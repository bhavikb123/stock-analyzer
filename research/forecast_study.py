"""How good is the forecast formula on years it had never seen? Writes research/results.json.

    python research/forecast_study.py download    about 1,200 price histories from Yahoo, once
    python research/analyst_study.py download     past analyst targets, once. Then run it without "download" for the firms' records
    python research/factor_study.py download      Ken French's size, value and momentum returns, once
    python research/forecast_study.py race        compares versions of the formula on 1996-2011 only
    python research/forecast_study.py             tests the app's formula on 2013 onward
    python research/forecast_study.py earnings    does counting earnings days help? The app's 50 companies, live data

Each forecast is for a company that was in the S&P 500 on that date, and only sees data up to that date.
Yahoo's analyst targets start in 2012, so the older years are tested without them.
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
from stockapp import analysts, market, model  # noqa: E402

DATA = HERE / "data"
MEMBERS = "https://raw.githubusercontent.com/fja05680/sp500/master/"
PREMIUMS = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html"
HORIZONS = (21, 63, 126, 252)
PER_MONTH = 22                  # companies drawn at random each month
ENDS = ("q2", "q25", "q75", "q97")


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

OLD, NEW = ("1996-01", "2010-12"), ("2013-01", "2026-12")       # chosen on OLD, tested on NEW
VERY_WILD = 0.45
TEXTBOOK_YEARS = (1, 2, 3)
QS = ("q10", "q50", "q90")

# Every version of the formula that was compared: weights in % (3 months, year, typical), kind of average, trim
MIXES = {"the app's (50, 20, 30)": ((50, 20, 30), "geometric", 1), "same, 5% narrower": ((50, 20, 30), "geometric", .95),
         "same, plain average": ((50, 20, 30), "plain", 1), "equal parts": ((1, 1, 1), "geometric", 1),
         "no typical stock": ((5, 2, 0), "geometric", 1), "last 3 months only": ((1, 0, 0), "geometric", 1),
         "last year only": ((0, 1, 0), "geometric", 1), "typical stock only": ((0, 0, 1), "geometric", 1)}
CAPM_ONLY = {"w_factor": 0, "w_capm": 100, "w_target": 0}
DIRECTIONS = {"CAPM + size, value, momentum": {}, "CAPM alone": {"cfg": CAPM_ONLY}, "same return for every stock": {"beta": 1.0, "cfg": CAPM_ONLY},
              "bond yield only": {"beta": 0.0, "cfg": CAPM_ONLY}, "the stock's own last 3 years": {"cfg": {"w_factor": 0, "w_past": 100, "w_target": 0}}}


def _start(change: dict | None = None) -> None:
    """Load the data in each worker. `change` swaps one part of the formula, for the races below."""
    global PX, INDEX, BOND, CFG, FACTORS, TARGETS, RECORDS
    PX, INDEX, BOND = load()
    FACTORS, TARGETS = pd.read_pickle(DATA / "factors.pkl"), pd.read_pickle(DATA / "targets.pkl")
    RECORDS = json.loads((HERE / "analyst_results.json").read_text())["records"]
    change = change or {}
    CFG = dict(change.get("cfg", {}))
    if "vol" in change:
        weights, how, trim = change["vol"]
        CFG |= dict(zip(("v_recent", "v_year", "v_typical"), weights))
        standard = model.expected_vol

        def other(returns, cfg):
            v = standard(returns, cfg)
            if how == "plain":
                v["vol"] = float(np.average([v["recent"], v["year"], v["typical"]], weights=weights))
            return v | {"vol": v["vol"] * trim}
        model.expected_vol = other
    if "beta" in change:
        model.adjusted_beta = lambda raw: change["beta"]


def _one(job) -> list:
    n, ticker, day, horizons = job
    p, cal = PX[ticker].dropna().astype(float), INDEX.index
    path, j, out = p.reindex(cal).ffill(), cal.get_loc(day), []      # a bought-out company stays at its last price
    r = np.log(p.loc[:day].iloc[-757:]).diff().dropna().to_numpy()
    targets, shares, total = TARGETS
    view = analysts.expected_return(targets[ticker], shares[ticker], total[ticker], day, RECORDS) if ticker in targets and CFG.get("w_target", 1) else None
    for h in horizons:
        if j + h >= len(cal):
            continue
        try:
            f = model.forecast(p, INDEX, day, h, model.ModelConfig(n_sims=1500, target_return=view, **CFG), BOND, seed=n % 1000, factors=FACTORS)
        except ValueError:                                          # not enough history
            continue
        books = [x for y in TEXTBOOK_YEARS for x in model.textbook_range(r[-252 * y:], h)]
        out.append((ticker, day, cal[j + h], h, *(f[k] for k in (*QS, "prob_up", *ENDS, "vol")), view is not None, *books, float(np.log(path.iloc[j + h] / path.iloc[j]))))
    return out


def run(picks: list, horizons, change: dict | None = None) -> pd.DataFrame:
    jobs = [(n, t, d, horizons) for n, (t, d) in enumerate(picks)]
    with Pool(initializer=_start, initargs=(change,)) as pool:
        rows = [r for part in pool.imap_unordered(_one, jobs, chunksize=25) for r in part]
    books = [f"tb{y}_{q[1:]}" for y in TEXTBOOK_YEARS for q in QS]
    cols = ["ticker", "asof", "end", "h", *QS, "prob_up", *ENDS, "vol", "analysts", *books, "actual"]
    return pd.DataFrame(rows, columns=cols).sort_values(["h", "asof", "ticker"], ignore_index=True)


def race() -> None:
    """What the formula was chosen from. One year ahead, older years only."""
    picks = sample(load()[0], *OLD)
    base = run(picks, (252,))
    miss = lambda d: float((np.expm1(d.actual) - np.expm1(d.q50)).abs().median())  # noqa: E731
    print(f"{len(base):,} forecasts, 1996-2010\nTextbook windows")
    for y in TEXTBOOK_YEARS:
        s = bt.score_range(base, f"tb{y}_")
        print(f"  {y} years of history   caught {s['coverage']:.1%}  score {bt.interval_score(base.actual, base[f'tb{y}_10'], base[f'tb{y}_90']).mean():.3f}")
    for title, options, wrap in (("Expected volatility", MIXES, lambda w: {"vol": w}), ("Expected return", DIRECTIONS, lambda w: w)):
        print(title)
        for name, w in options.items():
            d = run(picks, (252,), wrap(w))
            c, t = bt.compare_scores(d, base), bt.compare_scores(d, d, other_prefix="tb3_")
            print(f"  {name:30s} caught {bt.score_range(d)['coverage']:.1%}  against the app's {c['gain']:+.1%} ({c['ci'][0]:+.1%} to {c['ci'][1]:+.1%})"
                  f"  against the textbook {t['gain']:+.1%}  middle missed by {miss(d):.1%}", flush=True)


def by_level(x: pd.DataFrame) -> dict:
    """How often each range was right. A range of n% should be right n% of the time."""
    return {str(k): float(((x.actual >= x[a]) & (x.actual <= x[b])).mean()) for k, (a, b) in model.RANGES.items()}


def by_risk(x: pd.DataFrame) -> dict:
    """The same forecasts in three equal groups, by the volatility the formula expected on the day. Then the very wildest alone."""
    cuts = [float(v) for v in x.vol.quantile([1 / 3, 2 / 3])]
    group = pd.cut(x.vol, [0, *cuts, np.inf], labels=["calm", "normal", "wild"])
    out = {"cuts": cuts}
    for name, g in [*x.groupby(group, observed=True), ("very_wild", x[x.vol > VERY_WILD])]:
        out[name] = {"tests": len(g), "vol": float(g.vol.median()), "width": float((np.expm1(g.q90) - np.expm1(g.q10)).median()),
                     "below": float((g.actual < g.q10).mean()), "above": float((g.actual > g.q90).mean()), **by_level(g)}
    out["very_wild"]["from"] = VERY_WILD
    return out


def report(x: pd.DataFrame) -> dict:
    s, u = bt.score_range(x), bt.up_score(x)
    caught = (x.actual >= x.q10) & (x.actual <= x.q90)
    books = {str(y): {"caught": bt.score_range(x, f"tb{y}_")["coverage"], "we_score_better_by": bt.compare_scores(x, x, other_prefix=f"tb{y}_")["gain"]} for y in TEXTBOOK_YEARS}
    ours, theirs = (float((np.expm1(x[f"{p}90"]) - np.expm1(x[f"{p}10"])).median()) for p in ("q", "tb3_"))
    r = {"caught": s["coverage"], "caught_ci": s["ci"], "below": s["below"], "above": s["above"],
         "textbook_caught": books["3"]["caught"], "better_than_textbook": books["3"]["we_score_better_by"], "width": ours, "textbook_width": theirs, "textbook_by_years": books,
         "middle_miss": float(np.expm1(x.actual - x.q50).abs().median()), "said_up": u["said"], "rose": u["rose"], "levels": by_level(x), "by_risk": by_risk(x), "with_analysts": float(x.analysts.mean()),
         "by_year": {str(y): float(g.mean()) for y, g in caught.groupby(x["asof"].dt.year)}}
    r = json.loads(json.dumps(r), parse_float=lambda v: round(float(v), 3))
    return {"tests": len(x), "from": int(x["asof"].dt.year.min()), "to": int(x["asof"].dt.year.max()), **r}


def test() -> None:
    """The app's formula on the years it had never seen, with the older years beside it."""
    px, out = load()[0], {}
    new, old = (run(sample(px, *years), HORIZONS) for years in (NEW, OLD))
    before = run(sample(px, *NEW), HORIZONS, {"cfg": CAPM_ONLY})        # the same forecasts with CAPM alone, to see what the rest adds
    miss = lambda d: float(np.expm1(d.actual - d.q50).abs().median())  # noqa: E731
    for h in HORIZONS:
        a, b = new[new.h == h], before[before.h == h]
        gain = bt.compare_scores(a, b)
        rank = {k: float(np.mean([g.q50.corr(g.actual, method="spearman") for _, g in d.groupby("asof")])) for k, d in (("app", a), ("capm", b))}
        out[str(h)] = report(a) | {"capm_alone": json.loads(json.dumps({"caught": bt.score_range(b)["coverage"], "middle_miss": miss(b), "we_score_better_by": gain["gain"], "ci": gain["ci"], "rank": rank}),
                                                            parse_float=lambda v: round(float(v), 4)), "older": report(old[old.h == h])}
        print(h, "against CAPM alone", out[str(h)]["capm_alone"])
        for name, x in (("new", out[str(h)]), ("old", out[str(h)]["older"])):
            print(h, name, {k: v for k, v in x.items() if k not in ("by_year", "by_risk", "older")}, "\n    ", x["by_risk"], flush=True)
    (HERE / "results.json").write_text(json.dumps(out, indent=1) + "\n")


