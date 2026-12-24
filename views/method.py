"""Method: every input and its source, the formulas, the limits and data checks."""
import numpy as np
import pandas as pd
import streamlit as st

import loaders
from stockapp import lessons, scorecard
from stockapp.data import quality_checks
from stockapp.tickers import is_canadian
from ui import esc, label, pct, terms

s = loaders.current()
f, cfg = loaders.get_forecast(s, 63), loaders.formula(s)
t_in, t_how, t_lim, t_data = st.tabs(["Inputs", "Formulas", "Limits", "Data checks"])

with t_in:
    label(f"What the forecast assumes for {s.ticker}", "exp_return", heading=True)
    source = ("Sample value" if s.sample else "Standard value, because the live yield didn't load" if s.rates is None else
              "Bank of Canada" if is_canadian(s.ticker) else "10-year Treasury, Yahoo Finance")
    total = cfg.w_capm + cfg.w_past + (cfg.w_target if cfg.target_return is not None else 0)
    mix = ", ".join(f"{w / total:.0%} {n}" for w, n in ((cfg.w_capm, "CAPM"), (cfg.w_past, "past return"),
                    (cfg.w_target if cfg.target_return is not None else 0, "analyst targets")) if w) if total else "100% CAPM"
    k = loaders.learned_scale(s)
    st.table(pd.DataFrame([
        ("Expected return", f"{pct(f['expected_return'])} a year", mix),
        ("Risk-free rate", pct(s.rate, 2), source),
        ("Equity risk premium", pct(s.erp, 2), "Aswath Damodaran, NYU Stern"),
        ("Beta", f"{s.beta:.2f}", f"2 years of weekly returns ({s.beta_raw:.2f}), nudged toward 1"),
        ("Volatility", f"{pct(f['vol'], 0)} expected", f"{pct(f['vol_now'], 0)} last 3 months, {pct(f['vol_long'], 0)} last year, {pct(f['vol_typical'], 0)} for a typical large stock"),
        ("History used", f"{f['window_start']:%b %Y} to {f['asof']:%b %Y}", "Daily closes, adjusted for splits and dividends"),
        ("Earnings days", f"{f['earnings_mult']:.1f}x a normal day" if cfg.earnings_jumps else "Off", "How the stock moved on past report days"),
        ("Range correction", f"{k:.2f}x", "Learned in Track record" if k != 1 else "None in use"),
    ], columns=["Input", "Value", "Where it comes from"]).set_index("Input"))
    terms(("Risk-free rate", "rf"), ("Risk premium", "erp"), ("Beta", "beta"), ("Volatility", "volatility"), ("Expected volatility", "vol_mix"))
    st.markdown(f"**What matters most:** adding 5 points to the expected return moves the middle of a 3-month range by about {0.05 * 63 / 252:.1%}. "
                f"The range itself spans {np.expm1(f['q90']) - np.expm1(f['q10']):.0%}, so volatility does most of the work.")

with t_how:
    label("Forecast", "monte_carlo", heading=True)
    st.markdown("""
1. **Direction.** A weighted average of up to three estimates: CAPM (bond yield + beta × equity risk premium), the stock's own past return, and analysts' average target. The standard formula is 100% CAPM.
2. **Bumpiness.** Expected volatility is 50% the stock's last 3 months, 20% its last year and 30% a typical large stock.
3. **Shocks.** Random moves redrawn from the stock's own history, so extremes happen as often as they really did. Report days get larger ones.
4. **Range.** 5,000 simulated paths. The 80% range runs from the 10th to the 90th percentile.""")
    label("Scorecard", "scorecard", heading=True)
    st.markdown(f"""
Each of the {len(scorecard.METRICS)} metrics scores 0 to 100 on a straight line between a weak and a strong value. Metrics are averaged into seven qualities, and your weights combine those:

**Score = sum of (quality score × its weight) ÷ sum of weights**

Anything that can't be measured drops out and its weight is shared. Banks and insurers use return on equity and price-to-book in place of ROIC, cash flow and debt ratios.""")
    label("Fair value", "fair_value", heading=True)
    st.markdown("""
- **Cash flow model:** ten years of free cash flow plus a terminal value, discounted at WACC, less debt, plus cash, divided by shares. Banks use an excess return model.
- **Peer multiples:** forward earnings per share × the peers' median forward P/E.
- **Analyst targets:** the average published target.

The blend is the average of these, using the weights you set on the Valuation page.""")

with t_lim:
    label("What this tool can't capture", None, heading=True)
    for t, d in [*lessons.LIMITS, ("Whether the scorecard works", "It uses today's financials, and Yahoo doesn't keep the old versions, so it hasn't been backtested. Treat it as a way to organise your thinking.")]:
        st.markdown(esc(f"- **{t}.** {d}"))

with t_data:
    label(f"Is the data for {s.ticker} sound?", None, heading=True)
    for good, t, d in quality_checks(s.prices, s.market, s.company, today=s.asof if s.sample else None):
        st.markdown(esc(f"{':green[:material/check_circle:]' if good else ':orange[:material/warning:]'} **{t}:** {d}."))
