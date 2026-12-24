"""Summary: the answers from every other page, on one screen."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import scorecard
from stockapp.data import consensus
from ui import BLUE, ORANGE, esc, info, label, money, ok, pct, read_this, show, stat, style, times

s = loaders.current()
c = s.company

# ---- what it does
what = loaders.about(s)
if what:
    st.markdown(esc(what["text"]) + (f" [Wikipedia]({what['url']})" if what["url"] else ""))
    if what["source"] and not what["url"]:
        st.caption(f"Source: {what['source']}")

# ---- four headline answers
cols = st.columns(4)


def tile(col, title, term, value, note, page, link):
    with col.container(border=True, height="stretch"):
        stat(st.container(), title, term, value, note, big=True)
        st.page_link(f"views/{page}.py", label=link, icon=":material/arrow_forward:", icon_position="right")


m = loaders.rate_stock(s)
sc = scorecard.total(scorecard.factor_scores(m), loaders.weights())[0] if m is not None else float("nan")
tile(cols[0], "Your score", "scorecard", f"{sc:.0f} / 100" if ok(sc) else "n/a", "how well it matches your weights", "scorecard", "Change what matters")
with st.spinner("Valuing"):
    fair = loaders.blended(s)[0]
tile(cols[1], "Blended fair value", "fair_value", money(fair, s.cur), f"{pct(fair / s.price - 1, 0, True)} against today's price" if ok(fair) else "not enough data",
     "valuation", "See the methods")
f = loaders.get_forecast(s, 252)
tile(cols[2], "Likely range in 1 year", "pct_range", f"{pct(np.expm1(f['q10']), 0, True)} to {pct(np.expm1(f['q90']), 0, True)}",
     f"{money(s.price * np.exp(f['q10']), s.cur)} to {money(s.price * np.exp(f['q90']), s.cur)}, 80% of simulations", "forecast", "See the forecast")
ev = loaders.evidence()["252"]
tile(cols[3], "Past accuracy", "accuracy", f"{ev['caught'] * 100:.0f} in 100", "one-year ranges were right in our tests. The goal is 80", "track_record", "Check the record")

# ---- key numbers
label("Key numbers", None, heading=True)
if c:
    r = st.columns(4)
    rank = loaders.size_rank(s)
    stat(r[0], "Market cap", "market_cap", money(c["market_cap"], s.cur), f"#{rank[0]} {rank[1]}" if rank else "",
         f"{money(s.price, s.cur)} × {c['shares'] / 1e9:.2f}B shares = {money(c['market_cap'], s.cur)}" if ok(c["shares"]) else None)
    stat(r[1], "P/E ratio", "pe", times(c["pe"]), "last 12 months",
         f"You'd pay about ${c['pe']:.0f} for each $1 {s.name} earned last year." if ok(c["pe"]) else "No P/E usually means the company lost money.")
    stat(r[2], "Forward P/E", "fwd_pe", times(c["pe_fwd"]), "next 12 months, forecast")
    stat(r[3], "EPS", "eps", money(c["eps"], s.cur), "last 12 months")
    r = st.columns(4)
    stat(r[0], "Revenue growth", "rev_growth", pct(c["rev_growth"], sign=True), "latest quarter, year over year")
    stat(r[1], "Net profit margin", "margin", pct(c["net_margin"]), "of sales",
         f"{s.name} keeps about {c['net_margin'] * 100:.0f} cents of each $1 in sales." if ok(c["net_margin"]) else None)
    pays = loaders.dividend_yield(s)
    stat(r[2], "Dividend yield", "div_yield", pct(pays) if pays else "None", "a year, paid in cash" if pays else "it doesn't pay a dividend")
    stat(r[3], "52-week range", "price", f"{money(c['low52'], s.cur)} – {money(c['high52'], s.cur)}" if ok(c["low52"]) else "n/a", "")
else:
    st.info(loaders.NO_FACTS)

# ---- against the index
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    with st.container(width="content"):
        label(f"Against {s.bench if s.sample else 'the ' + s.bench}", "benchmark", heading=True)
    span = st.segmented_control("Period", ["1 year", "2 years", "5 years"], default="5 years", required=True,
                                label_visibility="collapsed")
w = pd.concat([s.prices, s.market], axis=1, join="inner").dropna().iloc[-({"1 year": 252, "2 years": 504, "5 years": 1260}[span] + 1):]
g = w / w.iloc[0] * 10_000
fig = go.Figure()
for i, (n, col) in enumerate(((s.ticker, BLUE), (s.bench[0].upper() + s.bench[1:], ORANGE))):
    fig.add_trace(go.Scatter(x=g.index, y=g.iloc[:, i], name=n, line=dict(color=col, width=2), hovertemplate="$%{y:,.0f}"))
show(style(fig, "Growth of $10,000, dividends included", 330, "$,.0f"))
x, y = g.iloc[-1]
read_this(f"both start at $10,000. {s.ticker} ended at ${x:,.0f} and the index at ${y:,.0f}, a gap of ${abs(x - y):,.0f} "
          f"{'in the stock' if x > y else 'in the index'}'s favour.")

# ---- earnings and analysts
a, b = st.columns(2, gap="large")
with a:
    label("Earnings against estimates", "surprise", heading=True)
    past = s.earnings.dropna(subset=["surprise_pct"]).tail(8) if s.earnings is not None and "surprise_pct" in s.earnings else None
    if past is None or past.empty:
        st.caption("No earnings history available.")
    else:
        q = [d.strftime("%b %Y") for d in past["report_date"]]
        fig = go.Figure(go.Bar(x=q, y=past["surprise_pct"], marker_color=[BLUE if v > 0 else ORANGE for v in past["surprise_pct"]],
                               text=[f"{v + 0.0:+.0f}%".replace("-0%", "0%").replace("+0%", "0%") for v in past["surprise_pct"]], textposition="outside", cliponaxis=False,
                               hovertemplate="%{y:+.1f}% vs estimate<extra></extra>"))
        fig.update_yaxes(ticksuffix="%")
        show(style(fig, f"Beat the estimate in {int((past['surprise_pct'] > 0).sum())} of the last {len(past)} reports", 270, legend=False))
        with st.expander("Estimates and results"):
            tb = past[["eps_estimate", "eps_reported", "surprise_pct"]].iloc[::-1]
            tb.index = q[::-1]
            st.dataframe(tb.rename(columns={"eps_estimate": "Estimate", "eps_reported": "Actual", "surprise_pct": "Surprise %"}).style.format("{:.2f}"))
            label("Estimate", "estimate")
        if s.next_earnings is not None:
            with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
                st.caption(f"Next report around {s.earnings.loc[s.next_earnings, 'report_date']:%b %d, %Y}. Watch for guidance.", width="content")
                info("guidance")
with b:
    label("What analysts expect", "target", heading=True)
    tg, rt = s.analyst.get("targets") or {}, s.analyst.get("ratings")
    if tg.get("mean"):
        stat(st.container(), "Average price target", "target", money(tg["mean"], s.cur), f"{pct(tg['mean'] / s.price - 1, 0, True)} from today's price", big=True)
    if rt and sum(rt.values()):
        stat(st.container(), "Consensus rating", "ratings", consensus(rt), f"the average of {sum(rt.values())} analysts", big=True)
    if tg.get("mean") or rt:
        st.page_link("views/forecast.py", label="See every target and rating", icon=":material/arrow_forward:", icon_position="right")
    else:
        st.caption("No analyst data available.")
