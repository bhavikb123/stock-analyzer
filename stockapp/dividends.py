"""Dividends: the regular yearly rate, growth, streaks and whether the company can afford them.

Yahoo's dividend history has three traps, and each one gives a wrong growth rate or a false "cut":
  - one-off SPECIAL dividends (Costco's $30 in 2026), so they're split out first
  - ex-dates that slip into the next calendar year, or a payment missing from the data, so a year's
    regular dividend is its AVERAGE payment x payments a year, never a plain sum
  - payments set in another currency, which change a little every time (see `varies`)
Amounts are per share, adjusted for splits.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

FREQ = {12: "monthly", 4: "every three months", 2: "twice a year", 1: "once a year"}
STOPPED_AFTER = 1.6          # no payment for this many usual gaps means the dividend has stopped


def _times_a_year(gap_days: float) -> int:
    return min(FREQ, key=lambda n: abs(math.log(gap_days / (365.25 / n))))


def split_special(d: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(regular, special) payments. Special = far bigger than the payments on both sides, or off the usual schedule."""
    d = d[d > 0].sort_index()
    if len(d) < 5:
        return d, d.iloc[:0]
    days = np.array([x.toordinal() for x in d.index])
    v, gaps, special = d.to_numpy(), np.diff(days), np.zeros(len(d), bool)
    for k in range(1, len(d)):
        near = gaps[max(0, k - 9):k + 8]
        usual = float(np.median(near))
        before, after = v[max(0, k - 4):k][~special[max(0, k - 4):k]], v[k + 1:k + 5]
        big = len(before) and v[k] > 1.8 * np.median(before)
        squeezed = gaps[k - 1] < .55 * usual and (k == len(d) - 1 or gaps[k - 1] + gaps[k] < 1.45 * usual)
        special[k] = (big and len(after) > 0 and v[k] > 1.8 * np.median(after)) or (squeezed and (big or v[k] < .55 * np.median(before)))
    return d[~special], d[special]


