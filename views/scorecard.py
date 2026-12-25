"""Scorecard: the user decides which qualities matter and how much."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import scorecard as sc
from stockapp.tickers import TOP_50
from stockapp.weights import round_100
from ui import BLUE, GREY, INK, esc, held_key, label, ok, pct, show, split_100, stat, style, times

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()


def apply_style(name):
    for f, w in sc.STYLES[name].items():
        st.session_state[f"keep_w_{f}"] = w
    st.session_state.pop(held_key(KEYS), None)


KEYS = {f: f"w_{f}" for f in sc.FACTORS}
W = loaders.weights()
match = next((n for n, w in sc.STYLES.items() if w == W), None)
metrics = loaders.rate_stock(s)
factors = sc.factor_scores(metrics)
own = loaders.own_scale()
standard = sc.factor_scores(loaders.rate_stock(s, True)) if own else factors        # weak spots and styles are always judged on our scale
score, share = sc.total(factors, W)
shown = round_100(share.to_dict())      # after anything unmeasured drops out
others = sc.styles(standard)
if not ok(score):
    st.info("There isn't enough data to score this company right now.")
    st.stop()
_, word, weak, agree = loaders.judge(s)
RULE = {"High match": f"{sc.HIGH} or more, with no weak spot", "Low match": f"Under {sc.PARTIAL}",
        "Partial match": f"Between {sc.PARTIAL} and {sc.HIGH - 1}" if round(score) < sc.HIGH else f"{sc.HIGH} or more, but it has a weak spot" if weak else
        f"{sc.HIGH} or more, but only {agree} of the 6 investing styles {'agrees' if agree == 1 else 'agree'}" if agree else f"{sc.HIGH} or more, but none of the 6 investing styles agree"}[word]
beside = "" if match == "Balanced" and not own else f" <span class='sub' style='white-space:nowrap'>{'The standard scale' if own else 'Balanced'} gives {others['Balanced']:.0f}</span>"

box = st.container()                    # the score stays in view on a phone for as long as this box is on screen
with box.container(key="score_top"):
    stat(st.container(), f"{s.name} against your weights", "scorecard", f"{score:.0f} / 100 · {word}{beside}", f"{RULE}. Uses your {match or 'custom'} weights{' and your own scale' if own else ''}. Not a view on whether to buy.", big=True)
if weak:
    box.markdown(f":orange[:material/warning:] **Weak spot{'s' if len(weak) > 1 else ''}:** " + ", ".join(f"{f} scores {standard[f]:.0f}" for f in weak)
                 + f". Anything under {sc.WEAK} is a weak spot, and {'neither your weights nor your scale' if own else 'your weights'} can{'' if own else "'t"} hide it.")
left, right = box.columns([2, 3], gap="large")
with left:
    label("What matters to you?", "scorecard", heading=True)
    st.caption("Think of it as splitting \\$100, so it always adds up to 100%. The sliders you've already set stay put, unless the rest can't reach 100% without them.")
    st.markdown("**Start from an investing style**")
    with st.container(horizontal=True, gap="xsmall"):
        for n in sc.STYLES:
            st.button(n, key=f"style_{n}", help=sc.STYLE_NOTES[n], on_click=apply_style, args=(n,), type="primary" if n == match else "secondary", width="content")
    st.caption(f"**{match}:** {sc.STYLE_NOTES[match]}" if match else "**Custom:** your own mix of weights.")
    split_100(KEYS, sc.STYLES["Balanced"], sc.FACTORS, cap=sc.MAX_WEIGHT)
    st.caption(f"**Why stop at {sc.MAX_WEIGHT}%?** So one or two good qualities can't carry a weak company. For the same reason, your own mix is only a high match if at least {sc.AGREE} of the 6 styles agree.")
with right:
    d = pd.DataFrame({"score": factors, "share": share}).iloc[::-1]
    fig = go.Figure(go.Bar(y=d.index, x=d["score"].fillna(0), orientation="h", width=0.55,
                           marker_color=[BLUE if w > 0 else GREY for w in d["share"]],
                           text=["not measured" if pd.isna(v) else f"{v:.0f}" for v in d["score"]], textposition="outside", cliponaxis=False,
                           customdata=[f"counts for {shown[f]}%" for f in d.index], hovertemplate="%{x:.0f} out of 100<br>%{customdata}<extra></extra>"))
    fig.update_xaxes(range=[0, 112], tickvals=[0, 25, 50, 75, 100], showgrid=True)
    fig = style(fig, "Score by quality", 330, legend=False, ygrid=False)
    fig.update_layout(hovermode="closest")
    show(fig)
    if ((share <= 0) & factors.notna()).any():
        st.caption("Grey bars don't count, because you gave them no weight.")
    zero = [x for x in metrics.itertuples() if x.score == 0 and x.factor != "Income" and x.factor not in weak]
    if zero:
        st.caption("**Hidden by the averages:** " + ", ".join(f"{sc.name_in_text(x.label)} scores 0, inside {x.factor.lower()}" for x in zero) + ".")
    un = [f for f in factors.index if pd.isna(factors[f])]
    if un:
        st.caption(f"Not measured for this company: {', '.join(un).lower()}. "
                   f"Its weight is shared among the others, and none goes over {sc.MAX_WEIGHT}%.")
    thin = metrics.groupby("factor")["score"].agg(["count", "size"])
    for f in thin.index[(thin["count"] == 1) & (thin["size"] > 1)]:
        gone = [sc.name_in_text(x.label) for x in metrics[metrics["factor"] == f].itertuples() if not ok(x.score)]
        st.caption(f"**{f}** rests on one number here, because Yahoo doesn't have its {' or '.join(gone)}.")
    if s.is_bank:
        st.caption("**Banks and insurers** get one test of financial strength, the equity cushion. Yahoo doesn't have their bad loans or official capital ratio, so read this score as less complete.")
    lo, hi = min(others.values()), max(others.values())
    label("**How much does the score depend on your weights?**", "scorecard")
    says = {n: sc.verdict(v, weak) for n, v in others.items()}
    counts = [(w, list(says.values()).count(w)) for w in ("High match", "Partial match", "Low match") if w in says.values()]
    split = " and ".join(f"{k}{' of 6 styles' if i == 0 else ''} call{'s' * (k == 1)} it a {w.lower()}" for i, (w, k) in enumerate(counts))
    near = len(counts) > 1 and round(hi) - round(lo) <= 10
    st.markdown(f"Other investors would give it **{lo:.0f} to {hi:.0f}**" + (" on our standard scale. " if own else ". ")
                + (f"All six styles call it a **{counts[0][0].lower()}**" + (", so the weights don't change the answer much." if hi - lo < 20 else ", but the scores are far apart, so it depends on what you want from a stock.")
                   if len(counts) == 1 else f"**{split}**. The scores are close, so the styles nearly agree. It just sits near the line between the two." if near else
                   f"**{split}**, so the answer depends on what you want from a stock.")
                + (f" Your {score:.0f} is higher than any of them, so it comes from your mix more than from the company." if round(score) > round(hi) else ""))
    st.table(pd.DataFrame({"Score": [f"{v:.0f}" for v in others.values()], "Match": [says[n].split()[0] for n in others]}, index=pd.Index(others, name="Style")))

t1, t2, t3 = st.tabs(["What's behind the score", "Compare companies", "What counts as good"])
with t1:
    seen = metrics.copy()
    fmt = {"%": pct, "x": times, "n": lambda v: f"{v:.2f}" if ok(v) else "n/a"}
    for f in sc.FACTORS:
        rows = seen[seen["factor"] == f]
        if rows.empty:
            continue
        st.markdown(f"**{f}**  \n:gray[{sc.FACTORS[f]}]")
        for x, col in zip(rows.itertuples(), st.container(key=f"twoup_{f.replace(' ', '_')}").columns(4)):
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
        st.markdown(f"**3. Give it a word.** {sc.HIGH} or more is a high match, and {sc.PARTIAL} to {sc.HIGH - 1} is a partial match. A quality in the bottom quarter of the scale, under {sc.WEAK}, is a weak spot. "
                    "A company with one is never called a high match, whatever your weights. "
                    f"Your own mix also needs at least {sc.AGREE} of the 6 styles to agree, so an odd mix can't make a company look better than it is. A low dividend isn't a weak spot, because many strong companies choose not to pay one.")
        st.caption("Anything that can't be measured drops out and its weight is shared. Banks and insurers use return on equity, price to book and the equity cushion in place of ROIC, cash flow and debt ratios.")
with t2:
    st.markdown("Rank other companies with the same weights.")
    who = st.segmented_control("Compare with", ["Its peers", "All 50 companies"], default="Its peers", required=True, label_visibility="collapsed")
    key = (s.sample, s.ticker if who == "Its peers" else "all")
    pool = loaders.peer_list(s) if who == "Its peers" else list(loaders.sample_data()["company"]) if s.sample else TOP_50
    ask = (s.sample, tuple(dict.fromkeys([s.ticker, *pool])), str(s.asof))
    if st.button("Rank them", type="primary"):
        if st.session_state.get("ranked") == key and len(loaders.measure_many(*ask)) < len(ask[1]):
            loaders.measure_many.clear(*ask)            # some were missing, so a second press tries those again
        st.session_state["ranked"] = key
    if st.session_state.get("ranked") != key:
        st.caption("The first run downloads each company, which takes a few minutes for all 50. After that, changing weights is instant.")
    else:
        got = loaders.measure_many(*ask)
        rows = {}
        for tk, (nm, bank, v) in got.items():
            fs = sc.factor_scores(sc.score_metrics(v, bank, loaders.scale()))
            total, said, bad, _ = sc.judge(fs, W, sc.factor_scores(sc.score_metrics(v, bank)) if own else None)
            rows[tk] = {"Company": nm, "Your score": total, "Match": said.split()[0] if ok(total) else "n/a", "Weak spots": ", ".join(bad) or "None", **fs.to_dict()}
        tab = pd.DataFrame(rows).T
        nums = ["Your score", *sc.FACTORS]
        tab[nums] = tab[nums].apply(pd.to_numeric)
        tab = tab.sort_values("Your score", ascending=False)
        tab.insert(0, "Rank", range(1, len(tab) + 1))
        st.dataframe(tab, height=min(35 * len(tab) + 38, 560), column_config={
            "Your score": st.column_config.ProgressColumn("Your score", format="%.0f", min_value=0, max_value=100)}
            | {c: st.column_config.NumberColumn(c, format="%.0f") for c in nums[1:]})
        st.caption(f"A company can score {sc.HIGH} or more and still be a partial match, if one of its qualities is under {sc.WEAK}" + ("." if match and not own else f" or fewer than {sc.AGREE} of the 6 styles agree with your mix."))
        if s.ticker in tab.index and len(tab) > 1:
            st.markdown(f"**{s.name}** ranks **{tab.loc[s.ticker, 'Rank']} of {len(tab)}** with your weights.")
        gone = [t for t in ask[1] if t not in got]
        if gone:
            st.caption(f"Yahoo Finance didn't return {', '.join(gone)}. Press \"Rank them\" to try again.")
with t3:
    st.markdown("Each metric scores 0 to 100 on a straight line between these two values. Double-click a number to change it.")
    st.caption("Weak spots and the six styles always use the standard values, so a kinder scale can't make a company a high match by itself.")
    if "scale_edit" not in st.session_state:            # arriving on the page: start from the last edits
        st.session_state["scale_base"] = loaders.scale()

    def take_scale():
        """Runs before the page redraws, so the score at the top already uses the new numbers."""
        t = st.session_state["scale_base"].copy()
        for row, change in st.session_state["scale_edit"]["edited_rows"].items():
            for col, x in change.items():
                t.iloc[int(row), t.columns.get_loc(col)] = float("nan") if x is None else float(x)
        st.session_state["scale_table"] = t
    st.data_editor(st.session_state["scale_base"], key="scale_edit", hide_index=True, disabled=["Quality", "Metric", "Unit"], on_change=take_scale,
                   height=35 * (len(sc.METRICS) + 1) + 3)

    def reset_scale():
        for k in ("scale_table", "scale_base", "scale_edit"):
            st.session_state.pop(k, None)
    st.button("Reset to the starting values", on_click=reset_scale)
    st.caption("The starting values are rules of thumb. A normal margin or P/E varies a lot by industry, so compare similar companies "
               "or adjust these for the industry you're looking at.")
