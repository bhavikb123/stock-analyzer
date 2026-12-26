"""How fast does sales growth fade, and which rule predicts the next years best? Uses SEC filings.

    python research/growth_study.py

The rule in the app (dcf.growth_path): year 1 is next year's expected growth, and every later year a fifth of what's above the lasting
rate is still there. The lasting rate is 4%, plus 0.3 times the growth the company has already proven: the lower one of its growth
last year and over the last 3 years, counted up to 40%. The three numbers are rounded picks from the grid below.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import valuation_study as vs                                        # noqa: E402
from stockapp import dcf                                            # noqa: E402

G = [f"g{k}" for k in range(1, 6)]
APP = (dcf.TYPICAL_GROWTH, dcf.PROVEN_SHARE, dcf.FADE)


def company_years() -> pd.DataFrame:
    """One row per company and start year (2011 to 2023): its growth before, and in each of the five years after."""
    s, _ = vs.tables()
    rows = []
    for y in range(2011, 2024):
        d = pd.DataFrame({"year": y, "sales": s[y], "past1": s[y] / s[y - 1] - 1, "past3": (s[y] / s[y - 3]) ** (1 / 3) - 1})
        for k in range(1, 6):
            d[f"g{k}"] = s[y + k] / s[y + k - 1] - 1 if y + k <= 2025 else np.nan
        rows.append(d)
    d = pd.concat(rows).reset_index(names="cik")
    d["proven"] = d[["past1", "past3"]].min(axis=1, skipna=False).clip(0, dcf.PROVEN_CAP)
    return d[(d.sales > 1e9) & d.g1.between(-.5, 1.5) & d.proven.notna()]


def full(d: pd.DataFrame) -> pd.DataFrame:
    """Only those with all five years, and no year with a jump of over 150%: that's a merger."""
    return d[d[G].notna().all(axis=1) & (d[G[1:]].abs() < 1.5).all(axis=1)]


def path(d: pd.DataFrame, typical: float, share: float, fade: float) -> list[pd.Series]:
    lasting = typical + share * d.proven
    return [lasting + (d.g1.clip(-.3, 1) - lasting) * fade ** k for k in range(5)]


def before(d: pd.DataFrame) -> list[pd.Series]:
    """Version 5: one flat rate, a third of next year's growth (up to 40%) and two thirds of 4%."""
    return [d.g1.clip(-.2, .4) / 3 + .04 * 2 / 3] * 5


def error(d: pd.DataFrame, guess: list[pd.Series], start: int = 1) -> pd.Series:
    """Guess minus truth in years 2 to 5, in points a year. Year 1 is left out (start=0 counts it), because the test already knows it."""
    return (sum(np.log1p(x) for x in guess[start:]) - np.log1p(d[G[start:]]).sum(axis=1)) / (5 - start) * 100


def main() -> None:
    d = company_years()
    z = full(d)
    print("What happened next: the middle company's growth in each of the five years")
    for name, m in (("Growing over 20%, and proven", (d.past1 > .2) & (d.past3 > .2) & (d.g1 > .2)), ("Growing over 20%, but not the year before", (d.past1 < .1) & (d.g1 > .2)),
                    ("Everyone else", d.g1 <= .2)):
        x = d[m]
        print(f"  {name:42}", " ".join(f"{v:6.1%}" for v in x[G].median()), f"  {len(x):,} company-years, {x.cik.nunique():,} companies")
    fast = lambda x: x[(x.proven > .2) & (x.g1 > .2)]  # noqa: E731
    old, new = z[z.year <= 2016], z[z.year >= 2017]
    groups = {"sales over $1B": (old, new), "sales over $5B": tuple(x[x.sales > 5e9] for x in (old, new)), "proven fast growers over $1B": (fast(old), fast(new)),
              "proven fast growers over $5B": tuple(fast(x[x.sales > 5e9]) for x in (old, new))}
    rules = {"the app": lambda x: path(x, *APP), "4%, whatever it has proven": lambda x: path(x, .04, 0, .2), "version 5, a flat third": before,
             "next year's growth lasts": lambda x: [x.g1.clip(-.3, 1)] * 5}
    rules |= {f"typical {a:.0%}, share {b}, fade {c}": lambda x, th=(a, b, c): path(x, *th) for a, b, c in ((.03, .3, .2), (.05, .3, .2), (.04, .2, .2), (.04, .4, .2), (.04, .3, .1), (.04, .3, .3))}
    for name, (a, b) in groups.items():
        print(f"\n{name}: average miss in years 2 to 5 in points a year, and the middle error. Starts in 2011-2016 ({len(a):,}), then 2017-2020 ({len(b):,})")
        for rule, f in rules.items():
            e = [error(x, f(x)) for x in (a, b)]
            print(f"  {rule:36}" + "   ".join(f"{x.abs().mean():5.2f} ({x.median():+.1f})" for x in e))
        print("  All five years, with next year's real growth in place of the forecast: " + ", ".join(
            f"{rule} " + " / ".join(f"{error(x, rules[rule](x), 0).abs().mean():.2f}" for x in (a, b)) for rule in ("the app", "version 5, a flat third")))
    print("\nNVIDIA in December 2026, 71.7% expected next year and over 40% proven: " + ", ".join(f"{g:.0%}" for g in dcf.growth_path(.717, .4)) + f". Average {dcf.average_growth(dcf.growth_path(.717, .4)):.1%} a year")


if __name__ == "__main__":
    main()
