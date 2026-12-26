"""Three-statement checks: do the income statement, balance sheet and cash flow agree with each
other, and is the profit backed by cash?"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def ratios(s: pd.DataFrame) -> pd.DataFrame:
    """Ratios by fiscal year. Rows are ratios, columns are years."""
    g = s.loc
    fcf = g["cfo"] + g["capex"]                     # capex is stored as a negative number
    invested = g["equity"] + g["debt"].fillna(0) - g["cash_inv"].fillna(0)
    tax = (g["tax"] / g["pretax"]).clip(0.0, 0.35).fillna(0.21)
    out = pd.DataFrame({
        "Revenue growth": g["revenue"].pct_change(fill_method=None),
        "Gross margin": g["gross_profit"] / g["revenue"],
        "Operating margin": g["op_income"] / g["revenue"],
        "Net margin": g["net_income"] / g["revenue"],
        "Free cash flow": fcf, "FCF margin": fcf / g["revenue"],
        "Cash conversion": (g["cfo"] / g["net_income"]).where(g["net_income"] > 0),
        "ROIC": (g["op_income"] * (1 - tax) / invested).where(invested > 0),
        "Interest coverage": g["ebit"] / g["interest"].abs().replace(0, np.nan),
        "Net debt / EBITDA": (g["debt"] - g["cash_inv"]) / g["ebitda"],
        "Diluted shares": g["diluted_shares"],
        "Stock pay / revenue": g["sbc"] / g["revenue"],
    })
    return out.T


def volatility(prices: pd.Series, days: int = 252) -> float:
    """Yearly volatility from daily moves over the last year. The one figure every page shows, and the forecast's "last year"."""
    r = np.log(prices.dropna()).diff().dropna()
    return float(r.iloc[-days:].std() * np.sqrt(252)) if len(r) >= days else float("nan")


def roe(s: pd.DataFrame) -> float:
    """Return on common equity in the latest fiscal year, on the average of the opening and closing equity.

    Preferred shares and their dividends are left out, because that money isn't the common owners'."""
    y = s.iloc[:, -1]
    profit = y["ni_common"] if math.isfinite(y.get("ni_common", math.nan)) else y["net_income"]
    return float(profit / (s.loc["equity"] - s.loc["preferred"].fillna(0)).iloc[-2:].mean())


def cushion(s: pd.DataFrame) -> float:
    """Tangible common equity / tangible assets: how much a bank or insurer could lose before its owners have nothing left."""
    y = s.iloc[:, -1]
    soft, pref = (0.0 if math.isnan(y[k]) else float(y[k]) for k in ("goodwill", "preferred"))
    return float((y["equity"] - pref - soft) / (y["assets"] - soft))


# The ratios on the Financials page: key -> (name, glossary entry, unit, is higher better?, which kind of company).
KEY_RATIOS = {
    "rev_growth": ("Revenue growth, full year", "rev_growth", "%", True, "all"),
    "op_margin": ("Operating margin", "margin", "%", True, "company"),
    "net_margin": ("Net margin", "margin", "%", True, "all"),
    "roe": ("Return on equity", "roe", "%", True, "all"),
    "roic": ("ROIC", "roic", "%", True, "company"),
    "roa": ("Return on assets", "roa", "%", True, "bank"),
    "fcf_margin": ("Free cash flow margin", "fcf_margin", "%", True, "company"),
    "current": ("Current ratio", "current_ratio", "x", True, "company"),
    "debt_equity": ("Debt to equity", "debt_equity", "x", False, "company"),
    "interest_cov": ("Interest coverage", "interest_cov", "x", True, "company"),
    "cushion": ("Equity cushion", "cushion", "%", True, "bank"),
    "payout": ("Payout ratio", "payout", "%", False, "bank"),
    "pe": ("P/E ratio", "pe", "x", False, "all"),
    "pb": ("Price to book", "pb", "x", False, "bank"),
}


