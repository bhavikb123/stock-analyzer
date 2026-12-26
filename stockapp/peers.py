"""Comparable companies: how does the price tag look next to competitors'?

Two price tags are used: forward P/E, and EV/EBITDA, which also counts debt. The value is the average of the two.

Every peer is checked on the same four things: business, size, growth and margin. McKinsey's advice is to pick peers with similar growth and return on capital, even if that leaves very few (research/README.md has the sources).
Return on capital needs every peer's full accounts, so margin stands in for it. Banks are checked on return on equity.
Each peer counts once for every check it passes, so the most alike ones decide the value. One that passes none doesn't
count, one that's over five times bigger or smaller, or over 30 points apart in margin, counts once at most, and there's no answer with fewer than two.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from stockapp.dcf import is_financial
from stockapp.tickers import CROSS_LISTED, RESEARCH

COLUMNS = {  # label -> (company field, format, is a multiple?)
    "P/E": ("pe", "x", True), "Forward P/E": ("pe_fwd", "x", True),
    "EV/EBITDA": ("ev_ebitda", "x", True), "Expected growth": ("growth_next", "%", False),
    "Gross margin": ("gross_margin", "%", False), "Operating margin": ("op_margin", "%", False),
    "Net margin": ("net_margin", "%", False), "Return on equity": ("roe", "%", False),
}


def peer_table(company: dict, peers: list[dict]) -> pd.DataFrame:
    rows = {}
    for c in [company] + peers:
        rows[c["ticker"]] = {"Name": c["name"], "Market cap": c.get("cap_common", c["market_cap"]),
                             **{lab: c.get(f, float("nan")) for lab, (f, _, _) in COLUMNS.items()}}
    df = pd.DataFrame(rows).T
    for lab, (_, _, mult) in COLUMNS.items():
        df[lab] = pd.to_numeric(df[lab], errors="coerce")
        if mult:
            df[lab] = df[lab].where(df[lab] > 0)    # negative multiples mean nothing
    return df


FEWEST = 2              # an average of one company is just that company
LEAST_MULTIPLE = 4      # and one below this says the profit is about to fall, or was a one-off
MAX_MULTIPLE = 100      # a P/E above this says the profit is close to zero, and one of them would wreck an average


def counts(df: pd.DataFrame, ticks: dict[str, int], lab: str = "Forward P/E") -> pd.Series:
    """How much each peer counts for, as shares of 1: once for every check it passes. All zero if fewer than two count."""
    x = df[lab].iloc[1:]
    use = x.notna() & (x <= MAX_MULTIPLE if COLUMNS[lab][2] else True)
    w = pd.Series({t: ticks.get(t, 0) for t in x.index}, dtype=float).where(use, 0.0)
    return w / w.sum() if (w > 0).sum() >= FEWEST else w * 0


def typical(df: pd.DataFrame, ticks: dict[str, int]) -> pd.Series:
    """The peers' average on every measure, weighted by how alike they are."""
    out = {}
    for lab in COLUMNS:
        w = counts(df, ticks, lab)
        out[lab] = float((df[lab].iloc[1:].fillna(0) * w).sum()) if w.sum() else float("nan")
    return pd.Series(out)


def implied_prices(company: dict, typ: pd.Series) -> dict[str, float]:
    """The share price if this company cost as much as its peers, by each measure.

    P/E is the forward one, or the one on past profit if no forward one exists. EV/EBITDA prices the whole company, debt included,
    so the debt comes off again (cash and debt here are what Yahoo used). Banks and insurers have no EV/EBITDA: debt is their raw material.
    """
    out = {}
    for lab, eps in (("Forward P/E", company["eps_fwd"]), ("P/E", company["eps"])):
        if math.isfinite(eps) and eps > 0 and math.isfinite(typ[lab]):
            out[lab] = float(eps * typ[lab])
            break
    own, ev, cap = (company.get(k, float("nan")) for k in ("ev_ebitda", "ev", "market_cap"))
    if not is_financial(company) and all(map(math.isfinite, (own, ev, cap, typ["EV/EBITDA"]))) and 0 < own and ev > 0:
        worth = typ["EV/EBITDA"] / own * ev - (ev - cap)
        if worth > 0:                       # with a lot of debt, a lower multiple can leave nothing for the shares
            out["EV/EBITDA"] = float(worth / cap * company["price"])
    return out


