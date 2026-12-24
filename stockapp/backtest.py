"""Go back in time, forecast, then check what happened.

Dates come from the index's calendar so every stock is tested on the same days, and test
windows never overlap (a new forecast starts only when the last one has finished).
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from . import risk
from .market import rate_asof
from .model import MIN_HISTORY, ModelConfig, forecast

TARGET = 0.80        # the 10th-90th percentile range should catch 80% of outcomes
ALPHA = 1 - TARGET


def test_dates(market: pd.Series, horizon: int, test_days: int) -> list[int]:
    last = len(market) - 1 - horizon
    first = max(MIN_HISTORY, last - test_days)
    return sorted(range(last, first - 1, -horizon))


def _features(p: pd.Series, m: pd.Series, earnings, f: dict) -> dict:
    """Things known on the day that might explain who beats the index next."""
    def chg(s, a, b):
        return float(s.iloc[-1 - a] / s.iloc[-1 - b] - 1)
    surprise = 0.0
    if earnings is not None and "surprise_pct" in earnings:
        past = earnings.loc[:p.index[-1], "surprise_pct"].dropna()
        if len(past):
            surprise = float(np.clip(past.iloc[-1], -50, 50)) / 100
    return {"rel_mom_12_1": chg(p, 21, 252) - chg(m, 21, 252),
            "rel_mom_1m": chg(p, 0, 21) - chg(m, 0, 21),
            "surprise": surprise, "vol_now": f["vol_now"],
            "vol_ratio": f["vol_now"] / f["vol_long"],
            "dist_high": float(p.iloc[-1] / p.iloc[-252:].max() - 1),
            "market_up": int(m.iloc[-1] > m.iloc[-200:].mean()),
            "earnings_in_window": int(len(f["earnings_steps"]) > 0)}


def backtest(price_map: dict, market: pd.Series, horizon: int = 21, test_days: int = 1260,
             earnings_map: dict | None = None, rates: pd.Series | None = None,
             n_sims: int = 1000, progress=None, cfg: ModelConfig | None = None) -> pd.DataFrame:
    """One row per stock per test date: the range predicted, and what really happened.

    `cfg` is the user's formula. Analyst targets are dropped from it: nobody gives away what
    targets used to be, and using today's would leak the future.
    """
    cfg = replace(cfg or ModelConfig(), n_sims=n_sims, range_scale=1.0, target_return=None)
    grid = test_dates(market, horizon, test_days)
    rows = []
    for k, (tk, px) in enumerate(price_map.items()):
        # Line up with the index calendar. A gap of up to 5 days is carried forward.
        s = px.reindex(market.index, method="ffill", limit=5)
        e = (earnings_map or {}).get(tk)
        for i in grid:
            hist = s.iloc[max(0, i - cfg.lookback):i + 1].dropna()
            if len(hist) < MIN_HISTORY or np.isnan(s.iloc[i + horizon]) or np.isnan(s.iloc[i]):
                continue
            asof = market.index[i]
            f = forecast(hist, market.iloc[:i + 1], asof, horizon, cfg, rates, e, seed=i)
            actual = float(np.log(s.iloc[i + horizon] / s.iloc[i]))
            rows.append({
                "ticker": tk, "asof": asof, "end": market.index[i + horizon],
                "price": f["price"], "q10": f["q10"], "q50": f["q50"], "q90": f["q90"],
                "tb10": f["tb10"], "tb50": f["tb50"], "tb90": f["tb90"],
                "prob_up": f["prob_up"], "pit": float((f["endings"] < actual).mean()),
                "actual": actual,
                "index": float(np.log(market.iloc[i + horizon] / market.iloc[i])),
                **_features(hist, market.iloc[:i + 1], e, f)})
        if progress:
            progress((k + 1) / len(price_map), tk)
    df = pd.DataFrame(rows)
    if len(df):
        df["beat"] = (df["actual"] > df["index"]).astype(int)
        df["inside"] = ((df["actual"] >= df["q10"]) & (df["actual"] <= df["q90"])).astype(int)
    return df


# ------------------------------------------------------------------ accuracy score

def cluster_ci(values, dates, n_boot: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% interval for an average. Stocks move together on the same day, so whole dates are
    resampled: 50 stocks on one day is much less evidence than 50 separate days."""
    g = pd.DataFrame({"v": np.asarray(values, float), "d": np.asarray(dates)}).groupby("d")["v"]
    s, n = g.sum().to_numpy(), g.size().to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(s), (n_boot, len(s)))
    lo, hi = np.percentile(s[pick].sum(1) / n[pick].sum(1), [2.5, 97.5])
    return float(lo), float(hi)


def interval_score(actual, lo, hi) -> np.ndarray:
    """Width of the range plus a fine for missing it (Winkler score). Lower is better, so a
    lazily wide range can't win."""
    a = np.asarray(actual)
    return (hi - lo) + (2 / ALPHA) * (np.maximum(lo - a, 0) + np.maximum(a - hi, 0))


