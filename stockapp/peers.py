"""Comparable companies: how does the price tag look next to competitors'?

Every peer is checked on the same four things: business, size, growth and margin. McKinsey's advice is to pick
peers with similar growth and returns, even if that leaves very few (research/README.md has the sources).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from stockapp.dcf import HIGH_MARGIN

COLUMNS = {  # label -> (company field, format, is a multiple?)
    "P/E": ("pe", "x", True), "Forward P/E": ("pe_fwd", "x", True),
    "EV/EBITDA": ("ev_ebitda", "x", True), "Revenue growth": ("rev_growth", "%", False),
    "Gross margin": ("gross_margin", "%", False), "Operating margin": ("op_margin", "%", False),
    "Net margin": ("net_margin", "%", False),
}


def peer_table(company: dict, peers: list[dict]) -> pd.DataFrame:
    rows = {}
    for c in [company] + peers:
        rows[c["ticker"]] = {"Name": c["name"], "Market cap": c.get("cap_common", c["market_cap"]),
                             **{lab: c[f] for lab, (f, _, _) in COLUMNS.items()}}
    df = pd.DataFrame(rows).T
    for lab, (_, _, mult) in COLUMNS.items():
        df[lab] = pd.to_numeric(df[lab], errors="coerce")
        if mult:
            df[lab] = df[lab].where(df[lab] > 0)    # negative multiples mean nothing
    return df


def peer_medians(df: pd.DataFrame) -> pd.Series:
    """Median, not average: one peer on 200x earnings would wreck an average."""
    return df.iloc[1:][list(COLUMNS)].median()


def implied_prices(company: dict, med: pd.Series) -> dict[str, float]:
    """The share price if this company traded at its peers' median P/E."""
    out = {}
    for lab, eps in (("P/E", company["eps"]), ("Forward P/E", company["eps_fwd"])):
        if math.isfinite(eps) and eps > 0 and math.isfinite(med[lab]):
            out[lab] = float(eps * med[lab])
    return out


def reading(df: pd.DataFrame) -> list[str]:
    """Plain-English comparison. Describes, never recommends."""
    me, med, out = df.iloc[0], peer_medians(df), []
    lab = "Forward P/E" if np.isfinite(me["Forward P/E"]) else "P/E"
    if np.isfinite(me[lab]) and np.isfinite(med[lab]):
        d = me[lab] / med[lab] - 1
        out.append(f"Investors pay **\\${me[lab]:.0f}** for each \\$1 of {'next year' if 'F' in lab else 'last year'}'s profit ({'forward P/E' if 'F' in lab else 'P/E'}), "
                   + (f"**{abs(d):.0%} {'more' if d > 0 else 'less'}** than for the others (\\${med[lab]:.0f})."
                      if abs(d) > 0.05 else f"about the same as for the others (\\${med[lab]:.0f})."))
    gap = {c: (me[c] - med[c]) * 100 for c in ("Revenue growth", "Operating margin")
           if np.isfinite(me[c]) and np.isfinite(med[c])}
    words = {"Revenue growth": ("Its revenue is growing", "faster", "slower"), "Operating margin": ("It keeps", "more", "less")}
    for c, g in gap.items():
        a, up, down = words[c]
        out.append(f"{a} **{abs(g):.0f} points {up if g > 0 else down}** than the others."
                   if c == "Revenue growth" else f"{a} **{abs(g):.0f} cents {up if g > 0 else down}** of each \\$1 of sales than the others (operating margin).")
    if len(gap) == 2 and np.isfinite(me[lab]) and np.isfinite(med[lab]):
        better, dear = sum(g > 0 for g in gap.values()), me[lab] > med[lab]
        out.append({(True, 2): "A higher price for faster growth and better margins. The question is whether the gap is justified.",
                    (True, 0): "A higher price with slower growth and thinner margins. Ask what else investors see.",
                    (False, 2): "A lower price despite better growth and margins. Ask what investors are worried about.",
                    (False, 0): "A lower price alongside weaker growth and margins, which is what you'd expect."}
                   .get((bool(dear), better), "Better on one measure and worse on the other, so look at which matters more here."))
    return out


# What makes two companies alike. The same limits for every company.
SIZE_LIMIT, POINTS_LIMIT = 5, 0.10
ALIKE = {
    "Business": "The same industry, so similar customers, costs and risks. A rival that Yahoo files under another industry gets no tick.",
    "Size": f"Worth no more than {SIZE_LIMIT} times as much, or as little. Giants are safer but have less room to grow.",
    "Growth": f"Revenue growth within {POINTS_LIMIT * 100:.0f} points. Faster growth earns a higher P/E.",
    "Margin": f"Operating margin within {POINTS_LIMIT * 100:.0f} points. Companies that keep more of each sale earn a higher P/E.",
}


def alike(company: dict, peer: dict) -> dict[str, bool | None]:
    """Does this peer match on each of the four? None if a number is missing."""
    a, b = (c.get("cap_common", c["market_cap"]) for c in (company, peer))
    near = lambda f: abs(company[f] - peer[f]) <= POINTS_LIMIT if math.isfinite(company[f]) and math.isfinite(peer[f]) else None  # noqa: E731
    return {"Business": bool(company["industry"]) and company["industry"] == peer["industry"],
            "Size": max(a, b) <= SIZE_LIMIT * min(a, b) if math.isfinite(a) and math.isfinite(b) else None,
            "Growth": near("rev_growth"), "Margin": near("op_margin")}


# Where the weights start, in %. Tested on SEC filings and set next to how professionals do it (research/README.md).
FAST = 0.10
KINDS = {
    "steady": ("a steady company", {"Cash flow model": 40, "Peer multiples": 60, "Analyst targets": 0}),
    "fast": ("a fast-growing or high-margin company", {"Cash flow model": 20, "Peer multiples": 80, "Analyst targets": 0}),
    "bank": ("a bank or insurer", {"Cash flow model": 30, "Peer multiples": 70, "Analyst targets": 0}),
}


def kind(is_bank: bool, statements: pd.DataFrame | None) -> tuple[str, float, float]:
    """(kind of company, yearly sales growth, average operating margin), from its last few annual reports."""
    growth = margin = float("nan")
    if statements is not None:
        rev = statements.loc["revenue"].dropna()
        if len(rev) > 1 and rev.iloc[0] > 0 and rev.iloc[-1] > 0:
            growth = float((rev.iloc[-1] / rev.iloc[0]) ** (1 / (len(rev) - 1)) - 1)
        margin = float((statements.loc["op_income"] / statements.loc["revenue"]).dropna().iloc[-3:].mean())
    if is_bank:
        return "bank", growth, margin
    return ("fast" if growth > FAST or margin > HIGH_MARGIN else "steady"), growth, margin


def blend(values: dict[str, float], weights: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Weighted fair value. Methods with no answer drop out and the rest share their weight."""
    use = {k: weights.get(k, 0) for k, v in values.items() if v is not None and math.isfinite(v) and weights.get(k, 0) > 0}
    total = sum(use.values())
    if not total:
        return float("nan"), {}
    share = {k: w / total for k, w in use.items()}
    return sum(values[k] * w for k, w in share.items()), share
