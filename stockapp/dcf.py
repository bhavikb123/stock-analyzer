"""Discounted cash flow: what are the company's future cash flows worth today?

Free cash flow to the firm for what's left of this financial year and the next 10 years, then a terminal value:

    FCF = operating profit x (1 - tax) - reinvestment
    Value per share = (sum of discounted FCF + terminal value + cash + investments - debt) / shares

Banks and insurers get a different model (excess returns), because debt is their raw material
and "free cash flow" doesn't mean much for them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.optimize import brentq


@dataclass(frozen=True)
class DCFInputs:
    revenue: float            # last finished financial year
    growth: float             # average yearly growth in years 1-5, after this year; then fades to terminal by year 10
    margin_now: float
    margin_target: float      # reached by year 5
    wacc: float
    terminal_growth: float
    tax: float
    sales_to_capital: float   # $ of new sales per $1 reinvested
    terminal_roic: float      # return on new investment after year 10
    debt: float
    cash: float
    minority: float
    shares: float
    fx: float = 1.0           # reporting currency -> trading currency
    age: float = 0.0          # how much of this financial year is already over (0 to 1)
    first: float | None = None    # growth in this financial year. None means the same as in years 1-5
    investments: float = 0.0  # shares and bonds held for longer than a year
    shape: tuple | None = None    # how years 1-5 differ from their average, as in shape_of. None means they're all the same


def growth_path(near: float, proven: float) -> list[float]:
    """Sales growth in years 1 to 5: next year as expected, then most of what's above (or below) the lasting rate fades each year.

    A company that has already grown fast keeps some of it, so its lasting rate is higher. `proven`: the lower one of its growth
    last year and over the last 3 years. The three numbers come from SEC filings (research/growth_study.py).
    """
    lasting = TYPICAL_GROWTH + PROVEN_SHARE * float(np.clip(proven, 0, PROVEN_CAP))
    near = float(np.clip(near, -.30, 1.0))
    return [lasting + (near - lasting) * FADE ** t for t in range(5)]


# What really happened to companies like that: (at least this much next year, at least this much proven, the middle company's growth in years 1 to 5, cases).
# research/growth_study.py, US companies with over $1 billion of sales, starting in 2011 to 2023.
BEFORE = ((.40, .30, (.521, .268, .154, .121, .128), 122), (.20, .20, (.275, .188, .156, .142, .135), 305))


def happened_before(near: float, proven: float) -> tuple[tuple, int] | None:
    return next(((path, n) for a, b, path, n in BEFORE if near >= a and proven > b), None)


def average_growth(path: list[float]) -> float:
    return float(np.prod([1 + g for g in path]) ** (1 / len(path)) - 1)


def shape_of(path: list[float]) -> tuple:
    """Each year's growth against the average, so the user can move the average and keep the shape."""
    return tuple((1 + g) / (1 + average_growth(path)) for g in path)


def growth_in(i: DCFInputs, t: int) -> float:
    """Growth in one of years 1 to 5."""
    return (1 + i.growth) * i.shape[t - 1] - 1 if i.shape else i.growth


def project(i: DCFInputs) -> pd.DataFrame:
    """Year 0 is the financial year under way. Years 1 to 10 follow it."""
    rows, rev, rest = [], i.revenue, 1 - i.age
    fifth = growth_in(i, 5)
    for t in range(11):
        g = i.first if t == 0 and i.first is not None else i.growth if t == 0 else growth_in(i, t) if t <= 5 else fifth + (i.terminal_growth - fifth) * (t - 5) / 5
        m = i.margin_now + (i.margin_target - i.margin_now) * min(t, 5) / 5
        new = rev * (1 + g)
        nopat = new * m * (1 - i.tax)
        reinvest = (new - rev) / i.sales_to_capital
        # Cash arrives through the year, so on average halfway. Only what's left of this year still counts.
        left = rest if t == 0 else 1.0
        df = (1 + i.wacc) ** -(rest / 2 if t == 0 else rest + t - 0.5)
        fcf = nopat - reinvest
        rows.append({"Year": t, "Growth": g, "Revenue": new, "Operating margin": m,
                     "After-tax profit": nopat, "Reinvestment": reinvest, "Free cash flow": fcf,
                     "Discount factor": df, "Present value": fcf * left * df})
        rev = new
    return pd.DataFrame(rows).set_index("Year")


