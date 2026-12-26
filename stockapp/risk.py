"""Risk, benchmark comparison and attribution (where did the return come from?)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .model import TRADING_DAYS

# Each index's own falls: (the day of its high, the day of its low, the fall), price only.
CRASHES = {"S&P 500": {"2008 financial crisis": ("2007-10-09", "2009-03-09", -0.57), "COVID crash, 2020": ("2020-02-19", "2020-03-23", -0.34),
                       "Rate-hike bear market, 2022": ("2022-01-03", "2022-10-12", -0.25)},
           "S&P/TSX Composite": {"2008 financial crisis": ("2008-06-18", "2009-03-09", -0.50), "COVID crash, 2020": ("2020-02-20", "2020-03-23", -0.37),
                                 "Rate-hike bear market, 2022": ("2022-03-29", "2022-10-12", -0.18)}}


def crash_move(prices: pd.Series, start: str, end: str) -> float:
    """What the stock really did between two days, dividends included. NaN if its prices don't cover them."""
    start, end = map(pd.Timestamp, (start, end))
    if prices.index[0] > start or prices.index[-1] < end:
        return float("nan")
    return float(prices.loc[:end].iloc[-1] / prices.loc[:start].iloc[-1] - 1)


def value_at_risk(simple_returns: np.ndarray, level: float = 0.95) -> float:
    return float(-np.percentile(simple_returns, (1 - level) * 100))


def conditional_var(simple_returns: np.ndarray, level: float = 0.95) -> float:
    cut = np.percentile(simple_returns, (1 - level) * 100)
    return float(-simple_returns[simple_returns <= cut].mean())


def drawdown_series(prices: pd.Series) -> pd.Series:
    return prices / prices.cummax() - 1


def max_drawdown(prices: pd.Series) -> float:
    return float(-drawdown_series(prices).min())


def sharpe_parts(prices: pd.Series, rate: float) -> dict:
    """The Sharpe ratio and the two numbers it divides: (average return - safe rate) / volatility, all per year."""
    r = prices.pct_change().dropna()
    extra, vol = float(r.mean() * TRADING_DAYS - rate), float(r.std() * np.sqrt(TRADING_DAYS))
    return {"extra": extra, "volatility": vol, "sharpe": extra / vol if vol > 0 else float("nan")}


def sharpe_ratio(prices: pd.Series, rate: float) -> float:
    return sharpe_parts(prices, rate)["sharpe"]


def performance(prices: pd.Series, rate: float) -> dict:
    years = (prices.index[-1] - prices.index[0]).days / 365.25
    total = float(prices.iloc[-1] / prices.iloc[0] - 1)
    return {"total_return": total,
            "annual_return": float((1 + total) ** (1 / years) - 1) if years >= 1 else np.nan,
            "volatility": float(np.log(prices).diff().std() * np.sqrt(TRADING_DAYS)),
            "max_drawdown": max_drawdown(prices), "sharpe": sharpe_ratio(prices, rate)}


