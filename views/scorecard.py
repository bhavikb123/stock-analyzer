"""Scorecard: the user decides which qualities matter and how much."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import scorecard as sc
from stockapp.tickers import TOP_50
from stockapp.weights import round_100
from ui import BLUE, GREY, INK, esc, label, ok, pct, read_this, show, split_100, stat, style, times

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()


def apply_style(name):
    for f, w in sc.STYLES[name].items():
        st.session_state[f"keep_w_{f}"] = w


W = loaders.weights()
left, right = st.columns([2, 3], gap="large")
with left:
    label("What matters to you?", "scorecard", heading=True)
    st.caption("Think of it as splitting \\$100. Giving more to one quality takes from the others, so it always adds up to 100%.")
    match = next((n for n, w in sc.STYLES.items() if w == W), None)
    st.markdown("**Start from an investing style**")
    with st.container(horizontal=True, gap="xsmall"):
        for n in sc.STYLES:
            st.button(n, key=f"style_{n}", help=sc.STYLE_NOTES[n], on_click=apply_style, args=(n,), type="primary" if n == match else "secondary", width="content")
    st.caption(f"**{match}:** {sc.STYLE_NOTES[match]}" if match else "**Custom:** your own mix of weights.")
    split_100({f: f"w_{f}" for f in sc.FACTORS}, sc.STYLES["Balanced"], sc.FACTORS, cap=sc.MAX_WEIGHT)
    st.caption(f"**Why stop at {sc.MAX_WEIGHT}%?** So one or two good qualities can't carry a weak company.")
W = loaders.weights()
metrics = loaders.rate_stock(s)
factors = sc.factor_scores(metrics)
score, share = sc.total(factors, W)
shown = round_100(share.to_dict())      # after anything unmeasured drops out
others = {n: sc.total(factors, w)[0] for n, w in sc.STYLES.items()}
with right:
    if not ok(score):
        st.info("Give at least one quality some weight to get a score.")
        st.stop()
    weak = sc.weak_spots(factors)
    word = sc.verdict(score, weak)
    stat(st.container(), f"{s.name} against your weights", "scorecard", f"{score:.0f} / 100", f"{word} with your {match or 'custom'} weights. Not a view on whether to buy.", big=True)
    if weak:
        st.markdown(f":orange[:material/warning:] **Weak spot{'s' if len(weak) > 1 else ''}:** " + ", ".join(f"{f} scores {factors[f]:.0f}" for f in weak)
                    + ". Your weights can't hide this." + (" So it isn't called a high match." if round(score) >= 65 else ""))
    d = pd.DataFrame({"score": factors, "share": share}).iloc[::-1]
    fig = go.Figure(go.Bar(y=d.index, x=d["score"].fillna(0), orientation="h", width=0.55,
                           marker_color=[BLUE if w > 0 else GREY for w in d["share"]],
                           text=["not measured" if pd.isna(v) else f"{v:.0f}" for v in d["score"]], textposition="outside", cliponaxis=False,
                           customdata=[f"counts for {shown[f]}%" for f in d.index], hovertemplate="%{x:.0f} out of 100<br>%{customdata}<extra></extra>"))
    fig.update_xaxes(range=[0, 112], tickvals=[0, 25, 50, 75, 100], showgrid=True)
    fig = style(fig, "Score by quality", 330, legend=False, ygrid=False)
    fig.update_layout(hovermode="closest")
    show(fig)
    read_this("longer bars are stronger. Grey ones don't count because you gave them no weight.")
    un = [f for f in factors.index if pd.isna(factors[f])]
    if un:
        st.caption(f"Not measured for this company: {', '.join(un).lower()}. "
                   + ("Debt ratios don't apply to banks and insurers. " if s.is_bank else "") + "Its weight is shared among the others.")
    lo, hi = min(others.values()), max(others.values())
    label("**How much does the score depend on your weights?**", "scorecard")
    st.markdown(f"Other investors would give it **{lo:.0f} to {hi:.0f}**."
                + (f" Your {score:.0f} is higher than any of them, so it comes from your mix more than from the company." if round(score) > round(hi) else
                   " That's a wide gap, so the answer depends on what you want from a stock." if hi - lo >= 20 else " That's a narrow gap, so the weights don't change the answer much."))
    st.dataframe(pd.DataFrame({n: [f"{v:.0f}"] for n, v in others.items()}, index=["Score"]))

t1, t2, t3 = st.tabs(["What's behind the score", "Compare companies", "What counts as good"])
with t1:
    seen = metrics.copy()
    fmt = {"%": pct, "x": times, "n": lambda v: f"{v:.2f}" if ok(v) else "n/a"}
    for f in sc.FACTORS:
        rows = seen[seen["factor"] == f]
        if rows.empty:
            continue
        st.markdown(f"**{f}**  \n:gray[{sc.FACTORS[f]}]")
        for x, col in zip(rows.itertuples(), st.columns(4)):
            v = "Loss expected" if x.key == "pe_fwd" and x.value == float("inf") else "Negative" if x.value == float("inf") else fmt[x.unit](x.value)
            stat(col, x.label, x.term, v, f"scores {x.score:.0f}" if ok(x.score) else "no data, left out")
    with st.expander("How this is calculated"):
        st.markdown("**1. Score each number.** It gets 0 to 100 on a straight line between a weak value and a strong one. You can change those under \"What counts as good\".")
        one = next((x for x in metrics.itertuples() if ok(x.score) and x.unit == "%" and 0 < x.score < 100), None)
        if one is not None:
            ends = loaders.scale().loc[one.key]
            fig = go.Figure(go.Scatter(x=[ends["Scores 0"] / 100, ends["Scores 100"] / 100], y=[0, 100], mode="lines+markers", line=dict(color=GREY, width=4), marker_size=10, hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=[one.value], y=[one.score], mode="markers+text", marker=dict(size=16, color=BLUE), text=[f"{s.ticker}: {one.value:.1%} scores {one.score:.0f}"],
                                     textposition="bottom right" if one.score < 60 else "top left", textfont=dict(color=INK, size=13), hoverinfo="skip"))
            fig.update_layout(hovermode=False)
            fig.update_yaxes(title="Score", range=[-8, 108])
            show(style(fig, f"Example: {one.label.lower()}", 270, None, ".0%", legend=False))
        st.markdown("**2. Average the numbers in each quality, then use your weights.**")
        pts = sc.points(factors, share).iloc[::-1]
        fig = go.Figure(go.Bar(y=pts.index, x=pts["points"], orientation="h", width=.55, marker_color=BLUE, text=[f"{r.score:.0f} × {r.weight:g}% = {r.points:.1f}" for r in pts.itertuples()],
                               textposition="outside", cliponaxis=False, hoverinfo="skip"))
        fig.update_xaxes(visible=False, range=[0, max(pts["points"].max(), 1) * 1.7])
        show(style(fig, f"Score × weight = points, adding up to {pts['points'].sum():.1f}", 90 + 34 * len(pts), legend=False, ygrid=False))
        st.markdown(f"**3. Give it a word.** 65 or more is a high match, and 45 to 64 is a partial match. A quality scoring under {sc.WEAK} is a weak spot, and a company with one is never called a high match. "
                    "A low dividend isn't a weak spot, because many strong companies choose not to pay one.")
        st.caption("Anything that can't be measured drops out and its weight is shared. Banks and insurers use return on equity and price to book in place of ROIC, cash flow and debt ratios.")
with t2:
    st.markdown("Rank other companies with the same weights.")
    who = st.segmented_control("Compare with", ["Its peers", "All 50 companies"], default="Its peers", required=True, label_visibility="collapsed")
    key = (s.sample, s.ticker if who == "Its peers" else "all")
    if st.button("Rank them", type="primary"):
        st.session_state["ranked"] = key
    if st.session_state.get("ranked") != key:
        st.caption("The first run downloads each company, which takes a few minutes for all 50. After that, changing weights is instant.")
    else:
        pool = loaders.peer_list(s) if who == "Its peers" else list(loaders.sample_data()["company"]) if s.sample else TOP_50
        got = loaders.measure_many(s.sample, tuple(dict.fromkeys([s.ticker, *pool])), str(s.asof))
        rows = {}
        for tk, (nm, bank, v) in got.items():
            fs = sc.factor_scores(sc.score_metrics(v, bank, loaders.scale()))
            rows[tk] = {"Company": nm, "Your score": sc.total(fs, W)[0], **fs.to_dict()}
        tab = pd.DataFrame(rows).T
        nums = [c for c in tab if c != "Company"]
        tab[nums] = tab[nums].apply(pd.to_numeric)
        tab = tab.sort_values("Your score", ascending=False)
        tab.insert(0, "Rank", range(1, len(tab) + 1))
        st.dataframe(tab, height=min(35 * len(tab) + 38, 560), column_config={
            "Your score": st.column_config.ProgressColumn("Your score", format="%.0f", min_value=0, max_value=100)}
            | {c: st.column_config.NumberColumn(c, format="%.0f") for c in nums[1:]})
        if s.ticker in tab.index:
            st.markdown(f"**{s.name}** ranks **{tab.loc[s.ticker, 'Rank']} of {len(tab)}** with your weights.")
        if len(got) < len(pool):
            st.caption("Companies Yahoo Finance didn't return are left out.")
with t3:
    st.markdown("Each metric scores 0 to 100 on a straight line between these two values. Double-click a number to change it.")
    if "scale_edit" not in st.session_state:            # arriving on the page: start from the last edits
        st.session_state["scale_base"] = loaders.scale()
    st.session_state["scale_table"] = st.data_editor(st.session_state["scale_base"], key="scale_edit", hide_index=True, disabled=["Quality", "Metric", "Unit"],
                                                     height=35 * (len(sc.METRICS) + 1) + 3)

    def reset_scale():
        for k in ("scale_table", "scale_base", "scale_edit"):
            st.session_state.pop(k, None)
    st.button("Reset to the starting values", on_click=reset_scale)
    st.caption("The starting values are rules of thumb. A normal margin or P/E varies a lot by industry, so compare similar companies "
               "or adjust these for the industry you're looking at.")