def peer_value(company: dict, typ: pd.Series) -> float:
    """The average of those prices. On 505 US companies in 2011 to 2025, the average of the two was closer to the share price than P/E
    alone, in the earlier years and the later ones (research/weights_study.py). On one day in December 2026 P/E alone was closer, except for companies over $100 billion, where it was a tie (multiples_study.py). We went with the 15 years."""
    got = implied_prices(company, typ)
    return sum(got.values()) / len(got) if got else float("nan")


def reading(df: pd.DataFrame, med: pd.Series, bank: bool = False) -> list[str]:
    """Plain-English comparison with the peers' average. Describes, never recommends. Banks are read on return on equity, like the table."""
    me, out = df.iloc[0], []
    lab = "Forward P/E" if np.isfinite(me["Forward P/E"]) else "P/E"
    their = peer = "its peers"
    if np.isfinite(me[lab]) and np.isfinite(med[lab]):
        d = me[lab] / med[lab] - 1
        out.append(f"Investors pay **\\${me[lab]:.0f}** for each \\$1 of profit {'expected over the next 12 months' if 'F' in lab else 'from the last 12 months'} ({'forward P/E' if 'F' in lab else 'P/E'}), "
                   + (f"**{d + 1:.0f} times as much** as for {their} (\\${med[lab]:.0f})." if d > 1.5 else
                      f"**{abs(d):.0%} {'more' if d > 0 else 'less'}** than for {their} (\\${med[lab]:.0f})."
                      if abs(d) > 0.05 else f"about the same as for {their} (\\${med[lab]:.0f})."))
    earns = "Return on equity" if bank else "Operating margin"
    gap = {c: (me[c] - med[c]) * 100 for c in ("Expected growth", earns)
           if np.isfinite(me[c]) and np.isfinite(med[c])}
    words = {"Expected growth": ("Analysts expect its sales to grow", "faster", "slower"), "Operating margin": ("It keeps", "more", "less"),
             "Return on equity": ("It earns", "more", "less")}
    of = {"Operating margin": "of each \\$1 of sales", "Return on equity": "a year on each \\$1 of its owners' money"}
    for c, g in gap.items():
        a, up, down = words[c]
        if abs(g) < .5:
            out.append(f"{a} about as fast as {peer}." if c == "Expected growth" else f"{a} about as much {of[c]} as {peer} ({c.lower()}).")
            continue
        n = "point" if c == "Expected growth" else "cent"
        n += "s" * (round(abs(g)) != 1)
        out.append(f"{a} **{abs(g):.0f} {n} {up if g > 0 else down}** than {peer}."
                   if c == "Expected growth" else f"{a} **{abs(g):.0f} {n} {up if g > 0 else down}** {of[c]} than {peer} ({c.lower()}).")
    if len(gap) == 2 and np.isfinite(me[lab]) and np.isfinite(med[lab]):
        it = "return on equity" if bank else "margin"
        up, down = ([w for w, g in zip(("growth", it), gap.values()) if s * g >= .5] for s in (1, -1))
        better, dear = len(up), me[lab] > med[lab]
        if abs(me[lab] / med[lab] - 1) <= .05 or not up and not down:
            return out
        if len(up) + len(down) == 1:        # the other one is about the same
            out.append(f"So buyers pay {'more' if dear else 'less'}{', which fits its' if bool(up) == dear else ' even though it has'} {('faster' if up else 'slower') if (up or down)[0] == 'growth' else 'higher' if up else 'lower'} {(up or down)[0]}."
                       + ("" if bool(up) == dear else " Something else has to explain it, such as " + ("faster growth later on, steadier profit or lower risk." if dear else "doubts that it will last.")))
            return out
        out.append({(True, 2): f"So buyers pay more, and get faster growth and a higher {it} for it.",
                    (True, 0): f"So buyers pay more even though growth is slower and {it} is lower. Something else has to explain it, such as faster growth later on, steadier profit or lower risk.",
                    (False, 2): f"So buyers pay less even though growth and {it} are better. That can mean they don't expect it to last.",
                    (False, 0): f"So buyers pay less, which fits its slower growth and lower {it}."}
                   .get((bool(dear), better), f"It's better on one and worse on the other, so growth and {it} alone don't settle which should cost more."))
    return out