def attribution(prices: pd.Series, market: pd.Series, rate: float) -> dict:
    """Split the average yearly return into: safe rate + market exposure + everything else.

    The averages are the same ones the Sharpe ratio uses, so the two always agree. Beta and alpha's error come from
    regressing weekly excess returns on the index's. "Everything else" is alpha. Its t-stat, alpha / its error,
    says whether it can be told apart from luck (above about 2 is the usual bar).

    Weeks can start on any of five weekdays, and one choice gives a noticeably different beta
    from the next. So it's done for all five and averaged.
    """
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    each = []
    for k in range(5):
        r = df.iloc[:len(df) - k].iloc[::-5].iloc[::-1].pct_change().dropna()
        fit = stats.linregress(r.iloc[:, 1], r.iloc[:, 0])
        each.append({"beta": fit.slope, "r2": fit.rvalue**2, "alpha_error": fit.intercept_stderr * TRADING_DAYS / 5})
    out = {n: float(v) for n, v in pd.DataFrame(each).mean().items()}
    extra, index_extra = (sharpe_parts(df.iloc[:, k], rate)["extra"] for k in (0, 1))
    out["from_market"] = out["beta"] * index_extra
    out["alpha"] = extra - out["from_market"]
    out["alpha_t"] = out["alpha"] / out["alpha_error"] if out["alpha_error"] else 0.0
    return out | {"from_cash": rate, "total": rate + extra, "weeks": (len(df) - 1) // 5}


# ------------------------------------------------------------------ why is the range this wide, and why did it miss?

# One low-cost fund per sector, by Yahoo's sector names. Toronto has no suitable fund for the sectors left out.
SECTOR_FUNDS = {"Technology": ("XLK", "XIT.TO"), "Financial Services": ("XLF", "XFN.TO"), "Healthcare": ("XLV", None),
                "Consumer Cyclical": ("XLY", None), "Consumer Defensive": ("XLP", "XST.TO"), "Energy": ("XLE", "XEG.TO"),
                "Industrials": ("XLI", None), "Basic Materials": ("XLB", "XMA.TO"), "Utilities": ("XLU", "XUT.TO"),
                "Real Estate": ("XLRE", "XRE.TO"), "Communication Services": ("XLC", None)}


# Weights of the ten largest holdings in each sector fund, and in a fund that holds each index (SPY and XIC.TO).
# From Yahoo's fund pages, Dec 25, 2026. They change slowly, so a saved copy is enough.
FUND_WEIGHTS = json.loads((Path(__file__).parent / "fund_weights.json").read_text())
INDEX_FUNDS = {"^GSPC": "SPY", "^SP500TR": "SPY", "^GSPTSE": "XIC.TO", "XIC.TO": "XIC.TO", "XIU.TO": "XIC.TO", "SPY": "SPY"}


def weight_in(ticker: str, fund: str) -> float:
    """How much of a fund is this company, 0 if it isn't among the largest. Alphabet has two share classes."""
    same = {"GOOGL": ("GOOGL", "GOOG"), "GOOG": ("GOOGL", "GOOG")}.get(ticker, (ticker,))
    held = FUND_WEIGHTS.get(INDEX_FUNDS.get(fund, fund), {})
    return sum(held.get(t, 0.0) for t in same)


def without(fund: pd.Series, stock: pd.Series, weight: float) -> pd.Series:
    """The fund's log returns with the stock's own part taken out, so a stock isn't compared with itself."""
    return np.log1p((np.expm1(fund) - weight * np.expm1(stock)) / (1 - weight))


def swing_sources(prices: pd.Series, market: pd.Series, sector: pd.Series | None = None, weeks: int = 104,
                  weights: tuple[float, float] = (0.0, 0.0)) -> dict[str, float]:
    """Split a stock's variance into the market's part, its sector's part and its own. The parts add up to 1.

    Uses the same two years of weekly returns as beta. The market comes first: its part is
    beta² x the market's variance. The sector only gets what the market doesn't already explain.
    `weights`: the stock's own share of the index and of the sector fund, which is taken out first.
    A sector that moved the opposite way didn't cause the stock's swings, so it gets 0.
    """
    df = pd.concat([prices, market] + ([sector] if sector is not None else []), axis=1, join="inner").dropna().iloc[-(weeks * 5 + 1):]
    day = np.log(df).diff().fillna(0)
    for k, w in enumerate(weights[:df.shape[1] - 1], start=1):
        if w:
            day.iloc[:, k] = without(day.iloc[:, k], day.iloc[:, 0], w)
    r = day.rolling(5).sum().iloc[5:].to_numpy()
    if len(r) < 200:
        return {}
    y, x = r[:, 0] - r[:, 0].mean(), r[:, 1] - r[:, 1].mean()
    rest = y - (x @ y) / (x @ x) * x
    out = {"market": 1 - float(rest @ rest / (y @ y)), "sector": 0.0}
    if sector is not None:
        z = r[:, 2] - r[:, 2].mean()
        z = z - (x @ z) / (x @ x) * x                       # the sector's moves beyond the market's
        if z @ z > 1e-12 and z @ rest > 0:
            left = rest - (z @ rest) / (z @ z) * z
            out["sector"] = float((rest @ rest - left @ left) / (y @ y))
    return out | {"own": 1 - out["market"] - out["sector"]}


def beta_range(prices: pd.Series, market: pd.Series, weeks: int = 104) -> tuple[float, float]:
    """Where the true beta probably is: the measured one, give or take two standard errors.

    The error is the average of five regressions, one for weeks ending on each weekday, because overlapping weeks would make it look too small.
    """
    r = np.log(pd.concat([prices, market], axis=1, join="inner").dropna()).iloc[-(weeks * 5 + 1):]
    all_weeks = (r - r.shift(5)).dropna()
    slope = stats.linregress(all_weeks.iloc[:, 1], all_weeks.iloc[:, 0]).slope
    err = np.mean([stats.linregress(w.iloc[:, 1], w.iloc[:, 0]).stderr for w in (all_weeks.iloc[k::5] for k in range(5))])
    return float(slope - 2 * err), float(slope + 2 * err)


def report_day_share(days: int, times_bigger: float, horizon: int) -> float:
    """Share of the simulated variance that falls on earnings days."""
    big = days * times_bigger**2
    return big / (horizon - days + big)


def explain_misses(tests: pd.DataFrame, prices: pd.Series, market: pd.Series, earnings: pd.DataFrame | None) -> pd.DataFrame:
    """For each past forecast that missed, split what the price did into market + earnings days + everything else.

    The market's part is the index's move x the measured beta on the day of the forecast, since a beta changes over the years. Earnings days get the stock's own move on those days,
    beyond the market's. The log moves add up exactly. `reason` is the part that pushed hardest in the direction of the miss.
    """
    r = np.log(pd.concat([prices, market], axis=1, join="inner").dropna()).diff()
    rows = []
    for t in tests[tests["inside"] == 0].rename(columns={"index": "index_move"}).itertuples():
        beta, own = t.beta_raw, r.iloc[:, 0] - t.beta_raw * r.iloc[:, 1]
        days = earnings.index[(earnings.index > t.asof) & (earnings.index <= t.end)] if earnings is not None else []
        part = {"market": beta * t.index_move, "earnings": float(own.reindex(days).fillna(0).sum()) if len(days) else 0.0}
        part["other"] = t.actual - part["market"] - part["earnings"]
        way = 1 if t.actual > t.q50 else -1
        rows.append({"asof": t.asof, "end": t.end, "low": t.q10, "high": t.q90, "actual": t.actual, **part,
                     "reason": max(part, key=lambda k: way * part[k])})
    return pd.DataFrame(rows)
