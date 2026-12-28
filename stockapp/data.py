"""Free data: Yahoo Finance (via yfinance) and the Bank of Canada. No API keys.

yfinance is unofficial, so fields go missing. Everything here returns None (or NaN) for a
missing field instead of crashing, and the app shows "n/a".
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd
import yfinance as yf

from stockapp import analysts, backup

HISTORY = "10y"


def _naive(idx) -> pd.DatetimeIndex:
    idx = pd.DatetimeIndex(idx)
    return idx.tz_localize(None) if idx.tz is not None else idx


def _clean(close: pd.Series, name: str) -> pd.Series:
    s = close.dropna().astype(float)
    s.index = _naive(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.name = name
    return s


# ------------------------------------------------------------------ prices and rates

def get_prices(ticker: str) -> pd.Series:
    """Daily closes adjusted for splits AND dividends, so changes are total returns."""
    df = yf.Ticker(ticker).history(period=HISTORY, auto_adjust=True)
    if df is None or df.empty:
        raise ValueError(f"no price data for {ticker}")
    return _clean(df["Close"], ticker)


def get_prices_between(ticker: str, start: str, end: str) -> pd.Series:
    """The same, for a few old months. Empty if the stock wasn't trading yet."""
    df = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
    return pd.Series(dtype=float) if df is None or df.empty else _clean(df["Close"], ticker)


def get_many_prices(tickers: list[str]) -> dict[str, pd.Series]:
    """All tickers in one bulk request, which is much kinder to Yahoo's rate limit."""
    out: dict[str, pd.Series] = {}
    try:
        df = yf.download(list(tickers), period=HISTORY, auto_adjust=True, group_by="ticker",
                         progress=False, threads=True)
        for tk in tickers:
            if tk in df.columns.get_level_values(0):
                s = _clean(df[tk]["Close"], tk)
                if len(s):
                    out[tk] = s
    except Exception:  # noqa: BLE001
        pass
    for tk in tickers:
        if tk not in out:
            try:
                out[tk] = get_prices(tk)
            except Exception:  # noqa: BLE001
                pass
    return out


def get_rates(canadian: bool) -> pd.Series | None:
    """History of the 10-year government bond yield, as fractions (0.04 = 4%)."""
    try:
        if canadian:
            url = ("https://www.bankofcanada.ca/valet/observations/BD.CDN.10YR.DQ.YLD/json"
                   "?start_date=2015-01-01")
            with urllib.request.urlopen(url, timeout=15) as r:
                return parse_boc(json.load(r))
        df = yf.Ticker("^TNX").history(period=HISTORY)
        return _clean(df["Close"], "US 10-year") / 100
    except Exception:  # noqa: BLE001
        return None


def parse_boc(js: dict) -> pd.Series:
    key = "BD.CDN.10YR.DQ.YLD"
    d = {o["d"]: float(o[key]["v"]) / 100 for o in js["observations"] if o.get(key, {}).get("v")}
    s = pd.Series(d, name="Canada 10-year")
    s.index = pd.DatetimeIndex(s.index)
    return s.sort_index()


def get_fx(src: str | None, dst: str | None) -> float:
    """How many `dst` one `src` buys. NaN if unknown, so a wrong currency never slips through."""
    if not src or not dst or src == dst:
        return 1.0
    try:
        return float(yf.Ticker(f"{src}{dst}=X").history(period="5d")["Close"].dropna().iloc[-1])
    except Exception:  # noqa: BLE001
        return float("nan")


# ------------------------------------------------------------------ company facts

def _num(info: dict, *keys) -> float:
    for k in keys:
        v = info.get(k)
        if isinstance(v, (int, float)) and math.isfinite(v):
            return float(v)
    return float("nan")


def next_12_months(info: dict) -> float:
    """Expected profit per share over the next 12 months: what's left of this financial year, then the start of the next.

    Yahoo's own forward EPS is for the whole next financial year. Apple's ends in September and Microsoft's in June,
    so comparing those would compare different periods.
    """
    this, following = _num(info, "epsCurrentYear"), _num(info, "forwardEps")
    end, now = _num(info, "nextFiscalYearEnd"), _num(info, "regularMarketTime")
    # For companies that report in another currency, Yahoo mixes the two. Then only its own forward EPS is safe.
    if not all(map(math.isfinite, (this, following, end, now))) or info.get("currency") != info.get("financialCurrency"):
        return following
    left = min(max((end - now) / (365.25 * 86400), 0), 1)
    return left * this + (1 - left) * following


