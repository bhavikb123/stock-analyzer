"""How good is the forecast formula on years it had never seen? Writes research/results.json.

    python research/forecast_study.py download    about 1,200 price histories from Yahoo, once
    python research/forecast_study.py race        compares weight mixes on 1996-2011 only
    python research/forecast_study.py             tests the app's formula on 2013 onward
    python research/forecast_study.py levels      the 50, 80 and 95% ranges on 1996-2011

Each forecast is for a company that was in the S&P 500 on that date, and only sees data up to that date.
Downloaded data stays in research/data, which git ignores.
"""
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from stockapp import backtest as bt  # noqa: E402
from stockapp import market  # noqa: E402
from stockapp.model import RANGES, ModelConfig, forecast  # noqa: E402

DATA = HERE / "data"
MEMBERS = "https://raw.githubusercontent.com/fja05680/sp500/master/"
PREMIUMS = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html"
HORIZONS = (21, 63, 126, 252)
PER_MONTH = 22                  # companies drawn at random each month
ENDS = ("q2", "q25", "q75", "q97")
MIXES = {"the app's (5, 2, 3)": (5, 2, 3), "last 3 months only": (1, 0, 0), "last year only": (0, 1, 0),
         "typical stock only": (0, 0, 1), "equal parts": (1, 1, 1), "no typical stock": (5, 2, 0)}


# ------------------------------------------------------------------ data

def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=60).read()


def _latest_ticker(ticker: str, start: str, renames: list) -> str:
    """Follow renames, so Facebook's early years are found under META."""
    for _ in range(9):
        later = [(day, new) for day, old, new in renames if old == ticker and day >= start]
        if not later:
            break
        start, ticker = min(later)
    return ticker


def download() -> None:
    import yfinance as yf
    DATA.mkdir(exist_ok=True)
    read = lambda name: pd.read_csv(io.BytesIO(_get(MEMBERS + urllib.parse.quote(name))), keep_default_na=False)  # noqa: E731
    members, changes = read("S&P 500 Ticker Intervals.csv"), read("inputs/sp500_changes.csv")
    r = changes[(changes.reason == "rename") & (changes.action == "remove") & (changes.related != "")]
    renames = list(zip(r.date, r.ticker, r.related))
    members["yahoo"] = [_latest_ticker(m.ticker, m.start_date, renames).replace(".", "-") for m in members.itertuples()]
    members.to_csv(DATA / "members.csv", index=False)

    table = pd.read_html(io.StringIO(_get(PREMIUMS).decode("latin1")))[0]
    erp = {int(y): float(p.strip("%")) / 100 for y, p in zip(table[0], table[8]) if str(y).isdigit() and str(p).endswith("%")}
    (DATA / "premiums.json").write_text(json.dumps(erp))

    names = sorted(set(members.yahoo) | set(members.ticker.str.replace(".", "-")))
    out = {}
    for i in range(0, len(names), 60):
        d = yf.download(names[i:i + 60], period="max", auto_adjust=True, group_by="ticker", progress=False, threads=8)
        for t in d.columns.get_level_values(0).unique():
            s = d[t]["Close"].dropna()
            if len(s) > 300:
                out[t] = s.loc["1985":]
        print(f"{min(i + 60, len(names))} of {len(names)}", flush=True)
        time.sleep(.5)
    for name, t in (("index", "^SP500TR"), ("bond", "^TNX")):
        x = yf.Ticker(t).history(period="max")["Close"].dropna()
        x.index = x.index.tz_localize(None).normalize()
        x.to_pickle(DATA / f"{name}.pkl")
    px = pd.DataFrame(out)
    px.index = pd.DatetimeIndex(px.index).tz_localize(None).normalize()
    px.astype("float32").to_pickle(DATA / "prices.pkl")


def load() -> tuple:
    px, index, bond = (pd.read_pickle(DATA / f"{n}.pkl") for n in ("prices", "index", "bond"))
    erp = {int(k): v for k, v in json.loads((DATA / "premiums.json").read_text()).items()}
    # Damodaran publishes each year's figure in January, so it's known from then on
    market.IMPLIED_ERP = pd.Series(list(erp.values()), index=pd.to_datetime([f"{y + 1}-01-05" for y in erp]))
    return px.reindex(index.loc["1993":].index), index.loc["1993":], bond / 100


def sample(px: pd.DataFrame, first: str, last: str, seed: int = 7) -> list:
    """Month-ends × random companies that were index members on that day and have two years of prices."""
    m = pd.read_csv(DATA / "members.csv", keep_default_na=False)
    cal, rng, out = px.index, np.random.default_rng(seed), []
    enough = px.notna().rolling(504).mean()
    for d in pd.Series(cal, index=cal).groupby(cal.to_period("M")).last().loc[first:last]:
        day = str(d.date())
        now = m[(m.start_date <= day) & ((m.end_date == "") | (m.end_date > day))]
        ok = enough.loc[d]
        names = {t for t in now.yahoo if ok.get(t, 0) > .95}
        out += [(t, d) for t in rng.permutation(sorted(names))[:PER_MONTH]]
    return out


