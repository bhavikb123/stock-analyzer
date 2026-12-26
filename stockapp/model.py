"""The forecast: where the range of future prices comes from.

Three steps:
  1. MIDDLE   80% CAPM plus size, value and momentum (factors.py): bond yield + beta x equity risk premium + a small
              addition. 20% analysts' price targets (analysts.py). The user can change the mix (ModelConfig).
  2. WIDTH    Expected volatility = the stock's last 3 months (50%), its last year (20%) and a
              typical large US stock (30%), as a weighted geometric average. The mix was chosen on
              1996-2011 and tested on years it had never seen, 2013-2026. See research/README.md.
  3. SHOCKS   Redraw the stock's own past daily surprises, so big moves happen as often as they
              really did. Earnings days get bigger shocks, sized from past report days.

Everything takes data up to `asof` and nothing later. That is what keeps backtests honest.
Prices are adjusted for splits and dividends, so every return here is a TOTAL return.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import factors as extra
from .market import erp_asof, rate_asof

TRADING_DAYS = 252
MIN_HISTORY = 504
TYPICAL_VOL = 0.32        # the middle S&P 500 stock, 1996-2011
RANGES = {50: ("q25", "q75"), 80: ("q10", "q90"), 95: ("q2", "q97")}     # range -> its two ends in a forecast
Z10 = 1.2815515655446004  # normal score for the 10th / 90th percentile


@dataclass
class ModelConfig:
    lookback: int = 756          # ~3 years of daily returns
    n_sims: int = 5000
    range_scale: float = 1.0     # learned width correction (learn.py); 1 = untouched
    # What the expected return is made of, in %. Only the proportions matter. A part with no data leaves its weight to the others.
    w_factor: float = 80.0       # CAPM plus size, value and momentum. Just CAPM where there's no factor data, such as Canada
    w_capm: float = 0.0          # CAPM alone
    w_past: float = 0.0          # the stock's own average return over the lookback
    w_target: float = 20.0       # analysts' price targets
    target_return: float | None = None    # analysts' implied 1-year return, if known
    # What the expected volatility is made of, in %.
    v_recent: float = 50.0       # the stock's last 3 months
    v_year: float = 20.0         # the stock's last year
    v_typical: float = 30.0      # a typical large US stock
    earnings_jumps: bool = True  # bigger shocks on report days


# ------------------------------------------------------------------ inputs

def raw_beta(prices: pd.Series, market: pd.Series, weeks: int = 104) -> float:
    """Slope of weekly stock returns on weekly index returns, 2 years.

    Uses the week ending on every day, not just one weekday. With one weekday a stock's beta jumped by
    0.13 from one day to the next on average, only because the weekday changed. This way it's 0.01.
    """
    df = np.log(pd.concat([prices, market], axis=1, join="inner").dropna()).iloc[-(weeks * 5 + 1):]
    r = (df - df.shift(5)).dropna().to_numpy()
    if len(r) < 200:
        return 1.0
    c = np.cov(r[:, 0], r[:, 1])
    return float(c[0, 1] / c[1, 1])


def adjusted_beta(raw: float) -> float:
    """Blume adjustment (the one Bloomberg shows): betas drift toward 1 over time."""
    return 0.67 * raw + 0.33


def capm(rate: float, beta: float, erp: float) -> float:
    return rate + beta * erp


def blend_return(cfg: ModelConfig, capm_ret: float, past_ret: float, factor_ret: float | None = None) -> float:
    """Weighted average of the return estimates the user chose to trust."""
    parts = [(cfg.w_factor, capm_ret if factor_ret is None else factor_ret), (cfg.w_capm, capm_ret), (cfg.w_past, past_ret)]
    if cfg.target_return is not None:
        parts.append((cfg.w_target, cfg.target_return))
    total = sum(w for w, _ in parts)
    return sum(w * r for w, r in parts) / total if total > 0 else capm_ret


def expected_vol(returns: pd.Series, cfg: ModelConfig) -> dict:
    """Next year's volatility, as a weighted geometric average of three readings: recent^0.5 x year^0.2 x 32%^0.3.

    A stock that has been unusually calm or wild tends to drift back toward normal, which is why a
    typical stock gets a vote. Geometric, because doubling and halving should count the same. On
    1996-2011 it scored about 1% better than a plain average.
    """
    recent, year = (max(float(returns.iloc[-n:].std() * np.sqrt(TRADING_DAYS)), 0.03) for n in (63, 252))
    w = np.array([cfg.v_recent, cfg.v_year, cfg.v_typical], float)
    if w.sum() <= 0:
        w = np.array([50.0, 20.0, 30.0])
    vol = float(np.exp(w @ np.log([recent, year, TYPICAL_VOL]) / w.sum()))
    return {"vol": vol, "recent": recent, "year": year, "typical": TYPICAL_VOL}


def surprises(returns: pd.Series) -> pd.Series:
    """Each day's move divided by how bumpy the stock was just before it: 1 is an ordinary day."""
    r = returns - returns.mean()
    before = np.sqrt((r**2).ewm(alpha=0.06).mean()).shift(1)
    return (r / before.clip(lower=1e-5)).iloc[21:].dropna()


