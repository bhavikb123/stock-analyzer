"""Scorecard: the user decides which qualities matter and how much."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import scorecard as sc
from stockapp.tickers import TOP_50
from stockapp.weights import round_100
from ui import BLUE, GREY, INK, held_key, label, ok, pct, show, split_100, stat, style, table, times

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
group = sc.group_of(s.company)
like = {sc.BANKS: "banks", sc.INSURERS: "insurers", sc.ALL: "companies"}.get(group, f"{group.lower()} companies")       # who it's compared with
N = len(sc.STYLES)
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
        f"{sc.HIGH} or more, but only {agree or 'none'} of the {N} styles {'does' if agree == 1 else 'do'} the same, and it takes {sc.AGREE}".replace("only none", "none")}[word]
standard_mix = match == "Balanced" and not own
head = f"{score:.0f} / 100 · {word}" if standard_mix else f"{score:.0f} your way, {others['Balanced']:.0f} {'on the default scale' if own else 'with the default weights'} · {word}"

box = st.container()                    # the score stays in view on a phone for as long as this box is on screen
with box.container(key="score_top"):
    stat(st.container(), f"How {s.name} scores", "scorecard", head, f"{RULE}.{' It sits right on the line, so a small change could move it.' if abs(score - sc.HIGH) < 1 and not weak else ''} {'Uses the default weights' if match == 'Balanced' else f'Uses the {match} weights' if match else 'Uses your own weights'}{' and your own scale' if own else ''}. Not a view on whether to buy.", big=True)
if weak:
    box.markdown(f":orange[:material/warning:] **Weak spot{'s' if len(weak) > 1 else ''}:** " + ", ".join(f"{f} scores {standard[f]:.0f}" for f in weak)
                 + f". Anything under {sc.WEAK} is a weak spot, and {'neither your weights nor your scale' if own else 'your weights'} can{'' if own else "'t"} hide it.")
left, right = box.columns([2, 3], gap="large")
with left:
    label("What matters to you?", "scorecard", heading=True)
    st.caption("Think of it as splitting \\$100, so it always adds up to 100%. Give one quality all of it if you like. The sliders you've already set stay put for as long as they can.")
    st.markdown("**Start from an investing style**")
    with st.container(horizontal=True, gap="xsmall"):
        for n in sc.STYLES:
            st.button(n, key=f"style_{n}", help=sc.STYLE_NOTES[n], on_click=apply_style, args=(n,), type="primary" if n == match else "secondary", width="content")
    st.caption(f"**{match}:** {sc.STYLE_NOTES[match]}" if match else "**Custom:** your own mix of weights.")
    split_100(KEYS, sc.STYLES["Balanced"], sc.FACTORS)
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
                   "Its weight is shared among the others.")
    thin = metrics.groupby("factor")["score"].agg(["count", "size"])
    for f in thin.index[(thin["count"] == 1) & (thin["size"] > 1)]:
        gone = [sc.name_in_text(x.label) for x in metrics[metrics["factor"] == f].itertuples() if not ok(x.score)]
        st.caption(f"**{f}** rests on one number here, because Yahoo doesn't have its {' or '.join(gone)}.")
    if (odd := sc.ODD_ONES.get(s.company.get("industry"))):
        st.caption(f"**Compared with all {like}.** {odd}")
    if s.is_bank:
        st.caption("**Canadian banks and insurers** get no score for financial strength. Their accounts count assets and capital differently from US ones, so the comparison wouldn't be fair. The Financials page shows their equity cushion." if s.company.get("report_currency") == "CAD" else
                   "**Banks and insurers** get one test of financial strength, the equity cushion. Yahoo doesn't have their bad loans or official capital ratio, so read this score as less complete.")
    lo, hi = min(others.values()), max(others.values())
    label("**How much does the score depend on your weights?**", "scorecard")
    split = f"{agree} of the {N} styles score{'s' * (agree == 1)} it {sc.HIGH} or more"
    near = round(hi) - round(lo) <= 10
    st.markdown(f"The {N} styles give it **{lo:.0f} to {hi:.0f}**" + (" on the default scale. " if own else ". ")
                + (f"**{'All' if agree else 'None'} of the {N} styles score it {sc.HIGH} or more**" + (", so the weights don't change the answer much." if hi - lo < 20 else ", but the scores are far apart, so it depends on what you want from a stock." if agree else ", so it isn't a high match for any of them.")
                   if agree in (0, N) else f"**{split}**. The scores are close, so the styles nearly agree. It just sits near the line." if near else
                   f"**{split}**, so the answer depends on what you want from a stock.")
                + (f" Your {score:.0f} is higher than any of them, so it comes from your mix more than from the company." if round(score) > round(hi) else ""))
    table(pd.DataFrame({"Score": [f"{v:.0f}" for v in others.values()], f"{sc.HIGH} or more?": ["Yes" if round(v) >= sc.HIGH else "No" for v in others.values()]}, index=pd.Index(others, name="Style")))
    with st.expander("Why these default weights?"):
        st.markdown("The qualities that paid best for the risk they took count most. We checked US stocks from July 1963 to October 2026.")
        for f, w in sorted(sc.STYLES["Balanced"].items(), key=lambda x: -x[1]):
            st.markdown(f"**{f}, {w}%.** {sc.WHY[f]}")
        st.caption("\"Extra\" means a year, for the top fifth of stocks on that quality, beyond what their market risk explains, before trading costs. "
                   "With hindsight the best mix put about a third in profitability and a third in momentum. We went about halfway from equal shares to that, because the past flatters its own winners, and gave Income less. "
                   "Per unit of risk, these weights did about 9% better than equal ones, so they help a little and guarantee nothing. "
                   "Prices: [Ken French's data library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html).")
        st.caption("The other styles follow what big index makers look at: [S&P's growth and value indexes](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-us-style.pdf), "
                   "[S&P's quality index](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-quality-indices.pdf), and [a well-known study](https://alphaarchitect.com/quantitative-momentum-research-price-and-earnings-momentum/) that found rising prices work best together with rising profit. The exact percentages are our judgement.")

t1, t2, t3 = st.tabs(["What's behind the score", "Compare companies", "What counts as good"])
with t1:
    seen = metrics.copy()
    fmt = {"%": pct, "x": times, "n": lambda v: f"{v:.2f}" if ok(v) else "n/a"}
    for f in sc.FACTORS:
        rows = seen[seen["factor"] == f]
        if rows.empty:
            continue
        name, *cells = st.container(key=f"twoup_part_{f.replace(' ', '_')}").columns([1.25, 1, 1, 1])
        name.html(f"<div class='part'>{f}<span>{sc.FACTORS[f]}</span></div>")
        for x, col in zip(rows.itertuples(), cells):
            v = "Loss expected" if x.key == "pe_fwd" and x.value == float("inf") else "Negative" if x.value == float("inf") else "Now a loss" if x.value == float("-inf") else fmt[x.unit](x.value)
            stat(col, x.label, x.term, v, (f"scores {x.score:.0f}" + (". Below 0 means more cash than debt" if x.key == "net_debt" and x.value < 0 else "")) if ok(x.score) else "no data, left out")
    with st.expander("How this is calculated"):
        st.markdown("**1. Score each number.** The middle company in the group scores 50. Beating 9 in 10 of them scores 100, and losing to 9 in 10 scores 0. The group is its sector for value, growth, profitability and financial strength, and the whole S&P 500 for the rest. In between it's a straight line. You can change those numbers under \"What counts as good\".")
        one = next((x for x in metrics.itertuples() if ok(x.score) and x.unit == "%" and 0 < x.score < 100), None)
        if one is not None:
            ends = loaders.scale(group).loc[one.key]
            fig = go.Figure(go.Scatter(x=[ends[c] / 100 for c in sc.ENDS], y=[0, 50, 100], mode="lines+markers", line=dict(color=GREY, width=4), marker_size=10, hoverinfo="skip"))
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
        st.markdown(f"**3. Give it a word.** {sc.HIGH} or more is a high match, and {sc.PARTIAL} to {sc.HIGH - 1} is a partial match. A quality under {sc.WEAK} is a weak spot, because that's close to the worst of its group. "
                    "A company with one is never called a high match, whatever your weights. "
                    f"At least {sc.AGREE} of the {N} styles must score it {sc.HIGH} or more too, so one kind mix can't make a company look better than it is. A low dividend isn't a weak spot, because many strong companies choose not to pay one.")
        st.caption("Anything that can't be measured drops out and its weight is shared. Banks and insurers use return on equity, price to book and the equity cushion in place of ROIC, cash flow and debt ratios. "
                   f"We checked the words on 487 S&P 500 companies: with the default weights 23 in 100 score {sc.HIGH} or more, and 17 in 100 are a high match. Putting all the weight on each company's best quality still leaves it at 17 in 100.")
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
        for tk, (nm, g, v) in got.items():
            bank = g in (sc.BANKS, sc.INSURERS)
            fs = sc.factor_scores(sc.score_metrics(v, bank, loaders.scale(g)))
            total, said, bad, _ = sc.judge(fs, W, sc.factor_scores(sc.score_metrics(v, bank, sc.default_scale(g))) if own else None)
            rows[tk] = {"Company": nm, "Score": total, "Match": said.split()[0] if ok(total) else "n/a", "Weak spots": ", ".join(bad) or "None", **fs.to_dict()}
        tab = pd.DataFrame(rows).T
        nums = ["Score", *sc.FACTORS]
        tab[nums] = tab[nums].apply(pd.to_numeric)
        tab = tab.sort_values("Score", ascending=False)
        tab.insert(0, "Rank", range(1, len(tab) + 1))
        st.dataframe(tab, height=min(35 * len(tab) + 38, 560), column_config={
            "Score": st.column_config.ProgressColumn("Score", format="%.0f", min_value=0, max_value=100)}
            | {c: st.column_config.NumberColumn(c, format="%.0f") for c in nums[1:]})
        st.caption(f"Each company is compared with its own sector. One can score {sc.HIGH} or more and still be a partial match, if one of its qualities is under {sc.WEAK} or fewer than {sc.AGREE} of the {N} styles score it that high.")
        if s.ticker in tab.index and len(tab) > 1:
            st.markdown(f"**{s.name}** ranks **{tab.loc[s.ticker, 'Rank']} of {len(tab)}** with {'the default' if match == 'Balanced' else 'these'} weights.")
        gone = [t for t in ask[1] if t not in got]
        if gone:
            st.caption(f"Yahoo Finance didn't return {', '.join(gone)}. Press \"Rank them\" to try again.")
with t3:
    a, b, c = (loaders.scale(group).loc["rev_cagr", x] for x in sc.ENDS)
    st.markdown(f"These numbers come from {sc.GOOD['companies']} real S&P 500 companies, not from rules of thumb. The **middle** company scores 50. One that **beats 9 in 10** of the others scores 100, and one that **loses to 9 in 10** scores 0.")
    st.caption(f"Value, growth, profitability and financial strength are compared with {'other ' if group != sc.ALL else ''}{like}{' in the S&P 500' if group != sc.ALL else ''} ({sc.GOOD['groups'][group]['n']} of them), because what's normal depends on the business. "
               f"For example, sales growth over 3 years scores 0 at {a:.0f}%, 50 at {b:.0f}% and 100 at {c:.0f}% here. Momentum, stability and income are compared with every company, because a fall hurts just as much in any sector.")
    edit = f"scale_edit_{group}"
    if edit not in st.session_state:            # arriving on the page, or a company from another sector: start from the last edits
        st.session_state["scale_base"] = loaders.scale(group)

    def take_scale():
        """Runs before the page redraws, so the score at the top already uses the new numbers."""
        t, own = st.session_state["scale_base"], {k: dict(v) for k, v in st.session_state.get("scale_own", {}).items()}
        normal = sc.default_scale(group)
        for row, change in st.session_state[edit]["edited_rows"].items():
            for col, x in change.items():
                key = t.index[int(row)]
                own.setdefault(key, {})[col] = float("nan") if x is None else float(x)
                if own[key][col] == normal.loc[key, col]:
                    del own[key][col]
        st.session_state["scale_own"] = {k: v for k, v in own.items() if v}
    rows = [m.key for m in sc.METRICS if m.who != ("company" if s.is_bank else "bank")]
    st.session_state["scale_base"] = st.session_state["scale_base"].loc[[k for k in rows if k in st.session_state["scale_base"].index]]
    st.data_editor(st.session_state["scale_base"], key=edit, hide_index=True, disabled=["Quality", "Metric", "Unit"], on_change=take_scale, height="content")
    wrong = [sc.name_in_text(x.label) for x in metrics.itertuples() if ok(x.value) and not ok(x.score)]
    if wrong:
        st.caption(f":orange[:material/warning:] Left out: {', '.join(wrong)}. The three numbers have to go steadily up or steadily down.")

    def reset_scale():
        for k in [k for k in st.session_state if str(k).startswith("scale_")]:
            del st.session_state[k]
    st.button("Reset to the default numbers", on_click=reset_scale)
    st.caption(f"Double-click a number to change it. Your number is then used for every company. Weak spots and the {N} styles keep using the default ones, so a kinder scale can't make a company a high match by itself. "
               f"The numbers are from {pd.Timestamp(sc.GOOD['asof']):%B %Y}. They say what's normal today, which isn't always healthy. A sector where everyone is struggling still has a middle company.")
