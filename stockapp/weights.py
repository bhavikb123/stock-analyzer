"""Weights that always add up to 100, like splitting $100 between choices."""
from __future__ import annotations


def round_100(shares: dict[str, float]) -> dict[str, int]:
    """Whole percentages that add up to exactly 100. Rounding each one alone can give 99 or 102."""
    total = sum(shares.values())
    if total <= 0:
        return dict.fromkeys(shares, 0)
    raw = {k: v / total * 100 for k, v in shares.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[:100 - sum(out.values())]:
        out[k] += 1                 # the biggest leftovers get the spare points
    return out


def rebalance(weights: dict[str, int], changed: str, cap: int = 100) -> dict[str, int]:
    """Keep the weight the user just set and scale the others, so the total stays 100 and none goes over the cap."""
    others = {k: float(v) for k, v in weights.items() if k != changed}
    if not others:
        return {changed: 100}
    mine = min(max(int(weights[changed]), 100 - cap * len(others), 0), cap)
    left, fixed, free = 100 - mine, {}, dict(others)
    while free:
        base = free if sum(free.values()) > 0 else dict.fromkeys(free, 1.0)
        room = left - sum(fixed.values())
        got = {k: v / sum(base.values()) * room for k, v in base.items()}
        over = [k for k, v in got.items() if v > cap + 1e-9]
        if not over:
            break
        for k in over:
            fixed[k] = float(cap)
            free.pop(k)
    else:
        got = {}
    whole = {k: int(v + 1e-9) for k, v in {**fixed, **got}.items()}
    exact = {**fixed, **got}
    spare = left - sum(whole.values())
    for k in sorted(whole, key=lambda k: (whole[k] < cap, exact[k] - whole[k]), reverse=True)[:spare]:
        whole[k] += 1
    return {k: mine if k == changed else whole[k] for k in weights}
