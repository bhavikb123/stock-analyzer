"""The scorecard: rate a company on the qualities the user cares about, weighted their way.

Each metric is turned into 0-100 on a straight line between a "weak" and a "strong" value. The
defaults are ordinary rules of thumb, shown in the app and editable there. Nothing is hidden and
nothing is predicted: this says how well a company matches a set of priorities.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .dcf import is_financial


@dataclass(frozen=True)
class Metric:
    key: str
    factor: str
    label: str
    weak: float     # scores 0
    strong: float   # scores 100
    unit: str       # "%", "x" or "n"
    term: str       # glossary entry
    who: str = "all"  # "all", "company" (not banks) or "bank"


FACTORS = {
    "Value": "Is the price low for what you get?",
    "Growth": "Are sales expanding?",
    "Profitability": "Does it earn a lot on what it sells and invests?",
    "Financial strength": "Could it handle a bad year?",
    "Momentum": "Has the stock been beating the index?",
    "Stability": "Is the ride smooth?",
    "Income": "Does it pay you to hold it?",
}

METRICS = [
    Metric("pe_fwd", "Value", "Forward P/E", 40, 12, "x", "fwd_pe"),
    Metric("ev_ebitda", "Value", "EV/EBITDA", 28, 8, "x", "ev_ebitda", "company"),
    Metric("fcf_yield", "Value", "Free cash flow yield", 0.0, 0.07, "%", "fcf_yield", "company"),
    Metric("pb", "Value", "Price / book", 3.0, 0.9, "x", "book", "bank"),
    Metric("rev_growth", "Growth", "Growth, latest quarter", 0.0, 0.20, "%", "rev_growth"),
    Metric("rev_cagr", "Growth", "Growth, last 3 years", 0.0, 0.18, "%", "rev_growth"),
    Metric("op_margin", "Profitability", "Operating margin", 0.05, 0.30, "%", "margin", "company"),
    Metric("roic", "Profitability", "ROIC", 0.05, 0.25, "%", "roic", "company"),
    Metric("cash_conv", "Profitability", "Cash conversion", 0.6, 1.2, "x", "cash_conv", "company"),
    Metric("roe", "Profitability", "Return on equity", 0.05, 0.18, "%", "book", "bank"),
    Metric("net_debt", "Financial strength", "Net debt / EBITDA", 4.0, 0.0, "x", "net_debt", "company"),
    Metric("interest_cov", "Financial strength", "Interest coverage", 2, 15, "x", "interest_cov", "company"),
    Metric("rel_mom", "Momentum", "12 months vs index", -0.25, 0.25, "%", "momentum"),
    Metric("dist_high", "Momentum", "Distance from 52-week high", -0.35, 0.0, "%", "price"),
    Metric("vol", "Stability", "Volatility, 1 year", 0.45, 0.15, "%", "volatility"),
    Metric("beta", "Stability", "Beta", 1.7, 0.6, "n", "beta"),
    Metric("drawdown", "Stability", "Worst drop, 5 years", 0.60, 0.20, "%", "drawdown"),
    Metric("div_yield", "Income", "Dividend yield", 0.0, 0.04, "%", "div_yield"),
]

# Checked on 54 real companies in December 2026. With no limits, some mix of weights could call 52 of them a high match.
# With these two, 24 could be, and none of those scored under 45 with Balanced weights.
MAX_WEIGHT = 30     # % one quality can count for, so one or two perfect ones (60 points at most) can't make a high score alone
WEAK = 20           # a quality scoring below this is a weak spot

# How much each quality counts, in %. Each style adds up to 100.
STYLES = {
    "Balanced": dict(zip(FACTORS, (15, 15, 15, 15, 15, 15, 10))),
    "Value": dict(zip(FACTORS, (30, 10, 20, 20, 0, 10, 10))),
    "Growth": dict(zip(FACTORS, (10, 30, 25, 15, 20, 0, 0))),
    "Quality": dict(zip(FACTORS, (10, 10, 30, 25, 5, 15, 5))),
    "Income": dict(zip(FACTORS, (10, 5, 15, 20, 0, 20, 30))),
    "Low risk": dict(zip(FACTORS, (10, 5, 15, 25, 0, 30, 15))),
}


# What each style of investor looks for, shown on hover
STYLE_NOTES = {
    "Balanced": "A bit of everything. No single quality decides the score.",
    "Value": "Looks for stocks that are cheap compared with what the company earns, expecting the price to catch up. The risk: some are cheap for a good reason.",
    "Growth": "Looks for companies whose sales are rising fast, and accepts a high price for them. The risk: if growth slows, the price can fall hard.",
    "Quality": "Looks for companies that earn a lot on what they invest and carry little debt. The risk: everyone likes them, so they're rarely cheap.",
    "Income": "Looks for companies that pay a good dividend and can afford to keep paying it. The risk: a very high dividend can be a sign that a cut is coming.",
    "Low risk": "Looks for calm stocks with strong finances that tend to fall less in bad markets. The risk: they often lag when markets rise.",
}


def default_scale() -> pd.DataFrame:
    return pd.DataFrame({"Quality": [m.factor for m in METRICS], "Metric": [m.label for m in METRICS],
                         "Scores 0": [m.weak * (100 if m.unit == "%" else 1) for m in METRICS],
                         "Scores 100": [m.strong * (100 if m.unit == "%" else 1) for m in METRICS],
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
        from .fundamentals import ratios
        r = ratios(s).iloc[:, -1]
        v["roic"], v["cash_conv"] = float(r["ROIC"]), float(r["Cash conversion"])
        v["net_debt"], v["interest_cov"] = float(r["Net debt / EBITDA"]), float(r["Interest coverage"])
        if s.loc["ebitda"].iloc[-1] <= 0:
            v["net_debt"] = float("inf")
        cap = company.get("market_cap", float("nan"))
        v["fcf_yield"] = float(r["Free cash flow"]) * fx / cap if cap else float("nan")
        rev = s.loc["revenue"].dropna().iloc[-4:]
        if len(rev) > 1 and rev.iloc[0] > 0:
            v["rev_cagr"] = float((rev.iloc[-1] / rev.iloc[0]) ** (1 / (len(rev) - 1)) - 1)
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    p, m = df.iloc[:, 0], df.iloc[:, 1]
    if len(p) > 253:
        v["rel_mom"] = float(p.iloc[-22] / p.iloc[-253] - m.iloc[-22] / m.iloc[-253])
        v["dist_high"] = float(p.iloc[-1] / p.iloc[-252:].max() - 1)
        v["vol"] = float(np.log(p.iloc[-253:]).diff().std() * np.sqrt(252))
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
        lo, hi, x = scale.loc[m.key, "Scores 0"] / k, scale.loc[m.key, "Scores 100"] / k, v[m.key]
        if x is None or math.isnan(x) or lo == hi or math.isnan(lo) or math.isnan(hi):
            sc = float("nan")
        elif math.isinf(x):
            sc = 0.0
        else:
            sc = float(np.clip((x - lo) / (hi - lo), 0, 1) * 100)
        rows.append({"key": m.key, "factor": m.factor, "label": m.label, "value": x, "unit": m.unit,
                     "term": m.term, "score": sc})
    return pd.DataFrame(rows)


def factor_scores(metrics: pd.DataFrame) -> pd.Series:
    """Average of the metrics we have. NaN when a quality can't be measured at all."""
    return metrics.groupby("factor")["score"].mean().reindex(FACTORS)


def total(factors: pd.Series, weights: dict[str, float]) -> tuple[float, pd.Series]:
    """(score, share of the total weight). Unmeasured qualities drop out."""
    w = pd.Series(weights, dtype=float).reindex(factors.index).fillna(0).where(factors.notna(), 0)
    if w.sum() <= 0:
        return float("nan"), w
    share = w / w.sum()
    return float((factors.fillna(0) * share).sum()), share


def weak_spots(factors: pd.Series) -> list[str]:
    """Qualities so low that no choice of weights should hide them. Paying no dividend is a choice, not a weakness."""
    f = factors.drop("Income").dropna()
    return list(f[f < WEAK].sort_values().index)


def verdict(score: float, weak: list[str]) -> str:
    score = round(score)        # what the reader sees
    return "High match" if score >= 65 and not weak else "Partial match" if score >= 45 else "Low match"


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
    return score_metrics(measure(company, s, prices, market, beta, fx), is_financial(company), scale)
