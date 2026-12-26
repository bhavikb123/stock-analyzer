"""Comparable companies: how does the price tag look next to competitors'?

Every peer is checked on the same four things: business, size, growth and margin. McKinsey's advice is to pick
peers with similar growth and return on capital, even if that leaves very few (research/README.md has the sources).
Return on capital needs every peer's full accounts, so margin stands in for it. Banks are checked on return on equity.
Each peer counts once for every check it passes, so the most alike ones decide the value. One that passes none doesn't
count, one that's over five times bigger or smaller, or over 30 points apart in margin, counts once at most, and there's no answer with fewer than two.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from stockapp.dcf import is_financial, usual_margin
from stockapp.tickers import RIVALS

COLUMNS = {  # label -> (company field, format, is a multiple?)
    "P/E": ("pe", "x", True), "Forward P/E": ("pe_fwd", "x", True),
    "EV/EBITDA": ("ev_ebitda", "x", True), "Revenue growth": ("rev_growth", "%", False),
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
    """The share price if this company traded at its peers' P/E."""
    out = {}
    for lab, eps in (("P/E", company["eps"]), ("Forward P/E", company["eps_fwd"])):
        if math.isfinite(eps) and eps > 0 and math.isfinite(typ[lab]):
            out[lab] = float(eps * typ[lab])
    return out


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
    gap = {c: (me[c] - med[c]) * 100 for c in ("Revenue growth", earns)
           if np.isfinite(me[c]) and np.isfinite(med[c])}
    words = {"Revenue growth": ("Its revenue is growing", "faster", "slower"), "Operating margin": ("It keeps", "more", "less"),
             "Return on equity": ("It earns", "more", "less")}
    of = {"Operating margin": "of each \\$1 of sales", "Return on equity": "a year on each \\$1 of its owners' money"}
    for c, g in gap.items():
        a, up, down = words[c]
        if abs(g) < .5:
            out.append(f"{a} about as fast as {peer}." if c == "Revenue growth" else f"{a} about as much {of[c]} as {peer} ({c.lower()}).")
            continue
        n = "point" if c == "Revenue growth" else "cent"
        n += "s" * (round(abs(g)) != 1)
        out.append(f"{a} **{abs(g):.0f} {n} {up if g > 0 else down}** than {peer}."
                   if c == "Revenue growth" else f"{a} **{abs(g):.0f} {n} {up if g > 0 else down}** {of[c]} than {peer} ({c.lower()}).")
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
TOO_FAR = 5         # beyond this many times the size, passing the other three isn't enough: Ford isn't Tesla
ALIKE = {
    "Business": "The same industry on Yahoo Finance, or a direct rival on our own short list, such as Apple and Google in phones. They share customers, costs and risks.",
    "Size": f"Between half and twice the market value. Giants are safer but have less room to grow. More than {TOO_FAR} times bigger or smaller is never a close match.",
    "Growth": f"Revenue growth in the latest quarter within {POINTS_LIMIT * 100:.0f} points. Faster growth earns a higher P/E.",
    "Margin": f"Operating margin over the last 12 months within {POINTS_LIMIT * 100:.0f} points. Companies that keep more of each sale earn a higher P/E.",
}
ROE_CHECK = f"Return on equity within {POINTS_LIMIT * 100:.0f} points. Banks that earn more on their owners' money get a higher P/E."


def rivalry(company: dict, peer: dict) -> str | None:
    """What two companies from different industries compete in, from the list in tickers.py."""
    return RIVALS.get(frozenset((company.get("ticker"), peer.get("ticker"))))


def times_size(company: dict, peer: dict) -> float:
    """How many times bigger the bigger one is. NaN if a size is missing."""
    a, b = (c.get("cap_common", c["market_cap"]) for c in (company, peer))
    return max(a, b) / min(a, b) if math.isfinite(a) and math.isfinite(b) and min(a, b) > 0 else float("nan")


def alike(company: dict, peer: dict) -> dict[str, bool | None]:
    """Does this peer match on each of the four? None if a number is missing."""
    size = times_size(company, peer)
    near = lambda f: abs(company[f] - peer[f]) <= POINTS_LIMIT if math.isfinite(company[f]) and math.isfinite(peer[f]) else None  # noqa: E731
    return {"Business": bool(company["industry"]) and company["industry"] == peer["industry"] or rivalry(company, peer) is not None,
            "Size": size <= SIZE_LIMIT if math.isfinite(size) else None,
            "Growth": near("rev_growth"), "Margin": near("roe" if is_financial(company) else "op_margin")}