def key_ratios(company: dict, s: pd.DataFrame, bank: bool) -> dict[str, float]:
    """The most used ratios, from the latest fiscal year. NaN when one is missing or means nothing."""
    y, r = s.iloc[:, -1], ratios(s).iloc[:, -1]
    owners = y["equity"] - (0.0 if math.isnan(y["preferred"]) else y["preferred"])
    price = lambda k: x if math.isfinite(x := company.get(k, math.nan)) and x > 0 else math.nan  # noqa: E731
    v = {"rev_growth": r["Revenue growth"], "net_margin": r["Net margin"], "roe": roe(s) if owners > 0 else math.nan, "pe": price("pe")}
    if bank:
        v |= {"roa": y["net_income"] / s.loc["assets"].iloc[-2:].mean(), "cushion": cushion(s), "payout": company.get("payout", math.nan), "pb": price("pb")}
    else:
        due = y.get("current_liabilities", math.nan)
        v |= {"op_margin": r["Operating margin"], "roic": r["ROIC"], "fcf_margin": r["FCF margin"], "interest_cov": r["Interest coverage"],
              "current": y.get("current_assets", math.nan) / due if due > 0 else math.nan,
              "debt_equity": y["debt"] / y["equity"] if y["equity"] > 0 else math.nan}
    return {k: float(v[k]) for k, (_, _, _, _, who) in KEY_RATIOS.items() if who in ("all", "bank" if bank else "company")}


NO_INTEREST = " Yahoo doesn't have its interest cost, so we couldn't check that part."
FLOOR = 0.03        # international bank rules (Basel III) set this minimum for a similar measure, the leverage ratio


def _near(a, b, tol):
    return abs(a - b) <= tol * max(abs(a), abs(b), 1.0)


def years_of(x: float) -> str:
    """0.1 -> "1 month", 2.4 -> "2.4 years"."""
    months = max(1, round(x * 12))
    return f"{months} month{'s' * (months > 1)}" if x < 1.5 else f"{x:.1f} years"


def _usual_cash(conv: pd.Series) -> str:
    """Put a weak year in context: was the year before fine, or weak too?"""
    before = float(conv.iloc[-2]) if len(conv) > 1 else float("nan")
    if not math.isfinite(before):
        return ""
    return (f" It was ${before:.2f} the year before, and one year can mislead." if before >= .9 else
            f" It was ${before:.2f} the year before too. Two weak years are worth a look: the cash flow statement shows if large one-time payments explain them.")


TIE = "Do the statements tie together?"
MATTERS = "What an investor should know"


