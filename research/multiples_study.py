"""Which peer multiple comes closest to real prices: forward P/E, EV/EBITDA or the two together? Uses today's S&P 500 from Yahoo Finance.

    python research/multiples_study.py

It's one day, so it says what buyers pay now and not what works every year. The peers here are every company in the same industry,
or the same sector if there are fewer than two. The first run asks Yahoo for about 500 companies and keeps them in research/data.
"""
import io
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
FILE = Path(__file__).resolve().parent / "data" / "sp500_today.pkl"
FIELDS = {"sector": "sector", "industry": "industry", "price": "currentPrice", "cap": "marketCap", "ev": "enterpriseValue", "ebitda": "ebitda"}


def one(ticker: str) -> dict | None:
    import yfinance as yf
    try:
        y = yf.Ticker(ticker)
        info, eps, sales = y.info, y.earnings_estimate, y.revenue_estimate
        return {"ticker": ticker, **{k: info.get(v) for k, v in FIELDS.items()}, "eps": float(eps.loc["+1y", "avg"]), "growth": float(sales.loc["+1y", "growth"])}
    except Exception:  # noqa: BLE001
        return None


def companies() -> pd.DataFrame:
    if not FILE.exists():
        page = urllib.request.Request("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers={"User-Agent": "research script"})
        with urllib.request.urlopen(page, timeout=60) as r:
            todo = [t.replace(".", "-") for t in pd.read_html(io.StringIO(r.read().decode()))[0]["Symbol"]]
        got = {}
        for k in range(5):                                              # Yahoo turns some requests away, so ask again
            with ThreadPoolExecutor(4) as pool:
                got |= {x["ticker"]: x for x in pool.map(one, todo) if x}
            todo = [t for t in todo if t not in got]
            time.sleep(10 * k if todo else 0)
        FILE.parent.mkdir(exist_ok=True)
        pd.DataFrame(got.values()).set_index("ticker").to_pickle(FILE)
    d = pd.read_pickle(FILE)
    d[[c for c in d if c not in ("sector", "industry")]] = d[[c for c in d if c not in ("sector", "industry")]].apply(pd.to_numeric, errors="coerce")
    return d


def others(x: pd.Series, d: pd.DataFrame) -> pd.Series:
    """The middle multiple of the other companies in the industry, or in the sector if fewer than two have one."""
    out = {}
    for t in x.index:
        for col in ("industry", "sector"):
            o = x[(d[col] == d.at[t, col]) & (x.index != t)].dropna()
            if len(o) >= 2:
                break
        out[t] = o.median() if len(o) >= 2 else np.nan
    return pd.Series(out)


def main() -> None:
    d = companies()
    d["pe"] = (d.price / d.eps).where(lambda x: x.between(3, 120))
    d = d[d.pe.notna() & d.growth.notna() & d.sector.notna() & ~d.sector.isin(["Financial Services", "Real Estate"])]
    d["multiple"] = (d.ev / d.ebitda).where(lambda x: x.between(3, 80))
    d = d[d.multiple.notna()]
    pe = others(d.pe, d) * d.eps
    ev = ((others(d.multiple, d) * d.ebitda - (d.ev - d.cap)) / d.cap * d.price).where(lambda x: x > 0)
    ways = {"forward P/E": pe, "EV/EBITDA": ev, "the average of the two": pd.concat([pe, ev], axis=1).mean(axis=1)}
    groups = {"all": d.price > 0, "over $100B": d.cap > 1e11, "sales growing over 15%": d.growth > .15, "neither": (d.cap <= 1e11) & (d.growth <= .15)}
    print(f"{len(d)} companies without banks, insurers and real estate. Middle gap to the share price")
    print(" " * 26 + "".join(f"{f'{k} ({int(m.sum())})':>30}" for k, m in groups.items()))
    for name, v in ways.items():
        gap = np.exp(np.log(v / d.price).abs()) - 1
        print(f"  {name:24}" + "".join(f"{gap[m].median():>30.0%}" for m in groups.values()))


if __name__ == "__main__":
    main()
