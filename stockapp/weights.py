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


def _share_out(others: dict[str, float], left: int, cap: int) -> dict[str, int]:
    """Split `left` whole points in the same proportions as `others`, with none over the cap."""
    exact, free = {}, dict(others)
    while free:
        base = free if sum(free.values()) > 0 else dict.fromkeys(free, 1.0)
        room = left - sum(exact.values())
        got = {k: v / sum(base.values()) * room for k, v in base.items()}
        over = [k for k, v in got.items() if v > cap + 1e-9]
        if not over:
            exact |= got
            break
        for k in over:
            exact[k] = float(cap)
            free.pop(k)
    whole = {k: int(v + 1e-9) for k, v in exact.items()}
    spare = left - sum(whole.values())
    for k in sorted(whole, key=lambda k: (whole[k] < cap, exact[k] - whole[k]), reverse=True)[:spare]:
        whole[k] += 1
    return whole


def rebalance(weights: dict[str, int], changed: str, cap: int = 100, held: list[str] | None = None) -> dict[str, int]:
    """Keep the weight the user just set and move the others, so the total stays 100 and none goes over the cap.

    `held`: the ones the user set earlier, newest first. They stay put for as long as the rest can make up the total.
    """
    others = [k for k in weights if k != changed]
    if not others:
        return {changed: 100}
    mine = min(max(int(weights[changed]), 100 - cap * len(others), 0), cap)
    keep = [k for k in held or [] if k in others]
    while True:
        free = [k for k in others if k not in keep]
        left = 100 - mine - sum(weights[k] for k in keep)
        if (0 <= left <= cap * len(free)) and (free or left == 0):
            break
        keep.pop()                  # let go of the one set longest ago
    out = {changed: mine, **{k: int(weights[k]) for k in keep}, **_share_out({k: float(weights[k]) for k in free}, left, cap)}
    return {k: out[k] for k in weights}