# What makes two companies alike. The same limits for every company.
SIZE_LIMIT, POINTS_LIMIT, CLOSE = 2, 0.05, 3
MARGIN_FAR = 0.30   # the same for margin, in points: Visa keeps 66% of its sales and American Express 19%
GROWTH_FAR = 0.15   # a peer growing this many points faster or slower is never a close match: Google isn't Apple
TOO_FAR = 5         # beyond this many times the size, passing the other three isn't enough: Ford isn't Tesla
ALIKE = {
    "Business": "A rival on our own list, or a company Yahoo Finance puts in the same industry. We made the list from annual reports, and the table says what they compete in. They share customers, costs and risks.",
    "Size": f"Between half and twice the market value. Giants are safer but have less room to grow. More than {TOO_FAR} times bigger or smaller is never a close match.",
    "Growth": f"The sales growth analysts expect next year, within {POINTS_LIMIT * 100:.0f} points. Forward P/E looks ahead, so growth should too: across 484 S&P 500 companies, a higher forward P/E went with faster expected growth.",
    "Margin": f"Operating margin over the last 12 months within {POINTS_LIMIT * 100:.0f} points. Companies that keep a similar share of each sale tend to run a similar business.",
}
ROE_CHECK = f"Return on equity within {POINTS_LIMIT * 100:.0f} points. Banks that earn a similar profit on their owners' money tend to run a similar business."


def research(company: dict, peer: dict) -> dict | None:
    """What we wrote down about this pair in peers.json: what they compete in and why. The other way around if only that is there."""
    home = lambda t: CROSS_LISTED[t] if t in CROSS_LISTED and not t.endswith(".TO") else t  # noqa: E731
    a, b = home(company.get("ticker") or ""), home(peer.get("ticker") or "")
    for x, y in ((a, b), (b, a)):
        for p in RESEARCH.get(x, {"peers": []})["peers"]:
            if p["t"] == y:
                return p if x == a else {**p, "why": ""}
    return None


def rivalry(company: dict, peer: dict) -> str | None:
    """What two companies compete in, or None if they aren't on our list."""
    p = research(company, peer)
    return p["in"] if p else None


def times_size(company: dict, peer: dict) -> float:
    """How many times bigger the bigger one is. NaN if a size is missing."""
    a, b = (c.get("cap_common", c["market_cap"]) for c in (company, peer))
    return max(a, b) / min(a, b) if math.isfinite(a) and math.isfinite(b) and min(a, b) > 0 else float("nan")


def alike(company: dict, peer: dict) -> dict[str, bool | None]:
    """Does this peer match on each of the four? None if a number is missing."""
    size = times_size(company, peer)
    def near(field):
        a, b = company.get(field, math.nan), peer.get(field, math.nan)
        return abs(a - b) <= POINTS_LIMIT if math.isfinite(a) and math.isfinite(b) else None

    return {"Business": bool(company["industry"]) and company["industry"] == peer["industry"] or rivalry(company, peer) is not None,
            "Size": size <= SIZE_LIMIT if math.isfinite(size) else None,
            "Growth": near("growth_next"), "Margin": near("roe" if is_financial(company) else "op_margin")}


def ticks(company: dict, peer: dict) -> int:
    return sum(map(bool, alike(company, peer).values()))


def far_apart(company: dict, peer: dict) -> bool:
    """Too different in size or margin for the other checks to make up for it. American Express isn't Visa: it lends its own money."""
    f = "roe" if is_financial(company) else "op_margin"
    return times_size(company, peer) > TOO_FAR or abs(company.get(f, float("nan")) - peer.get(f, float("nan"))) > MARGIN_FAR


def votes(company: dict, peer: dict) -> int:
    """How many times a peer's P/E counts: once a tick, but only once if it's very different in size or margin, or a partner too."""
    n = ticks(company, peer)
    return min(n, 1) if far_apart(company, peer) or partners(company, peer) else n