# ------------------------------------------------------------------ tests

def _start() -> None:
    global PX, INDEX, BOND
    PX, INDEX, BOND = load()


def _one(job) -> list:
    n, ticker, day, horizons, weights = job
    p, cal = PX[ticker].dropna().astype(float), INDEX.index
    path, j, out = p.reindex(cal).ffill(), cal.get_loc(day), []      # a bought-out company stays at its last price
    v = dict(zip(("v_recent", "v_year", "v_typical"), weights)) if weights else {}
    for h in horizons:
        if j + h >= len(cal):
            continue
        try:
            f = forecast(p, INDEX, day, h, ModelConfig(n_sims=1500, **v), BOND, seed=n % 1000)
        except ValueError:                                          # not enough history
            continue
        out.append((ticker, day, cal[j + h], h, *(f[k] for k in ("q10", "q50", "q90", "tb10", "tb50", "tb90", "prob_up", *ENDS, "vol")),
                    float(np.log(path.iloc[j + h] / path.iloc[j]))))
    return out


def run(picks: list, horizons, weights=None) -> pd.DataFrame:
    jobs = [(n, t, d, horizons, weights) for n, (t, d) in enumerate(picks)]
    with Pool(initializer=_start) as pool:
        rows = [r for part in pool.imap_unordered(_one, jobs, chunksize=25) for r in part]
    cols = ["ticker", "asof", "end", "h", "q10", "q50", "q90", "tb10", "tb50", "tb90", "prob_up", *ENDS, "vol", "actual"]
    return pd.DataFrame(rows, columns=cols).sort_values(["h", "asof", "ticker"], ignore_index=True)


def race() -> None:
    picks = sample(load()[0], "1996-01", "2010-12")
    for name, w in MIXES.items():
        d = run(picks, (252,), w)
        s, c = bt.score_range(d), bt.compare_scores(d, d, other_prefix="tb")
        print(f"{name:22s} {len(d):,} forecasts  caught {s['coverage']:.1%}  better than the textbook by {c['gain']:.1%}", flush=True)


def by_level(x: pd.DataFrame) -> dict:
    """How often each range was right. A range of n% should be right n% of the time."""
    return {str(k): float(((x.actual >= x[a]) & (x.actual <= x[b])).mean()) for k, (a, b) in RANGES.items()}


def by_risk(x: pd.DataFrame) -> dict:
    """The same forecasts in three equal groups, by the volatility the formula expected on the day."""
    cuts = [float(v) for v in x.vol.quantile([1 / 3, 2 / 3])]
    group = pd.cut(x.vol, [0, *cuts, np.inf], labels=["calm", "normal", "wild"])
    out = {"cuts": cuts}
    for name, g in x.groupby(group, observed=True):
        out[name] = {"tests": len(g), "vol": float(g.vol.median()), "width": float((np.expm1(g.q90) - np.expm1(g.q10)).median()), **by_level(g)}
    return out


def levels() -> None:
    d = run(sample(load()[0], "1996-01", "2010-12"), (252,))
    print(f"1996-2010, one year, {len(d):,} forecasts:", by_level(d))
    print(json.dumps(by_risk(d), indent=1))


def test() -> None:
    d, out = run(sample(load()[0], "2013-01", "2026-12"), HORIZONS), {}
    for h, x in d.groupby("h"):
        s, c, u = bt.score_range(x), bt.compare_scores(x, x, other_prefix="tb"), bt.up_score(x)
        caught = (x.actual >= x.q10) & (x.actual <= x.q90)
        r = {"caught": s["coverage"], "caught_ci": s["ci"], "below": s["below"], "above": s["above"],
             "textbook_caught": bt.score_range(x, "tb")["coverage"], "better_than_textbook": c["gain"],
             "middle_miss": float(np.expm1(x.actual - x.q50).abs().median()), "said_up": u["said"], "rose": u["rose"],
             "levels": by_level(x), "by_risk": by_risk(x),
             "by_year": {str(y): float(g.mean()) for y, g in caught.groupby(x["asof"].dt.year)}}
        r = json.loads(json.dumps(r), parse_float=lambda v: round(float(v), 3))
        out[str(h)] = {"tests": len(x), "from": int(x["asof"].dt.year.min()), "to": int(x["asof"].dt.year.max()), **r}
        print(h, {k: v for k, v in out[str(h)].items() if k not in ("by_year", "by_risk")}, flush=True)
    (HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    {"download": download, "race": race, "levels": levels, "test": test}[sys.argv[1] if len(sys.argv) > 1 else "test"]()
