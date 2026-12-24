"""Risk, benchmark comparison and attribution (where did the return come from?)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .model import TRADING_DAYS

# Approximate S&P 500 falls, peak to trough, price only.
STRESS = {"2008 financial crisis (2007-09)": -0.57, "COVID crash (Feb-Mar 2020)": -0.34,
          "2022 rate-hike bear market": -0.25}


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

    A regression of weekly excess returns on the index's. "Everything else" is alpha. Its
    t-stat says whether it can be told apart from luck (above about 2 is the usual bar).

    Weeks can start on any of five weekdays, and one choice gives a noticeably different alpha
    from the next. So it's done for all five and averaged.
    """
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    each = []
    for k in range(5):
        r = df.iloc[:len(df) - k].iloc[::-5].iloc[::-1].pct_change().dropna() - rate / 52
        fit = stats.linregress(r.iloc[:, 1], r.iloc[:, 0])
        each.append({"beta": fit.slope, "r2": fit.rvalue**2, "from_market": fit.slope * r.iloc[:, 1].mean() * 52,
                     "alpha": fit.intercept * 52, "alpha_t": fit.intercept / fit.intercept_stderr if fit.intercept_stderr else 0.0})
    out = {n: float(v) for n, v in pd.DataFrame(each).mean().items()}
    return out | {"from_cash": rate, "total": rate + out["from_market"] + out["alpha"], "weeks": (len(df) - 1) // 5}
