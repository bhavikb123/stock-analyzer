"""Which profit margin predicts a big company's margin five years later best? Uses SEC filings. growth_study.py does the same for growth.

    python research/valuation_study.py

Sales and operating profit come from the SEC's free "frames" data, one file per year, saved in research/data/sec.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stockapp import dcf                                            # noqa: E402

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


def usual_margins(m: pd.DataFrame, y: int) -> pd.Series:
    """The app's rule: the last 3 years, without any that had less than half the latest margin."""
    x = m.loc[m[y].notna(), [y - 2, y - 1, y]]
    return x.apply(lambda r: dcf.usual_margin(r)[0], axis=1).reindex(m.index)


def company_years() -> pd.DataFrame:
    s, m = tables()
    rows = [pd.DataFrame({"year": y, "sales": s[y], "margin": m[y], "margin3": m[[y - 2, y - 1, y]].mean(axis=1), "usual": usual_margins(m, y),
                          "margin_later": m[y + 5]}) for y in range(2011, 2021)]
    d = pd.concat(rows)
    return d[d.sales > BIG]


def main() -> None:
    d = company_years()
    q = d.dropna(subset=["margin", "margin3", "margin_later"])
    jumped = (q.margin > 0) & (q.usual > q.margin3 + 1e-9)
    print("\nAverage miss in profit margin five years later, in points")
    for who, x in (("everyone", q), ("a year was under half the latest", q[jumped])):
        print(f"  {who} ({len(x):,} company-years, {x.index.nunique()} companies): " + ", ".join(
            f"{name} {float((x.margin_later - x[c]).abs().mean()) * 100:.1f}" for name, c in (("latest year", "margin"), ("3-year average", "margin3"), ("the app's rule", "usual"))))


if __name__ == "__main__":
    main()
