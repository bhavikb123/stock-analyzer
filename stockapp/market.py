"""Market-wide inputs: the equity risk premium, as it was known at each date.

Source: Aswath Damodaran (NYU Stern), implied equity risk premium for the S&P 500 over the
10-year Treasury. https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm
Using the value known at the time keeps today's number out of old forecasts.
Update this table each January.
"""
from __future__ import annotations

import pandas as pd

IMPLIED_ERP = pd.Series({
    pd.Timestamp("2021-01-01"): 0.0472,
    pd.Timestamp("2022-01-01"): 0.0424,
    pd.Timestamp("2023-01-01"): 0.0594,
    pd.Timestamp("2024-01-01"): 0.0460,
    pd.Timestamp("2025-01-01"): 0.0433,
    pd.Timestamp("2026-01-01"): 0.0423,
    pd.Timestamp("2026-12-01"): 0.0462,
})
FALLBACK_RATE = 0.04  # only used if the live bond yield can't be downloaded


def erp_asof(date) -> float:
    past = IMPLIED_ERP.loc[:pd.Timestamp(date)]
    return float(past.iloc[-1] if len(past) else IMPLIED_ERP.iloc[0])


def rate_asof(rates: pd.Series | None, date) -> float:
    """10-year government bond yield on `date`, as a fraction."""
    if rates is None or rates.empty:
        return FALLBACK_RATE
    past = rates.loc[:pd.Timestamp(date)]
    return float(past.iloc[-1]) if len(past) else FALLBACK_RATE


# How often professionals lose to the index: all large-cap US funds against the S&P 500, after fees.
# S&P publishes a new scorecard every March and September.
FUNDS = {"behind": 0.9049, "years": 15, "behind_1y": 0.7869, "to": "June 2026",
         "url": "https://www.spglobal.com/spdji/en/documents/spiva/spiva-us-mid-year-2026.pdf"}

# How often big US companies beat the average analyst estimate, from FactSet. Beating is the norm, not the exception.
BEATS = {"share": 0.78, "years": 5, "asof": "November 2026", "url": "https://insight.factset.com/sp-500-earnings-season-update-november-6-2026"}

# How analysts rate S&P 500 stocks, from FactSet (13,599 ratings, December 21, 2026). The rest are holds.
RATINGS_MIX = {"buy": 0.596, "sell": 0.047, "asof": "December 2026",
               "url": "https://insight.factset.com/where-are-analysts-most-optimistic-and-pessimistic-on-ratings-for-sp-500-companies-heading-into-2027"}

# Consumer prices, yearly averages. Only used if the live figures don't load. 2026 is January to November.
# US: CPI-U, all items, from the Bureau of Labor Statistics through FRED (CPIAUCSL). Canada: total CPI from Statistics Canada, through the Bank of Canada.
CPI = {
    "USD": pd.Series({2005: 195.3, 2006: 201.6, 2007: 207.3, 2008: 215.3, 2009: 214.6, 2010: 218.1, 2011: 224.9, 2012: 229.6, 2013: 233.0, 2014: 236.7, 2015: 237.0,
                      2016: 240.0, 2017: 245.1, 2018: 251.1, 2019: 255.7, 2020: 258.9, 2021: 271.0, 2022: 292.6, 2023: 304.7, 2024: 313.7, 2025: 322.0, 2026: 332.8}),
    "CAD": pd.Series({2005: 107.0, 2006: 109.1, 2007: 111.4, 2008: 114.1, 2009: 114.4, 2010: 116.5, 2011: 119.9, 2012: 121.7, 2013: 122.8, 2014: 125.2, 2015: 126.6,
                      2016: 128.4, 2017: 130.4, 2018: 133.4, 2019: 136.0, 2020: 137.0, 2021: 141.6, 2022: 151.2, 2023: 157.1, 2024: 160.8, 2025: 164.2, 2026: 168.6}),
}
CPI_SOURCE = {"USD": ("the Bureau of Labor Statistics", "https://fred.stlouisfed.org/series/CPIAUCSL"),
              "CAD": ("Statistics Canada", "https://www.bankofcanada.ca/rates/price-indexes/cpi/")}