def value(i: DCFInputs) -> dict:
    if i.wacc <= i.terminal_growth + 0.005:
        raise ValueError(f"These DCF assumptions can't work together. The discount rate ({i.wacc:.1%}) has to be clearly above the growth after year 10 "
                         f"({i.terminal_growth:.1%}), or the value becomes infinite.")
    p = project(i)
    last = p.iloc[-1]
    nopat = last["Revenue"] * (1 + i.terminal_growth) * i.margin_target * (1 - i.tax)
    # Growing forever takes investment forever: growth / return on that investment
    fcf = nopat * (1 - i.terminal_growth / i.terminal_roic)
    tv = fcf / (i.wacc - i.terminal_growth)
    pv_tv = tv * (1 + i.wacc) ** -(10.5 - i.age)
    pv = float(p["Present value"].sum())
    ev = pv + pv_tv
    equity = ev - i.debt - i.minority + i.cash + i.investments
    return {"table": p, "pv_fcf": pv, "pv_terminal": pv_tv, "terminal_share": pv_tv / ev if ev else np.nan,
            "enterprise": ev, "equity": equity, "per_share": max(equity, 0) / i.shares * i.fx,
            # Sense check: what multiple of year-10 operating profit does the terminal value imply?
            "exit_ev_ebit": tv / (last["Revenue"] * i.margin_target) if i.margin_target > 0 else np.nan}


def grid(i: DCFInputs, x: str, xs, y: str, ys) -> pd.DataFrame:
    """Sensitivity table: value per share for every pair of assumptions."""
    def one(a, b):
        kw = {x: a, y: b}
        try:
            return value(replace(i, **kw))["per_share"]
        except ValueError:
            return np.nan
    return pd.DataFrame([[one(a, b) for a in xs] for b in ys], index=list(ys), columns=list(xs))


BEAR, BULL = (-0.04, 0.85, 0.01), (0.04, 1.10, -0.005)      # growth + points, margin x, discount rate + points


def scenarios(i: DCFInputs) -> dict[str, dict]:
    """Bear, base and bull. A single number pretends to know more than anyone does."""
    out = {}
    for name, (dg, dm, dw) in {"Bear": BEAR, "Base": (0, 1, 0), "Bull": BULL}.items():
        j = replace(i, growth=i.growth + dg, margin_target=i.margin_target * dm, wacc=i.wacc + dw)
        try:
            out[name] = {"inputs": j, "per_share": value(j)["per_share"]}
        except ValueError:
            pass
    return out


def what_matters(i: DCFInputs) -> list[tuple[str, float, float]]:
    """(plain name, value if it's worse, value if it's better), changing one thing at a time."""
    tests = (("Revenue growth<br>2 points off", {"growth": i.growth - .02}, {"growth": i.growth + .02}),
             ("Operating margin<br>2 points off", {"margin_target": i.margin_target - .02}, {"margin_target": i.margin_target + .02}),
             ("Discount rate<br>1 point off", {"wacc": i.wacc + .01}, {"wacc": i.wacc - .01}))
    out = []
    for name, worse, better in tests:
        try:
            out.append((name, value(replace(i, **worse))["per_share"], value(replace(i, **better))["per_share"]))
        except ValueError:
            pass
    return sorted(out, key=lambda x: abs(x[2] - x[1]), reverse=True)


