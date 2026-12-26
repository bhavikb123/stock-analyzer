"""How right were analysts' price targets, and how should they be weighted? Writes research/analyst_results.json.

    python research/forecast_study.py download   the list of S&P 500 members and their prices, once
    python research/analyst_study.py download    past targets from Yahoo for about 600 companies, once (about 15 minutes)
    python research/analyst_study.py             a few minutes

Yahoo has each firm's targets from 2012 on. A target is compared with the share price a year later. Firms are only compared with others that
had a target on the same company in the same quarter, so covering calm stocks doesn't look like skill. Records are worked out for the start of
every year, from targets whose year was already over, so backtests can use what was known. Only totals per firm are saved, never single targets.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from stockapp import analysts  # noqa: E402

DATA = HERE / "data"
MIN_PAST = 20                       # firms with fewer past targets aren't listed. They count as "no record"
CHOOSE, TEST = ("2013", "2018"), ("2019", "2025")


# ------------------------------------------------------------------ data

def names() -> list[str]:
    """Every company that was in the S&P 500 at some point since 2012 and still has prices on Yahoo."""
    m = pd.read_csv(DATA / "members.csv", keep_default_na=False)
    m = m[(m.end_date == "") | (m.end_date >= "2012-01-01")]
    return sorted(set(m.yahoo) & set(pd.read_pickle(DATA / "prices.pkl").columns))


def _one(t: str) -> tuple:
    import yfinance as yf
    try:
        x = yf.Ticker(t)
        h = x.history(period="max", auto_adjust=False)[["Close", "Adj Close"]].loc["2010":]
        h.index = h.index.tz_localize(None).normalize()
        return t, analysts.tidy(x.upgrades_downgrades, x.splits), h
    except Exception:  # noqa: BLE001
        return t, None, None


def download() -> None:
    todo, targets, shares, total = names(), {}, {}, {}
    for k in range(4):                                                  # Yahoo turns some requests away, so ask again
        with ThreadPoolExecutor(4) as ex:
            for t, x, h in ex.map(_one, todo):
                if h is not None and len(h):
                    targets[t], shares[t], total[t] = x, h["Close"], h["Adj Close"]
        todo = [t for t in todo if t not in shares]
        print(f"{len(shares)} companies, {len(todo)} without an answer", flush=True)
        if not todo:
            break
        time.sleep(60)
    pd.to_pickle((targets, pd.DataFrame(shares).astype("float32"), pd.DataFrame(total).astype("float32")), DATA / "targets.pkl")


def load() -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    return pd.read_pickle(DATA / "targets.pkl")


def outcomes(targets: dict, shares: pd.DataFrame) -> pd.DataFrame:
    """Every target with the price the day before and a year later, and how far off it was."""
    out = []
    for t, x in targets.items():
        x, p = x[x.target.notna()], shares[t].dropna()
        i = p.index.searchsorted(x.date.to_numpy(), side="right") - 1
        x, i = x[i >= 1], i[i >= 1]
        j, last = i + 252, len(p) - 1
        out.append(x.assign(ticker=t, before=p.to_numpy()[i - 1], after=np.where(j <= last, p.to_numpy()[np.minimum(j, last)], np.nan)))
    x = pd.concat([o for o in out if len(o)], ignore_index=True).astype({"target": float, "before": float, "after": float})
    x = x[(x.target / x.before).between(*analysts.SOUND)]
    return x.assign(miss=np.log(x.after / x.target).abs(), done=x.date + pd.Timedelta(days=370))


def against_others(x: pd.DataFrame) -> pd.DataFrame:
    """One target per firm, company and quarter, against the average miss of the other firms there. Needs three others."""
    x = x[x.after.notna()].sort_values("date").assign(q=lambda d: d.date.dt.to_period("Q")).drop_duplicates(["ticker", "firm", "q"], keep="last")
    g = x.groupby(["ticker", "q"]).miss
    n = g.transform("size")
    return x.assign(worse=x.miss - (g.transform("sum") - x.miss) / (n - 1))[n >= 4]


def records(x: pd.DataFrame, days: list[str]) -> dict:
    """{usual: {day: average miss}, firms: {firm: {day: [past targets, how much worse than the others]}}}, from targets whose year was over."""
    out = {"start": .2, "usual": {}, "firms": {}}
    for day in days:
        known = x[x.done < day]
        out["usual"][day] = round(float(known.miss.mean()), 4)
        for f, r in known.groupby("firm").worse.agg(["size", "mean"]).query("size >= @MIN_PAST").iterrows():
            out["firms"].setdefault(f, {})[day] = [int(r["size"]), round(float(r["mean"]), 4)]
    return out


# ------------------------------------------------------------------ tests

def _weights(age, n, usual, miss) -> dict:
    fresh, old_hand = .5 ** (age / analysts.HALF_LIFE), .5 + .5 * n / (n + analysts.PULL)
    right = (usual / miss) ** analysts.POWER
    return {"all the same": age * 0 + 1., "only accuracy": right, "only experience": old_hand, "only freshness": fresh, "the app's (all three)": fresh * old_hand * right}


def consensus(x: pd.DataFrame, rec: dict, shares: pd.DataFrame, total: pd.DataFrame) -> pd.DataFrame:
    """Each way of averaging the targets on file, at the start of every month since 2013, with what the price did next."""
    x, cal, out = x.sort_values("date"), shares.index, []
    now, later = shares.ffill(), shares.ffill().shift(-252)
    grown = np.log(total.ffill().shift(-252) / total.ffill())
    for d in pd.date_range("2013-01-01", "2025-12-01", freq="MS"):
        i = cal.searchsorted(d) - 1
        if i + 252 >= len(cal):
            continue
        z = x[(x.date < d) & (x.date >= d - pd.Timedelta(days=analysts.OLDEST))].drop_duplicates(["ticker", "firm"], keep="last")
        usual, firms = analysts.record_asof(rec, d)
        n = z.firm.map(lambda f: firms.get(f, (0, 0))[0]).to_numpy(float)  # noqa: B023
        worse = z.firm.map(lambda f: firms.get(f, (0, 0))[1]).to_numpy(float) * n / (n + analysts.PULL)  # noqa: B023
        w = _weights((d - z.date).dt.days.to_numpy(float), n, usual, usual + worse)
        row = {k: pd.Series(z.target.to_numpy() * v).groupby(z.ticker.to_numpy()).sum() / pd.Series(v).groupby(z.ticker.to_numpy()).sum() for k, v in w.items()}
        row = pd.DataFrame(row)[z.groupby("ticker").size() >= analysts.FEWEST]
        out.append(row.assign(day=d, now=now.iloc[i], later=later.iloc[i], grown=grown.iloc[i]).dropna().reset_index(names="ticker"))
    return pd.concat(out, ignore_index=True)


def main() -> None:
    targets, shares, total = load()
    x = outcomes(targets, shares)
    o = against_others(x)
    today = str(shares.index[-1].date())
    rec = records(o, [f"{y}-01-01" for y in range(2014, int(today[:4]) + 1)] + [today])
    span = lambda c, years: c[(c.day >= years[0]) & (c.day < str(int(years[1]) + 1))]  # noqa: E731
    c = consensus(x, rec, shares, total)
    ways = [k for k in c if k not in ("ticker", "day", "now", "later", "grown")]
    app, study = ways[-1], {}
    for name, years in (("2013-2018", CHOOSE), ("2019-2025", TEST)):
        z = span(c, years)
        miss = {k: float(np.log(z[k] / z.later).abs().mean()) for k in ways}
        rank = {k: float(np.mean([(g[k] / g.now).corr(g.grown, method="spearman") for _, g in z.groupby("day")])) for k in ways}
        # The middle of a forecast: a steady 5% a year (about what the formula's median is), with a share for the analysts
        steady, view = np.log(z.now) + .05, np.log(z[app])
        mix = {f"{w}%": float(((1 - w / 100) * steady + w / 100 * view - np.log(z.later)).abs().mean()) for w in (0, 10, 20, 30, 40, 50, 100)}
        study[name] = {"forecasts": len(z), "companies": int(z.ticker.nunique()), "miss": miss, "rank": rank, "weight_on_analysts": mix, "said": float((z[app] / z.now - 1).median()), "was": float((z.later / z.now - 1).median())}
    # Do the best firms stay the best?
    halves = [o[o.date.dt.year.between(*y)].groupby("firm").worse.agg(["size", "mean"]).query("size > 150")["mean"] for y in ((2012, 2018), (2019, 2025))]
    both = pd.concat(halves, axis=1, keys=("a", "b")).dropna()
    big = o.groupby("firm").worse.agg(["size", "mean"]).query("size > 400")["mean"].sort_values()
    small = o[o.groupby("firm").firm.transform("size") <= 100]
    out = {"targets": int(len(x)), "with_outcome": int(x.after.notna().sum()), "companies": int(x.ticker.nunique()), "firms": int(x.firm.nunique()), "from": int(x.date.dt.year.min()), "to": today,
           "typical_miss": float(np.expm1(np.log(o.after / o.target)).abs().median()), "too_high": float((o.target > o.after).mean()),
           "firms_stay_good": {"rank_correlation": float(both.a.corr(both.b, method="spearman")), "firms": len(both)},
           "best": {k: float(v) for k, v in big.head(5).items()}, "worst": {k: float(v) for k, v in big.tail(5).items()}, "small_firms": {"targets": len(small), "worse": float(small.worse.mean())},
           "study": study, "records": rec}
    out = json.loads(json.dumps(out), parse_float=lambda v: round(float(v), 4))
    print(json.dumps({k: v for k, v in out.items() if k != "records"}, indent=1))
    text = json.dumps({k: v for k, v in out.items() if k != "records"}, indent=1)[:-2] + ',\n "records": ' + json.dumps(out["records"], separators=(",", ":")) + "\n}\n"
    (HERE / "analyst_results.json").write_text(text)


if __name__ == "__main__":
    download() if "download" in sys.argv else main()
