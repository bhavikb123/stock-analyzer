"""How much should a DCF count next to a peer comparison, and what do companies earn on new money?

    python research/weights_study.py            values past companies both ways and compares with the share price
    python research/weights_study.py --today    the app's own DCF against today's price, for the 50 big companies
    python research/weights_study.py --peers    ranks every company's rivals by the app's four checks, from live data

Needs research/data/premiums.json, which forecast_study.py saves. Company figures come from the SEC, prices from Yahoo.
The first run downloads about 400 small files. Everything is kept in research/data, which stays off GitHub.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import valuation_study as vs                                        # noqa: E402
from stockapp import dcf, peers as comps                            # noqa: E402

DATA, YEARS, START = vs.DATA.parent, vs.YEARS, range(2010, 2025)
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
FLOWS = {"ni": ["NetIncomeLoss"], "ocf": ["NetCashProvidedByUsedInOperatingActivities"], "sbc": ["ShareBasedCompensation"],
         "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
         "bought": ["PaymentsToAcquireBusinessesNetOfCashAcquired"], "tax": ["IncomeTaxExpenseBenefit"]}
STOCKS = {"equity": ["StockholdersEquity"], "debt": ["LongTermDebtNoncurrent", "LongTermDebt"], "goodwill": ["Goodwill"],
          "cash": ["CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalentsAtCarryingValue"]}


# ------------------------------------------------------------------ data

def get(url: str) -> dict | None:
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research script"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:                       # nobody used that label that year
                return None
        except OSError:
            pass
        time.sleep(1 + 2 * k)
    raise RuntimeError(url)


def frame(tag: str, period: str, unit: str = "USD") -> dict:
    """One line of every company's filings for one period: {company: [name, value, period end, year it was filed]}."""
    f = vs.DATA / f"{tag}_{period}{'_filed' if unit == 'shares' else ''}.json"
    if not f.exists():
        rows = (get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{period}.json") or {"data": []})["data"]
        f.write_text(json.dumps({x["cik"]: [x["entityName"], x["val"], x.get("end"), 2000 + int(x["accn"].split("-")[1])] for x in rows}))
        time.sleep(.3)
    return {int(k): v for k, v in json.loads(f.read_text()).items()}


def table(tags: list[str], quarters: tuple = ("",)) -> pd.DataFrame:
    """Companies down, years across. Later tags and earlier quarters only fill gaps."""
    out = None
    for tag in tags:
        for q in quarters:
            t = pd.DataFrame({y: pd.Series({k: float(v[1]) for k, v in frame(tag, f"CY{y}{q}").items()}, dtype=float) for y in YEARS})
            out = t if out is None else out.combine_first(t)
    return out


def companies(big: list[int]) -> dict:
    """{company: its tickers and industry code}."""
    f = DATA / "tickers.json"
    if not f.exists():
        def one(c):
            d = get(f"https://data.sec.gov/submissions/CIK{c:010d}.json") or {}
            time.sleep(.35)
            return c, {"tickers": d.get("tickers"), "sic": d.get("sic")}
        with ThreadPoolExecutor(5) as pool:
            f.write_text(json.dumps(dict(pool.map(one, big))))
    return {int(k): v for k, v in json.loads(f.read_text()).items() if v and v["tickers"]}


def monthly(tickers: list[str]) -> tuple[pd.DataFrame, ...]:
    """Month-start closes, closes with dividends, and splits."""
    f = DATA / "monthly.pkl"
    if not f.exists():
        import yfinance as yf
        got = [yf.download(tickers[i:i + 150], start="2009-01-01", interval="1mo", auto_adjust=False, actions=True, progress=False)
               for i in range(0, len(tickers), 150)]
        pd.concat(got, axis=1)[["Close", "Adj Close", "Stock Splits"]].to_pickle(f)
    d = pd.read_pickle(f)
    close, adj, split = (d[k].loc[:, ~d[k].columns.duplicated()] for k in ("Close", "Adj Close", "Stock Splits"))
    return close, adj, split.fillna(0).replace(0, 1.0)


def panel() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """One row per company and fiscal year, priced on March 1 of the next year, when annual reports are out."""
    import yfinance as yf
    sales, margins = vs.tables()
    big = sales.index[(sales[list(range(2011, 2026))] > 3e9).any(axis=1)]
    info = companies(list(big))
    F = {k: table(v) for k, v in FLOWS.items()} | {k: table(v, ("Q4I", "Q3I", "Q2I")) for k, v in STOCKS.items()}
    shares = {(c, y): (float(v[1]), v[3]) for y in START for c, v in frame(SHARES, f"CY{y}", "shares").items()}
    close, adj, split = monthly(sorted({v["tickers"][0] for v in info.values()}))
    by_year = split.groupby(split.index.year).prod()
    ix = {k: yf.Ticker(k).history(start="2009-01-01", interval="1mo")["Close"].tz_localize(None) for k in ("^SP500TR", "^TNX")}
    premium = {int(k): v for k, v in json.loads((DATA / "premiums.json").read_text()).items()}
    moves, market = np.log(adj).diff(), np.log(ix["^SP500TR"]).diff()
    rows = []
    for c, v in info.items():
        t = v["tickers"][0]
        if t not in close or c not in sales.index:
            continue
        for y in START:
            day, s = pd.Timestamp(y + 1, 3, 1), sales.at[c, y]
            n, filed = shares.get((c, y), (0, 0))
            if not s > 3e9 or not n > 1e6 or not close.at[day, t] > 0 or by_year[t].get(filed, 1) != 1:
                continue                                                # in a split year the share count could be either kind
            # Yahoo's prices are in today's shares. The filing's count is in the shares of the year it was filed.
            later = by_year[t][by_year.index > filed].prod()
            before = sales.at[c, y - 3] if y - 3 in sales else np.nan
            r = pd.concat([moves[t], market], axis=1).loc[:day].iloc[-60:].dropna()
            beta = np.cov(r.values.T)[0, 1] / r.iloc[:, 1].var() if len(r) > 24 else 1.0
            at = lambda k: day + pd.DateOffset(years=k)  # noqa: E731,B023
            beat = {f"beat{k}": (adj.at[at(k), t] / adj.at[day, t]) / (ix["^SP500TR"].asof(at(k)) / ix["^SP500TR"].asof(day)) - 1
                    if at(k) in adj.index else np.nan for k in (1, 3, 5)}
            rows.append({"cik": c, "year": y, "sic": int(v["sic"] or 0), "sales": s, "shares": n, "mcap": close.at[day, t] * n * later,
                         "margin": margins.at[c, y], "margin3": dcf.usual_margin(margins.loc[c, [y - 2, y - 1, y]])[0] if np.isfinite(margins.at[c, y]) else np.nan,
                         "loss": margins.loc[c].reindex([y - 3, y - 2, y - 1, y]).min() < 0,
                         "growth": (s / before) ** (1 / 3) - 1 if before > 0 else np.nan,
                         "beta": .67 * beta + .33, "rate": ix["^TNX"].asof(day) / 100, "premium": premium.get(y + 1, .0423), **beat,
                         **{k: d.at[c, y] if c in d.index else np.nan for k, d in F.items()}})
    return pd.DataFrame(rows), sales, F


# ------------------------------------------------------------------ tests

def lasting_return(p: pd.DataFrame, sales: pd.DataFrame, F: dict) -> None:
    """Growth in years 6 to 10, divided by the share of profit reinvested to get it (takeovers included).

    Many companies leave the takeover line out. Counting that as zero flatters the return, and skipping them leaves
    mostly companies that buy a lot of others, which lowers it. The truth is somewhere between the two.
    """
    f = lambda k, c, y: F[k].loc[c, list(range(y + 6, y + 11))].sum(min_count=5) if c in F[k].index else np.nan  # noqa: E731
    rows = []
    for r in p[(p.year <= 2014) & p.margin3.notna()].itertuples():
        ni, ocf, capex, stock_pay, bought = (f(k, r.cik, r.year) for k in ("ni", "ocf", "capex", "sbc", "bought"))
        a, b = sales.at[r.cik, r.year + 5], sales.at[r.cik, r.year + 10]
        if ni > 0 and np.isfinite(ocf + capex) and a > 0 and b > 0:
            rows.append((r.cik, r.margin3, 1 - (ocf - capex - np.nan_to_num(stock_pay) - np.nan_to_num(bought)) / ni, (b / a) ** .2 - 1, np.isfinite(stock_pay + bought)))
    z = pd.DataFrame(rows, columns=["cik", "margin", "reinvested", "growth", "complete"])
    z["group"] = pd.cut(z.margin, [-1, .1, .2, .9], labels=["under 10%", "10% to 20%", "over 20%"])
    for name, x in (("Missing takeovers count as zero", z), ("Only companies that reported every line", z[z.complete])):
        g = x.groupby("group", observed=True).agg(company_years=("cik", "size"), firms=("cik", "nunique"), reinvested=("reinvested", "median"), growth=("growth", "median"))
        g["return"] = g.growth / g.reinvested
        print(f"\nReturn on new money in years 6 to 10, by profit margin. {name}\n", g.round(3).to_string())


def dcf_value(r, new: bool) -> float:
    """The app's own DCF, with past sales growth standing in for the analysts' forecast."""
    invested = r.equity + r.debt - r.cash - r.goodwill
    s2c = float(np.clip(r.sales / invested, 1, 4)) if invested > 0 else 4.0
    w = dcf.wacc(r.rate + r.beta * r.premium, r.rate, r.mcap, r.debt, float("nan"), r.taxrate)["wacc"]
    tg = float(np.clip(min(dcf.ECONOMY_GROWTH, r.rate, w - dcf.MIN_GAP), 0, dcf.ECONOMY_GROWTH))
    roic = max(w + .03, dcf.LASTING_RETURN["high" if r.margin3 >= dcf.HIGH_MARGIN else "other"] if new else .10)
    g = dcf.NEAR_WEIGHT * min(r.near, dcf.NEAR_CAP) + (1 - dcf.NEAR_WEIGHT) * dcf.TYPICAL_GROWTH
    try:
        return dcf.value(dcf.DCFInputs(r.sales, g, r.margin, r.margin3, w, tg, r.taxrate, s2c, roic, r.debt, r.cash, 0, r.shares))["equity"]
    except ValueError:
        return np.nan


def closest(x: pd.DataFrame, r, distance) -> pd.DataFrame | None:
    """The three most alike companies in the group."""
    o = x[x.cik != r.cik]
    return o.loc[distance(o).nsmallest(3).index] if len(o) >= 3 else None


def checks(o: pd.DataFrame, r, margin: str) -> pd.Series:
    """How many of the app's 4 checks each one passes: business, size, growth and margin."""
    return (o.sic == r.sic).astype(int) + (np.log(o.mcap / r.mcap).abs() <= np.log(comps.SIZE_LIMIT)) + ((o.near - r.near).abs() <= comps.POINTS_LIMIT) \
        + ((o[margin] - getattr(r, margin)).abs() <= comps.POINTS_LIMIT)


def closest_pe(x: pd.DataFrame, r, distance, margin: str = "margin3") -> dict:
    """Their P/E averaged like the app does, each counting once per check it passes (see peers.votes), other ways to average, and how many are close matches."""
    o = closest(x, r, distance)
    if o is None:
        return dict.fromkeys(("peer", "median", "plain", "harmonic", "close"), np.nan)
    n = checks(o, r, margin)
    near = (np.log(o.mcap / r.mcap).abs() <= np.log(comps.TOO_FAR)) & ((o[margin] - getattr(r, margin)).abs() <= comps.MARGIN_FAR)
    n_used = n.where(near, n.clip(upper=1))      # a very different size or margin counts once at most
    w = n_used if n_used.sum() else n_used + 1
    return {"peer": np.average(o.pe, weights=w), "median": o.pe.median(), "plain": o.pe.mean(), "harmonic": 1 / np.average(1 / o.pe, weights=w),
            "close": float(((n >= comps.CLOSE) & near).sum())}


def add_peers(d: pd.DataFrame, groups: list, distance, margin: str = "margin3") -> pd.DataFrame:
    """The peer value of every company, as profit times the peers' P/E."""
    got = pd.DataFrame({r.Index: closest_pe(x, r, distance(r), margin) for x in groups for r in x.itertuples()}).T
    d = d.join(got)
    ways = ["peer", "median", "plain", "harmonic"]
    d[ways] = d[ways].mul(d.ni, axis=0)
    return d[d.peer.notna() & (d.dcf > 0)]


def own_history(p: pd.DataFrame, d: pd.DataFrame) -> pd.Series:
    """Profit times the company's own usual P/E: the middle one of up to 5 earlier years, at least 3. Never the year being valued."""
    pe = p.assign(pe=p.mcap / p.ni).pivot_table(index="cik", columns="year", values="pe")
    pe = pe.where((pe >= comps.LEAST_MULTIPLE) & (pe <= comps.MAX_MULTIPLE))
    past = pd.concat([pe.shift(k, axis=1) for k in range(1, 6)], keys=range(5))
    usual, n = past.groupby(level=1).median(), past.notna().groupby(level=1).sum()
    return pd.Series([usual.at[c, y] if n.at[c, y] >= 3 else np.nan for c, y in zip(d.cik, d.year)], d.index) * d.ni


def blend(d: pd.DataFrame, weights: tuple) -> pd.Series:
    """(DCF, peers, own history). Like the app, a method without an answer drops out and the rest share its weight."""
    v = d[["dcf", "peer", "own"]]
    w = v.notna() * np.array(weights)
    return (v.fillna(0) * w).sum(axis=1) / w.sum(axis=1)


APP = tuple(comps.START[k] / 100 for k in ("Cash flow model", "Peer multiples", "Own history"))
MIXES = {"DCF alone": (1, 0, 0), "peers alone": (0, 1, 0), "40/60, no own P/E": (.4, .6, 0), "20/80, no own P/E": (.2, .8, 0), "20/45/35 (the app)": APP, "a third each": (1 / 3,) * 3,
         "40/30/30": (.4, .3, .3), "10/45/45": (.1, .45, .45), "own P/E alone": (0, 0, 1)}


def three_ways(d: pd.DataFrame, groups: dict) -> None:
    """Middle gap to the share price for mixes of DCF, peers and the company's own usual P/E, where all three have an answer."""
    x = d[d.own.notna()]
    print(f"\nWith the company's own usual P/E, {len(x):,} company-years, {x.cik.nunique()} companies. Middle gap to the share price, 2011-2018, 2019-2025 and all years")
    print(" " * 22 + "".join(f"{n:>26}" for n in groups))
    for name, w in MIXES.items():
        g = np.log(blend(x, w) / x.mcap).abs()
        print(f"  {name:20}" + "".join("   " + " ".join(f"{g[x.index.isin(d[m].index) & y].median():.3f}" for y in (x.year <= 2017, x.year >= 2018, x.year > 0)).rjust(23) for m in groups.values()))


def trust(d: pd.DataFrame, name: str) -> None:
    """How far off one value usually is: the limits in peers.FAR."""
    miss = np.exp(np.log(blend(d, APP) / d.mcap).abs())
    print(f"  {name}: with the app's weights, 3 in 4 values were less than {miss.quantile(.75):.2f} times away from the price and 92 in 100 less than {miss.quantile(.92):.2f} times ({len(d)}, {d.cik.nunique()} companies)")


WEIGHTS = np.arange(0, 1.01, .1)


def misses(x: pd.DataFrame) -> list[float]:
    """The middle gap between each mix and the share price (as a log ratio), for 0%, 10% ... 100% DCF."""
    return [float(np.log((w * x.dcf + (1 - w) * x.peer) / x.mcap).abs().median()) for w in WEIGHTS]


def mix_test(p: pd.DataFrame) -> None:
    d = p[~p.sic.between(6000, 6799) & (p.margin.abs() < .7) & (p.ni > 0) & (p.margin3 > .01) & (p.mcap > 1e9) & p.growth.notna()].copy()
    d["near"], d["pe"] = d.growth.clip(-.2, .6), d.mcap / d.ni
    d["taxrate"] = (d.tax / (d.ni + d.tax)).clip(.12, .30).fillna(.21)
    d[["debt", "cash", "goodwill"]] = d[["debt", "cash", "goodwill"]].fillna(0)
    d["dcf"], d["dcf_before"] = [dcf_value(r, True) for r in d.itertuples()], [dcf_value(r, False) for r in d.itertuples()]
    d = d[d.pe.between(4, 100)]
    def gap(r):
        return lambda o: ((o.margin3 - r.margin3) / .10).abs() + ((o.near - r.near) / .08).abs() + (np.log(o.mcap / r.mcap) / 2).abs()
    d = add_peers(d, [x for _, x in d.groupby(["year", d.sic // 100])], gap)
    d["own"] = own_history(p, d)
    fast = d.near > .10
    print(f"\n{len(d):,} company-years, {d.cik.nunique()} companies. Middle gap to the share price for 0%, 10% ... 100% DCF, the rest peers")
    match = {"no close peer": d.close == 0, "one or two": d.close.between(1, 2), "three": d.close == 3}
    for name, x in (("steady", d[~fast]), *((f"  {k}", d[~fast & m]) for k, m in match.items()), ("  margin over 20%", d[~fast & (d.margin3 > .20)]),
                    ("fast-growing", d[fast]), *((f"  {k}", d[fast & m]) for k, m in match.items()), ("a loss in the last 4 years", d[d.loss])):
        for when, y in (("2011-2018", x[x.year <= 2017]), ("2019-2025", x[x.year >= 2018]), ("all", x)):
            print(f"  {name:28}{when:10}", " ".join(f"{m:.3f}" for m in misses(y)), f" ({len(y)}, {y.cik.nunique()} companies)")
    three_ways(d, {"growing under 10%": ~fast, "over 10%": fast, "over $100B": d.mcap > 1e11, "margin over 20%": d.margin3 > .2})
    v = d[["dcf", "peer", "own"]]
    miss, apart = np.log(blend(d, APP) / d.mcap).abs(), np.log(v.max(axis=1) / v.min(axis=1)) > np.log(2)
    print("\nWays to average the peers. Middle gap with the app's weights, in 2011-2018, 2019-2025 and all years")
    for way, about in (("peer", "once per check passed (the app)"), ("median", "the middle one"), ("plain", "all the same"), ("harmonic", "once per check, harmonic")):
        g = np.log(blend(d.assign(peer=d[way]), APP) / d.mcap).abs()
        print(f"  {about:34}", " ".join(f"{g[m].median():.3f}" for m in (d.year <= 2017, d.year >= 2018, d.year > 0)))
    print()
    trust(d, "Companies")
    print(f"  Middle miss {miss[apart].median():.3f} when the methods were over 2 times apart ({apart.mean():.0%} of cases), {miss[~apart].median():.3f} otherwise")
    print("\nDoes a low price against the mix lead to better returns? Rank correlation with beating the index (0 = no)")
    d = d[d.own.notna()]
    for name, w in MIXES.items():
        gap = np.log(blend(d, w) / d.mcap)
        print(f"  {name:20}", {f"{k} years": round(float(np.nanmean([gap[i].corr(d.loc[i, f"beat{k}"], method="spearman") for i in d.groupby("year").groups.values()
                                                                             if d.loc[i, f"beat{k}"].notna().sum() > 30])), 3) for k in (1, 3, 5)})
    giant = d[d.mcap > 1e11]
    print(f"\nDCF as a share of the price: {(d.dcf_before / d.mcap).median():.2f} with the old return on new money, {(d.dcf / d.mcap).median():.2f} with the new one."
          f" Over $100B: {(giant.dcf_before / giant.mcap).median():.2f} and {(giant.dcf / giant.mcap).median():.2f}")
    t = pd.DataFrame({"DCF / price": (giant.dcf / giant.mcap).groupby(giant.year + 1).median(), "P/E": giant.pe.groupby(giant.year + 1).median(), "companies": giant.groupby(giant.year + 1).size(),
                      "10-year rate": giant.rate.groupby(giant.year + 1).median()})
    print("Over $100B, by the year of the price\n", t.round(3).T.to_string())


def bank_test(p: pd.DataFrame, name: str, codes: tuple[int, int]) -> None:
    """Banks, or insurers without the health plans, which the app values with a DCF."""
    b = p[p.sic.between(*codes) & (p.sic != 6324) & (p.ni > 0) & (p.equity > 0)].copy()
    b["pe"], b["roe"] = b.mcap / b.ni, (b.ni / b.equity).clip(upper=.35)
    b = b[b.pe.between(4, 60)]
    b["dcf"] = [dcf.excess_return_value(r.equity, r.roe, .35, r.rate + r.beta * r.premium)["per_share"] for r in b.itertuples()]
    b["near"] = b.growth
    b = add_peers(b, [x for _, x in b.groupby("year")], lambda r: lambda o: np.log(o.mcap / r.mcap).abs() + ((o.roe - r.roe) / .03).abs(), "roe")
    print(f"\n{name}: {len(b)} company-years, {b.cik.nunique()} companies. 0% to 100% excess return model:\n ", " ".join(f"{m:.3f}" for m in misses(b)))
    b["own"] = own_history(p, b)
    three_ways(b, {name: b.mcap > 0})
    trust(b, name)


# ------------------------------------------------------------------ today's peers

RIVALS = """AAPL:MSFT GOOGL AMZN META DELL HPQ|MSFT:GOOGL AMZN ORCL AAPL META CRM|NVDA:AMD AVGO TSM QCOM INTC MRVL|GOOGL:META MSFT AMZN AAPL
AMZN:WMT COST MSFT GOOGL MELI|META:GOOGL MSFT AMZN NFLX SPOT AAPL|BRK-B:PGR CB TRV ALL AIG|AVGO:NVDA AMD QCOM TXN MRVL TSM|TSLA:GM F TM RACE BYDDY
LLY:NVO ABBV MRK JNJ AZN AMGN|JPM:BAC WFC C GS MS|V:MA AXP PYPL|MA:V AXP PYPL|WMT:COST TGT KR BJ AMZN|COST:WMT TGT BJ KR
XOM:CVX SHEL TTE BP COP|CVX:XOM SHEL TTE BP COP|UNH:ELV CI CVS HUM|ORCL:MSFT SAP CRM NOW IBM|HD:LOW FND TJX COST|PG:CL KMB UL CHD EL
JNJ:ABBV MRK ABT PFE AMGN NVO AZN MDT|NFLX:DIS SPOT WBD CMCSA|ABBV:AMGN MRK BMY JNJ GILD PFE|BAC:JPM WFC C USB PNC|KO:PEP KDP MNST
CRM:ADBE NOW ORCL SAP WDAY INTU|MRK:PFE BMY ABBV AMGN GILD JNJ AZN|AMD:NVDA INTC QCOM AVGO MRVL|PEP:KO KDP MDLZ KHC GIS|TMO:DHR A IQV WAT
ADBE:CRM INTU NOW ADSK WDAY|CSCO:ANET HPE MSI|LIN:APD ECL SHW DD|ACN:IBM CTSH INFY|MCD:YUM SBUX CMG|WFC:JPM BAC C USB PNC|ABT:MDT SYK BSX JNJ DHR
IBM:ACN ORCL HPE CTSH CSCO|PM:MO BTI|GE:RTX HWM|QCOM:AVGO TXN AMD NXPI ADI|TXN:ADI NXPI MCHP ON QCOM|INTU:ADBE ADP PAYX CRM NOW|CAT:DE CMI PCAR
DIS:NFLX WBD CMCSA SPOT|VZ:T TMUS CMCSA CHTR|AMGN:GILD REGN BMY ABBV VRTX MRK|NOW:CRM ADBE WDAY ORCL SAP INTU|GS:MS JPM C
RY.TO:TD.TO BMO.TO BNS.TO CM.TO|TD.TO:RY.TO BMO.TO BNS.TO CM.TO|SHOP.TO:MELI AMZN EBAY XYZ WIX GDDY|CNR.TO:CP.TO UNP CSX NSC|ENB.TO:TRP.TO KMI WMB OKE PPL.TO"""


def todays_ratio() -> None:
    """The DCF exactly as the app starts it, divided by today's price. The middle one is dcf.TYPICAL_RATIO."""
    from stockapp import data
    from stockapp.market import erp_asof, rate_asof
    from stockapp.model import adjusted_beta, capm, raw_beta
    from stockapp.tickers import TOP_50
    prices, rates, out = data.get_many_prices([*TOP_50, "SPY"]), data.get_rates(False), {}
    todo = list(TOP_50)

    def one(t):
        try:
            latest = data.get_balance(t)
        except Exception:  # noqa: BLE001
            latest = None
        return t, data.get_company(t), data.get_statements(t), data.get_analyst(t), latest
    for k in range(6):                                                  # Yahoo turns some requests away, so ask again
        with ThreadPoolExecutor(4) as ex:
            for t, c, s, a, latest in ex.map(one, todo):
                if c is None or s is None or latest is None or not a["estimates"].get("revenue") or t not in prices:
                    continue
                if dcf.is_financial(c):
                    out[t] = np.nan
                    continue
                px, day = prices[t], prices[t].index[-1]
                rate = rate_asof(rates, day)
                ke = capm(rate, adjusted_beta(raw_beta(px, prices["SPY"])), erp_asof(day))
                i = dcf.default_inputs(s, c, ke, rate, a["growth"], 1.0, day, a["estimates"]["revenue"].get("0y"), latest)[0]
                out[t] = dcf.value(i)["per_share"] / px.iloc[-1]
        todo = [t for t in TOP_50 if t not in out]
        if not todo:
            break
        time.sleep(5 + 10 * k)
    r = pd.Series(out).dropna().sort_values()
    print(r.round(2).to_string(), f"\nNo data: {todo}. Middle of {len(r)} non-banks: {r.median():.3f}. Above the price: {(r > 1).sum()}")


def pick_peers() -> None:
    """Rank each company's direct rivals by how many of the four checks they pass. Prices play no part."""
    from stockapp import data
    from stockapp.tickers import PEERS
    pool = {a: b.split() for a, b in (x.split(":") for x in RIVALS.replace("\n", "|").split("|"))}
    todo, co = sorted({*pool, *(q for v in pool.values() for q in v)}), {}
    for k in range(6):                                                  # Yahoo turns some requests away, so ask again
        with ThreadPoolExecutor(4) as ex:
            co |= {a: b for a, b in zip(todo, ex.map(data.get_company, todo)) if b and np.isfinite(b["market_cap"])}
        todo = [t for t in todo if t not in co]
        if not todo:
            break
        time.sleep(5 + 10 * k)
    print("No data for", todo)
    usd = {c: data.get_fx(c, "USD") for c in {v["currency"] for v in co.values()}}
    for v in co.values():
        v["cap_common"] = v["market_cap"] * usd[v["currency"]]
    score = lambda t, q: (comps.ticks(co[t], co[q]), "".join(k[0] for k, v in comps.alike(co[t], co[q]).items() if v), "close" if comps.is_close(co[t], co[q]) else "")  # noqa: E731
    all_, two, none = [], [], []
    for t, rivals in pool.items():
        if t not in co:
            continue
        ranked = sorted(((*score(t, q), q) for q in rivals if q in co and co[q]["pe_fwd"] > 0), reverse=True)      # no profit expected, no P/E to compare
        used = [score(t, q) for q in PEERS[t] if q in co]
        all_ += [n for n, _, _ in used]
        two += [t] * (sum(n >= 2 for n, _, _ in used) < 2)
        none += [t] * (not any(c for _, _, c in used))
        print(f"{t:8} app uses {' '.join(PEERS[t]):16} checks passed: " + ", ".join(f"{q} {n} {b} {c}".strip() for n, b, c, q in ranked))
    print(f"{sum(n >= 2 for n in all_)} of {len(all_)} peers pass two checks or more. Fewer than two such peers: {two}. No close match ({len(none)}): {none}")


def main() -> None:
    if "--today" in sys.argv:
        return todays_ratio()
    if "--peers" in sys.argv:
        return pick_peers()
    p, sales, F = panel()
    lasting_return(p, sales, F)
    mix_test(p)
    bank_test(p, "Banks", (6020, 6099))
    bank_test(p, "Insurers", (6311, 6399))


if __name__ == "__main__":
    main()