def biggest_driver(i: DCFInputs) -> str | None:
    """Which bear-to-bull change moves the value most when it's the only thing that changes?"""
    tests = {"sales growth": [{"growth": i.growth + d} for d in (-0.04, 0.04)],
             "profit margin": [{"margin_target": i.margin_target * m} for m in (0.85, 1.10)],
             "the discount rate": [{"wacc": i.wacc + d} for d in (0.01, -0.005)]}
    gap = {}
    for name, pair in tests.items():
        try:
            lo, hi = (value(replace(i, **kw))["per_share"] for kw in pair)
            gap[name] = abs(hi - lo)
        except ValueError:
            pass
    return max(gap, key=gap.get) if gap and max(gap.values()) > 0 else None


def _solve(change, price: float, lo: float, hi: float) -> float | None:
    """The x between lo and hi where value(change(x)) equals the price, or None if there isn't one."""
    def gap(x):
        j = change(x)
        return value(j)["enterprise"] - (price / j.fx * j.shares + j.debt + j.minority - j.cash - j.investments)
    try:
        return float(brentq(gap, lo, hi)) if lo < hi else None
    except ValueError:
        return None


def implied_growth(i: DCFInputs, price: float) -> float | None:
    """Reverse DCF: what growth would you have to believe to pay today's price?"""
    return _solve(lambda x: replace(i, growth=x), price, -0.30, 0.80)


# The three assumptions, and how far each moves for one step of "a bit better on everything".
# One step is the same as going from the base case to the bull case.
def _together(i: DCFInputs, k: float) -> DCFInputs:
    return replace(i, growth=i.growth + 0.04 * k, margin_target=i.margin_target * (1 + 0.10 * k), wacc=i.wacc - 0.005 * k)


def price_needs(i: DCFInputs, price: float) -> dict[str, dict[str, float | None]]:
    """What today's price assumes about growth, margin and WACC: changing one alone, or all three together."""
    floor = i.terminal_growth + 0.006
    alone = {"growth": implied_growth(i, price),
             "margin_target": _solve(lambda x: replace(i, margin_target=x), price, 0.0, 0.95),
             "wacc": _solve(lambda x: replace(i, wacc=x), price, floor, 0.40)}
    both = dict.fromkeys(alone)
    if i.margin_target > 0:
        k = _solve(lambda x: _together(i, x), price, max(-9.9, (-0.30 - i.growth) / 0.04),
                   min((i.wacc - floor) / 0.005, (0.80 - i.growth) / 0.04, (0.95 / i.margin_target - 1) / 0.10))
        if k is not None:
            j = _together(i, k)
            both = {f: getattr(j, f) for f in alone}
    return {"alone": alone, "together": both}


# ------------------------------------------------------------------ sensible starting points

TYPICAL_GROWTH = 0.04     # median five-year sales growth of US companies with over $5B in sales
ECONOMY_GROWTH = 0.04     # long-run growth of the US economy in dollars, inflation included
MIN_GAP = 0.045
TYPICAL_RATIO = 0.83      # value over price for the middle one of the 45 non-banks in tickers.TOP_50, Dec 26, 2026 (weights_study.py --today)
SWING = 0.20              # a jump in this year's sales that matters
FADE = 0.2                # how much of the growth above the lasting rate is still there a year later
PROVEN_SHARE, PROVEN_CAP = 0.3, 0.40      # the lasting rate goes up by this share of growth the company has already proven, counted up to 40%
HIGH_MARGIN = 0.20
# What big US companies earned on new money 6 to 10 years later, a little above the low end of what the filings show:
# 18% to 32% with margins above 20%, and 13% to 24% with lower ones (research/README.md).
LASTING_RETURN = {"high": 0.20, "other": 0.15}


def wacc(cost_equity, rate, equity_value, debt, interest, tax) -> dict:
    kd = interest / debt if debt > 0 and math.isfinite(interest) else rate + 0.015
    kd = float(np.clip(kd, rate + 0.005, rate + 0.05))
    we = equity_value / (equity_value + debt)
    return {"wacc": we * cost_equity + (1 - we) * kd * (1 - tax), "cost_equity": cost_equity,
            "cost_debt": kd, "equity_weight": we, "tax": tax}


