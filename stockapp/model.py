"""The forecast: where the range of future prices comes from.

Three pieces, each a standard one:
  1. DIRECTION  CAPM by default. Expected return = bond yield + beta x equity risk premium. The
                user can mix in the stock's own past return or analysts' targets (ModelConfig).
  2. BUMPINESS  GARCH volatility (volatility.py), which starts from today's conditions.
  3. SHOCKS     "Filtered historical simulation": redraw the stock's own past surprises, so big
                moves happen as often as they really did. Earnings days get bigger shocks, sized
                from how this stock reacted to earnings before.

Everything takes data up to `asof` and nothing later. That is what keeps backtests honest.
Prices are adjusted for splits and dividends, so every return here is a TOTAL return.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .market import erp_asof, rate_asof
from .volatility import Garch, fit_garch

TRADING_DAYS = 252
MIN_HISTORY = 504
Z10 = 1.2815515655446004  # normal score for the 10th / 90th percentile


@dataclass
class ModelConfig:
    lookback: int = 756          # ~3 years of daily returns
    n_sims: int = 5000
    range_scale: float = 1.0     # learned width correction (learn.py); 1 = untouched
    # What the expected return is made of. Weights are relative, so (1, 0, 0) is pure CAPM.
    w_capm: float = 1.0
    w_past: float = 0.0          # the stock's own average return over the lookback
    w_target: float = 0.0        # the average analyst price target
    target_return: float | None = None    # analysts' implied 1-year return, if known
    recent_weight: float = 1.0   # 1 = start from today's volatility, 0 = from the long-run average
    earnings_jumps: bool = True  # bigger shocks on report days


# ------------------------------------------------------------------ inputs

def raw_beta(prices: pd.Series, market: pd.Series, weeks: int = 104) -> float:
    """Slope of weekly stock returns on weekly index returns, 2 years."""
    df = pd.concat([prices, market], axis=1, join="inner").dropna()
    df = df.iloc[::-5].iloc[::-1].iloc[-(weeks + 1):]
    r = np.log(df).diff().dropna().to_numpy()
    if len(r) < 40:
        return 1.0
    c = np.cov(r[:, 0], r[:, 1])
    return float(c[0, 1] / c[1, 1])


def adjusted_beta(raw: float) -> float:
    """Blume adjustment (the one Bloomberg shows): betas drift toward 1 over time."""
    return 0.67 * raw + 0.33


def capm(rate: float, beta: float, erp: float) -> float:
    return rate + beta * erp


def blend_return(cfg: ModelConfig, capm_ret: float, past_ret: float) -> float:
    """Weighted average of the return estimates the user chose to trust."""
    parts = [(cfg.w_capm, capm_ret), (cfg.w_past, past_ret)]
    if cfg.target_return is not None:
        parts.append((cfg.w_target, cfg.target_return))
    total = sum(w for w, _ in parts)
    return sum(w * r for w, r in parts) / total if total > 0 else capm_ret


def earnings_shock(g: Garch, dates: pd.DatetimeIndex, earnings: pd.DataFrame | None,
                   asof: pd.Timestamp) -> float:
    """How many times bigger is a normal shock on earnings day? (1 = no different)"""
    if earnings is None or earnings.empty:
        return 1.0
    days = earnings.loc[:asof].index
    hit = dates.isin(days)
    if hit.sum() < 6:
        return 1.0
    return float(np.clip(np.sqrt(np.mean(g.z[hit] ** 2)), 1.0, 6.0))


def earnings_steps(asof: pd.Timestamp, horizon: int, earnings: pd.DataFrame | None,
                   known_next: pd.Timestamp | None = None) -> list[int]:
    """Which future trading days are earnings days?

    Uses the announced date if given (today's forecast). In backtests it projects 13 weeks on
    from the last report, because the real future date wasn't necessarily public yet.
    """
    if earnings is None or earnings.empty:
        return []
    past = earnings.loc[:asof].index
    if known_next is None and len(past) == 0:
        return []
    nxt = known_next if known_next is not None else past[-1] + pd.Timedelta(days=91)
    out = []
    for _ in range(12):
        step = int(np.busday_count(asof.date(), nxt.date()))
        if step > horizon:
            break
        if step >= 1:
            out.append(step)
        nxt = nxt + pd.Timedelta(days=91)
    return out


# ------------------------------------------------------------------ simulation

def simulate(g: Garch, annual_return: float, horizon: int, n_sims: int, e_steps=(),
             e_mult: float = 1.0, seed: int | None = 0, keep_paths: bool = True) -> np.ndarray:
    """Simulated cumulative log returns: (n_sims, horizon+1), or (n_sims,) endings only."""
    rng = np.random.default_rng(seed)
    z = g.z - g.z.mean()
    z = z / z.std()
    mu = np.log1p(annual_return) / TRADING_DAYS
    var = np.full(n_sims, g.next_var)
    cap = 25 * g.long_var                     # stops a freak run of shocks compounding forever
    cum = np.zeros(n_sims)
    paths = np.zeros((n_sims, horizon + 1)) if keep_paths else None
    for t in range(1, horizon + 1):
        shock = np.sqrt(var) * rng.choice(z, n_sims)
        size = e_mult if t in e_steps else 1.0
        # minus half the variance: keeps the AVERAGE price growing at the expected return
        cum += mu - 0.5 * var * size**2 + shock * size
        var = np.minimum(g.omega + g.alpha * shock**2 + g.beta * var, cap)
        if keep_paths:
            paths[:, t] = cum
    return paths if keep_paths else cum


def widen(log_paths: np.ndarray, scale: float) -> np.ndarray:
    """Stretch (or shrink) the range around its median by the learned correction."""
    if scale == 1.0:
        return log_paths
    med = np.median(log_paths, axis=0)
    return med + scale * (log_paths - med)


def textbook_range(returns: np.ndarray, horizon: int) -> tuple[float, float, float]:
    """The version-1 formula, kept as the thing to beat: past average return, flat volatility,
    bell-curve shocks. Returns (p10, median, p90) as log returns."""
    r = returns[-504:]
    m, s = r.mean() * horizon, r.std() * np.sqrt(horizon)
    return float(m - Z10 * s), float(m), float(m + Z10 * s)


def forecast(prices: pd.Series, market: pd.Series, asof: pd.Timestamp, horizon: int,
             cfg: ModelConfig, rates: pd.Series | None = None,
             earnings: pd.DataFrame | None = None, known_next: pd.Timestamp | None = None,
             seed: int | None = 0, keep_paths: bool = False) -> dict:
    """Run the model standing on `asof`, blind to everything after it."""
    p = prices.loc[:asof].iloc[-(cfg.lookback + 1):]
    m = market.loc[:asof]
    if len(p) < MIN_HISTORY:
        raise ValueError("needs about 2 years of price history before the forecast date")
    r = np.log(p).diff().dropna()
    g = fit_garch(r.to_numpy())

    rate, erp = rate_asof(rates, asof), erp_asof(asof)
    b_raw = raw_beta(p, m)
    beta = adjusted_beta(b_raw)
    capm_ret = capm(rate, beta, erp)
    past_ret = float(np.expm1((r.mean() + 0.5 * r.var()) * TRADING_DAYS))
    exp_ret = blend_return(cfg, capm_ret, past_ret)
    g.next_var = cfg.recent_weight * g.next_var + (1 - cfg.recent_weight) * g.long_var

    if not cfg.earnings_jumps:
        earnings = None
    e_steps = earnings_steps(p.index[-1], horizon, earnings, known_next)
    e_mult = earnings_shock(g, r.index, earnings, asof)
    sims = widen(simulate(g, exp_ret, horizon, cfg.n_sims, e_steps, e_mult, seed, keep_paths),
                 cfg.range_scale)
    end = sims[:, -1] if keep_paths else sims
    q10, q50, q90 = np.percentile(end, [10, 50, 90])
    tb = textbook_range(r.to_numpy(), horizon)
    out = {
        "asof": p.index[-1], "price": float(p.iloc[-1]),
        "q10": float(q10), "q50": float(q50), "q90": float(q90),
        "tb10": tb[0], "tb50": tb[1], "tb90": tb[2],
        "prob_up": float((end > 0).mean()),
        "rate": rate, "erp": erp, "beta_raw": b_raw, "beta": beta, "expected_return": exp_ret,
        "capm_return": capm_ret, "past_return": past_ret,
        "vol_now": float(np.sqrt(g.next_var * TRADING_DAYS)),
        "vol_long": float(np.sqrt(g.long_var * TRADING_DAYS)),
        "garch_alpha": g.alpha, "garch_beta": g.beta,
        "earnings_steps": e_steps, "earnings_mult": e_mult,
        "window_start": p.index[0], "endings": end,
    }
    if keep_paths:
        out["paths"] = out["price"] * np.exp(sims)
    return out
