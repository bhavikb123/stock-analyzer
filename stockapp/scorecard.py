"""The scorecard: rate a company on the qualities the user cares about, weighted their way.

Each metric becomes a score of 0 to 100 by comparing it with real S&P 500 companies: the middle one scores 50, one that beats
9 in 10 scores 100 and one that 9 in 10 beat scores 0. Growth, profit, debt and price are compared inside the company's own
sector. The numbers are in good_numbers.json, made by research/scale_study.py, and the user can change them.
Nothing is predicted: this says how well a company matches a set of priorities.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .dcf import is_financial
from .fundamentals import cushion, ratios, roe, volatility


@dataclass(frozen=True)
class Metric:
    key: str
    factor: str
    label: str
    higher: bool    # is a higher number better?
    unit: str       # "%", "x" or "n"
    term: str       # glossary entry
    who: str = "all"  # "all", "company" (not banks) or "bank"


FACTORS = {
    "Value": "Is the price low for what you get?",
    "Growth": "Are sales and profit rising?",
    "Profitability": "Does it earn a lot on what it sells and invests?",
    "Financial strength": "Could it handle a bad year?",
    "Momentum": "Has the stock been beating the index?",
    "Stability": "Is the ride smooth?",
    "Income": "Does it pay you to hold it?",
}
BY_SECTOR = ("Value", "Growth", "Profitability", "Financial strength")     # what's normal here depends on the industry. A smooth ride doesn't

METRICS = [
    Metric("pe_fwd", "Value", "Forward P/E", False, "x", "fwd_pe"),
    Metric("ev_ebitda", "Value", "EV/EBITDA", False, "x", "ev_ebitda", "company"),
    Metric("fcf_yield", "Value", "Free cash flow yield", True, "%", "fcf_yield", "company"),
    Metric("pb", "Value", "Price to book", False, "x", "pb", "bank"),
    Metric("rev_growth", "Growth", "Sales growth, latest quarter", True, "%", "rev_growth"),
    Metric("rev_cagr", "Growth", "Sales growth, last 3 years", True, "%", "rev_growth"),
    Metric("profit_cagr", "Growth", "Profit growth, last 3 years", True, "%", "profit_growth"),
    Metric("op_margin", "Profitability", "Operating margin, last year", True, "%", "margin", "company"),
    Metric("roic", "Profitability", "ROIC", True, "%", "roic", "company"),
    Metric("fcf_margin", "Profitability", "Free cash flow margin", True, "%", "fcf_margin", "company"),
    Metric("roe", "Profitability", "Return on equity, last year", True, "%", "roe", "bank"),
    Metric("net_debt", "Financial strength", "Net debt / EBITDA", False, "x", "net_debt", "company"),
    Metric("interest_cov", "Financial strength", "Interest coverage", True, "x", "interest_cov", "company"),
    Metric("cushion", "Financial strength", "Equity cushion", True, "%", "cushion", "bank"),
    Metric("rel_mom", "Momentum", "Year to last month, vs index", True, "%", "momentum"),
    Metric("dist_high", "Momentum", "Distance from 52-week high", True, "%", "price"),
    Metric("vol", "Stability", "Volatility, 1 year", False, "%", "volatility"),
    Metric("beta", "Stability", "Beta", False, "n", "beta"),
    Metric("drawdown", "Stability", "Worst drop, 5 years", False, "%", "drawdown"),
    Metric("div_yield", "Income", "Dividend yield", True, "%", "div_yield"),
]

GOOD = json.loads((Path(__file__).parent / "good_numbers.json").read_text())       # {"asof", "companies", "groups": {sector: {"n", "scale", "typical"}}}
BANKS, INSURERS, ALL = "Banks", "Insurers", "S&P 500"
ENDS = ["Scores 0", "Scores 50", "Scores 100"]

# Checked on 487 S&P 500 companies in December 2026 (research/scale_study.py --check). With Balanced weights 23 in 100 score HIGH or more
# and 28 in 100 score under PARTIAL. There's no limit on a weight, so putting everything on its best quality gives 96 in 100 a high score.
# The two rules below stop that: it's still 17 in 100 that are called a high match, the same as with Balanced, and none of them scores under 54 with Balanced.
HIGH, PARTIAL = 60, 45
WEAK = 15           # a quality this low is a weak spot: close to the worst of its sector
AGREE = 4           # only a high match if most of the seven styles score it HIGH or more

# How much each quality counts, in %. Each style adds up to 100.
STYLES = {
    #                             Value Growth Profitability Strength Momentum Stability Income
    "Balanced": dict(zip(FACTORS, (15, 10, 25, 10, 20, 15, 5))),
    "Value": dict(zip(FACTORS, (45, 0, 25, 15, 0, 5, 10))),
    "Growth": dict(zip(FACTORS, (0, 50, 20, 5, 25, 0, 0))),
    "Momentum": dict(zip(FACTORS, (0, 30, 15, 5, 50, 0, 0))),
    "Quality": dict(zip(FACTORS, (5, 10, 45, 25, 0, 15, 0))),
    "Income": dict(zip(FACTORS, (10, 0, 15, 20, 0, 10, 45))),
    "Low risk": dict(zip(FACTORS, (5, 0, 10, 25, 0, 50, 10))),
}

# Why each quality gets its default share. Numbers: the top fifth of US stocks on each one, July 1963 to 2026, return a year
# above what their market risk explains (research/scale_study.py --weights, from Ken French's data library).
WHY = {
    "Profitability": "The biggest share of the best mix since 1963, and an even bigger one since 1995. Profitable companies stayed ahead when other patterns faded.",
    "Momentum": "The biggest extra return since 1963, about 3.7% a year. It has been under half that since 1995, so it isn't first.",
    "Value": "Cheap stocks returned about 3.3% a year extra, but with long bad spells.",
    "Stability": "Calm stocks returned about 2.1% a year more than their risk explains, and they're easier to hold on to.",
    "Growth": "It counts a little, because it shows a healthy business. We have no 60-year test of sales or profit growth. The closest one found that companies that grew their assets the fastest returned about 1.9% a year less.",
    "Financial strength": "It mostly protects you in a bad year. We have no 60-year test of it, so its share is our own judgement.",
    "Income": "High payers did well, and the best mix gave them more. But they're often the same stocks that are cheap, which Value already counts, so we cut it.",
}

# What each style of investor looks for, shown on hover
STYLE_NOTES = {
    "Balanced": "Everything counts, but not equally. The qualities that paid best over the last 60 years count most.",
    "Value": "Looks for cheap stocks of companies that still earn well, expecting the price to catch up. The risk: some are cheap for a good reason.",
    "Growth": "Looks for companies whose sales and profit are rising fast, and accepts a high price for them. S&P's own growth index uses profit growth, sales growth and momentum too. The risk: if growth slows, the price can fall hard.",
    "Momentum": "Looks for stocks whose price is already rising, backed by rising profit. Studies found the two together work better than either alone. The risk: it can reverse suddenly, and you buy after the price has gone up.",
    "Quality": "Looks for companies that earn a lot on what they invest and carry little debt, as S&P's and MSCI's quality indexes do. The risk: everyone likes them, so they're rarely cheap.",
    "Income": "Looks for companies that pay a good dividend and can afford to keep paying it. The risk: a very high dividend can be a sign that a cut is coming.",
    "Low risk": "Looks for calm stocks with strong finances that tend to fall less in bad markets. The risk: they often lag when markets rise.",
}


# Companies whose sector isn't a fair comparison, because there are too few like them in the S&P 500 to make a group of their own.
ODD_ONES = {"Healthcare Plans": "Health insurers pay out most of what they take in, so next to drug and device makers their margins always look low.",
            "Oil & Gas Midstream": "Pipelines carry more debt than oil producers, because their income is steadier. So their debt always looks high here."}


def name_in_text(label: str) -> str:
    """A metric's name in the middle of a sentence: "Growth, last 3 years" -> "growth, last 3 years", but "ROIC" stays."""
    return label if label[:2].isupper() else label[0].lower() + label[1:]


