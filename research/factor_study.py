"""Do size, value and momentum improve on CAPM? Writes research/factor_results.json.

    python research/forecast_study.py download   the list of S&P 500 members and their prices, once
    python research/factor_study.py download     Ken French's daily factors, once
    python research/factor_study.py              a few minutes

At the end of each month it gives every S&P 500 member an expected return, using only what was known then, and checks a year later.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import forecast_study as fs  # noqa: E402
from stockapp import factors, market, model  # noqa: E402

FILE = fs.DATA / "factors.pkl"
PERIODS = {"1999-2011": ("1999-01", "2011-12"), "2013-2025": ("2013-01", "2025-12")}


def download() -> None:
    factors.download().to_pickle(FILE)


def table() -> pd.DataFrame:
    """One row per company and month: its CAPM return, its three loadings, the premiums known then and its real return a year later."""
    px, index, bond = fs.load()
    f, m = pd.read_pickle(FILE), pd.read_csv(fs.DATA / "members.csv", keep_default_na=False)
    cal, logs, out = px.index, np.log(px.where(px > 0)), []
    five = logs - logs.shift(5)
    mk = np.log(index).reindex(cal)
    mk5, days = mk - mk.shift(5), np.log1p(f).reindex(cal)
    f5 = days.rolling(5).sum()
    for d in pd.Series(cal, index=cal).groupby(cal.to_period("M")).last().loc["1998":]:
        i = cal.get_loc(d)
        if i + 252 >= len(cal):
            break
        day = str(d.date())
        now = [t for t in m[(m.start_date <= day) & ((m.end_date == "") | (m.end_date > day))].yahoo.unique() if t in px]
        y, k = five[now].iloc[i - 519:i + 1], cal.searchsorted(d - factors.LAG, side="right") - 1
        y = y.loc[:, y.notna().all()]
        x = mk5.iloc[i - 519:i + 1].to_numpy()
        beta = .67 * ((x - x.mean()) @ (y - y.mean()).to_numpy()) / ((x - x.mean()) @ (x - x.mean())) + .33
        g = f5.iloc[k - 515:k + 1]
        y2 = five[y.columns].iloc[k - 515:k + 1].sub(g["safe"], axis=0)
        fit = np.linalg.lstsq(np.column_stack([np.ones(len(g)), g[["market", *factors.NAMES]]]), y2.fillna(0).to_numpy(), rcond=None)[0][2:]
        load = np.clip(factors.SHRINK * fit, -factors.MOST, factors.MOST)
        p = factors.premiums(f, d)
        vol = logs[y.columns].iloc[i - 252:i + 1].diff().std() * 252 ** .5
        end = logs[y.columns].ffill().iloc[i + 252] - logs[y.columns].iloc[i]
        out.append(pd.DataFrame({"day": d, "capm": market.rate_asof(bond, d) + beta * market.erp_asof(d), **{n: load[j] * p[n] for j, n in enumerate(factors.NAMES)},
                                 "drag": .5 * np.exp(.7 * np.log(vol) + .3 * np.log(model.TYPICAL_VOL)) ** 2, "real": end}))
    return pd.concat(out).dropna().reset_index(names="ticker")


def main() -> None:
    t, f, out = table(), pd.read_pickle(FILE), {}
    extra = t[list(factors.NAMES)].sum(axis=1)
    ways = {"CAPM": t.capm, "CAPM + size, value and momentum, at half (the app's)": t.capm + extra, "the same, at full": t.capm + extra / factors.KEPT,
            "CAPM + size": t.capm + t["size"], "CAPM + value": t.capm + t.value, "CAPM + momentum": t.capm + t.momentum}
    for name, (a, b) in PERIODS.items():
        on = t.day.dt.strftime("%Y-%m").between(a, b)
        r = {}
        for k, e in ways.items():
            mid = np.log1p(e[on]) - t.drag[on]
            rank = [mid[g.index].corr(g.real, method="spearman") for _, g in t[on].groupby("day")]
            r[k] = {"miss": float((mid - t.real[on]).abs().mean()), "rank": float(np.mean(rank)), "expected": float(e[on].mean()), "spread": float(e[on].std())}
        out[name] = {"forecasts": int(on.sum()), "companies": int(t[on].ticker.nunique()), "ways": r}
    out["premiums"] = {k: {n: float(f.loc[a:, n].mean() * 252) for n in factors.NAMES} for k, a in (("since 1963", "1963"), ("since 2000", "2000"))} | {"to": str(f.index[-1].date())}
    out = json.loads(json.dumps(out), parse_float=lambda v: round(float(v), 4))
    (HERE / "factor_results.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    download() if "download" in sys.argv else main()
