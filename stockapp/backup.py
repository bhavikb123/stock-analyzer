"""Company facts for when Yahoo won't send its company summary.

Yahoo limits how often one internet address can ask for that summary, and Streamlit's free sites share their addresses with many
others. It doesn't limit prices or company accounts in the same way, so the same facts are worked out from those. What analysts
expect can't be worked out, so it stays missing. The pages say when these figures are used, and how old they are.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import yfinance as yf

# What each listed company and peer does, and the currency of its accounts. These hardly ever change. Made by research/make_profiles.py.
# `shares_x` turns the share count in the accounts into the listed share's: Berkshire counts A shares, each worth 1,500 of its B shares.
# `no_backup` marks the few whose share count in the accounts isn't the full one, and `no_ebitda` the few whose EBITDA from the
# accounts was more than a fifth away from the one Yahoo shows, mostly after a one-off charge.
PROFILES = json.loads((Path(__file__).parent / "profiles.json").read_text(encoding="utf-8"))
NAN = float("nan")


def _get(table: pd.DataFrame | None, *names, col: int = 0) -> float:
    """The first of these rows that has a number, from the newest column on."""
    if table is None or table.empty or table.shape[1] <= col:
        return NAN
    for n in names:
        if n in table.index and math.isfinite(v := float(table.loc[n].iloc[col])):
            return v
    return NAN


def yearly_dividend(paid: pd.Series) -> float:
    """Dividends per share over the last year, without special ones (Costco's was 15 times its usual payment). NaN if it paid none."""
    if not len(paid):
        return NAN
    last = paid[paid.index > paid.index[-1] - pd.Timedelta(days=350)]
    return float(last[last <= 3 * last.median()].sum())


def _margin(quarters: pd.DataFrame) -> float:
    """Operating margin in the newest quarter that has one. Yahoo fills in a new report over a few days. For a bank it's profit before tax."""
    tops = [_get(quarters, "Operating Income", "Pretax Income", col=k) / _get(quarters, "Total Revenue", "Operating Revenue", col=k) for k in range(min(2, quarters.shape[1]))]
    return next((m for m in tops if math.isfinite(m)), NAN)


def _over(a: float, b: float) -> float:
    return a / b if b else NAN


def company(profile: dict, ticker: str, meta: dict, price: float, year: pd.DataFrame, quarters: pd.DataFrame, balance: pd.DataFrame,
            paid: pd.Series, fx: float) -> dict:
    """The same facts as data.parse_info. `year` is the last four quarters added up, `quarters` and `balance` are by quarter, newest first,
    `paid` is dividends per share, and `fx` turns the accounts' currency into the share's."""
    newest = lambda t: t[sorted(t.columns, reverse=True)] if t is not None else t  # noqa: E731
    year, quarters, balance = newest(year), newest(quarters), newest(balance)
    shares = _get(balance, "Ordinary Shares Number", "Share Issued") * profile.get("shares_x", 1)
    cap = price * shares
    revenue, profit = _get(year, "Total Revenue", "Operating Revenue"), _get(year, "Net Income Common Stockholders", "Net Income")
    ebitda = NAN if profile.get("no_ebitda") else _get(year, "Operating Income") + _get(year, "Reconciled Depreciation")
    equity, before = (_get(balance, "Common Stock Equity", "Stockholders Equity", col=k) for k in (0, 4))
    debt, cash = _get(balance, "Total Debt"), _get(balance, "Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents")
    eps = _get(year, "Diluted EPS", "Basic EPS")
    eps = (_over(profit, shares) if math.isnan(eps) or "shares_x" in profile else eps) * fx
    ev = cap + ((0 if math.isnan(debt) else debt) - (0 if math.isnan(cash) else cash)) * fx
    then = _get(quarters, "Total Revenue", "Operating Revenue", col=4)
    dividend, insurer = yearly_dividend(paid), "insurance" in profile["industry"].lower()       # an insurer's revenue jumps with its investments
    return {
        "ticker": ticker, "name": meta.get("longName") or profile["name"], "sector": profile["sector"], "industry": profile["industry"],
        "exchange": meta.get("fullExchangeName") or "", "currency": meta.get("currency") or profile["currency"], "report_currency": profile["report_currency"],
        "summary": "", "price": price, "market_cap": cap, "shares": shares,
        "eps": eps, "eps_fwd": NAN, "pe": price / eps if eps > 0 else NAN, "pe_fwd": NAN,
        "ps": _over(cap, revenue * fx), "pb": _over(cap, equity * fx),
        "ev_ebitda": _over(ev, ebitda * fx), "ev": ev, "ebitda": ebitda, "total_debt": debt, "total_cash": cash,
        "gross_margin": _over(_get(year, "Gross Profit"), revenue), "op_margin": _margin(quarters),
        "net_margin": NAN if insurer else _over(profit, revenue), "rev_growth": NAN if insurer else _over(_get(quarters, "Total Revenue", "Operating Revenue"), then) - 1,
        "roe": _over(profit, equity if math.isnan(before) else (equity + before) / 2),
        "div_yield": dividend / price, "payout": dividend / eps if eps > 0 else NAN,
        "ex_dividend": paid.index[-1] if len(paid) else pd.NaT, "last_year_end": pd.NaT, "targets": {}, "n_targets": NAN,
        "high52": meta.get("fiftyTwoWeekHigh", NAN), "low52": meta.get("fiftyTwoWeekLow", NAN), "growth_next": NAN, "backup": balance.columns[0],       # the date of the accounts used
    }


def get_company(ticker: str, get_fx) -> dict | None:
    """None if we don't know the company, or if Yahoo doesn't send its accounts either."""
    p = PROFILES.get(ticker)
    if not p or p.get("no_backup"):
        return None                     # without its industry, a bank would be valued like a shop
    t = yf.Ticker(ticker)
    h = t.history(period="2y", auto_adjust=False)
    year, quarters, balance = t.ttm_income_stmt, t.quarterly_income_stmt, t.quarterly_balance_sheet
    if any(x is None or x.empty for x in (h, year, quarters, balance)):
        return None
    paid = h["Dividends"][h["Dividends"] > 0]
    paid.index = paid.index.tz_localize(None)
    meta = t.history_metadata or {}
    c = company(p, ticker, meta, float(h["Close"].dropna().iloc[-1]), year, quarters, balance, paid,
                get_fx(p["report_currency"], meta.get("currency") or p["currency"]))
    return c if math.isfinite(c["market_cap"]) else None