def earnings_shock(z: pd.Series, earnings: pd.DataFrame | None, asof: pd.Timestamp) -> float:
    """How many times bigger is a normal shock on earnings day? (1 = no different)"""
    if earnings is None or earnings.empty:
        return 1.0
    hit = z.index.isin(earnings.loc[:asof].index)
    if hit.sum() < 6:
        return 1.0
    return float(np.clip(np.sqrt(np.mean(z[hit] ** 2) / np.mean(z[~hit] ** 2)), 1.0, 6.0))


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

def simulate(z: np.ndarray, annual_return: float, vol: float, horizon: int, n_sims: int, e_steps=(),
             e_mult: float = 1.0, seed: int | None = 0, keep_paths: bool = True) -> np.ndarray:
    """Simulated cumulative log returns: (n_sims, horizon+1), or (n_sims,) endings only."""
    rng = np.random.default_rng(seed)
    z = np.asarray(z, float)
    z = (z - z.mean()) / z.std()
    size = np.ones(horizon)
    size[[e - 1 for e in e_steps if 1 <= e <= horizon]] = e_mult
    # `vol` already includes earnings days, about one in every 63. So a month with a report swings more than usual, and one without swings less.
    size /= np.sqrt(np.mean(size**2) if horizon >= 63 else (62 + e_mult**2) / 63)
    s = vol / np.sqrt(TRADING_DAYS) * size
    # minus half the variance: keeps the AVERAGE price growing at the expected return
    steps = np.log1p(annual_return) / TRADING_DAYS - 0.5 * s**2 + s * rng.choice(z, (n_sims, horizon))
    if not keep_paths:
        return steps.sum(axis=1)
    return np.concatenate([np.zeros((n_sims, 1)), steps.cumsum(axis=1)], axis=1)


def widen(log_paths: np.ndarray, scale: float) -> np.ndarray:
    """Stretch (or shrink) the range around its median by the learned correction."""
    if scale == 1.0:
        return log_paths
    med = np.median(log_paths, axis=0)
    return med + scale * (log_paths - med)


def textbook_range(returns: np.ndarray, horizon: int) -> tuple[float, float, float]:
    """The thing to beat: past average return, flat volatility and bell-curve shocks. Give it the same
    3 years of returns our formula gets, which was also its best window on 1996-2011.
    Returns (p10, median, p90) as log returns."""
    m, s = returns.mean() * horizon, returns.std() * np.sqrt(horizon)
    return float(m - Z10 * s), float(m), float(m + Z10 * s)


def forecast(prices: pd.Series, market: pd.Series, asof: pd.Timestamp, horizon: int,
             cfg: ModelConfig, rates: pd.Series | None = None,
             earnings: pd.DataFrame | None = None, known_next: pd.Timestamp | None = None,
             seed: int | None = 0, keep_paths: bool = False, factors: pd.DataFrame | None = None) -> dict:
    """Run the model standing on `asof`, blind to everything after it. `factors`: daily returns from factors.py."""
    p = prices.loc[:asof].iloc[-(cfg.lookback + 1):]
    m = market.loc[:asof]
    if len(p) < MIN_HISTORY:
        raise ValueError("needs about 2 years of price history before the forecast date")
    r = np.log(p).diff().dropna()
    v, z = expected_vol(r, cfg), surprises(r)

    rate, erp = rate_asof(rates, asof), erp_asof(asof)
    b_raw = raw_beta(p, m)
    beta = adjusted_beta(b_raw)
    capm_ret = capm(rate, beta, erp)
    past_ret = float(np.expm1((r.mean() + 0.5 * r.var()) * TRADING_DAYS))
    add = extra.addition(p, factors, asof) if cfg.w_factor else None
    factor_ret = capm_ret + add["total"] if add else None
    exp_ret = blend_return(cfg, capm_ret, past_ret, factor_ret)

    if not cfg.earnings_jumps:
        earnings = None
    e_steps = earnings_steps(p.index[-1], horizon, earnings, known_next)
    e_mult = earnings_shock(z, earnings, asof)
    sims = widen(simulate(z, exp_ret, v["vol"], horizon, cfg.n_sims, e_steps, e_mult, seed, keep_paths),
                 cfg.range_scale)
    end = sims[:, -1] if keep_paths else sims
    q10, q50, q90 = np.percentile(end, [10, 50, 90])
    q2, q25, q75, q97 = np.percentile(end, [2.5, 25, 75, 97.5])       # the ends of the 95% and 50% ranges
    tb = textbook_range(r.to_numpy(), horizon)
    out = {
        "asof": p.index[-1], "price": float(p.iloc[-1]),
        "q10": float(q10), "q50": float(q50), "q90": float(q90),
        "q2": float(q2), "q25": float(q25), "q75": float(q75), "q97": float(q97),
        "tb10": tb[0], "tb50": tb[1], "tb90": tb[2],
        "prob_up": float((end > 0).mean()),
        "rate": rate, "erp": erp, "beta_raw": b_raw, "beta": beta, "expected_return": exp_ret,
        "capm_return": capm_ret, "past_return": past_ret, "factor_return": factor_ret, "factors": add,
        "target_return": cfg.target_return,
        "vol": v["vol"], "vol_now": v["recent"], "vol_long": v["year"], "vol_typical": v["typical"],
        "earnings_steps": e_steps, "earnings_mult": e_mult,
        "window_start": p.index[0], "endings": end,
    }
    if keep_paths:
        out["paths"] = out["price"] * np.exp(sims)
    return out
