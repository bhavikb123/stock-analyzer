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
