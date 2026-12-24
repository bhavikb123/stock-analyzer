"""The Practise tab of the Learn page."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import practice
from ui import BLUE, GREY, INK, MUTED, ORANGE, esc, kept, label, pct, read_this, show, stat, style


def _data(sample: bool):
    """(prices by company, index, yields, names)"""
    if sample:
        D = loaders.sample_data()
        return D["prices"], D["market"], D["rates"], {t: c["name"] for t, c in D["company"].items()}
    from stockapp.tickers import NAMES, TOP_50
    return loaders.live_many(tuple(TOP_50)), loaders.live_prices("SPY"), loaders.maybe(loaders.live_rates, False), NAMES


def _earnings(sample, t):
    return loaders.sample_data()["earnings"][t] if sample else loaders.maybe(loaders.live_earnings, t)


def draw():
    S = st.session_state
    sample = kept("sample", False)
    if S.get("pr_sample") != sample:                 # real and invented companies don't share a score
        S["pr_sample"], S["pr_done"], S["pr_round"], S["pr_result"] = sample, [], None, None

    def deal(first=False):
        S["pr_want"], S["pr_result"] = True, None
        S["pr_guess"] = (-10, 10)

    label("Guess the range, then see what happened", "pct_range", heading=True)
    st.markdown("You get a year of a real company's price, with its name and the date hidden. Choose a range you're **80% sure** the price "
                "will land in three months later. The tool makes its own forecast, just as blind as you." if not sample else
                "You get a year of an invented company's price. Choose a range you're **80% sure** the price will land in three months later. "
                "The tool makes its own forecast, just as blind as you.")
    if S.get("pr_round") is None and not S.get("pr_want"):
        st.button("Start", type="primary", on_click=deal)
        if not sample:
            st.caption("The first round downloads prices for 50 companies, which can take a minute.")
        return
    try:
        with st.spinner("Loading prices"):
            px, m, rates, names = _data(sample)
        if S.pop("pr_want", False):
            seen = [r["ticker"] for r in S["pr_done"][-10:]]
            S["pr_round"] = practice.new_round(px, m, np.random.default_rng(), seen)
    except Exception:  # noqa: BLE001
        S["pr_round"], S["pr_want"] = None, False
        st.error("Couldn't load past prices.")
        st.markdown("Yahoo Finance is probably limiting requests. Wait a few minutes, or turn on **Sample companies** in Settings.")
        st.button("Try again", on_click=deal)
        return

    rnd, res = S["pr_round"], S.get("pr_result")
    t = rnd["ticker"]
    c = practice.clues(px[t], m, rnd["asof"])
    left, right = st.columns([5, 3], gap="large")
    x = np.arange(-len(c["stock"]) + 1, 1)
    now = c["stock"][-1]
    with left:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=x, y=c["index"], name="Index", line=dict(color=GREY, width=1.5), hovertemplate="%{y:.0f}"))
        fig.add_trace(go.Scatter(x=x, y=c["stock"], name="The stock" if not res else names.get(t, t), line=dict(color=INK, width=2), hovertemplate="%{y:.0f}"))
        lo, hi = S.get("pr_guess", (-10, 10)) if not res else (res["you_lo"] * 100, res["you_hi"] * 100)
        end = practice.HORIZON
        if res:
            fig.add_trace(go.Scatter(x=np.arange(len(res["path"])), y=res["path"] * now, name="What happened", line=dict(color=ORANGE, width=2), hovertemplate="%{y:.0f}"))
        for nm, a, b, col, at in [("Your range", lo, hi, BLUE, end + 5)] + ([("The tool's range", res["tool_lo"] * 100, res["tool_hi"] * 100, MUTED, end + 14)] if res else []):
            fig.add_trace(go.Scatter(x=[at, at], y=[now * (1 + a / 100), now * (1 + b / 100)], mode="lines", name=nm, line=dict(color=col, width=7),
                                     hovertemplate="%{y:.0f}<extra>" + nm + "</extra>"))
        fig.add_vline(x=0, line=dict(color=GREY, dash="dot", width=1))
        fig.update_xaxes(range=[x[0], end + 22], tickvals=[-252, -126, 0, 63], tickangle=0,
                         ticktext=["1 year ago", "6 months", "Today", "+3 mo"])
        fig = style(fig, "Price, starting at 100", 430)
        fig.update_layout(hovermode="closest", margin_b=110, legend=dict(orientation="h", x=0, y=-.12, yanchor="top"))
        show(fig, f"The stock returned {c['year']:.0%} over the year and the index {c['index_year']:.0%}."
             + (f" Over the next three months it returned {res['actual']:.0%}." if res else ""))
    with right:
        if not res:
            a, b = st.columns(2)
            stat(a, "Last year", "total_return", pct(c["year"], 0, True), f"index {pct(c['index_year'], 0, True)}")
            stat(b, "Volatility", "volatility", pct(c["vol"], 0), "a year")
            st.caption(f"Over the two years before this day, its usual three-month move was about {c['typical']:.0%} up or down.")
            if "pr_guess" not in S:
                S["pr_guess"] = (-10, 10)
            st.slider("I'm 80% sure the price change will be between", -60, 80, step=1, format="%d%%", key="pr_guess")

            def lock():
                g = S["pr_guess"]
                out = practice.reveal(rnd, px[t], m, g[0] / 100, g[1] / 100, rates, _earnings(sample, t))
                S["pr_result"] = out
                S["pr_done"].append(out)
            st.button("Lock it in", type="primary", on_click=lock, width="stretch")
        else:
            st.markdown(esc(f"**{names.get(t, t)}**, {res['asof']:%b %d, %Y} to {res['end']:%b %d, %Y}"))
            stat(st.container(), "What happened", None, pct(res["actual"], 0, True), "in three months", big=True)
            for who, nm in (("you", "You"), ("tool", "The tool")):
                st.markdown(f"{':green[:material/check_circle:]' if res[who + '_in'] else ':orange[:material/close:]'} **{nm}:** "
                            f"{pct(res[who + '_lo'], 0, True)} to {pct(res[who + '_hi'], 0, True)}, {'landed inside' if res[who + '_in'] else 'missed'}")
            st.button("Next one", type="primary", on_click=deal, width="stretch")
    if S["pr_done"]:
        y = practice.tally(S["pr_done"])
        st.divider()
        label("Your record so far", "accuracy", heading=True)
        r = st.columns(4)
        stat(r[0], "Rounds", None, f"{y['n']}", "")
        stat(r[1], "Landed in your range", "accuracy", pct(y["you_in"], 0), f"the tool: {y['tool_in']:.0%}. The goal is 80%")
        stat(r[2], "Your average width", "pct_range", f"{y['you_width'] * 100:.0f} pts", f"the tool: {y['tool_width'] * 100:.0f} pts")
        stat(r[3], "Range score", "range_score", f"{y['you_score']:.2f}", f"the tool: {y['tool_score']:.2f}. Lower is better")
        st.markdown(practice.feedback(y))

        def restart():
            S["pr_done"], S["pr_round"], S["pr_result"], S["pr_want"] = [], None, None, False
        st.button("Start over", on_click=restart, icon=":material/restart_alt:")
        if not sample:
            st.caption("The companies are today's largest, so they did better than most. Don't learn from this that prices usually rise this much.")