def _with_and_without(job) -> pd.DataFrame:
    ticker, prices, index, reports, rates, h = job
    out = []
    for on in (False, True):
        d = bt.backtest({ticker: prices}, index, h, 1900, {ticker: reports} if on else None, rates)
        out.append(d.assign(h=h, on=on))
    a, b = out
    return pd.concat([a.assign(report=b["earnings_in_window"]), b.assign(report=b["earnings_in_window"])])


def earnings() -> None:
    """The study above has no earnings dates, because free ones don't go back far enough. Today's winners, so only compare the two columns."""
    from stockapp import data
    from stockapp.tickers import TOP_50
    prices, rates, dates = data.get_many_prices([*TOP_50, "SPY"]), data.get_rates(False), {}
    for _ in range(5):                                                  # Yahoo turns some requests away, so ask again
        dates |= {t: e for t in TOP_50 if t not in dates and (e := data.get_earnings(t)) is not None}
        if len(dates) == len(TOP_50):
            break
        time.sleep(5)
    jobs = [(t, prices[t], prices["SPY"], e, rates, h) for t, e in dates.items() for h in (21, 63, 252)]
    with Pool() as pool:
        x = pd.concat(pool.map(_with_and_without, jobs))
    x["score"] = bt.interval_score(x["actual"], x["q10"], x["q90"])
    look = lambda by: x.groupby(by).agg(forecasts=("inside", "size"), held=("inside", "mean"), score=("score", "mean")).round(4).to_string()  # noqa: E731
    print(f"{len(dates)} companies, {x['asof'].min():%Y} to {x['asof'].max():%Y}\n{look(['h', 'on'])}\n\nBy whether a report falls inside\n{look(['h', 'report', 'on'])}")


if __name__ == "__main__":
    {"download": download, "race": race, "test": test, "earnings": earnings}[sys.argv[1] if len(sys.argv) > 1 else "test"]()
