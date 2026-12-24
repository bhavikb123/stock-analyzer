"""Practise on the past: pick a real date, hide what came next, and see how good a guess is.

You give an 80% range and so does the tool, both blind to the future. The same range score judges both.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import interval_score
from .model import MIN_HISTORY, ModelConfig, forecast

HORIZON = 63                 # about 3 months of trading days
LOOK_BACK = 252              # how much past the player sees


def new_round(prices: dict, market: pd.Series, rng: np.random.Generator, avoid=()) -> dict:
    """A random company and date, with enough past to study and enough future to check."""
    names = [t for t in prices if t not in avoid] or list(prices)
    for t in rng.permutation(names):
        p = pd.concat([prices[t], market], axis=1, join="inner").dropna()
        first, last = MIN_HISTORY + 5, len(p) - 1 - HORIZON
        if last > first:
            i = int(rng.integers(first, last + 1))
            return {"ticker": str(t), "asof": p.index[i], "end": p.index[i + HORIZON]}
    raise ValueError("no company has enough history")


def clues(prices: pd.Series, market: pd.Series, asof: pd.Timestamp) -> dict:
    """Everything the player may see. Built only from data up to the date, with prices restarted at 100."""
    d = pd.concat([prices, market], axis=1, join="inner").dropna().loc[:asof]
    w = d.iloc[-(LOOK_BACK + 1):]
    r = np.log(d.iloc[:, 0]).diff().dropna()
    past = d.iloc[:, 0].iloc[-(504 + 1):]
    moves = (past / past.shift(HORIZON) - 1).dropna()
    return {"stock": (w.iloc[:, 0] / w.iloc[0, 0] * 100).to_numpy(), "index": (w.iloc[:, 1] / w.iloc[0, 1] * 100).to_numpy(),
            "year": float(w.iloc[-1, 0] / w.iloc[0, 0] - 1), "index_year": float(w.iloc[-1, 1] / w.iloc[0, 1] - 1),
            "vol": float(r.iloc[-LOOK_BACK:].std() * np.sqrt(252)),
            "typical": float(moves.abs().median())}


def reveal(rnd: dict, prices: pd.Series, market: pd.Series, lo: float, hi: float, rates=None, earnings=None) -> dict:
    """Score the player's range and the tool's, both given as simple returns."""
    p = pd.concat([prices, market], axis=1, join="inner").dropna().iloc[:, 0]
    f = forecast(p, market, rnd["asof"], HORIZON, ModelConfig(n_sims=3000), rates, earnings, seed=1)
    after = p.loc[rnd["asof"]:rnd["end"]]
    actual = float(after.iloc[-1] / after.iloc[0] - 1)
    out = {**rnd, "actual": actual, "path": (after / after.iloc[0]).to_numpy()}
    for who, a, b in (("you", lo, hi), ("tool", float(np.expm1(f["q10"])), float(np.expm1(f["q90"])))):
        out |= {f"{who}_lo": a, f"{who}_hi": b, f"{who}_in": bool(a <= actual <= b),
                f"{who}_score": float(interval_score(actual, a, b))}
    return out


def tally(rounds: list[dict]) -> dict:
    n = len(rounds)
    return {"n": n} | {f"{w}_{k}": float(np.mean([v(r, w) for r in rounds])) for w in ("you", "tool") for k, v in (
        ("in", lambda r, w: r[f"{w}_in"]), ("width", lambda r, w: r[f"{w}_hi"] - r[f"{w}_lo"]), ("score", lambda r, w: r[f"{w}_score"]))}


def feedback(t: dict) -> str:
    """Plain words about the player's habits. Quiet until there's enough to go on."""
    if t["n"] < 5:
        return f"Play {5 - t['n']} more to see a pattern."
    if t["you_in"] < 0.6:
        return "Your ranges miss too often, so they're too narrow. Most people start out overconfident. Try going wider."
    if t["you_in"] > 0.95 and t["you_width"] > 1.2 * t["tool_width"]:
        return "You rarely miss, but your ranges are wide. Try narrowing them and see if they still hold."
    if t["n"] < 15:
        return "Looking sensible so far. With this few rounds, luck still plays a big part."
    return "Your ranges are close to doing what an 80% range should."
