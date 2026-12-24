"""Learning from wrong calls, without cheating.

The rule: learn from OLDER tests, judge on NEWER ones the model has never seen. A correction is
only used for today's forecast if it helped on the newer data. Two things get learned:

  1. RANGE WIDTH  If only 70% of prices landed in an "80%" range, how much wider should it be?
                  (Split conformal prediction: take the 80th percentile of past misses.)
  2. THE CALLS    Which stocks beat the index? A small logistic regression tries to improve on a
                  fixed momentum rule. Expect this to fail most of the time. That is the lesson.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .backtest import TARGET, cluster_ci, compare_scores, portfolio, score_range

FEATURES = {"rel_mom_12_1": "12-month momentum vs index", "rel_mom_1m": "Last month vs index",
            "surprise": "Last earnings surprise", "vol_now": "Volatility",
            "dist_high": "Distance from 52-week high"}


def time_split(df: pd.DataFrame, train_frac: float = 0.6):
    """Older tests to learn from, newer to judge on. Any older test whose outcome wasn't known
    before the newer period began is dropped."""
    dates = np.sort(df["asof"].unique())
    cut = dates[int(len(dates) * train_frac)]
    return df[df["end"] <= cut].copy(), df[df["asof"] >= cut].copy()


def width_correction(df: pd.DataFrame) -> float:
    """How far did each price land from the middle, in units of the range's own half-width?
    The 80th percentile of that is the scale that would have caught 80%."""
    a, m = df["actual"].to_numpy(), df["q50"].to_numpy()
    half = np.where(a >= m, df["q90"].to_numpy() - m, m - df["q10"].to_numpy())
    miss = np.abs(a - m) / np.maximum(half, 1e-9)
    n = len(miss)
    return float(np.clip(np.quantile(miss, min(1.0, TARGET * (n + 1) / n)), 0.5, 2.5))


def learn_range(df: pd.DataFrame) -> dict:
    train, test = time_split(df)
    if train["asof"].nunique() < 12 or test["asof"].nunique() < 8:
        raise ValueError("not enough test dates to learn from")
    k = width_correction(train)
    before, after = score_range(test), score_range(test, scale=k)
    cmp = compare_scores(test, test, scale=k)
    helped = cmp["ci"][0] > 0                # better by more than luck usually explains
    return {"scale_tested": k, "before": before, "after": after, "helped": helped, "gain": cmp,
            "train": train, "test": test,
            # Once a method passes on unseen data, refit on everything for today's forecast.
            "scale_today": width_correction(df) if helped else 1.0}


def learn_calls(df: pd.DataFrame, horizon: int) -> dict:
    train, test = time_split(df)
    if len(train) < 200 or train["beat"].nunique() < 2:
        raise ValueError("needs the 50-stock test: one stock has too few calls to learn from")
    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=1000))
    model.fit(train[list(FEATURES)], train["beat"])
    rule = test["rel_mom_12_1"] > 0
    learned = pd.Series(model.predict_proba(test[list(FEATURES)])[:, 1] > 0.5, index=test.index)

    def hit(pick):
        ok = (pick.astype(int) == test["beat"]).astype(float)
        return {"accuracy": float(ok.mean()), "ci": cluster_ci(ok, test["asof"])}
    return {"rule": hit(rule), "learned": hit(learned), "base": float(test["beat"].mean()),
            "weights": pd.Series(model[-1].coef_[0], index=list(FEATURES.values())),
            "portfolio": portfolio(test, learned, horizon), "n": len(test),
            "from": test["asof"].min(), "to": test["end"].max()}


def weak_spots(df: pd.DataFrame, min_n: int = 20) -> pd.DataFrame:
    """Accuracy score by condition: where do the assumptions break?"""
    v = df["vol_ratio"]
    groups = {
        "Stock was calmer than usual": v < 0.85, "Stock was about normal": (v >= 0.85) & (v <= 1.15),
        "Stock was wilder than usual": v > 1.15,
        "Earnings report in the window": df["earnings_in_window"] == 1,
        "No earnings report": df["earnings_in_window"] == 0,
        "Index trending up": df["market_up"] == 1, "Index trending down": df["market_up"] == 0,
    }
    for y in sorted(df["asof"].dt.year.unique()):
        groups[f"Forecasts made in {y}"] = df["asof"].dt.year == y
    rows = []
    for name, mask in groups.items():
        d = df[mask]
        if len(d) >= min_n:
            s = score_range(d)
            rows.append({"Condition": name, "Tests": s["n"], "Landed inside": s["coverage"],
                         "Fell below": s["below"], "Rose above": s["above"]})
    return pd.DataFrame(rows)