def _f(x, default=0.0):
    return float(x) if x is not None and math.isfinite(x) else default


def spare_investments(company: dict, y: pd.Series) -> float:
    """Long-term investments that belong to the owners, such as Apple's bonds or Coca-Cola's stakes in its bottlers.

    Operating profit leaves out what they earn, so a DCF misses them. Health insurers and GE hold theirs to pay
    future insurance claims, which Yahoo doesn't count as debt, so for them they aren't spare.
    """
    if is_financial(company) or company.get("industry") == "Healthcare Plans" or company.get("ticker") == "GE":
        return 0.0
    return max(_f(y.get("investments")), 0.0)


def usual_margin(margins: pd.Series) -> tuple[float, int]:
    """(average operating margin over the last 3 years, how many of them count).

    Years with less than half the latest margin are left out. After a jump like that, the old years say little about
    the business today. In the filings this predicted later margins better than a plain average (research/README.md).
    """
    m = margins.dropna().iloc[-3:]
    if len(m) and m.iloc[-1] > 0:
        m = m[m >= m.iloc[-1] / 2]
    return (float(m.mean()), len(m)) if len(m) else (float("nan"), 0)


def default_inputs(s: pd.DataFrame, company: dict, cost_equity: float, rate: float, analyst_growth: float, fx: float,
                   asof: pd.Timestamp | None = None, this_year: dict | None = None, latest: pd.Series | None = None) -> tuple[DCFInputs, dict, dict]:
    """Starting assumptions from the company's own numbers. Returns (inputs, wacc parts, notes).

    latest is the newest quarter's balance sheet. Debt and cash come from there, so they match today's share count:
    a company that borrows to buy back shares has fewer shares and more debt.

    analyst_growth is for next financial year. this_year is what analysts expect for the one under way: {"avg": sales, "growth"}.
    """
    y = s.iloc[:, -1]
    rev, year_end = float(y["revenue"]), s.columns[-1]
    margins = (s.loc["op_income"] / s.loc["revenue"]).dropna()
    margin = float(margins.iloc[-1])
    target, kept = usual_margin(margins)
    now = this_year or {}
    first, sales = _f(now.get("growth"), float("nan")), _f(now.get("avg"), float("nan"))
    # A year can be finished before Yahoo has the full report. Its sales are already in the estimates, so start from those.
    done = company.get("last_year_end")
    caught_up = isinstance(year_end, pd.Timestamp) and done is not None and done > year_end + pd.Timedelta(days=300) and sales > 0 and first > -1
    if caught_up:
        rev, year_end = sales / (1 + first), done
    elif sales > 0 and abs(sales / rev - 1 - first) < .02:
        first = sales / rev - 1         # Yahoo rounds the growth, so use the sales themselves
    # Sales that jump one year and fall back the next usually moved with a price, such as oil's. Margins move with it, so
    # an older year's margin on this year's sales would give a profit nobody expects. Take both from the same months.
    swing = first > SWING and math.isfinite(analyst_growth) and analyst_growth < 0 and math.isfinite(_f(company.get("op_margin"), float("nan")))
    if swing:
        margin = target = float(company["op_margin"])
    revs = s.loc["revenue"].dropna()
    cagr = float((revs.iloc[-1] / revs.iloc[0]) ** (1 / (len(revs) - 1)) - 1) if len(revs) > 1 else 0.05
    last = first if caught_up else float(revs.iloc[-1] / revs.iloc[-2] - 1) if len(revs) > 1 else 0.0
    proven = float(np.clip(min(last, cagr), 0, PROVEN_CAP))
    from_analysts = math.isfinite(analyst_growth)
    near = float(analyst_growth if from_analysts else cagr)
    path = growth_path(near, proven)
    growth = average_growth(path)
    tax = float(np.clip(_f(y["tax"] / y["pretax"] if y["pretax"] else np.nan, 0.21), 0.12, 0.30))
    debt, cash, held = _f(y["debt"]), _f(y["cash_inv"]), spare_investments(company, y)
    yearly_rate = abs(_f(y["interest"], float("nan"))) / debt if debt > 0 else float("nan")
    # Money tied up in running the business. Goodwill is left out: it's what was overpaid for past
    # purchases, and growing the business doesn't need it again.
    invested = _f(y["equity"]) + debt - cash - held - _f(y.get("goodwill"))
    s2c = float(np.clip(rev / invested, 1.0, 4.0)) if invested > 0 else 4.0
    mcap = _f(company["market_cap"]) / fx           # into the reporting currency
    b, b_date = y, s.columns[-1]
    if latest is not None and latest.name > s.columns[-1]:
        b, b_date = latest.reindex(y.index).fillna(y), latest.name
        debt, cash, held = _f(b["debt"]), _f(b["cash_inv"]), spare_investments(company, b)
    w = wacc(cost_equity, rate, mcap, debt, yearly_rate * debt, tax)
    # The economy grows about 4% a year before inflation is taken out, and nothing outgrows it forever.
    # The gap to the discount rate is at least the market's own (its premium), or low-risk companies explode.
    tg = float(np.clip(min(ECONOMY_GROWTH, rate, w["wacc"] - MIN_GAP), 0.0, ECONOMY_GROWTH))
    roic = max(w["wacc"] + 0.03, LASTING_RETURN["high" if target >= HIGH_MARGIN else "other"])
    age = (asof - year_end).days / 365.25 if asof is not None and isinstance(year_end, pd.Timestamp) else 0.0
    i = DCFInputs(rev, growth, margin, target, w["wacc"], tg, tax, s2c, roic, debt, cash,
                  _f(b["minority"]) + _f(b["preferred"]), company["shares"], fx, float(np.clip(age, 0, 1)), first if math.isfinite(first) else None, held, shape_of(path))
    notes = {"near": near, "proven": proven, "path": path, "from_analysts": from_analysts, "cagr": cagr, "years": len(revs) - 1, "kept": kept, "caught_up": caught_up,
             "year": year_end + pd.DateOffset(years=1) if isinstance(year_end, pd.Timestamp) else None,
             "balance": b_date if isinstance(b_date, pd.Timestamp) else None, "young": just_profitable(margins), "swing": swing}
    return i, w, notes


