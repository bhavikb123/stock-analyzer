"""GARCH(1,1): volatility that clusters.

Calm days follow calm days and wild days follow wild days, so one flat volatility number is
too wide in quiet markets and too narrow in rough ones. GARCH fixes that:

    variance(tomorrow) = omega + alpha * (today's shock)^2 + beta * variance(today)

omega is set so the long-run average matches the stock's own history ("variance targeting"),
which leaves two numbers to fit. They are chosen by maximum likelihood over a small grid:
slower optimisers land in nearly the same place, and a grid can never blow up.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import lfilter

_ALPHAS = (0.02, 0.04, 0.06, 0.09, 0.13, 0.18)
_PERSISTENCE = (0.85, 0.90, 0.94, 0.965, 0.98, 0.99)


@dataclass
class Garch:
    alpha: float
    beta: float
    long_var: float        # long-run daily variance
    next_var: float        # forecast variance for the next day
    z: np.ndarray          # past returns divided by their volatility that day

    @property
    def omega(self) -> float:
        return self.long_var * (1 - self.alpha - self.beta)


def _filter(r2: np.ndarray, alpha: float, beta: float, lv: float) -> np.ndarray:
    """Variance path, length len(r2)+1. The recursion is linear, so lfilter runs it fast."""
    x = lv * (1 - alpha - beta) + alpha * r2
    v, _ = lfilter([1.0], [1.0, -beta], x, zi=[beta * lv])
    return np.concatenate([[lv], v])


def fit_garch(returns: np.ndarray) -> Garch:
    r = np.asarray(returns, float)
    r = r - r.mean()
    r2 = r**2
    lv = max(float(r2.mean()), 1e-10)
    best = (np.inf, 0.06, 0.90)
    for a in _ALPHAS:
        for p in _PERSISTENCE:
            v = _filter(r2, a, p - a, lv)[:-1]
            nll = float(np.sum(np.log(v) + r2 / v))
            if nll < best[0]:
                best = (nll, a, p - a)
    _, a, b = best
    v = _filter(r2, a, b, lv)
    return Garch(a, b, lv, float(v[-1]), r / np.sqrt(v[:-1]))