def parse_info(ticker: str, info: dict) -> dict:
    price = _num(info, "currentPrice", "regularMarketPrice", "previousClose")
    cap = _num(info, "marketCap")
    # sharesOutstanding can cover only one share class (GOOGL, BRK-B), so avoid it.
    shares = _num(info, "impliedSharesOutstanding")
    if not math.isfinite(shares):
        shares = cap / price if price else float("nan")
    eps_fwd = next_12_months(info)
    return {
        "ticker": ticker, "name": info.get("longName") or info.get("shortName") or ticker,
        "sector": info.get("sector") or "", "industry": info.get("industry") or "",
        "exchange": info.get("fullExchangeName") or info.get("exchange") or "",
        "currency": info.get("currency"), "report_currency": info.get("financialCurrency") or info.get("currency"),
        "summary": info.get("longBusinessSummary") or "",
        "price": price, "market_cap": cap, "shares": shares,
        "eps": _num(info, "trailingEps"), "eps_fwd": eps_fwd,
        "pe": _num(info, "trailingPE"), "pe_fwd": price / eps_fwd if eps_fwd > 0 else float("nan"),
        "ps": _num(info, "priceToSalesTrailing12Months"), "pb": _num(info, "priceToBook"),
        "ev_ebitda": _num(info, "enterpriseToEbitda"), "ev": _num(info, "enterpriseValue"),
        "ebitda": _num(info, "ebitda"), "total_debt": _num(info, "totalDebt"), "total_cash": _num(info, "totalCash"),
        "gross_margin": _num(info, "grossMargins"), "op_margin": _num(info, "operatingMargins"),
        "net_margin": _num(info, "profitMargins"), "rev_growth": _num(info, "revenueGrowth"),
        "roe": _num(info, "returnOnEquity"),
        # Computed here because Yahoo has switched dividendYield between 0.02 and 2.0 for "2%".
        "div_yield": _num(info, "dividendRate") / price if price else float("nan"),
        "payout": _num(info, "payoutRatio"),
        "ex_dividend": pd.to_datetime(_num(info, "exDividendDate"), unit="s", errors="coerce"),
        "last_year_end": pd.to_datetime(_num(info, "lastFiscalYearEnd"), unit="s", errors="coerce"),
        "targets": {k: v for k in ("low", "mean", "median", "high") if math.isfinite(v := _num(info, f"target{k.title()}Price"))},
        "n_targets": _num(info, "numberOfAnalystOpinions"),
        "high52": _num(info, "fiftyTwoWeekHigh"), "low52": _num(info, "fiftyTwoWeekLow"),
    }


def one_currency(company: dict, fx: float) -> dict:
    """Yahoo divides a price in one currency by accounts in another: ASML's EV/EBITDA comes out at 1,768x.
    So rebuild it with the exchange rate (accounts -> trading). P/E is fine, because Yahoo converts EPS first."""
    ebitda = company["ebitda"] * fx
    ev = company["market_cap"] + (company["total_debt"] - company["total_cash"]) * fx
    return {**company, "ev": ev, "ev_ebitda": ev / ebitda if ebitda else float("nan"), "ps": float("nan"), "pb": float("nan")}


RATIO_LIMIT = 3.0           # accounts are a few months older than Yahoo's figures, so only a gap this many times over means an error


def sound_ratios(company: dict, s: pd.DataFrame | None, fx: float = 1.0) -> dict:
    """Check two of Yahoo's ratios against the accounts and replace the ones that can't be right. Yahoo divides Berkshire's
    B share by the book value of an A share, which gives a price to book of 0.001. `fx`: accounts -> trading currency."""
    if s is None or not s.shape[1]:
        return company
    y = s.iloc[:, -1].fillna({"preferred": 0, "minority": 0, "cash_inv": 0, "debt": 0})
    cap, book = company["market_cap"], float(y["equity"] - y["preferred"]) * fx
    ev, ebitda = cap + float(y["debt"] + y["minority"] - y["cash_inv"]) * fx, float(y["ebitda"]) * fx
    out, fixed = dict(company), []
    for key, name, top, bottom in (("pb", "price to book", cap, book), ("ev_ebitda", "EV/EBITDA", ev, ebitda)):
        ours, theirs = top / bottom if top > 0 and bottom > 0 else float("nan"), company[key]
        if math.isfinite(ours) and (math.isnan(theirs) or theirs > 0 and abs(math.log(theirs / ours)) > math.log(RATIO_LIMIT)):
            out[key] = ours
            if key == "ev_ebitda":
                out["ev"] = ev
            if math.isfinite(theirs):
                fixed.append(f"{name} was {theirs:.2g}x at Yahoo, but its accounts give {ours:.1f}x")
    return {**out, "fixed": fixed}