def partners(company: dict, peer: dict) -> bool:
    """One owns part of the other, so it isn't a full rival: Coca-Cola and Monster."""
    return bool((research(company, peer) or {}).get("partner"))


def is_close(company: dict, peer: dict) -> bool:
    gap = abs(company.get("growth_next", float("nan")) - peer.get("growth_next", float("nan")))
    return ticks(company, peer) >= CLOSE and alike(company, peer)["Business"] and not far_apart(company, peer) and not partners(company, peer) and not gap > GROWTH_FAR


def why_not_close(company: dict, peers: list[dict]) -> str:
    """What keeps the most alike peer from being a close match. Empty if a number is missing, because then we can't tell."""
    p = max(peers, key=lambda q: (not partners(company, q), votes(company, q), ticks(company, q), -np.nan_to_num(times_size(company, q), nan=1e9)))
    size = times_size(company, p)
    if ticks(company, p) >= CLOSE and size > TOO_FAR:
        bigger = p.get("cap_common", p["market_cap"]) > company["market_cap"]
        return f"Even its closest peer, {p['ticker']}, is about {size:.0f} times {'bigger' if bigger else 'smaller'}."
    if None in alike(company, p).values():
        return ""
    names = {"Business": "industry", "Size": "size", "Growth": "growth", "Margin": "return on equity" if is_financial(company) else "profit margin"}
    off = [names[k] for k, v in alike(company, p).items() if not v]
    more = [q["ticker"] for q in peers if ticks(company, q) > ticks(company, p) and not partners(company, q)]       # alike on more, but over five times bigger or smaller
    return f"Even its closest peer, {p['ticker']}, differs in {', '.join(off[:-1])}{' and ' if len(off) > 1 else ''}{off[-1]}." + \
           (f" {' and '.join(more)} match{'es' if len(more) == 1 else ''} on more, but {'is' if len(more) == 1 else 'are'} very different in size or margin." if more else "")


# Where the weights start: how often professionals use each method, scaled to 100% and rounded to 5. In 513 analyst reports
# 74.1% priced a stock against its peers, 63.5% against its own past P/E, and 30.2% with a DCF or a dividend model
# (Ben-David and Chinco, 2024, tables 5 and 7). Then tested on SEC filings (research/README.md).
USED = {"Cash flow model": .302, "Peer multiples": .741, "Own history": .635}
START = {"Cash flow model": 20, "Peer multiples": 45, "Own history": 35, "Analyst targets": 0}     # those shares scaled to 100%, in steps of 5
# How far a fair value can be from the price before we call it shaky, and before we don't trust it at all, in times.
# In the same test 3 in 4 values were closer than the first and 92 in 100 closer than the second. Each group has its own.
FAR = {"company": (1.7, 2.35), "bank": (1.4, 1.6), "insurer": (1.5, 1.9)}


ODD_YEAR = 2.0      # analysts expecting over twice the profit of the last 4 quarters, or under half, says those weren't a normal year
DIFFERENT = 1.5     # a P/E this many times away from the usual one says buyers changed their minds
STEADY = 0.05       # growth or return on equity that moved by less than 5 points a year is about what it was


