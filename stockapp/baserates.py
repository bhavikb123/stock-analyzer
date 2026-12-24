"""How often have big companies really grown that fast? A reality check for growth assumptions.

Shares of companies by 5-year sales growth per year, grouped by starting sales. From Michael
Mauboussin, Dan Callahan and Darius Majd, "The Base Rate Book" (Credit Suisse, 2016), Exhibit 4:
the 1,000 largest companies in the world by market value, 1950-2015.

The book's growth rates have inflation taken out and its sales sizes are in 2015 dollars, so both
are converted here before comparing.
"""
from __future__ import annotations

import math

import numpy as np

EDGES = np.array([-0.25, -0.20, -0.15, -0.10, -0.05, 0, .05, .10, .15, .20, .25, .30, .35, .40, .45])
INFLATION = 0.02          # assumed for the years ahead (the target of the Fed and the Bank of Canada)
PRICES_SINCE_2015 = 1.4   # US prices have risen by roughly 40% since 2015

# (smallest, largest starting sales in 2015 US dollars, name, % of companies in each growth band)
GROUPS = [
    (4.5e9, 7e9, "$6B to $10B", [.2, .2, .6, 1.9, 4.5, 15.6, 33.2, 23.1, 10.5, 5.6, 2.2, 1.1, .6, .3, .2, .3]),
    (7e9, 12e9, "$10B to $17B", [.3, .3, .7, 2.3, 6.3, 17.7, 31.9, 23.5, 9.5, 4.0, 1.5, 1.2, .5, .2, .1, .1]),
    (12e9, 25e9, "$17B to $35B", [.3, .6, 1.2, 2.5, 6.4, 19.7, 33.3, 21.1, 8.2, 3.6, 1.7, .7, .4, .3, 0, 0]),
    (25e9, 50e9, "more than $35B", [1.0, .6, 1.5, 3.0, 8.2, 21.3, 32.6, 18.1, 8.5, 3.2, 1.2, .4, .2, .1, .1, 0]),
    (50e9, math.inf, "more than $70B", [1.6, 1.0, 1.5, 2.7, 9.3, 22.8, 34.0, 16.9, 7.0, 2.3, .6, .3, .1, 0, 0, 0]),
]


def group_for(revenue_usd: float):
    """(name, shares) for a company with this much revenue today, or None if it's too small to compare."""
    if not math.isfinite(revenue_usd):
        return None
    then = revenue_usd / PRICES_SINCE_2015
    for lo, hi, name, p in GROUPS:
        if lo <= then < hi:
            return name, np.array(p) / sum(p)
    return None


def real(growth: float) -> float:
    """Growth after inflation."""
    return (1 + growth) / (1 + INFLATION) - 1


def share_at_least(growth: float, p: np.ndarray) -> float:
    """Share of companies that grew at least this fast (before inflation is taken out) for five years.
    Assumes companies are spread evenly inside each band."""
    g = real(growth)
    if g >= EDGES[-1]:
        return float(p[-1])
    if g < EDGES[0]:
        return 1.0
    k = int(np.searchsorted(EDGES, g, side="right"))       # band k runs from EDGES[k-1] to EDGES[k]
    inside = (EDGES[k] - g) / (EDGES[k] - EDGES[k - 1])
    return float(p[k + 1:].sum() + p[k] * inside)


def in_words(share: float) -> str:
    if share < 0.01:
        return "fewer than 1 in 100"
    if share > 0.99:
        return "nearly all"
    return f"about {share * 100:.0f} in 100"


def bands(p: np.ndarray) -> tuple[list[str], np.ndarray, list[tuple[float, float]]]:
    """The same shares in growth bands before inflation is taken out, for a chart."""
    e = (1 + EDGES) * (1 + INFLATION) - 1
    cuts = [-math.inf, e[4], e[5], e[6], e[7], e[8], e[9], math.inf]
    idx = [(0, 5), (5, 6), (6, 7), (7, 8), (8, 9), (9, 10), (10, 16)]
    names = [f"Below {cuts[1]:.0%}", *(f"{a:.0%} to {b:.0%}" for a, b in zip(cuts[1:-2], cuts[2:-1])), f"Above {cuts[-2]:.0%}"]
    return names, np.array([p[a:b].sum() for a, b in idx]), list(zip(cuts[:-1], cuts[1:]))