def get_company(ticker: str) -> dict | None:
    """Yahoo's company summary, or the same facts from its accounts if it refuses. The second kind has "backup" set."""
    c = _summary(ticker)
    if c is None:
        try:
            c = backup.get_company(ticker, get_fx)
        except Exception:  # noqa: BLE001
            pass
    elif not c.get("industry") and ticker in backup.PROFILES:           # Yahoo sometimes leaves these out, and a bank needs its own model
        c |= {k: backup.PROFILES[ticker][k] for k in ("sector", "industry")}
    return c


def _summary(ticker: str) -> dict | None:
    try:
        info = yf.Ticker(ticker).info
        if not info or len(info) <= 5:
            return None
        ahead = _table(lambda: yf.Ticker(ticker).revenue_estimate)
        try:
            ahead = float(ahead.loc["+1y", "growth"])           # what analysts expect sales to grow next financial year
        except Exception:  # noqa: BLE001
            ahead = float("nan")
        return {**parse_info(ticker, info), "growth_next": ahead}
    except Exception:  # noqa: BLE001
        return None


# Our short name -> the row names Yahoo has used for it, best first.
ROWS = {
    "revenue": ["Total Revenue", "Operating Revenue"], "gross_profit": ["Gross Profit"],
    "op_income": ["Operating Income", "EBIT"], "ebit": ["EBIT", "Operating Income"],
    "ebitda": ["EBITDA", "Normalized EBITDA"], "interest": ["Interest Expense"],
    "pretax": ["Pretax Income"], "tax": ["Tax Provision"],
    "net_income": ["Net Income", "Net Income Common Stockholders"], "ni_common": ["Net Income Common Stockholders", "Net Income"],
    "diluted_shares": ["Diluted Average Shares"],
    "assets": ["Total Assets"], "liabilities": ["Total Liabilities Net Minority Interest"],
    "total_equity": ["Total Equity Gross Minority Interest", "Stockholders Equity"],
    "equity": ["Stockholders Equity", "Common Stock Equity"], "minority": ["Minority Interest"],
    "preferred": ["Preferred Stock"],
    "current_assets": ["Current Assets"], "current_liabilities": ["Current Liabilities"],      # due within a year. Banks don't report them
    "debt": ["Total Debt"], "leases": ["Capital Lease Obligations"], "cash_bs": ["Cash And Cash Equivalents"],
    "cash_inv": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "cf_net_income": ["Net Income From Continuing Operations", "Net Income"],
    "cfo": ["Operating Cash Flow"], "capex": ["Capital Expenditure"],
    "goodwill": ["Goodwill And Other Intangible Assets", "Goodwill"],
    "investments": ["Investments And Advances"],                    # held for longer than a year, so not part of cash
    "sbc": ["Stock Based Compensation"], "buybacks": ["Repurchase Of Capital Stock"],
    "div_paid": ["Common Stock Dividend Paid"], "div_all": ["Cash Dividends Paid"], "cash_change": ["Changes In Cash"],
    "fx_effect": ["Effect Of Exchange Rate Changes"],
    "cash_begin": ["Beginning Cash Position"], "cash_end": ["End Cash Position"],
}
_IS = ("revenue", "gross_profit", "op_income", "ebit", "ebitda", "interest", "pretax", "tax",
       "net_income", "ni_common", "diluted_shares")
_BS = ("assets", "liabilities", "total_equity", "equity", "minority", "preferred", "current_assets", "current_liabilities", "debt", "leases",
       "cash_bs", "cash_inv", "goodwill", "investments")


def _norm(s) -> str:
    return str(s).replace(" ", "").lower()


def _row(src: pd.DataFrame, key: str) -> pd.Series:
    """One row by our short name. Missing numbers if Yahoo doesn't have it."""
    lookup = {_norm(i): i for i in src.index}
    hit = next((lookup[_norm(n)] for n in ROWS[key] if _norm(n) in lookup), None)
    return src.loc[hit] if hit is not None else pd.Series(np.nan, index=src.columns)