def score_range(df: pd.DataFrame, prefix: str = "q", scale: float = 1.0) -> dict:
    med = df[f"{prefix}50"].to_numpy()
    lo = med + scale * (df[f"{prefix}10"].to_numpy() - med)
    hi = med + scale * (df[f"{prefix}90"].to_numpy() - med)
    a = df["actual"].to_numpy()
    inside = ((a >= lo) & (a <= hi)).astype(float)
    return {"n": len(df), "dates": int(df["asof"].nunique()), "coverage": float(inside.mean()),
            "ci": cluster_ci(inside, df["asof"]), "below": float((a < lo).mean()),
            "above": float((a > hi).mean()), "width": float((np.exp(hi) - np.exp(lo)).mean()),
            "score": float(interval_score(a, lo, hi).mean())}


def compare_scores(mine: pd.DataFrame, other: pd.DataFrame, prefix: str = "q", other_prefix: str = "q",
                   scale: float = 1.0, n_boot: int = 2000, seed: int = 0) -> dict:
    """How much better is one range than another on the same tests, and could that be luck?

    `gain` is the cut in the range score (0.04 = 4% better). The 95% interval resamples whole dates.
    """
    def score(d, p, k):
        m, lo, hi = (d[f"{p}{q}"].to_numpy() for q in (50, 10, 90))
        return pd.Series(interval_score(d["actual"], m + k * (lo - m), m + k * (hi - m)),
                         index=pd.MultiIndex.from_frame(d[["ticker", "asof"]]))
    both = pd.concat([score(mine, prefix, scale), score(other, other_prefix, 1.0)], axis=1, join="inner")
    day = both.groupby(level="asof").sum().to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(day), (n_boot, len(day)))
    tot = day[pick].sum(1)
    lo, hi = np.percentile(1 - tot[:, 0] / tot[:, 1], [2.5, 97.5])
    return {"gain": float(1 - day[:, 0].sum() / day[:, 1].sum()), "ci": (float(lo), float(hi)),
            "clear": bool(lo > 0 or hi < 0), "dates": len(day)}


# ------------------------------------------------------------------ the "chance of ending higher"

def up_score(df: pd.DataFrame) -> dict:
    """Brier score: the average squared gap between the chance given and what happened (0 is perfect).

    The rival gives every stock the same chance: how often prices rose BEFORE each forecast's date
    in these tests. It has to earn its place too, so it only sees the past.
    """
    d = df.sort_values("asof")
    up = (d["actual"] > 0).astype(float)
    known = pd.DataFrame({"end": d["end"], "up": up}).groupby("end")["up"].agg(["sum", "size"]).cumsum()
    at = known.index.searchsorted(d["asof"].to_numpy(), side="right") - 1
    wins = np.where(at >= 0, known["sum"].to_numpy()[np.maximum(at, 0)], 0)
    seen = np.where(at >= 0, known["size"].to_numpy()[np.maximum(at, 0)], 0)
    base = (wins + 5) / (seen + 10)                       # starts at 50% and learns as results come in
    tool, rival = (d["prob_up"] - up) ** 2, (base - up) ** 2
    return {"said": float(d["prob_up"].mean()), "rose": float(up.mean()), "rose_ci": cluster_ci(up, d["asof"]),
            "brier": float(tool.mean()), "base_brier": float(rival.mean()),
            "gain_ci": cluster_ci(rival - tool, d["asof"]), "n": len(d)}


def up_curve(df: pd.DataFrame, bins: int = 5) -> pd.DataFrame:
    """When it said 60%, how often did the price rise? Forecasts are sorted by the chance given and
    split into equal groups."""
    up = (df["actual"] > 0).astype(float)
    g = pd.qcut(df["prob_up"].rank(method="first"), bins, labels=False)
    rows = []
    for k in range(bins):
        m = g == k
        lo, hi = cluster_ci(up[m], df.loc[m, "asof"])
        rows.append({"said": df.loc[m, "prob_up"].mean(), "rose": up[m].mean(), "lo": lo, "hi": hi, "tests": int(m.sum())})
    return pd.DataFrame(rows)


def pit_bars(df: pd.DataFrame, bins: int = 10) -> pd.DataFrame:
    """Where in the forecast did each price land? 0 is the very bottom, 1 the very top. If the
    forecasts are right, every tenth catches a tenth of the results."""
    n, _ = np.histogram(df["pit"], bins=bins, range=(0, 1))
    return pd.DataFrame({"slot": np.arange(1, bins + 1), "share": n / len(df)})