def statement_checks(s: pd.DataFrame, financial: bool = False, needed_return: float = float("nan"), canadian: bool = False) -> list[dict]:
    """Two kinds: do the statements tie together (bookkeeping), and the few things that matter to an owner.
    status: ok / watch / na. Uses the latest year unless it says otherwise. `needed_return` is a bank's cost of equity."""
    y = s.iloc[:, -1]
    r = ratios(s)
    ry = r.iloc[:, -1]
    out = []

    def add(kind, name, value, ok, good, bad, why=""):
        known = value is not None and math.isfinite(value)
        out.append({"kind": kind, "name": name, "status": "na" if not known else "ok" if ok else "watch",
                    "text": "Not enough data." if not known else good if ok else bad, "why": why})

    a, le = y["assets"], y["liabilities"] + y["total_equity"]
    add(TIE, "Assets = liabilities + equity", float(a - le), _near(a, le, 0.005),
        "The balance sheet balances.", f"Off by {abs(a - le) / a:.1%} of assets. Likely a data gap.")
    ni, cni = y["net_income"], y["cf_net_income"]
    add(TIE, "Profit starts the cash flow statement", float(ni - cni), _near(ni, cni, 0.05),
        "Net income matches on both statements.",
        "Net income differs between statements, often from minority owners or a sold-off division.")
    fx = 0 if math.isnan(y["fx_effect"]) else y["fx_effect"]
    calc = y["cash_begin"] + y["cash_change"]
    ok = _near(calc, y["cash_end"], 0.01) or _near(calc + fx, y["cash_end"], 0.01)
    add(TIE, "Opening cash + change = closing cash", float(calc - y["cash_end"]), ok,
        "The year's cash movement adds up.", "The cash roll-forward doesn't add up in this data.")
    add(TIE, "Closing cash = balance sheet cash", float(y["cash_end"] - y["cash_bs"]),
        _near(y["cash_end"], y["cash_bs"], 0.05), "Both statements show the same cash.",
        "They differ. Usually restricted cash, which only the cash flow statement includes.")

    if financial:
        earns, own = roe(s), cushion(s)
        if math.isfinite(needed_return):
            add(MATTERS, "Return on equity", earns, earns >= needed_return, f"It earned {earns:.1%} on its owners' money last year. They need about {needed_return:.1%}.",
                f"It earned {earns:.1%} on its owners' money last year, below the {needed_return:.1%} they need.", "It only adds value when it earns more on its owners' money than they could get elsewhere for the same risk.")
        text = f"Its owners' own money covers ${own * 100:.2f} of every $100 it holds."
        add(MATTERS, "Cushion against losses", own, own >= FLOOR + .01, text, text, f"That's what it can lose before the owners have nothing left. International bank rules set a floor of {FLOOR:.0%} for a similar measure. "
            + ("Canadian banks look lower than US ones, partly because of accounting rules." if canadian else ""))
    else:
        cc = float(ry["Cash conversion"])
        add(MATTERS, "Cash behind the profit", cc, cc >= 0.9, f"${cc:.2f} of operating cash per $1 of profit.",
            f"Only ${cc:.2f} of operating cash per $1 of profit." + _usual_cash(r.loc["Cash conversion"]), "Profit includes judgement calls. Cash is harder to dress up, so the two should be close. $0.90 or more passes.")
        nd, ic = float(ry["Net debt / EBITDA"]), float(ry["Interest coverage"])
        covered = (f" Operating profit covers its interest {ic:.0f} times." if math.isfinite(ic) and ic >= 1 else " Operating profit doesn't cover its interest." if math.isfinite(ic) else
                   NO_INTEREST if y["debt"] > 0 else "")
        low = nd < 3 and y["ebitda"] > 0 and not ic < 4
        held = float(y.get("investments", float("nan"))) / float(y["debt"]) if y["debt"] > 0 else float("nan")
        text = ("It has more cash than debt." if nd < 0 else f"After using its cash, paying off its debt would take about {years_of(nd)} of profit, measured as EBITDA."
                + (f" It also has long-term investments worth {held:.0%} of that debt." if held >= .25 else "")) if y["ebitda"] > 0 else "EBITDA is negative, so debt can't be paid from earnings."
        add(MATTERS, "Debt", nd, low, text + covered, text + covered, "EBITDA is a year's profit before interest, tax and depreciation. Under 3 years of it, with interest covered 4 times, is usually comfortable.")
        m = r.loc["Operating margin"].dropna()
        ch = float(m.iloc[-1] - m.iloc[0]) if len(m) >= 3 else float("nan")
        add(MATTERS, "Margins", ch, ch > -0.02, f"Operating margin moved {ch * 100:+.1f} points since {m.index[0].year}." if len(m) else "",
            f"Operating margin fell {abs(ch) * 100:.1f} points since {m.index[0].year}." if len(m) else "", "A falling margin often means rivals are forcing prices down or costs are rising. A fall of under 2 points passes.")
    sh = s.loc["diluted_shares"].dropna()
    g = float(sh.iloc[-1] / sh.iloc[0] - 1) if len(sh) >= 3 else float("nan")
    since = f" since {sh.index[0].year}." if len(sh) else ""
    add(MATTERS, "Share count", g, g < 0.03, (f"It has {abs(g):.1%} fewer shares{since}" if g < 0 else f"Share count grew only {g:.1%}{since}"),
        f"Share count grew {g:.1%}{since}", "More shares means each one owns less of the company. Fewer means yours owns more. Growth under 3% passes.")
    return out


def beta_parts(prices: pd.Series, market: pd.Series, weeks: int = 104) -> dict | None:
    """The same beta as model.raw_beta, split up: correlation x (stock volatility / market volatility)."""
    df = np.log(pd.concat([prices, market], axis=1, join="inner").dropna()).iloc[-(weeks * 5 + 1):]
    r = (df - df.shift(5)).dropna().to_numpy()
    if len(r) < 200:
        return None
    a, b = r.std(axis=0, ddof=1) * np.sqrt(252 / 5)
    c = float(np.corrcoef(r[:, 0], r[:, 1])[0, 1])
    return {"correlation": c, "stock": float(a), "market": float(b), "beta": float(c * a / b)}


def after_reports(earnings: pd.DataFrame | None, prices: pd.Series) -> pd.DataFrame:
    """Each past report with the share price's move on the first day that could react to it."""
    need = {"eps_estimate", "eps_reported", "surprise_pct"}
    if earnings is None or not need <= set(earnings):
        return pd.DataFrame()
    d = earnings.dropna(subset=["surprise_pct"]).copy()
    d["move"] = prices.pct_change().reindex(d.index)
    return d
