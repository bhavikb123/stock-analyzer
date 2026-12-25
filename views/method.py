"""Method: what goes into the forecast, what the tool can't capture, and whether the data is sound."""
import pandas as pd
import streamlit as st

import loaders
from stockapp.data import quality_checks
from stockapp.tickers import is_canadian
from ui import esc, label, pct, terms

s = loaders.current()
T = s.ticker
f, cfg = loaders.get_forecast(s, 252), loaders.formula(s)

LIMITS = [
    ("News it hasn't seen", "Lawsuits, takeovers, new products, a CEO leaving. The range only knows how the stock has moved before."),
    ("Crashes with no precedent", "The simulation reuses this stock's last 3 years. If nothing terrible happened then, the range is too calm."),
    ("Changes in the business", "Beta and volatility come from the past. A company that has just transformed itself isn't its old self."),
    ("The exact price", "The median comes from a standard formula and is often far off. The range is the part that has been tested."),
    ("Companies that disappeared", "Free price history leaves out many companies that failed or were bought, so past results look a little better than they were. That's survivorship bias."),
    ("Financials as first published", "Yahoo gives accounts as they stand now, not as first published. So the backtests use prices and earnings dates, never old accounts."),
    ("Whether the scorecard works", "For the same reason, it hasn't been backtested. It shows how well a company matches what you want, not what will happen."),
    ("Taxes and trading costs", "Returns are before tax, in the stock's trading currency."),
]


st.caption("Each page explains its own formula under **How this is calculated**. This page shows what goes in, what it can't know, and whether the data looks right.")
t_in, t_lim, t_data = st.tabs(["Inputs", "Limits", "Data checks"])

with t_in:
    label(f"What the forecast assumes for {T}", "exp_return", heading=True)
    source = ("Sample value" if s.sample else "Standard value, because the live yield didn't load" if s.rates is None else
              "Bank of Canada" if is_canadian(T) else "10-year Treasury, Yahoo Finance")
    total = cfg.w_capm + cfg.w_past + (cfg.w_target if cfg.target_return is not None else 0)
    mix = ", ".join(f"{w / total:.0%} {n}" for w, n in ((cfg.w_capm, "CAPM"), (cfg.w_past, "past return"),
                    (cfg.w_target if cfg.target_return is not None else 0, "analyst targets")) if w) if total else "100% CAPM"
    st.table(pd.DataFrame([
        ("Expected return", f"{pct(f['expected_return'])} a year", mix),
        ("Risk-free rate", pct(s.rate, 2), source),
        ("Equity risk premium", pct(s.erp, 2), "Aswath Damodaran, NYU Stern"),
        ("Beta", f"{s.beta:.2f}", f"2 years of weekly returns ({s.beta_raw:.2f}), nudged toward 1"),
        ("Expected volatility", f"{pct(f['vol'], 0)} a year", f"{pct(f['vol_now'], 0)} last 3 months, {pct(f['vol_long'], 0)} last year, {pct(f['vol_typical'], 0)} for a typical large stock"),
        ("Prices used", f"{f['window_start']:%b %Y} to {f['asof']:%b %Y}", "Daily closes from Yahoo Finance, adjusted for splits and dividends"),
        ("Earnings days", f"{f['earnings_mult']:.1f}x a normal day", "How the stock moved on past report days"),
    ], columns=["Input", "Value", "Where it comes from"]).set_index("Input"))
    terms(("Risk-free rate", "rf"), ("Equity risk premium", "erp"), ("Beta", "beta"), ("Volatility", "volatility"))

with t_lim:
    label("What this tool can't capture", None, heading=True)
    for t, d in LIMITS:
        st.markdown(esc(f"- **{t}.** {d}"))

with t_data:
    label(f"Is the data for {T} sound?", None, heading=True)
    for good, t, d in quality_checks(s.prices, s.market, s.company, today=s.asof if s.sample else None):
        st.markdown(esc(f"{':green[:material/check_circle:]' if good else ':orange[:material/warning:]'} **{t}:** {d}."))
