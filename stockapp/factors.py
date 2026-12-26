"""Size, value and momentum: what CAPM leaves out.

CAPM says only a stock's moves with the market earn extra return. Fama and French (1993) and Carhart (1997) found three more patterns:
small companies, cheap companies and recent winners have earned more than big, expensive and falling ones. This works out how much a stock
moves with each of the three, and what that has paid.

    Addition = half x (size loading x size premium + value loading x value premium + momentum loading x momentum premium)

Half, because these premiums have been smaller since they were published: about 58% smaller in McLean and Pontiff's study (2016).
This is a simpler version of Carhart's model: beta is measured on its own, as in CAPM, and only the three additions come from the joint regression.
Data: Ken French's library, daily: US stocks, or for a Canadian listing the US and Canada together from 1990 on, after US data. It appears a month or two late, so everything here stops LAG days before the forecast date.
"""
from __future__ import annotations

import io
import re
import urllib.request
import zipfile

import numpy as np
import pandas as pd

URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
SOURCE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html"
FILES = {"F-F_Research_Data_5_Factors_2x3_daily_CSV.zip": ["market", "size", "value", "profit", "invest", "safe"], "F-F_Momentum_Factor_daily_CSV.zip": ["momentum"]}
CANADA = {"North_America_3_Factors_Daily_CSV.zip": ["market", "size", "value", "safe"], "North_America_Mom_Factor_Daily_CSV.zip": ["momentum"]}
NAMES = ("size", "value", "momentum")
LAG = pd.Timedelta(days=60)
WEEKS = 104
SHRINK = 0.67           # a measured loading is partly noise, so pull it a third of the way to 0, like beta's pull toward 1
KEPT = 0.5              # how much of the past premium to count on
MOST = 2.0              # no loading beyond this is believed


def parse(text: str, names: list[str]) -> pd.DataFrame:
    """The daily rows of one of French's files, as fractions. -99.99 means missing."""
    rows = [x.split(",") for x in text.splitlines() if re.match(r"^\d{8}\s*,", x)]
    df = pd.DataFrame([[float(v) for v in r[1:len(names) + 1]] for r in rows], pd.to_datetime([r[0].strip() for r in rows]), names)
    return df.where(df > -99) / 100


def download(canadian: bool = False) -> pd.DataFrame:
    """Daily returns of the market, size, value and momentum since 1963, and the safe rate."""
    out = []
    for name, cols in (CANADA if canadian else FILES).items():
        with urllib.request.urlopen(urllib.request.Request(URL + name, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            z = zipfile.ZipFile(io.BytesIO(r.read()))
        out.append(parse(z.read(z.namelist()[0]).decode("latin1"), cols))
    df = out[0].join(out[1])[["market", *NAMES, "safe"]].dropna()
    if len(df) < 5000:
        raise LookupError("factors")
    # The North American files start in 1990, too late to say what these patterns pay in the long run. So the US ones fill in the years before.
    return pd.concat([(us := download()).loc[us.index < df.index[0]], df]) if canadian else df


def loadings(prices: pd.Series, factors: pd.DataFrame, asof: pd.Timestamp) -> dict[str, float] | None:
    """How much the stock moves with each factor: one regression on all four, on 5-day returns over 2 years. None without enough data."""
    seen = factors.loc[:asof - LAG].iloc[-(WEEKS * 5 + 40):]
    df = np.log(prices.loc[:asof - LAG].iloc[-(WEEKS * 5 + 60):]).diff().to_frame("stock").join(np.log1p(seen), how="inner").dropna()
    if len(df) < WEEKS * 4:
        return None
    r = df.iloc[-WEEKS * 5:].rolling(5).sum().dropna()
    x = np.column_stack([np.ones(len(r)), r[["market", *NAMES]]])
    fit = np.linalg.lstsq(x, (r["stock"] - r["safe"]).to_numpy(), rcond=None)[0]
    return {n: float(np.clip(SHRINK * b, -MOST, MOST)) for n, b in zip(NAMES, fit[2:])}


def premiums(factors: pd.DataFrame, asof: pd.Timestamp) -> dict[str, float]:
    """What each factor has paid a year since the data starts, counted at half."""
    m = factors.loc[:asof - LAG, list(NAMES)].mean() * 252
    return {n: float(KEPT * m[n]) for n in NAMES}


def addition(prices: pd.Series, factors: pd.DataFrame | None, asof: pd.Timestamp) -> dict | None:
    """{loadings, premiums, parts, total}: what size, value and momentum add to CAPM's expected return. None if it can't be worked out."""
    if factors is None or factors.empty:
        return None
    b = loadings(prices, factors, asof)
    if b is None:
        return None
    p = premiums(factors, asof)
    parts = {n: b[n] * p[n] for n in NAMES}
    return {"loadings": b, "premiums": p, "parts": parts, "total": sum(parts.values())}
