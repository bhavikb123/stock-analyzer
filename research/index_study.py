"""Can a simple rule pick stocks that beat the S&P 500? Writes research/index_results.json.

    python research/forecast_study.py download    price histories, once (shared with the forecast study)
    python research/index_study.py                about a minute

At the end of each month it ranks the companies that were in the S&P 500 on that day, using only prices up to that day, and buys
the best ones in equal amounts. 28 versions are compared on 1996-2011. The one with the highest return after trading costs is then
tested from 2013 on. Only monthly totals are saved, never prices.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forecast_study as fs  # noqa: E402

COST = .001                     # paid on every dollar bought or sold
OLD, NEW = ("1996-01", "2011-12"), ("2013-01", None)
IDEAS = {"momentum": "highest return over the past year, leaving out the latest month",
         "momentum / risk": "that return divided by volatility",
         "low risk": "lowest volatility over the past year",
         "near its high": "closest to its highest price of the past year",
         "momentum + low risk": "best average rank on momentum and low volatility",
         "momentum / risk + low risk": "best average rank on momentum divided by risk, and low volatility",
         "momentum + recent dip": "best average rank on momentum and a weak latest month"}
SHARES, HOLDS = (.10, .20), (1, 6)      # buy the top 10% or 20%, and hold for 1 or 6 months


def months() -> tuple[dict, pd.Series]:
    """{month end: table of member companies with their scores and next month's return}, and the index's return after each."""
    px, index, _ = fs.load()
    m = pd.read_csv(fs.DATA / "members.csv", keep_default_na=False)
    cal = px.index
    ends = pd.Series(cal, index=cal).groupby(cal.to_period("M")).last()
    ends = ends[(ends >= "1996-01-31") & (ends.index < cal[-1].to_period("M"))]     # the last month isn't over
    filled, r = px.ffill(), np.log(px.where(px > 0)).diff()
    vol = r.where(r.abs() < 1.2).rolling(252, min_periods=220).std() * 252 ** .5
    enough, last = px.notna().rolling(504).mean(), px.apply(pd.Series.last_valid_index)
    out, after = {}, {}
    for now, nxt in zip(ends, ends.iloc[1:]):
        i, day = cal.get_loc(now), str(now.date())
        names = m[(m.start_date <= day) & ((m.end_date == "") | (m.end_date > day))].yahoo.drop_duplicates()
        names = [t for t in names if t in px and enough.at[now, t] > .95 and last[t] >= now]
        p = lambda k: filled.iloc[i - k][names]  # noqa: B023,E731
        d = pd.DataFrame({"mom": p(21) / p(252) - 1, "month": p(0) / p(21) - 1, "vol": vol.loc[now, names],
                          "high": p(0) / filled.iloc[i - 251:i + 1][names].max(),
                          # Few different prices in a year means a badly recorded or wrongly matched stock
                          "sound": (filled.iloc[i - 251:i + 1][names].nunique() > 100).where(lambda x: x),
                          "next": filled.loc[nxt, names] / p(0) - 1}).astype(float).dropna()     # a bought-out company stays at its last price
        d = d[d.vol > .05]
        k = d.rank(pct=True)
        ratio = (d.mom / d.vol).rank(pct=True)
        out[now] = d[["next"]].assign(**dict(zip(IDEAS, (k.mom, ratio, 1 - k.vol, k.high, k.mom + 1 - k.vol, ratio + 1 - k.vol, k.mom + 1 - k.month))))
        after[now] = index[nxt] / index[now] - 1
    return out, pd.Series(after)


def follow(data: dict, idea: str, share: float, hold: int) -> pd.DataFrame:
    """Monthly returns of the rule after costs, and of holding every company equally. Each batch is held for `hold` months."""
    held, batches, rows = pd.Series(dtype=float), [], {}
    for now, d in data.items():
        batches = [*batches, d[idea].nlargest(max(10, int(len(d) * share))).index][-hold:]
        want = pd.Series(0.0, index=d.index)
        for b in batches:
            b = b.intersection(d.index)
            want[b] += 1 / len(b) / len(batches)
        gross = float((want * d.next).sum())
        rows[now] = {"rule": gross - COST * want.sub(held, fill_value=0).abs().sum(), "all": d.next.mean()}
        held = want[want > 0] * (1 + d.next[want > 0]) / (1 + gross)      # winners grow into a bigger share
    return pd.DataFrame(rows).T


def yearly(r: pd.Series) -> float:
    return float((1 + r).prod() ** (12 / len(r)) - 1)


def describe(r: pd.Series) -> dict:
    g = pd.concat([pd.Series([1.0]), (1 + r).cumprod()], ignore_index=True)
    return {"a_year": yearly(r), "volatility": float(r.std() * 12 ** .5), "worst_drop": float((g / g.cummax() - 1).min())}


def between(x, span):
    """Months whose return falls inside the period. A row is dated when the shares are bought, one month earlier."""
    earned = x.index.to_period("M") + 1
    return x[(earned >= pd.Period(span[0], "M")) & (earned <= pd.Period(span[1] or "2100-01", "M"))]


def main() -> None:
    data, index = months()
    race = [{"idea": idea, "share": share, "hold": hold, "r": follow(data, idea, share, hold)}
            for idea in IDEAS for share in SHARES for hold in HOLDS]
    for x in race:
        x["old"] = yearly(between(x["r"].rule, OLD))
    race.sort(key=lambda x: -x["old"])
    best = race[0]                                                      # decided here, before looking at any later year
    r = best["r"].assign(index=index)
    old, new = between(r, OLD), between(r, NEW)
    gap, rng = np.log1p(new.rule) - np.log1p(new["index"]), np.random.default_rng(0)
    # 95% interval for the yearly gap: redraw whole years, because months in a row go together
    years = [g.to_numpy() for _, g in gap.groupby((gap.index.to_period("M") + 1).year)]
    draws = [np.concatenate([years[k] for k in rng.integers(0, len(years), len(years))]).mean() * 12 for _ in range(5000)]
    dates = [(d.to_period("M")).end_time.strftime("%Y-%m-%d") for d in [new.index[0], *(new.index.to_period("M") + 1).to_timestamp()]]
    out = {"rule": {"idea": best["idea"], "meaning": IDEAS[best["idea"]], "share": best["share"], "hold_months": best["hold"], "cost": COST,
                    "versions_tried": len(race)},
           "old": {"from": OLD[0], "to": OLD[1], "months": len(old), **{k: describe(old[k]) for k in ("rule", "index", "all")}},
           "new": {"from": NEW[0], "to": str(new.index[-1].to_period("M") + 1), "months": len(new), **{k: describe(new[k]) for k in ("rule", "index", "all")},
                   "gap_ci": [float(v) for v in np.percentile(draws, [2.5, 97.5])],
                   "years_won": int(sum(g.sum() > 0 for g in years)), "years": len(years),
                   "companies": int(np.median([len(d) for t, d in data.items() if t in new.index])),
                   "bought": int(np.median([max(10, int(len(d) * best["share"])) for t, d in data.items() if t in new.index])),
                   "versions_ahead": int(sum(yearly(between(x["r"].rule, NEW)) > describe(new["index"])["a_year"] for x in race))},
           "growth": {"dates": dates, **{k: [10000, *(int(v) for v in (1 + new[k]).cumprod() * 10000)] for k in ("rule", "index", "all")}}}
    (HERE / "index_results.json").write_text(json.dumps(json.loads(json.dumps(out), parse_float=lambda v: round(float(v), 4)), indent=1) + "\n")
    for x in race:
        print(f"{x['idea']:28s} top {x['share']:.0%} held {x['hold']} months  1996-2011 {x['old']:6.1%}  2013 on {yearly(between(x['r'].rule, NEW)):6.1%}")
    print(json.dumps({k: v for k, v in out.items() if k != "growth"}, indent=1))


if __name__ == "__main__":
    main()