def yearly(regular: pd.Series) -> pd.Series:
    """Regular dividend per share for each calendar year: average payment x payments a year."""
    out = {}
    gap = regular.index.to_series().diff().dt.days
    gap = gap.where(gap < 500, -regular.index.to_series().diff(-1).dt.days)     # first payment, or first after a pause: look ahead
    for y, x in regular.groupby(regular.index.year):
        # The lower middle gap before this year's payments, so one missing payment doesn't look like a new schedule.
        g = sorted(gap[x.index].dropna())
        out[int(y)] = float(x.mean()) * _times_a_year(g[(len(g) - 1) // 2] if g else 365.25)
    return pd.Series(out, dtype=float)


def find_cuts(regular: pd.Series, y: pd.Series, slack: float) -> list[int]:
    """Years when the regular dividend fell by more than `slack`, or stopped. A cut is dated by its first lower payment."""
    v = regular.to_numpy()

    def fell_in(k: int, n: int) -> bool:
        """Was a payment that year lower than the one before it, and lower than the same one a year earlier?"""
        return any(regular.index[i].year == k and v[i] < v[i - 1] * (1 - slack) and v[i] < v[max(i - n, 0)] * (1 - slack) for i in range(1, len(v)))
    paid, count, out = regular.groupby(regular.index.year).sum(), regular.groupby(regular.index.year).size(), []
    for a, b in zip(y.index[:-1], y.index[1:]):
        if b - a > 1:                                       # whole years with nothing paid
            out.append(int(a) + 1)
        # The total has to fall too. A move from 2 payments a year to 4 makes each one smaller without being a cut,
        # and the year it happens (Accenture, 2019) can look low until the next one.
        elif y[b] < y[a] * (1 - slack) and paid[b] < paid[a] * (1 - slack) and not (y.get(b + 1, 0) >= y[a] and count[b + 1] > count[b]):
            # One cut in the middle of a year lowers two yearly averages: AT&T cut once, in 2022, and 2023 is lower than 2022 too.
            year = int(a) if not fell_in(b, count[a]) and fell_in(a, count[a]) else int(b)
            if year not in out:
                out.append(year)
    return out


def share_prices(adjusted: pd.Series, paid: pd.Series | None) -> pd.Series:
    """What the shares really traded at. Our price history is adjusted for dividends: every earlier price is lowered by
    the part of it each dividend was worth. This undoes that, from the newest dividend back."""
    if paid is None or paid.empty or len(adjusted) < 2:
        return adjusted
    a = adjusted.to_numpy(float)
    out, factor, end = a.copy(), 1.0, len(a)
    for day, amount in paid[::-1].items():
        i = int(adjusted.index.searchsorted(day))
        if not 0 < i < len(a):
            continue
        out[i:end], end = a[i:end] / factor, i
        factor = a[i - 1] / (a[i - 1] / factor + amount)
    out[:end] = a[:end] / factor
    return pd.Series(out, adjusted.index, name=adjusted.name)


def analyse(history: pd.Series, price: float, asof: pd.Timestamp, next_ex: pd.Timestamp | None = None) -> dict | None:
    """Everything the Dividends page shows about the payments. None if the company doesn't pay one now."""
    d = history[(history > 0) & (history.index <= asof)].sort_index()
    if d.empty:
        return None
    reg, spec = split_special(d)
    gaps = np.diff([x.toordinal() for x in reg.index[-9:]])
    n = _times_a_year(float(np.median(gaps))) if len(gaps) else 4
    last, gap = reg.index[-1], 365.25 / n
    if (asof - last).days > STOPPED_AFTER * gap + 30:
        return None
    # Twice-a-year payers often split it unevenly, so add up the last two. Others: latest payment x payments a year.
    recent = reg.iloc[-n:] if n == 2 and len(reg) >= 2 else None
    rate = float(recent.sum()) if recent is not None else float(reg.iloc[-1]) * n
    moves = reg.iloc[-13:].diff().dropna()
    varies = bool(n >= 2 and len(moves) >= 6 and (moves < -1e-9).sum() >= 3 and (moves.abs() < 1e-9).mean() < .5)
    y = yearly(reg)
    paid = reg.groupby(reg.index.year).sum()
    step = (y / y.shift(1)).where(lambda x: x >= 1, paid / paid.shift(1)) - 1      # see find_cuts on schedule changes
    cuts = find_cuts(reg, y, .10 if varies else .02)
    streak = 0
    for k in y.index[::-1]:
        this = step[k] if k - 1 in y.index else float("nan")
        if k == asof.year and not (this > .001):
            if (reg.index.year == k).sum() < n and not this < -.005:
                continue                                    # the yearly raise may still come
            break
        if not this > .001:
            break
        streak += 1
    done = y[y.index < asof.year] if (reg.index.year == asof.year).sum() < n else y
    # Growth needs years in a row. A pause in payments (Disney, 2020 to 2022) starts the count again.
    span = 0
    while span < min(5, len(done) - 1) and done.index[-1 - span] - done.index[-2 - span] == 1:
        span += 1
    growth = float((done.iloc[-1] / done.iloc[-1 - span]) ** (1 / span) - 1) if span else float("nan")
    future = next_ex is not None and pd.notna(next_ex) and next_ex > asof
    return {"rate": rate, "yield": rate / price if price else float("nan"), "times": n, "latest": float(reg.iloc[-1]), "last_ex": last,
            "next_ex": next_ex if future else last + pd.Timedelta(days=round(gap)), "next_known": bool(future),
            "yearly": y, "special": spec.groupby(spec.index.year).sum() if len(spec) else pd.Series(dtype=float),
            "last_special": (spec.index[-1], float(spec.iloc[-1])) if len(spec) and (asof - spec.index[-1]).days < 366 else None,
            "growth": growth, "span": span, "grew_from": int(done.index[-1 - span]) if span else None, "grew_to": int(done.index[-1]) if len(done) else None,
            "streak": streak, "streak_from_start": streak >= len(y) - 1, "since": int(y.index[0]), "cuts": cuts, "varies": varies}


def afford(s: pd.DataFrame | None) -> dict | None:
    """The latest year's dividends against profit and free cash flow, all in the reporting currency."""
    if s is None or "div_paid" not in s.index:
        return None
    y = s.iloc[:, -1]
    paid = y["div_paid"] if math.isfinite(y["div_paid"]) else y["div_all"]
    if not math.isfinite(paid) or paid == 0:
        return None
    paid, profit, fcf = abs(float(paid)), float(y["net_income"]), float(y["cfo"] + y["capex"])
    return {"paid": paid, "with_preferred": not math.isfinite(y["div_paid"]), "profit": profit, "fcf": fcf, "cfo": float(y["cfo"]), "year": s.columns[-1],
            "of_profit": paid / profit if profit > 0 else float("nan"), "of_cash": paid / fcf if fcf > 0 else float("nan"),
            "net_debt": float((y["debt"] - y["cash_inv"]) / y["ebitda"]) if y["ebitda"] > 0 else float("nan")}


def buybacks(s: pd.DataFrame | None) -> float:
    """What the company spent on its own shares in its latest year, in the reporting currency."""
    x = float(s.loc["buybacks"].iloc[-1]) if s is not None and "buybacks" in s.index else float("nan")
    return abs(x)


def verdict(a: dict, m: dict | None, bank: bool, asof: pd.Timestamp) -> tuple[str, str, list[str]]:
    """Can it keep paying? (status: ok / watch / na, one sentence, at most two facts behind it)."""
    if m is None:
        status, say = "na", "Yahoo Finance didn't return the accounts, so we can't tell if it can afford the dividend."
    elif m["profit"] <= 0:
        status, say = "watch", "The company lost money last year, so the dividend wasn't paid from profit."
    else:
        p, c = m["of_profit"], math.inf if m["fcf"] <= 0 else m["of_cash"]
        cents = lambda x: f"${x:.2f}" if x >= .995 else f"{x * 100:.0f} cent{'' if round(x * 100) == 1 else 's'}"  # noqa: E731
        say = f"Dividends took {cents(p)} of each $1 of profit"
        if bank or math.isnan(c):
            status = "ok" if p <= .75 else "watch"
            say += ", which leaves room if profit falls." if p <= .75 else ", which leaves little room if profit falls." if p <= 1 else ". That's more than it earned."
        elif c <= 1:
            status = "ok" if p <= .75 and c <= .8 else "watch"
            say += f" and {cents(c)} of each $1 of free cash flow. " + ("That leaves room if business gets worse." if status == "ok" else "That leaves little room if business gets worse.")
        else:
            status = "watch"
            say += (", but free cash flow was below zero" if c == math.inf else f"{' and' if p > 1 else ', but'} {cents(c)} of each $1 of free cash flow") + \
                   (". That's more than it earned, and" if p > 1 else ". So") + " last year's cash didn't cover them. The rest came from savings or borrowing."
    facts = []
    if m and not bank and m["profit"] > 0 and m["fcf"] < .75 * m["profit"] and m["of_cash"] > 1:
        facts.append(f"The business itself brought in enough cash, ${m['cfo'] / m['profit']:.2f} for each $1 of profit. Most of it went into equipment and buildings, called capital spending, which can pay off later." if m.get("cfo", 0) >= .9 * m["profit"] else
                     "Its free cash flow was far below its profit. A big one-time payment can cause that, and the Financials page shows whether the year before was weak too.")
    recent = [c for c in a["cuts"] if c > asof.year - 10]
    years = asof.year - max(a["since"], asof.year - 10)
    if recent:
        facts.append(f"It fell in {', '.join(map(str, recent))}." + (" Some of that can be the exchange rate." if a["varies"] else ""))
        if status == "ok" and recent[-1] > asof.year - 5:
            status, say = "watch", f"{say[:-1]}, but it was lowered in {recent[-1]}."
    elif years >= 3:
        facts.append(f"It hasn't been cut in the last {years} years.")
    if m and not bank and m["net_debt"] >= 3:
        facts.append(f"Paying off its debt, after using its cash, would take {m['net_debt']:.1f} years of EBITDA, and lenders get paid first.")
        if status == "ok":
            status, say = "watch", f"{say[:-1]}, but the company has a lot of debt."
    return status, say, facts


def before_the_cut(a: dict, cpi: pd.Series | None, asof: pd.Timestamp) -> dict | None:
    """After a cut in the last 10 years: is the dividend still worth less than before it, once prices are counted?
    Growth measured from just after a cut looks great, because it starts from almost nothing."""
    recent = [c for c in a["cuts"] if c > asof.year - 10]
    if not recent or cpi is None or a["grew_to"] not in cpi.index:
        return None
    old = a["yearly"][(a["yearly"].index < recent[0]) & a["yearly"].index.isin(cpi.index)]
    if old.empty or old.index[-1] >= a["grew_to"]:
        return None
    needed, now = float(old.iloc[-1] * cpi[a["grew_to"]] / cpi[old.index[-1]]), float(a["yearly"][a["grew_to"]])
    return {"year": int(old.index[-1]), "was": float(old.iloc[-1]), "needed": needed, "below": 1 - now / needed} if now < .98 * needed else None


def after_inflation(a: dict, cpi: pd.Series | None) -> dict | None:
    """Did the dividend keep up with prices? Yearly averages against yearly averages."""
    if cpi is None or not a["span"] or a["grew_from"] not in cpi.index or a["grew_to"] not in cpi.index or not a["yearly"][a["grew_from"]] > 0:
        return None
    prices = float((cpi[a["grew_to"]] / cpi[a["grew_from"]]) ** (1 / a["span"]) - 1)
    return {"prices": prices, "real": (1 + a["growth"]) / (1 + prices) - 1, "needed": float(a["yearly"][a["grew_from"]] * cpi[a["grew_to"]] / cpi[a["grew_from"]])}