def pit_reading(df: pd.DataFrame) -> str:
    """What the shape says, only when it can be told apart from luck."""
    p, d = df["pit"], df["asof"]
    lo, hi = cluster_ci(p, d)
    out = []
    if lo > 0.5:
        out.append("Results landed high in the range more often than they should, so the forecasts were too cautious about direction.")
    elif hi < 0.5:
        out.append("Results landed low in the range more often than they should, so the forecasts were too hopeful about direction.")
    lo, hi = cluster_ci((p < 0.1) | (p > 0.9), d)
    if lo > 0.2:
        out.append("Too many results landed at the edges, so the range was too narrow.")
    elif hi < 0.2:
        out.append("Too few results landed at the edges, so the range was too wide.")
    return " ".join(out) or "No lean that can be told apart from luck."


def coverage_curve(df: pd.DataFrame) -> pd.DataFrame:
    """The same check at every range size: a 50% range should catch 50%, and so on."""
    levels = np.array([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95])
    d = np.abs(df["pit"].to_numpy() - 0.5) * 2
    return pd.DataFrame({"promised": levels, "actual": [(d <= x).mean() for x in levels]})


# ------------------------------------------------------------------ against the index

def versus_index(prices: pd.Series, market: pd.Series, rates=None,
                 windows=((126, "6 months"), (252, "1 year"), (504, "2 years"), (1260, "5 years"))):
    """Holding the stock vs simply holding the index, over the same dates."""
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    rows = []
    for days, label in windows:
        if len(df) <= days:
            continue
        w = df.iloc[-(days + 1):]
        rate = rate_asof(rates, w.index[0])
        a, b = risk.performance(w.iloc[:, 0], rate), risk.performance(w.iloc[:, 1], rate)
        rows.append({"Period": label, "Stock": a["total_return"], "Index": b["total_return"],
                     "Difference": a["total_return"] - b["total_return"],
                     "Stock worst drop": -a["max_drawdown"], "Index worst drop": -b["max_drawdown"],
                     "Stock Sharpe": a["sharpe"], "Index Sharpe": b["sharpe"]})
    return pd.DataFrame(rows)


def time_machine(prices, market, rates=None, earnings=None,
                 windows=((126, "6 months ago"), (252, "1 year ago"), (504, "2 years ago")),
                 n_sims: int = 3000, cfg: ModelConfig | None = None) -> pd.DataFrame:
    """The range the model would have given N months ago for today's price."""
    cfg = replace(cfg or ModelConfig(), n_sims=n_sims, range_scale=1.0, target_return=None)
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    p, m = df.iloc[:, 0], df.iloc[:, 1]
    rows = []
    for h, label in windows:
        i = len(p) - 1 - h
        if i < MIN_HISTORY:
            continue
        f = forecast(p.iloc[:i + 1], m.iloc[:i + 1], p.index[i], h, cfg,
                     rates, earnings, seed=h)
        s0, now = float(p.iloc[i]), float(p.iloc[-1])
        lo, hi = s0 * np.exp(f["q10"]), s0 * np.exp(f["q90"])
        rows.append({"When": label, "Date": p.index[i], "Price then": s0, "Range low": lo,
                     "Range middle": s0 * np.exp(f["q50"]), "Range high": hi, "Price now": now,
                     "Inside range": bool(lo <= now <= hi), "Stock return": now / s0 - 1,
                     "Index return": float(m.iloc[-1] / m.iloc[i] - 1)})
    return pd.DataFrame(rows)


def portfolio(df: pd.DataFrame, pick: pd.Series, horizon: int, cost: float = 0.001) -> dict:
    """Each period, hold every picked stock equally, paying `cost` on whatever is traded.

    Compared with the index AND with holding all the stocks. The second is the fairer test:
    today's biggest companies are past winners, so owning all of them looks good for free.
    """
    d = df.assign(pick=np.asarray(pick, bool), r=np.expm1(df["actual"]), m=np.expm1(df["index"]))
    held: dict = {}
    out = []
    for date, g in d.groupby("asof"):
        c = g[g["pick"]]
        w = {t: 1 / len(c) for t in c["ticker"]} if len(c) else {}
        traded = sum(abs(w.get(t, 0) - held.get(t, 0)) for t in set(w) | set(held))
        out.append({"date": g["end"].iloc[0], "Calls": (c["r"].mean() if len(c) else 0.0) - cost * traded,
                    "All stocks": g["r"].mean(), "Index": g["m"].iloc[0]})
        held = w
    r = pd.DataFrame(out).set_index("date")
    per_year = 252 / horizon
    start = pd.DataFrame(1.0, index=[d["asof"].min()], columns=r.columns)
    growth = pd.concat([start, (1 + r).cumprod()])
    stats = pd.DataFrame({
        "Return per year": growth.iloc[-1] ** (per_year / len(r)) - 1,
        "Volatility": r.std() * np.sqrt(per_year),
        "Worst drop": (growth / growth.cummax() - 1).min()})
    diff = r["Calls"] - r["All stocks"]
    t = float(diff.mean() / (diff.std() / np.sqrt(len(diff)))) if len(diff) > 2 and diff.std() > 0 else 0.0
    return {"growth": growth, "stats": stats, "t_vs_all": t, "periods": len(r)}