def _without_leases(df: pd.DataFrame) -> pd.DataFrame:
    """Debt without leases. Yahoo counts them in, but the rent is already taken off operating profit and EBITDA,
    so leaving them in would count it twice. This takes out finance leases too, which Yahoo doesn't always show apart."""
    df.loc["debt"] = (df.loc["debt"] - df.loc["leases"].fillna(0)).clip(lower=0)
    return df.drop("leases")


def tidy_statements(inc, bal, cfs) -> pd.DataFrame | None:
    """Merge the three annual statements: rows = short names, columns = fiscal years, old to new."""
    if any(x is None or x.empty for x in (inc, bal, cfs)):
        return None
    out = {key: _row(inc if key in _IS else bal if key in _BS else cfs, key) for key in ROWS}
    df = _without_leases(pd.DataFrame(out).T.astype(float))
    df.columns = pd.DatetimeIndex(df.columns)
    df = df.sort_index(axis=1)
    df = df.loc[:, df.loc["revenue"].notna() & df.loc["assets"].notna()]
    return df if df.shape[1] else None


def get_statements(ticker: str) -> pd.DataFrame | None:
    try:
        t = yf.Ticker(ticker)
        return tidy_statements(t.income_stmt, t.balance_sheet, t.cashflow)
    except Exception:  # noqa: BLE001
        return None


def tidy_balance(quarters: pd.DataFrame) -> pd.Series:
    """The newest quarter's balance sheet by our short names, named by its date."""
    df = _without_leases(pd.DataFrame({key: _row(quarters, key) for key in _BS}).T.astype(float)).T
    df.index = pd.DatetimeIndex(df.index)
    return df[df["equity"].notna()].sort_index().iloc[-1]


def get_balance(ticker: str) -> pd.Series:
    """Raises if Yahoo returns nothing, so the page can fall back on the annual report."""
    return tidy_balance(yf.Ticker(ticker).quarterly_balance_sheet)


# ------------------------------------------------------------------ earnings and analysts

def tidy_earnings(df: pd.DataFrame) -> pd.DataFrame:
    """Index = the first trading day that could REACT to the report.

    Results released after the 4pm close can't be known at that day's close, so they count from
    the next business day. If Yahoo gives no time (midnight), assume after close: the safe side.
    """
    df = df.rename(columns={"EPS Estimate": "eps_estimate", "Reported EPS": "eps_reported",
                            "Surprise(%)": "surprise_pct"})
    idx = _naive(df.index)
    after = (idx.hour >= 16) | (idx.hour == 0)
    day = idx.normalize()
    eff = [d + pd.offsets.BDay(1) if a else d for d, a in zip(day, after)]
    keep = [c for c in ("eps_estimate", "eps_reported", "surprise_pct") if c in df.columns]
    out = df[keep].apply(pd.to_numeric, errors="coerce")
    out["report_date"] = day
    out.index = pd.DatetimeIndex(eff)
    return out[~out.index.duplicated()].sort_index()


def get_earnings(ticker: str, limit: int = 50) -> pd.DataFrame | None:
    try:
        df = yf.Ticker(ticker).get_earnings_dates(limit=limit)
        return tidy_earnings(df) if df is not None and not df.empty else None
    except Exception:  # noqa: BLE001
        return None


def get_dividends(ticker: str) -> pd.Series:
    """Every dividend per share, adjusted for splits, by ex-date. Empty means it has never paid one.

    Raises if Yahoo returns nothing, so "no data" is never mistaken for "no dividend".
    """
    df = yf.Ticker(ticker).history(period="max", auto_adjust=False)
    if df is None or df.empty or "Dividends" not in df:
        raise LookupError(ticker)
    d = _clean(df["Dividends"], ticker)
    return d[d > 0]


# ------------------------------------------------------------------ what the company does, and how big it is

AGENT = {"User-Agent": "stock-learning-app/4.0"}


def get_about(title: str) -> dict:
    """The opening of a Wikipedia article: {text, url}."""
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"), safe="")
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=10) as r:
        js = json.load(r)
    if js.get("type") != "standard" or not js.get("extract"):
        raise LookupError(title)
    return {"text": sentences(js["extract"]), "url": js["content_urls"]["desktop"]["page"]}