def group_of(company: dict, known: bool = True) -> str:
    """Which companies to compare it with. `known`: only a group we have numbers for."""
    g = (INSURERS if "insurance" in company.get("industry", "").lower() else BANKS) if is_financial(company) else company.get("sector") or ALL
    return g if g in GOOD["groups"] or not known else ALL


def default_scale(group: str = ALL) -> pd.DataFrame:
    """What scores 0, 50 and 100 for a company of this group."""
    own, everyone = GOOD["groups"][group]["scale"], GOOD["groups"][ALL]["scale"]
    ends = [[x * (100 if m.unit == "%" else 1) for x in (own if m.factor in BY_SECTOR and m.key in own else everyone).get(m.key, [math.nan] * 3)] for m in METRICS]
    return pd.DataFrame({"Quality": [m.factor for m in METRICS], "Metric": [m.label for m in METRICS],
                         **{c: [round(e[k], 2) for e in ends] for k, c in enumerate(ENDS)},
                         "Unit": [{"%": "%", "x": "times", "n": ""}[m.unit] for m in METRICS]},
                        index=[m.key for m in METRICS])


def measure(company: dict, s: pd.DataFrame | None, prices: pd.Series, market: pd.Series,
            beta: float, fx: float = 1.0) -> dict[str, float]:
    """Pull every metric out of the raw data. Missing ones are NaN."""
    v = {m.key: float("nan") for m in METRICS}
    for k in ("pe_fwd", "ev_ebitda", "rev_growth", "op_margin", "roe", "pb"):
        v[k] = company.get(k, float("nan"))
    if not math.isfinite(v["pe_fwd"]):
        # An expected loss has no P/E. It's expensive, not unknown.
        v["pe_fwd"] = float("inf") if company.get("eps_fwd", 0) < 0 else company.get("pe", float("nan"))
    if math.isfinite(v["ev_ebitda"]) and v["ev_ebitda"] < 0:
        v["ev_ebitda"] = float("inf")
    y = company.get("div_yield", float("nan"))
    v["div_yield"] = y if math.isfinite(y) else 0.0
    if s is not None:
        r = ratios(s).iloc[:, -1]
        # The same fiscal-year figures as the Financials page, not Yahoo's latest quarter
        v["op_margin"], v["roe"], v["cushion"] = float(r["Operating margin"]), roe(s), math.nan if company.get("report_currency") == "CAD" else cushion(s)     # Canada counts bank capital differently, so next to US ones every big Canadian bank would look weak
        v["roic"], v["fcf_margin"] = float(r["ROIC"]), float(r["FCF margin"])
        v["net_debt"], v["interest_cov"] = float(r["Net debt / EBITDA"]), float(r["Interest coverage"])
        if s.loc["ebitda"].iloc[-1] <= 0:
            v["net_debt"] = float("inf")
        cap = company.get("market_cap", float("nan"))
        v["fcf_yield"] = float(r["Free cash flow"]) * fx / cap if cap else float("nan")
        rev = s.loc["revenue"].dropna().iloc[-4:]
        if len(rev) > 1 and rev.iloc[0] > 0:
            v["rev_cagr"] = float((rev.iloc[-1] / rev.iloc[0]) ** (1 / (len(rev) - 1)) - 1)
        # Total profit, not profit per share: Yahoo doesn't always redo old share counts after a stock split
        won = s.loc["ni_common"].fillna(s.loc["net_income"]).dropna().iloc[-4:]
        if len(won) > 1 and won.iloc[0] > 0:
            v["profit_cagr"] = float((won.iloc[-1] / won.iloc[0]) ** (1 / (len(won) - 1)) - 1) if won.iloc[-1] > 0 else float("-inf")
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    p, m = df.iloc[:, 0], df.iloc[:, 1]
    if len(p) > 253:
        v["rel_mom"] = float(p.iloc[-22] / p.iloc[-253] - m.iloc[-22] / m.iloc[-253])
        v["dist_high"] = float(p.iloc[-1] / p.iloc[-252:].max() - 1)
        v["vol"] = volatility(prices)
        five = p.iloc[-1260:]
        v["drawdown"] = float(-(five / five.cummax() - 1).min())
    v["beta"] = beta
    return v


