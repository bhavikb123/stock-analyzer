"""Analysts' price targets, weighted: a fresh target counts for more, and so does a firm with a long and accurate record.

    Weight = freshness x experience x accuracy
    freshness    halves every 90 days
    experience   0.5 for a firm we have no record of, up to 1 for one with thousands of past targets
    accuracy     (usual miss of all firms / this firm's usual miss) ^ 4

research/analyst_study.py measured the records on past targets from Yahoo, and tested the weights. Freshness helps most. The firms differ
by a point or two, and the best ones in one period weren't reliably the best in the next, so each record is pulled toward the average.
Targets are 12-month share prices, without dividends.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

HALF_LIFE = 90          # days
OLDEST = 365            # days. After that the year it was about is over
STALE = 30              # days. With no newer target than this, the list is probably an old copy. See `now`
FEWEST = 5              # firms. With fewer, use the plain average
PULL = 300              # targets. A firm with this many past ones gets half its own record and half the average
POWER = 4
SOUND = (0.4, 2.5)      # a target this many times the price is a mistake in the data, or in another currency


def tidy(table: pd.DataFrame | None, splits: pd.Series | None = None) -> pd.DataFrame:
    """Yahoo's list of rating changes -> date, firm, rating, target and the target before it, in today's shares. Newest first."""
    cols = ["date", "firm", "rating", "target", "was"]
    if table is None or not len(table) or "currentPriceTarget" not in table:
        return pd.DataFrame(columns=cols)
    d = pd.to_datetime(pd.Index(table.index))
    d = (d.tz_localize(None) if d.tz is not None else d).normalize()
    out = pd.DataFrame({"date": d, "firm": table["Firm"].astype(str).to_numpy(), "rating": table["ToGrade"].astype(str).to_numpy(),
                        "target": pd.to_numeric(table["currentPriceTarget"], errors="coerce").to_numpy(),
                        "was": pd.to_numeric(table["priorPriceTarget"], errors="coerce").to_numpy() if "priorPriceTarget" in table else np.nan})
    if splits is not None and len(splits):
        for day, k in splits[splits > 0].items():                       # a target set before a split was for one old share
            out.loc[out["date"] < pd.Timestamp(day).tz_localize(None).normalize(), ["target", "was"]] /= float(k)
    out[["target", "was"]] = out[["target", "was"]].where(out[["target", "was"]] > 0)
    return out.sort_values("date", ascending=False, ignore_index=True)


def record_asof(records: dict, asof: pd.Timestamp) -> tuple[float, dict[str, tuple[int, float]]]:
    """(usual miss of all firms, {firm: (past targets, how much worse than others on the same stock)}) known on that day."""
    known = [y for y in sorted(records.get("usual", {})) if pd.Timestamp(y) <= asof]
    if not known:
        return float(records.get("start", .2)), {}
    y = known[-1]
    return records["usual"][y], {f: tuple(v[y]) for f, v in records["firms"].items() if y in v}


def weigh(targets: pd.DataFrame, price: float, asof: pd.Timestamp, records: dict) -> pd.DataFrame:
    """Each firm's latest target from the past year, how far its targets usually were from the price a year later, and its share of the average."""
    t = targets[(targets["date"] < asof + pd.Timedelta(days=1)) & (targets["date"] >= asof - pd.Timedelta(days=OLDEST))]
    t = t[t["target"].between(SOUND[0] * price, SOUND[1] * price)].sort_values("date", ascending=False).drop_duplicates("firm").copy()
    usual, firms = record_asof(records, asof)
    n = t["firm"].map(lambda f: firms.get(f, (0, 0.0))[0]).astype(float)
    worse = t["firm"].map(lambda f: firms.get(f, (0, 0.0))[1]).astype(float) * n / (n + PULL)
    t["past"], t["miss"] = n.astype(int), usual + worse
    fresh = 0.5 ** ((asof - t["date"]).dt.days.clip(lower=0) / HALF_LIFE)
    t["trust"] = (.5 + .5 * n / (n + PULL)) * (usual / t["miss"]) ** POWER
    w = fresh * t["trust"]
    t["share"] = w / w.sum() if len(t) else w
    return t.sort_values("share", ascending=False, ignore_index=True)


def average(table: pd.DataFrame) -> float:
    """The weighted average target. NaN with too few firms."""
    return float((table["target"] * table["share"]).sum()) if len(table) >= FEWEST else float("nan")


def now(table: pd.DataFrame, plain: float, asof: pd.Timestamp) -> tuple[float, pd.Timestamp | None]:
    """(today's weighted target, the newest date in the list if that's over STALE days ago).

    Yahoo's plain average is up to date, but its list of firms is often weeks old. Then the weights still say how much higher or lower
    the better firms were than a plain average of the same list, and that gap is put on today's plain average.
    """
    newest = table["date"].max()
    if not math.isfinite(plain) or (asof - newest).days <= STALE:
        return average(table), None
    return float(plain * average(table) / table["target"].mean()), newest


def expected_return(targets: pd.DataFrame | None, shares: pd.Series, total: pd.Series, asof: pd.Timestamp, records: dict) -> float | None:
    """What the weighted target meant for an owner's return over the next year, standing on a past day.

    `shares`: share prices adjusted for splits only. `total`: the same with dividends counted in. Their gap over the past year is the dividend yield,
    which is added because a target leaves dividends out.
    """
    if targets is None or not len(targets):
        return None
    p, a = shares.loc[:asof].dropna(), total.loc[:asof].dropna()
    if len(p) < 253 or len(a) < 253:
        return None
    goal = average(weigh(targets, float(p.iloc[-1]), asof, records))
    if not math.isfinite(goal):
        return None
    paid = float((a.iloc[-1] / a.iloc[-253]) / (p.iloc[-1] / p.iloc[-253]) - 1)
    return goal / float(p.iloc[-1]) - 1 + float(np.clip(paid, 0, .15))
