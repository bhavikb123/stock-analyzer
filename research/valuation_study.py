"""Which starting assumptions predict a big company's next five years best? Uses SEC filings.

    python research/valuation_study.py

Sales and operating profit come from the SEC's free "frames" data, one file per year, saved in research/data/sec.
"""
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent / "data" / "sec"
SALES = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")
YEARS = range(2008, 2026)
BIG = 5e9                       # sales of at least $5 billion


def fetch(tag: str, year: int) -> dict:
    f = DATA / f"{tag}_{year}.json"
    if not f.exists():
        url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/CY{year}.json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research script"}), timeout=60) as r:
                rows = json.load(r)["data"]
        except urllib.error.HTTPError as e:
            if e.code != 404:   # 404 means nobody used that label that year
                raise
            rows = []
        f.write_text(json.dumps({x["cik"]: [x["entityName"], x["val"]] for x in rows}))
        time.sleep(.3)
    return {int(k): float(v[1]) for k, v in json.loads(f.read_text()).items()}


def tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    DATA.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        got = {(t, y): pool.submit(fetch, t, y) for t in (*SALES, "OperatingIncomeLoss") for y in YEARS}
        got = {k: pd.Series(v.result(), dtype=float) for k, v in got.items()}
    sales = pd.DataFrame({y: pd.concat([got[t, y] for t in SALES], axis=1).max(axis=1) for y in YEARS})
    profit = pd.DataFrame({y: got["OperatingIncomeLoss", y] for y in YEARS}).reindex(sales.index)
    return sales, (profit / sales).where(lambda m: m.abs() < .9)


def company_years() -> pd.DataFrame:
    s, m = tables()
    rows = [pd.DataFrame({"year": y, "sales": s[y], "next1": s[y + 1] / s[y] - 1, "next5": (s[y + 5] / s[y]) ** .2 - 1,
                          "past3": (s[y] / s[y - 3]) ** (1 / 3) - 1, "margin": m[y], "margin3": m[[y - 2, y - 1, y]].mean(axis=1),
                          "margin_later": m[y + 5]}) for y in range(2011, 2021)]
    d = pd.concat(rows)
    return d[d.sales > BIG]


def main() -> None:
    d = company_years()
    g = d.dropna(subset=["next1", "next5", "past3"])
    g = g[(g[["next5", "past3"]].abs() < .6).all(axis=1) & (g.next1.abs() < .8)]    # drops mergers and split-ups
    old, new = g[g.year <= 2015], g[g.year >= 2016]
    miss = lambda x, guess: float((x.next5 - guess).abs().mean()) * 100  # noqa: E731
    print(f"{len(g):,} company-years. The middle one grew {g.next5.median():.1%} a year over the next five years.\n")
    print("Average miss in five-year sales growth, in points a year (2011-2015 / 2016-2020 starts)")
    print("Next year's growth stands in for the analysts' forecast, so real forecasts would miss by more.")
    for w in (1, 3 / 4, 1 / 2, 1 / 3, 1 / 4, 0):
        guess = lambda x: w * x.next1 + (1 - w) * .04  # noqa: B023,E731
        print(f"  {w:4.0%} next year's growth + {1 - w:4.0%} of 4%: {miss(old, guess(old)):5.1f} / {miss(new, guess(new)):5.1f}")
    q = d.dropna(subset=["margin", "margin3", "margin_later"])
    print(f"\nAverage miss in profit margin five years later, in points ({len(q):,} company-years)")
    for name, c in (("latest year", "margin"), ("3-year average", "margin3")):
        print(f"  {name}: {float((q.margin_later - q[c]).abs().mean()) * 100:.1f}")


if __name__ == "__main__":
    main()