def fits(is_bank: bool, statements: pd.DataFrame | None, expected: float, close: list[str], hard: bool = False, own: dict | None = None) -> dict[str, tuple[bool | None, str]]:
    """How well each method suits this company: {method: (good, weaker or can't tell, the reason)}. It informs the user and doesn't move the weights.

    `expected`: next year's sales growth from analysts. `close`: peers that are a close match. `hard`: losses, or sales that jump with prices such as oil's. `own`: from own_history.
    """
    p = lambda x: f"{x:.0%}".replace("-0%", "0%")  # noqa: E731
    names = f"{', '.join(close[:-1])} and {close[-1]}" if len(close) > 1 else "".join(close)
    out = {"Peer multiples": (bool(close), f"{names} {'are close matches' if len(close) > 1 else 'is a close match'}" if close else "no peer is a close match")}
    past = float("nan")
    if statements is not None:
        rev = statements.loc["revenue"].dropna()
        if len(rev) > 1 and rev.iloc[0] > 0 and rev.iloc[-1] > 0:
            past = float((rev.iloc[-1] / rev.iloc[0]) ** (1 / (len(rev) - 1)) - 1)
    if not math.isfinite(past) or not math.isfinite(expected):
        same = None, "no growth forecast to compare with"
    elif abs(expected - past) <= STEADY:
        same = True, f"sales grew {p(past)} a year, and analysts expect {p(expected)} next year"
    else:
        same = False, f"sales grew {p(past)} a year, but analysts expect {p(expected)} next year"
    out["Own history"] = same
    if own and not 1 / DIFFERENT < own["usual"] / own["now"] < DIFFERENT:
        out["Own history"] = False, f"buyers pay {own['now']:.0f}x its profit now, against {own['usual']:.0f}x usually, so they see it differently"
    if is_bank:
        earned = (statements.loc["ni_common"] / (statements.loc["equity"] - statements.loc["preferred"].fillna(0))).dropna() if statements is not None else pd.Series(dtype=float)
        gap = float(earned.max() - earned.min()) if len(earned) > 1 else float("nan")
        out["Cash flow model"] = (gap <= STEADY, f"return on equity was {p(earned.min())} to {p(earned.max())} in its last {len(earned)} years") if math.isfinite(gap) else (None, "too few years of accounts")
    elif hard:
        out["Cash flow model"] = False, "its profit has been too uneven to predict"
    elif max(past, expected) > .10:
        out["Cash flow model"] = False, f"growth of {p(max(past, expected))} a year is hard to predict for long"
    else:
        kept = (statements.loc["op_income"] / statements.loc["revenue"]).dropna() if statements is not None else pd.Series(dtype=float)
        out["Cash flow model"] = (kept.max() - kept.min() <= STEADY, f"its operating margin was {p(kept.min())} to {p(kept.max())} in its last {len(kept)} years") if len(kept) > 1 else (None, "too few years of accounts")
    return out


def odd_year(eps: float, eps_fwd: float) -> bool:
    """Was the latest year's profit far from a normal one? Merck, December 2026: $3.12 after two loss-making quarters, with $8.86 expected."""
    return math.isfinite(eps_fwd) and eps_fwd > 0 and not 1 / ODD_YEAR <= eps_fwd / eps <= ODD_YEAR


def own_history(earnings: pd.DataFrame | None, prices: pd.Series, years: int = 5) -> dict | None:
    """What buyers usually paid for this stock: its P/E each month for the last 5 years, on the last 4 reported quarters.

    `prices` are real share prices, not lowered for dividends. None without 12 quarters, or if over 4 months in 10 had no usable P/E
    (a loss, or a profit close to zero).
    """
    if earnings is None or "eps_reported" not in earnings:
        return None
    eps = earnings["eps_reported"].dropna().sort_index()
    eps = eps[eps.index <= prices.index[-1]]
    if len(eps) < 12:
        return None
    year = eps.rolling(4).sum().dropna()
    px = prices.iloc[::-1].iloc[:252 * years:21].iloc[::-1]             # every 21 trading days, ending today
    pe = px / year.reindex(px.index, method="ffill")
    good = pe[(pe >= LEAST_MULTIPLE) & (pe <= MAX_MULTIPLE)]
    if len(good) < .6 * len(px) or not year.iloc[-1] > 0:
        return None
    usual = float(good.median())
    return {"pe": good, "usual": usual, "eps": float(year.iloc[-1]), "now": float(prices.iloc[-1] / year.iloc[-1]), "value": usual * float(year.iloc[-1]),
            "low": float(good.quantile(.1)), "high": float(good.quantile(.9))}


def blend(values: dict[str, float], weights: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Weighted fair value. Methods with no answer drop out and the rest share their weight."""
    use = {k: weights.get(k, 0) for k, v in values.items() if v is not None and math.isfinite(v) and weights.get(k, 0) > 0}
    total = sum(use.values())
    if not total:
        return float("nan"), {}
    share = {k: w / total for k, w in use.items()}
    return sum(values[k] * w for k, w in share.items()), share
