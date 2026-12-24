"""Track record: go back in time, forecast, and check what really happened."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import backtest as bt
from stockapp import learn, risk
from stockapp.tickers import is_canadian
from ui import AQUA, BLUE, INK, MUTED, ORANGE, esc, info, keep, kept, label, ok, pct, read_this, show, stat, style, terms

s = loaders.current()
index = s.bench if s.sample else f"the {s.bench}"
cfg = loaders.formula(s)

label("How well have the forecasts held up?", "accuracy", heading=True)
a, b = st.columns([1, 1])
scope = a.segmented_control("Test on", ["This stock", "All 50 stocks"], key=keep("scope", "This stock"), required=True)
hh = {"1 month": 21, "3 months": 63}[b.segmented_control("Looking ahead", ["1 month", "3 months"], key=keep("test_h", "1 month"), required=True)]
many = scope != "This stock"
if loaders.is_custom():
    st.caption("Testing the formula you set on the Forecast page, not the standard one.")
df = None
if many:
    key = (s.sample, hh, loaders.formula_id(cfg))
    ran = st.session_state.setdefault("ran50", set())
    if key not in ran:
        st.markdown("This makes one forecast per stock per period over 5 years, about 3,000 in all, and scores every one."
                    + (" The list is US companies, so it uses the S&P 500." if is_canadian(s.ticker) else ""))
        if st.button("Run the 50-stock test", type="primary"):
            ran.add(key)
            st.rerun()
        st.caption("The first run downloads data for a few minutes. After that it's saved.")
    else:
        df = loaders.universe_test(s.sample, str(s.asof), hh, loaders.formula_id(cfg), cfg)
else:
    with st.spinner("Testing"):
        df = loaders.one_stock_test(s, hh)
if df is not None and (df.empty or df["asof"].nunique() < 8):
    st.warning("Not enough history to test.")
    df = None

t_acc, t_idx, t_weak, t_learn = st.tabs(["Accuracy", "Against the index", "Weak spots", "Learning"])

# ================================================================== accuracy
with t_acc:
    if df is not None:
        new, old = bt.score_range(df), bt.score_range(df, "tb")
        lo, hi = new["ci"]
        r = st.columns(4)
        stat(r[0], "Landed in the 80% range", "accuracy", pct(new["coverage"], 0), f"{new['n']:,} forecasts on {new['dates']} dates", big=True)
        stat(r[1], "Allowing for luck", "ci", f"{lo:.0%} to {hi:.0%}", "95% confidence interval")
        stat(r[2], "Missed low / high", "pct_range", f"{new['below']:.0%} / {new['above']:.0%}", "10% each would be ideal")
        cmp = bt.compare_scores(df, df, other_prefix="tb")
        g, (g_lo, g_hi) = cmp["gain"], cmp["ci"]
        stat(r[3], "Against a textbook range", "range_score", f"{abs(g):.0%} {'better' if g > 0 else 'worse'}",
             f"allowing for luck, {g_lo:+.0%} to {g_hi:+.0%}. " + ("A clear difference" if cmp["clear"] else "Too close to call"),
             "The textbook range uses flat volatility and a bell curve, drifting at the stock's past return.")
        st.markdown("**Consistent with the 80% it promises.**" if lo <= .8 <= hi else
                    "**Below the 80% it promises.** The range is too narrow, so real risk is higher than shown." if hi < .8 else
                    "**Above 80%.** The range is wider than it needs to be.")
        fig = go.Figure()
        if many:
            cc = bt.coverage_curve(df)
            fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect", line=dict(color=MUTED, dash="dot", width=1.5), hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=cc["promised"], y=cc["actual"], mode="lines+markers", name="This tool", line=dict(color=BLUE, width=2),
                                     marker=dict(size=9), hovertemplate="caught %{y:.0%}"))
            fig.update_xaxes(title="Range promised", range=[0.1, 1])
            fig.update_yaxes(title="Actually caught", range=[0.1, 1.02])
            show(style(fig, "Does every range keep its promise?", 360, ".0%", ".0%"))
            read_this("on the dotted line, a 50% range catches 50% and a 90% range catches 90%. Below it means overconfident.")
        else:
            d = df.sort_values("end")
            fig.add_trace(go.Bar(x=d["end"], y=np.expm1(d["q90"]) - np.expm1(d["q10"]), base=np.expm1(d["q10"]), marker_color="#cce3fd", name="80% range",
                                 hovertemplate="%{base:.1%} to %{customdata:.1%}", customdata=np.expm1(d["q90"])))
            for flag, n, c, sy in ((1, "Landed inside", BLUE, "circle"), (0, "Missed", ORANGE, "x")):
                q = d[d["inside"] == flag]
                fig.add_trace(go.Scatter(x=q["end"], y=np.expm1(q["actual"]), mode="markers", name=n, marker=dict(size=8, color=c, symbol=sy),
                                         hovertemplate="%{y:+.1%}"))
            show(style(fig, "Every forecast and what happened", 360, "+.0%"))
            read_this("each bar is a range given at the time and the mark is the real result. Bars widen after rough patches.")
        # ---- is the "chance of ending higher" honest?
        label("Is the chance of ending higher honest?", "up_check", heading=True)
        u = bt.up_score(df)
        r = st.columns(3)
        stat(r[0], "It said", "monte_carlo", pct(u["said"], 0), "average chance of ending higher")
        stat(r[1], "It happened", "up_check", pct(u["rose"], 0), f"of the time. Allowing for luck, {u['rose_ci'][0]:.0%} to {u['rose_ci'][1]:.0%}")
        lo_, hi_ = u["gain_ci"]
        stat(r[2], "Against a simple guess", "ci", "Better" if lo_ > 0 else "Worse" if hi_ < 0 else "No clear difference",
             "the guess: how often prices had risen so far", f"Average squared error: {u['brier']:.3f} for the tool, {u['base_brier']:.3f} for the simple guess. Lower is better.")
        if hi_ < 0:
            st.markdown("**The simple guess did better**, so don't read much into the exact percentage.")
        elif lo_ <= 0:
            st.markdown("**It can't be told apart from a simple guess.** That's normal: direction is the hard part, and the range is what this tool is for.")
        if many:
            c1, c2 = st.columns(2, gap="large")
            uc, pb = bt.up_curve(df), bt.pit_bars(df)
            with c1:
                fig = go.Figure()
                ax = [min(uc["said"].min(), uc["lo"].min()) - .03, max(uc["said"].max(), uc["hi"].max()) + .03]
                fig.add_trace(go.Scatter(x=ax, y=ax, mode="lines", name="Perfect", line=dict(color=MUTED, dash="dot", width=1.5), hoverinfo="skip"))
                fig.add_trace(go.Scatter(x=uc["said"], y=uc["rose"], mode="markers", name="This tool", marker=dict(size=10, color=BLUE),
                                         error_y=dict(type="data", symmetric=False, array=uc["hi"] - uc["rose"], arrayminus=uc["rose"] - uc["lo"], color=BLUE, thickness=1.5),
                                         customdata=uc["tests"], hovertemplate="said %{x:.0%}, rose %{y:.0%}<br>%{customdata} tests<extra></extra>"))
                fig.update_xaxes(title="Chance it gave", range=ax)
                fig.update_yaxes(title="How often it rose", range=ax)
                fig = style(fig, "When it gave a chance, how often did it happen?", 330, ".0%", ".0%")
                fig.update_layout(hovermode="closest")
                show(fig, f"It gave an average chance of {u['said']:.0%} and prices rose {u['rose']:.0%} of the time.")
                read_this("dots on the dotted line are honest. The bars show how much luck could move each dot.")
            with c2:
                fig = go.Figure(go.Bar(x=pb["slot"], y=pb["share"], marker_color=BLUE, width=0.8, hovertemplate="%{y:.1%} of results<extra></extra>"))
                fig.add_hline(y=.1, line=dict(color=MUTED, dash="dot", width=1.5))
                fig.update_xaxes(title="Bottom tenth of the forecast to the top tenth", dtick=1)
                show(style(fig, "Where in the forecast did prices land?", 330, ".0%", legend=False), bt.pit_reading(df))
                with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
                    st.caption(f"{bt.pit_reading(df)} Every bar would sit on the dotted line in a perfect forecast.", width="content")
                    info("landing")
        else:
            st.caption("The 50-stock test adds two charts here. One stock has too few forecasts to draw them.")
    label("What it would have said about today", "lookahead", heading=True)
    tm = bt.time_machine(s.prices, s.market, s.rates, s.earnings, cfg=cfg)
    if tm.empty:
        st.caption("Not enough history.")
    else:
        fig = go.Figure()
        for k, x in tm.iterrows():
            fig.add_trace(go.Scatter(x=[x["Range low"], x["Range high"]], y=[x["When"]] * 2, mode="lines", line=dict(color="#9dc8f7", width=12),
                                     name="80% range", legendgroup="r", showlegend=k == 0, hovertemplate="$%{x:,.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=tm["Price then"], y=tm["When"], mode="markers", name="Price then",
                                 marker=dict(size=11, color="white", line=dict(color=INK, width=2)), hovertemplate="then $%{x:,.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=tm["Price now"], y=tm["When"], mode="markers", name="Price now", marker=dict(size=12, color=ORANGE, symbol="diamond"),
                                 hovertemplate="now $%{x:,.2f}<extra></extra>"))
        fig = style(fig, "", 230, xfmt="$,.0f")
        fig.update_layout(hovermode="closest", margin=dict(t=40))
        fig.update_yaxes(range=[-0.6, len(tm) - 0.4])
        show(fig)
        with st.expander("The numbers"):
            tt = tm.assign(Date=tm["Date"].dt.strftime("%b %d, %Y"), **{"Inside range": np.where(tm["Inside range"], "Yes", "No")}).set_index("When")
            st.dataframe(tt.style.format({c: "{:,.2f}" for c in ("Price then", "Range low", "Range middle", "Range high", "Price now")}
                                         | {"Stock return": "{:+.1%}", "Index return": "{:+.1%}"}))
        st.caption("Uses only what was known on each date. Past prices are adjusted for later splits and dividends. Three dates are an illustration; the score above is the evidence.")

# ================================================================== against the index
with t_idx:
    label(f"{s.ticker} or {index}?", "benchmark", heading=True)
    d = bt.versus_index(s.prices, s.market, s.rates).set_index("Period")
    st.dataframe(d.style.format({c: "{:.2f}" if "Sharpe" in c else (lambda v: f"{v * 100:+.1f} pts") if c == "Difference" else "{:+.1%}" for c in d}))
    terms(("Total return", "total_return"), ("Worst drop", "drawdown"), ("Sharpe", "sharpe"))
    w = pd.concat([s.prices, s.market], axis=1, join="inner").dropna().iloc[-1261:]
    rs = s.rates.loc[w.index[0]:] if s.rates is not None else []
    at = risk.attribution(w.iloc[:, 0], w.iloc[:, 1], float(rs.mean()) if len(rs) else s.rate)
    label("Where the return came from", "alpha", heading=True)
    r = st.columns(4)
    stat(r[0], "Average per year", None, pct(at["total"], sign=True), f"last {at['weeks'] / 52:.0f} years")
    stat(r[1], "A safe bond", "rf", pct(at["from_cash"], sign=True), "what you'd earn with no stock risk")
    stat(r[2], "Moving with the market", "beta", pct(at["from_market"], sign=True), f"beta {at['beta']:.2f}")
    stat(r[3], "The stock itself", "alpha", pct(at["alpha"], sign=True), "bigger than luck usually explains" if abs(at["alpha_t"]) >= 2 else "can't be told apart from luck",
         f"Its t-stat is {at['alpha_t']:.1f}. Above 2 or below -2 is the usual bar.")

# ================================================================== weak spots
with t_weak:
    if df is not None:
        label("Where the assumptions break", "volatility", heading=True)
        ws = learn.weak_spots(df, 20 if many else 8)
        if len(ws):
            x = ws.loc[ws["Landed inside"].idxmin()]
            st.markdown(f"Weakest: **{x['Condition'].lower()}**, where {x['Landed inside']:.0%} landed inside ({int(x['Tests'])} tests).")
            st.dataframe(ws.set_index("Condition").style.format({"Landed inside": "{:.0%}", "Fell below": "{:.0%}", "Rose above": "{:.0%}"}),
                         height=35 * (len(ws) + 1) + 3)
            if not many:
                st.caption("These are small samples for one stock. The 50-stock test gives a clearer picture.")

# ================================================================== learning
with t_learn:
    label("Learning from wrong calls", "oos", heading=True)
    lr = None
    if not many or df is None:
        st.info("Choose **All 50 stocks** and run the test. One stock doesn't have enough past calls to learn from.")
    else:
        try:
            lr, lc = learn.learn_range(df), learn.learn_calls(df, hh)
        except ValueError as e:
            st.info(f"Skipped: {e}.")
    if lr:
        st.markdown(f"It learns from tests up to **{lr['train']['end'].max():%b %Y}** and is judged only on tests from "
                    f"**{lr['test']['asof'].min():%b %Y}** onward, which it has never seen.")
        b0, a0 = lr["before"], lr["after"]
        st.markdown("**Can it fix its range?**")
        r = st.columns(3)
        stat(r[0], "Correction it learned", None, f"{lr['scale_tested']:.2f}x", "as wide as before")
        stat(r[1], "Landed inside, newer data", "accuracy", f"{b0['coverage']:.0%} → {a0['coverage']:.0%}", "before and after")
        stat(r[2], "Range score, newer data", "range_score", f"{b0['score']:.3f} → {a0['score']:.3f}", f"lower is better. Allowing for luck, {lr['gain']['ci'][0]:+.0%} to {lr['gain']['ci'][1]:+.0%} better")
        if hh == 21:
            st.session_state.setdefault("learned", {})[(s.sample, "INDEX" if s.sample else "SPY", loaders.formula_id(cfg))] = lr["scale_today"]
        if lr["helped"]:
            st.success(f"It helped on data it hadn't seen, so Forecast now uses a {lr['scale_today']:.2f}x correction." if hh == 21 else
                       "It helped on data it hadn't seen. Forecast uses the correction from the 1-month test, which has the most data.")
        else:
            st.info("It didn't help by more than luck could explain on data it hadn't seen, so the forecast stays as it was.")
        st.markdown("**Can it pick stocks that beat the index?**")
        ci = lc["learned"]["ci"]
        r = st.columns(3)
        stat(r[0], "Fixed momentum rule", "momentum", pct(lc["rule"]["accuracy"], 0), "of calls were right")
        stat(r[1], "After learning", "oos", pct(lc["learned"]["accuracy"], 0), f"of {lc['n']:,} calls were right")
        stat(r[2], "Allowing for luck", "ci", f"{ci[0]:.0%} to {ci[1]:.0%}", "above 50% is rare, so look for a flaw" if ci[0] > .5 else "no better than a coin flip" if ci[1] >= .5 else "worse than a coin flip")
        pf = lc["portfolio"]
        gr = pf["growth"] * 10_000
        fig = go.Figure()
        for n, nm, c in (("Calls", "Stocks it picked", BLUE), ("Index", "Index", ORANGE), ("All stocks", "All 50 equally", AQUA)):
            fig.add_trace(go.Scatter(x=gr.index, y=gr[n], name=nm, line=dict(color=c, width=2), hovertemplate="$%{y:,.0f}"))
        show(style(fig, "$10,000 following its picks, newer data only, after 0.1% trading costs", 340, "$,.0f"))
        st.dataframe(pf["stats"].rename(index={"Calls": "Stocks it picked", "All stocks": "All 50 equally"})
                     .style.format({"Return per year": "{:+.1%}", "Volatility": "{:.1%}", "Worst drop": "{:.1%}"}))
        with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
            st.caption(f"Compare with all 50, not just the index: today's biggest companies are past winners. T-stat against all 50: {pf['t_vs_all']:.1f}. "
                       "Below about 2, assume luck.", width="content")
            info("survivor")
        with st.expander("What it learned"):
            st.dataframe(lc["weights"].rename("Weight").to_frame().style.format("{:+.2f}"))
            st.caption("Positive means a higher value made beating the index more likely in the older data.")