def sentences(text: str, most: int = 3, chars: int = 420) -> str:
    """The first few whole sentences. "Inc." and "U.S." don't end one."""
    parts = re.split(r"(?<!\bInc\.)(?<!\bCo\.)(?<!\bCorp\.)(?<!\bLtd\.)(?<!\bSt\.)(?<!\bNo\.)(?<!\b[A-Z]\.)(?<=[.!?])\s+(?=[A-Z])",
                     " ".join(text.split()))
    out = parts[0]
    for x in parts[1:most]:
        if len(out) + len(x) > chars:
            break
        out += " " + x
    return out


def rank_companies(quotes: list[dict]) -> dict[str, int]:
    """{ticker: place by market cap}. Share classes of one company (GOOG and GOOGL) share a place."""
    rows = []
    for q in quotes:
        name = f"{q.get('longName')} {q.get('shortName')}"
        if q.get("marketCap") and q.get("quoteType", "EQUITY") == "EQUITY" and not re.search(r"\bCDR\b|Canadian Depositary", name):
            rows.append((float(q["marketCap"]), q["symbol"], _company_key(q)))
    place, seen = {}, {}
    for _, sym, key in sorted(rows, reverse=True):
        place[sym] = seen.setdefault(key, len(seen) + 1)
    return place


def _company_key(q: dict) -> str:
    name = str(q.get("longName") or q.get("shortName") or q["symbol"]).upper()
    return re.sub(r"[^A-Z0-9]+", " ", name).strip()


def get_ranks(canadian: bool) -> dict[str, int]:
    """Places of the largest companies on US exchanges, or on the Toronto Stock Exchange, by today's market cap."""
    from yfinance import EquityQuery as Q
    where = [Q("eq", ["region", "ca"]), Q("eq", ["exchange", "TOR"])] if canadian else [Q("eq", ["region", "us"]), Q("is-in", ["exchange", "NMS", "NYQ"])]
    # Yahoo includes foreign companies with a US listing, such as TSMC, so say "on US exchanges" and not "in the US".
    got = yf.screen(Q("and", where), sortField="intradaymarketcap", sortAsc=False, size=250)
    place = rank_companies(got.get("quotes", []))
    if len(place) < 50:
        raise LookupError("ranks")
    return place


RATINGS = {"strongBuy": "Strong buy", "buy": "Buy", "hold": "Hold", "sell": "Sell", "strongSell": "Strong sell"}


def consensus(r: dict | None) -> str | None:
    """The average rating in words, on Wall Street's usual five-step scale."""
    n = sum((r or {}).values())
    if not n:
        return None
    score = sum(w * r.get(k, 0) for k, w in zip(RATINGS, (5, 4, 3, 2, 1))) / n
    return next(name for name, floor in zip(RATINGS.values(), (4.5, 3.5, 2.5, 1.5, 0)) if score >= floor)


def _table(fn):
    try:
        x = fn()
        return x if x is not None and not x.empty else None
    except Exception:  # noqa: BLE001
        return None


_NEWEST: dict[str, pd.DataFrame] = {}


def newest_changes(ticker: str, tries: int = 3) -> pd.DataFrame | None:
    """Analysts' rating changes. Some of Yahoo's servers answer with a copy that's weeks old, so ask a few times and keep the newest one seen."""
    for _ in range(tries):
        u = _table(lambda: yf.Ticker(ticker).upgrades_downgrades)
        if u is None:
            break
        if ticker not in _NEWEST or u.index.max() > _NEWEST[ticker].index.max():
            _NEWEST[ticker] = u
        if pd.Timestamp(u.index.max()).tz_localize(None) > pd.Timestamp.now() - pd.Timedelta(days=10):
            break
    return _NEWEST.get(ticker)


