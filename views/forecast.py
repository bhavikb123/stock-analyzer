"""Forecast: the simulated range, with every ingredient adjustable."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import backtest as bt
from stockapp import risk
from ui import BLUE, GREY, INK, MUTED, esc, info, keep, kept, label, money, ok, pct, read_this, show, stat, style

s = loaders.current()
price, cur = s.price, s.cur
HORIZONS = {"1 month": 21, "3 months": 63, "6 months": 126, "1 year": 252}

with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    with st.container(width="content"):
        label("Where could the price go?", "monte_carlo", heading=True)
    h_name = st.segmented_control("Look ahead", list(HORIZONS), key=keep("horizon", "3 months"), required=True, label_visibility="collapsed")
horizon = HORIZONS[h_name]
main, side = st.columns([5, 2], gap="large")

# ---- the user's formula
with side:
    label("Your formula", "exp_return", heading=True)
    st.markdown("**What should drive the direction?**")
    st.slider("Market risk (CAPM)", 0, 10, key=keep("f_capm", 10), help="Bond yield plus beta times the equity risk premium. The standard starting point.")
    st.slider("Its own past return", 0, 10, key=keep("f_past", 0), help="Assumes the recent past repeats. Usually a poor guide, and you can test that below.")
    has_t = ok((s.analyst.get("targets") or {}).get("mean"))
    st.slider("Analyst targets", 0, 10, key=keep("f_target", 0), disabled=not has_t, help="The average analyst price target as a one-year return.")
    st.markdown("**How should risk be measured?**")
    st.slider("Weight on recent volatility", 0, 100, step=10, format="%d%%", key=keep("f_recent", 100),
              help="100% starts from how bumpy the stock is now. 0% starts from its long-run average.")
    st.segmented_control("Years of history", [2, 3, 5], key=keep("f_years", 3), required=True)
    st.toggle("Bigger moves on earnings days", key=keep("f_jumps", True))

    def reset():
        for k, v in loaders.FORMULA.items():
            st.session_state[f"keep_f_{k}"] = v
    st.button("Reset to standard", on_click=reset, icon=":material/restart_alt:", disabled=not loaders.is_custom(), width="stretch")

f = loaders.get_forecast(s, horizon)
custom = loaders.is_custom()
lo, mid, hi = (price * np.exp(f[q]) for q in ("q10", "q50", "q90"))
with main:
    r = st.columns(3)
    stat(r[0], f"80% range in {h_name}", "pct_range", f"{money(lo, cur)} – {money(hi, cur)}", f"{pct(lo / price - 1, 0, True)} to {pct(hi / price - 1, 0, True)}")
    stat(r[1], "Expected return", "exp_return", pct(f["expected_return"]), "a year" + (", your formula" if custom else ", from CAPM"),
         f"CAPM says {pct(f['capm_return'])}. The stock's own past says {pct(f['past_return'])}.")
    stat(r[2], "Chance of ending higher", "monte_carlo", pct(f["prob_up"], 0), "of simulated futures. Track record tests this")
    P, future = f["paths"], pd.bdate_range(s.asof, periods=horizon + 1)
    q = {k: np.percentile(P, k, axis=0) for k in (10, 25, 50, 75, 90)}
    hist = s.prices.iloc[-max(126, horizon):]
    fig = go.Figure()
    for a, b, op, n in ((10, 90, .16, "80% range"), (25, 75, .30, "Middle half")):
        fig.add_trace(go.Scatter(x=future, y=q[b], line_width=0, showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=future, y=q[a], fill="tonexty", line_width=0, fillcolor=f"rgba(37,125,224,{op})", name=n, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=hist.index, y=hist, name="Past price", line=dict(color=INK, width=2), hovertemplate="$%{y:,.2f}"))
    fig.add_trace(go.Scatter(x=future, y=q[50], name="Median", line=dict(color=BLUE, width=2, dash="dash"), hovertemplate="$%{y:,.2f}"))
    if custom:
        std = loaders.get_forecast(s, horizon, standard=True)["paths"]
        for k, k2 in ((10, "Standard formula"), (90, None)):
            fig.add_trace(go.Scatter(x=future, y=np.percentile(std, k, axis=0), name=k2, showlegend=bool(k2), hoverinfo="skip",
                                     line=dict(color=MUTED, width=1.5, dash="dot")))
    for n, e in enumerate(f["earnings_steps"]):
        fig.add_vline(x=future[min(e, horizon)], line=dict(color=GREY, dash="dot", width=1))
        if n == 0:
            fig.add_annotation(x=future[min(e, horizon)], y=1, yref="paper", text="earnings", showarrow=False, xanchor="left", xshift=4,
                               font=dict(color=MUTED, size=11))
    show(style(fig, "5,000 simulated futures, summarised", 400, "$,.0f"))
    read_this("80% of simulated prices ended in the shaded area, so one in five lands outside it."
              + (" The dotted lines show the standard formula's range." if custom else ""))
    if loaders.learned_scale(s) != 1:
        st.caption(f"Includes a {loaders.learned_scale(s):.2f}x range correction learned in Track record and confirmed on newer data.")

# ---- does the user's formula work better?
if custom:
    with st.container(border=True):
        label("Is your formula better than the standard one?", "range_score", heading=True)
        test_h = 63 if horizon >= 63 else 21
        with st.spinner("Testing both on the last 5 years"):
            mine, std = bt.score_range(loaders.one_stock_test(s, test_h)), bt.score_range(loaders.one_stock_test(s, test_h, standard=True))
        cmp = bt.compare_scores(loaders.one_stock_test(s, test_h), loaders.one_stock_test(s, test_h, standard=True))
        gain, (g_lo, g_hi) = cmp["gain"], cmp["ci"]
        r = st.columns(3)
        stat(r[0], "Your formula", "accuracy", pct(mine["coverage"], 0), "landed in the 80% range")
        stat(r[1], "Standard formula", "accuracy", pct(std["coverage"], 0), "landed in the 80% range")
        stat(r[2], "Range score", "range_score", "About the same" if abs(gain) < .01 else f"{abs(gain):.0%} {'better' if gain > 0 else 'worse'}",
             f"{mine['n']} tests, {'3 months' if test_h == 63 else '1 month'} ahead")
        st.markdown(f"**{'A clear difference' if cmp['clear'] else 'Too close to call'}.** Allowing for luck, your formula is somewhere between "
                    f"{abs(g_lo):.0%} {'better' if g_lo > 0 else 'worse'} and {abs(g_hi):.0%} {'better' if g_hi > 0 else 'worse'}.")
        with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
            st.caption("Changing settings until this looks good is overfitting. Decide what makes sense first, then check it on other stocks.", width="content")
            info("overfit")
        if kept("f_target", 0) and has_t:
            st.caption("Analyst targets are left out of this test, because free data doesn't include what past targets were.")

st.divider()
label("What could go wrong", "var", heading=True)
end = np.expm1(f["endings"])
five = s.prices.iloc[-1260:]
var, cvar, dd = max(risk.value_at_risk(end), 0), max(risk.conditional_var(end), 0), risk.max_drawdown(five)
r = st.columns(5)
stat(r[0], "Value at risk", "var", f"-{pct(var, 0)}", f"or worse, 1 in 20 chance over {h_name}", f"On $10,000, that's a loss of ${var * 10_000:,.0f} or more.")
stat(r[1], "Expected shortfall", "cvar", f"-{pct(cvar, 0)}", "average of the worst 5%")
stat(r[2], "Volatility", "garch", pct(f["vol_now"], 0), f"a year. Long run: {pct(f['vol_long'], 0)}")
stat(r[3], "Beta", "beta", f"{s.beta:.2f}", f"unadjusted: {s.beta_raw:.2f}", f"If the index falls 10%, {s.ticker} tends to fall about {s.beta * 10:.0f}%.")
stat(r[4], "Worst drop", "drawdown", f"-{pct(dd, 0)}", "last 5 years", f"Recovering from that takes a {pct(1 / (1 - dd) - 1, 0)} gain.")
a, b = st.columns([3, 2], gap="large")
with a:
    d = risk.drawdown_series(five)
    fig = go.Figure(go.Scatter(x=d.index, y=d, fill="tozeroy", line=dict(color=BLUE, width=1.5), fillcolor="rgba(37,125,224,.15)",
                               hovertemplate="%{y:.1%}<extra></extra>"))
    show(style(fig, "How far below its last high", 280, ".0%", legend=False))
with b:
    label("If a past crash happened again", "stress")
    st.dataframe(pd.DataFrame({"S&P 500": [pct(v, 0) for v in risk.STRESS.values()],
                               s.ticker: [pct(max(v * s.beta, -1), 0) for v in risk.STRESS.values()]}, index=list(risk.STRESS)))
    st.caption("A rough estimate: beta times the index's fall, price only.")