def ticks(company: dict, peer: dict) -> int:
    return sum(map(bool, alike(company, peer).values()))


def far_apart(company: dict, peer: dict) -> bool:
    """Too different in size or margin for the other checks to make up for it. American Express isn't Visa: it lends its own money."""
    f = "roe" if is_financial(company) else "op_margin"
    return times_size(company, peer) > TOO_FAR or abs(company.get(f, float("nan")) - peer.get(f, float("nan"))) > MARGIN_FAR


def votes(company: dict, peer: dict) -> int:
    """How many times a peer's P/E counts: once a tick, but only once if it's very different in size or margin."""
    n = ticks(company, peer)
    return min(n, 1) if far_apart(company, peer) else n


def is_close(company: dict, peer: dict) -> bool:
    return ticks(company, peer) >= CLOSE and alike(company, peer)["Business"] and not far_apart(company, peer)


def why_not_close(company: dict, peers: list[dict]) -> str:
    """What keeps the most alike peer from being a close match. Empty if a number is missing, because then we can't tell."""
    p = max(peers, key=lambda q: (votes(company, q), ticks(company, q), -np.nan_to_num(times_size(company, q), nan=1e9)))
    size = times_size(company, p)
    if ticks(company, p) >= CLOSE and size > TOO_FAR:
        bigger = p.get("cap_common", p["market_cap"]) > company["market_cap"]
        return f"Even its closest peer, {p['ticker']}, is about {size:.0f} times {'bigger' if bigger else 'smaller'}."
    if None in alike(company, p).values():
        return ""
    names = {"Business": "industry", "Size": "size", "Growth": "growth", "Margin": "return on equity" if is_financial(company) else "profit margin"}
    off = [names[k] for k, v in alike(company, p).items() if not v]
    more = [q["ticker"] for q in peers if ticks(company, q) > ticks(company, p)]       # alike on more, but over five times bigger or smaller
    return f"Even its closest peer, {p['ticker']}, differs in {', '.join(off[:-1])}{' and ' if len(off) > 1 else ''}{off[-1]}." + \
           (f" {' and '.join(more)} match{'es' if len(more) == 1 else ''} on more, but {'is' if len(more) == 1 else 'are'} very different in size or margin." if more else "")


# Where the weights start, in %. Tested on SEC filings and set next to how professionals do it (research/README.md).
# For slower growers anything from 10% to 50% for the DCF came about equally close, and for fast ones less was better,
# so the exact numbers are judgements. Peers that don't match well add a warning, not other weights.
FAST = 0.10
# How far a fair value can be from the price before we call it shaky, and before we don't trust it at all, in times.
# In the same test 3 in 4 values were closer than the first and 92 in 100 closer than the second. Each group has its own.
FAR = {"company": (1.8, 2.55), "bank": (1.35, 1.6), "insurer": (1.5, 1.9)}
KINDS = {
    "steady": {"Cash flow model": 40, "Peer multiples": 60, "Analyst targets": 0},
    "fast": {"Cash flow model": 20, "Peer multiples": 80, "Analyst targets": 0},
    "bank": {"Cash flow model": 30, "Peer multiples": 70, "Analyst targets": 0},
}


def kind(is_bank: bool, statements: pd.DataFrame | None, expected: float = float("nan")) -> tuple[str, float, float]:
    """(kind of company, yearly sales growth, usual operating margin), from its last few annual reports.

    `expected`: next year's sales growth from analysts. A company is only a fast grower if that's fast too."""
    growth = margin = float("nan")
    if statements is not None:
        rev = statements.loc["revenue"].dropna()
        if len(rev) > 1 and rev.iloc[0] > 0 and rev.iloc[-1] > 0:
            growth = float((rev.iloc[-1] / rev.iloc[0]) ** (1 / (len(rev) - 1)) - 1)
        margin = usual_margin(statements.loc["op_income"] / statements.loc["revenue"])[0]
    if is_bank:
        return "bank", growth, margin
    return ("fast" if growth > FAST and not expected <= FAST else "steady"), growth, margin


def blend(values: dict[str, float], weights: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Weighted fair value. Methods with no answer drop out and the rest share their weight."""
    use = {k: weights.get(k, 0) for k, v in values.items() if v is not None and math.isfinite(v) and weights.get(k, 0) > 0}
    total = sum(use.values())
    if not total:
        return float("nan"), {}
    share = {k: w / total for k, w in use.items()}
    return sum(values[k] * w for k, w in share.items()), share