def score_metrics(v: dict[str, float], bank: bool, scale: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per metric that applies to this kind of company, with its 0-100 score."""
    scale = default_scale() if scale is None else scale
    rows = []
    for m in METRICS:
        if m.who == ("company" if bank else "bank"):
            continue
        k = 100 if m.unit == "%" else 1
        lo, mid, hi = (scale.loc[m.key, c] / k for c in ENDS)
        x = v.get(m.key, float("nan"))
        if x is None or math.isnan(x) or not (lo < mid < hi or lo > mid > hi):
            sc = float("nan")
        elif math.isinf(x):
            sc = 0.0
        else:
            part = (x - lo) / (mid - lo) / 2 if (x < mid) == (lo < mid) else .5 + (x - mid) / (hi - mid) / 2
            sc = float(np.clip(part, 0, 1) * 100)
        rows.append({"key": m.key, "factor": m.factor, "label": m.label, "value": x, "unit": m.unit,
                     "term": m.term, "score": sc})
    return pd.DataFrame(rows)


def factor_scores(metrics: pd.DataFrame) -> pd.Series:
    """Average of the metrics we have. NaN when a quality can't be measured at all."""
    return metrics.groupby("factor")["score"].mean().reindex(FACTORS)


def total(factors: pd.Series, weights: dict[str, float]) -> tuple[float, pd.Series]:
    """(score, share of the total weight). Unmeasured qualities drop out and the others share their weight."""
    w = pd.Series(weights, dtype=float).reindex(factors.index).fillna(0).where(factors.notna(), 0)
    if w.sum() <= 0:
        return float("nan"), w
    share = w / w.sum()
    return float((factors.fillna(0) * share).sum()), share


def weak_spots(factors: pd.Series) -> list[str]:
    """Qualities so low that no choice of weights should hide them. Paying no dividend is a choice, not a weakness."""
    f = factors.drop("Income").dropna()
    return list(f[f < WEAK].sort_values().index)


def styles(factors: pd.Series) -> dict[str, float]:
    """The score each investing style would give."""
    return {n: total(factors, w)[0] for n, w in STYLES.items()}


def verdict(score: float, weak: list[str], agree: int) -> str:
    """The score in a word. `agree`: how many of the styles score it HIGH or more."""
    score = round(score)        # what the reader sees
    return "High match" if score >= HIGH and not weak and agree >= AGREE else "Partial match" if score >= PARTIAL else "Low match"


def judge(factors: pd.Series, weights: dict[str, float], standard: pd.Series | None = None) -> tuple[float, str, list[str], int]:
    """(score, word, weak spots, how many of the styles score it HIGH or more). Every page uses this one.

    `standard`: the qualities on our own scale, when the user has changed it. Weak spots and the styles are always judged
    on that one, or a kinder scale could hide a weakness."""
    base = factors if standard is None else standard
    score, weak = total(factors, weights)[0], weak_spots(base)
    agree = sum(round(x) >= HIGH for x in styles(base).values())
    return score, verdict(score, weak, agree), weak, agree


def add_up(values: pd.Series) -> pd.Series:
    """Round to one decimal so that the parts still add up to the rounded total."""
    out = np.floor(values * 10 + 1e-9)
    spare = int(round(values.sum() * 10) - out.sum())
    out[(values * 10 - out).nlargest(max(spare, 0)).index] += 1
    return out / 10


def points(factors: pd.Series, share: pd.Series) -> pd.DataFrame:
    """Each quality's score, weight in % and points. The weights add up to 100 and the points to the score."""
    on = share[share > 0]
    return pd.DataFrame({"score": factors[on.index], "weight": add_up(on * 100), "points": add_up(factors[on.index] * on)})


def rate(company, s, prices, market, beta, fx=1.0, scale=None) -> pd.DataFrame:
    return score_metrics(measure(company, s, prices, market, beta, fx), is_financial(company), default_scale(group_of(company)) if scale is None else scale)