def get_analyst(ticker: str) -> dict:
    """Today's analyst views, and each firm's past price targets, which Yahoo has from 2012 on."""
    t = yf.Ticker(ticker)
    out: dict = {"ratings": None, "ratings_history": [], "targets": None, "growth": float("nan"),
                 "n_analysts": float("nan"), "estimates": {}, "changes": [], "firms": None}
    r = _table(lambda: t.recommendations_summary)
    if r is not None:
        for _, x in r.iterrows():                               # newest first: 0m, -1m, -2m, -3m
            months = int(str(x.get("period", "0m")).strip("-m") or 0)
            out["ratings_history"].append({"months_ago": months, **{k: int(x.get(k, 0) or 0) for k in RATINGS}})
        out["ratings"] = {k: out["ratings_history"][0][k] for k in RATINGS}
    try:
        pt = t.analyst_price_targets
        if pt and pt.get("mean"):
            out["targets"] = {k: float(pt[k]) for k in ("low", "mean", "median", "high") if pt.get(k)}
    except Exception:  # noqa: BLE001
        pass
    for name, fn in (("revenue", lambda: t.revenue_estimate), ("eps", lambda: t.earnings_estimate)):
        g = _table(fn)
        for period in ("0y", "+1y") if g is not None else ():
            if period in g.index:
                row = {k: float(g.loc[period, k]) for k in ("avg", "low", "high", "growth", "numberOfAnalysts") if k in g.columns}
                out["estimates"].setdefault(name, {})[period] = row
    nxt = out["estimates"].get("revenue", {}).get("+1y", {})
    out["growth"], out["n_analysts"] = nxt.get("growth", float("nan")), nxt.get("numberOfAnalysts", float("nan"))
    u = newest_changes(ticker)
    if u is not None:
        try:
            firms = analysts.tidy(u, t.splits)
        except Exception:  # noqa: BLE001 - without the splits, old targets can't be compared with prices
            firms = None
        if firms is not None and len(firms):
            out["firms"] = firms[firms["date"] >= firms["date"].iloc[0] - pd.Timedelta(days=7 * 365)]
            show = lambda v: float(v) if np.isfinite(v) else None  # noqa: E731
            out["changes"] = [{"date": x.date, "firm": x.firm, "rating": x.rating, "target": show(x.target), "was": show(x.was)} for x in firms.head(6).itertuples()]
    return out


# ------------------------------------------------------------------ consumer prices

def parse_cpi(text: str) -> pd.Series:
    """Yearly average consumer prices from a FRED or Bank of Canada CSV. A missing month (October 2025 in the US) is skipped."""
    rows = [x.replace('"', "").split(",") for x in text.splitlines()]
    v = {pd.Timestamp(r[0]): float(r[1]) for r in rows if len(r) == 2 and re.fullmatch(r"\d{4}-\d\d-\d\d", r[0]) and re.fullmatch(r"\d+(\.\d+)?", r[1])}
    if len(v) < 24:
        raise LookupError("no consumer prices")
    s = pd.Series(v).sort_index()
    return s.groupby(s.index.year).mean()


def get_cpi(cur: str) -> pd.Series:
    url = {"USD": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL&cosd=1990-01-01",
           "CAD": "https://www.bankofcanada.ca/valet/observations/V41690973/csv?start_date=1995-01-01"}[cur]
    with urllib.request.urlopen(url, timeout=10) as r:        # FRED drops client names it doesn't know, so keep Python's own
        return parse_cpi(r.read().decode("utf-8", "replace"))


# ------------------------------------------------------------------ data hygiene

def quality_checks(prices: pd.Series, market: pd.Series, company: dict | None, today=None) -> list[tuple]:
    """(ok, what was checked, detail). Shown at the bottom of the Financials page."""
    today = pd.Timestamp(today or pd.Timestamp.now()).normalize()
    out = []
    age = int(np.busday_count(prices.index[-1].date(), today.date()))
    out.append((age <= 3, "Prices are fresh", f"last close is {prices.index[-1]:%b %d, %Y}"))
    m = market.loc[prices.index[0]:prices.index[-1]]
    gap = 1 - len(prices.index.intersection(m.index)) / max(len(m), 1)
    out.append((gap < 0.01, "No missing days", f"{gap:.1%} of the index's trading days are missing"))
    r = prices.pct_change().dropna()
    big = r[r.abs() > 0.35]
    out.append((big.empty, "No split-sized jumps", "largest one-day move is "
                f"{r.loc[r.abs().idxmax()]:+.0%} on {r.abs().idxmax():%b %d, %Y}"
                + ("" if big.empty else ". Check it's real news and not an unadjusted split")))
    if company:
        a, b = company.get("currency"), company.get("report_currency")
        out.append((a == b, "One currency", f"trades and reports in {a}" if a == b else
                    f"trades in {a} but reports in {b}, so the DCF converts per-share value. "
                    "Treat Yahoo's P/E with care"))
        p = company["price"]
        if math.isfinite(p):
            off = abs(p / prices.iloc[-1] - 1)
            out.append((off < 0.1, "Two price sources agree", f"quote and history differ by {off:.1%}"))
        if "fixed" in company:
            out.append((not company["fixed"], "Yahoo's ratios fit the accounts", "price to book and EV/EBITDA are close to what the accounts give" if not company["fixed"] else
                        "; ".join(company["fixed"]) + ", so the app uses that"))
    return out