def just_profitable(margins: pd.Series) -> bool:
    """Made an operating loss in one of its last few annual reports, and a profit in the latest."""
    m = margins.dropna()
    return bool(len(m) > 1 and m.iloc[-1] > 0 and m.min() < 0)


# ------------------------------------------------------------------ banks and insurers

def is_financial(company: dict) -> bool:
    """Lenders and insurers. Visa and Mastercard are 'Financial Services' but earn fees."""
    ind = company.get("industry", "").lower()
    return any(w in ind for w in ("bank", "insurance", "capital markets"))


def excess_return_value(bvps: float, roe: float, payout: float, cost_equity: float,
                        years: int = 10, age: float = 0.0) -> dict:
    """Book value + the present value of earning more than shareholders require.

    ROE fades in a straight line to the cost of equity, since competition erodes it. `age`: years since the book value was
    reported. Owners need a return for that time too, less the dividends they were paid meanwhile.
    """
    bv, total, rows = bvps, bvps, []
    for t in range(1, years + 1):
        r = roe + (cost_equity - roe) * (t - 1) / (years - 1)
        extra = (r - cost_equity) * bv
        pv = extra / (1 + cost_equity) ** t
        total += pv
        rows.append({"Year": t, "Book value/share": bv, "ROE": r, "Excess profit/share": extra,
                     "Present value": pv})
        bv *= 1 + r * (1 - payout)
    since = total * ((1 + cost_equity) ** age - 1) - bvps * roe * payout * age
    return {"per_share": max(total + since, 0.0), "excess": total - bvps, "since": since, "table": pd.DataFrame(rows).set_index("Year")}
