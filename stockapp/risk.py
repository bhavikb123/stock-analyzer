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


def sharpe_ratio(prices: pd.Series, rate: float) -> float:
    r = prices.pct_change().dropna()
    if len(r) < 2 or r.std() == 0:
        return float("nan")
    return float((r.mean() - rate / TRADING_DAYS) / r.std() * np.sqrt(TRADING_DAYS))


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
    """
    df = pd.concat([prices, market], axis=1, join="inner").dropna().iloc[::-5].iloc[::-1]
    r = df.pct_change().dropna() - rate / 52
    fit = stats.linregress(r.iloc[:, 1], r.iloc[:, 0])
    return {"beta": float(fit.slope), "r2": float(fit.rvalue**2),
            "from_cash": rate, "from_market": float(fit.slope * r.iloc[:, 1].mean() * 52),
            "alpha": float(fit.intercept * 52),
            "alpha_t": float(fit.intercept / fit.intercept_stderr) if fit.intercept_stderr else 0.0,
            "total": float((r.iloc[:, 0].mean() + rate / 52) * 52), "weeks": len(r)}
