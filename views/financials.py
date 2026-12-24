"""Financials: do the three statements agree, and is the profit real?"""
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import fundamentals
from ui import AQUA, BLUE, ORANGE, answer, esc, label, money, ok, pct, read_this, show, style, terms, times

stock = loaders.current()
if stock.statements is None:
    st.info(loaders.NO_FACTS)
    st.stop()
s, fin = stock.statements, stock.is_bank
rc = (stock.company or {}).get("report_currency") or stock.cur
label("Do the statements hold up?", "checks", heading=True)
st.caption(f"Fiscal year ending {s.columns[-1]:%b %Y}, reported in {rc}.")
if fin:
    st.info("This is a bank or insurer. Debt and cash flow work differently there, so only the tie-out checks apply.")
res = fundamentals.statement_checks(s, fin)
known = [r for r in res if r["status"] != "na"]
answer(f"{stock.name} passes <b>{sum(r['status'] == 'ok' for r in known)} of {len(known)}</b> checks on its latest accounts.")
if len(known) < len(res):
    st.caption(f"{len(res) - len(known)} more couldn't be checked, because Yahoo Finance doesn't have the numbers.")
explain = {"Profit turns into cash": "cash_conv", "Can pay its interest": "interest_cov", "Debt is manageable": "net_debt"}
icon = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]", "na": ":gray[:material/help:]"}
for kind in dict.fromkeys(r["kind"] for r in res):
    st.markdown(f"**{kind}**")
    group = [r for r in res if r["kind"] == kind]
    for k in range(0, len(group), 2):                # row by row, so both columns always line up
        for r, col in zip(group[k:k + 2], st.columns(2, gap="large")):
            with col.container(gap="xxsmall"):
                label(f"{icon[r['status']]} **{r['name']}**", explain.get(r["name"]))
                st.caption(esc(r["text"]))
r = fundamentals.ratios(s)
yrs = [f"{d:%Y}" for d in s.columns]
if not fin:
    st.divider()
    c1, c2 = st.columns(2, gap="large")
    with c1:
        fig = go.Figure()
        for (key, nm), col in zip((("net_income", "Net income"), ("cfo", "Operating cash flow")), (BLUE, ORANGE)):
            fig.add_trace(go.Bar(x=yrs, y=s.loc[key] / 1e9, name=nm, marker_color=col, hovertemplate="%{y:,.2f}B"))
        fig.update_layout(bargap=0.35, bargroupgap=0.06)
        show(style(fig, f"Is the profit backed by cash? ({rc}, billions)", 320, ",.3~g"))
        read_this("in a healthy company the cash bar is about as tall as the profit bar, or taller.")
    with c2:
        fig = go.Figure()
        for key, col in zip(("Gross margin", "Operating margin", "Net margin"), (BLUE, ORANGE, AQUA)):
            if r.loc[key].notna().any():
                fig.add_trace(go.Scatter(x=yrs, y=r.loc[key], name=key, mode="lines+markers",
                                         line=dict(color=col, width=2), marker=dict(size=8), hovertemplate="%{y:.1%}"))
        show(style(fig, "What's left of each $1 of sales", 320, ".0%"))
        read_this("steady or rising lines suggest the company can hold its prices and control its costs.")
    st.divider()
    label("Ratios by year", None, heading=True)
    terms(("Free cash flow", "fcf"), ("Cash conversion", "cash_conv"), ("ROIC", "roic"), ("Interest coverage", "interest_cov"),
          ("Net debt / EBITDA", "net_debt"), ("Stock pay", "sbc"))
    show_r = r.copy().astype(object)
    for n in r.index:
        f = ((lambda v: money(v, rc)) if n == "Free cash flow" else (lambda v: f"{v / 1e9:.2f}B") if n == "Diluted shares"
             else times if n in ("Cash conversion", "Interest coverage", "Net debt / EBITDA") else pct)
        show_r.loc[n] = [f(float(v)) if ok(float(v)) else "n/a" for v in r.loc[n]]
    show_r.columns = yrs
    st.dataframe(show_r.astype(str), width="stretch", height="content")
