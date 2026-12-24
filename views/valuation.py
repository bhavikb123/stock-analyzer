"""Valuation: three ways to value the stock, blended with the user's weights."""
from dataclasses import replace

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
import ui
from stockapp import baserates, dcf, peers as comps
from ui import BLUE, GREY, INK, MUTED, esc, info, keep, kept, label, money, ok, pct, read_this, show, stat, style, terms, times

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()
c, cur, price, T = s.company, s.cur, s.price, s.ticker


def sens_table(t: pd.DataFrame, caption: str):
    """Sensitivity grid, tinted by distance from today's price."""
    d = t.copy()
    d.index, d.columns = [f"{v:.1%}" for v in t.index], [f"{v:.1%}" for v in t.columns]

    def paint(v):
        if not ok(float(v)):
            return ""
        x = max(-1, min(1, (v / price - 1) / 0.5))
        rgb = "37,125,224" if x > 0 else "236,70,71"
        return f"background-color: rgba({rgb},{abs(x) * 0.35:.2f})"
    st.caption(f"{caption}. Blue is above today's price, red is below.")
    st.dataframe(d.style.map(paint).format(lambda v: money(float(v), cur)))


def value_ranges(rows):
    """'Football field': each method's range against today's price."""
    fig = go.Figure()
    for n, lo, hi in rows[::-1]:
        fig.add_trace(go.Bar(y=[n], x=[hi - lo], base=[lo], orientation="h", marker_color=BLUE, width=0.42, showlegend=False,
                             text=[f"{money(lo, cur)} to {money(hi, cur)}"], textposition="outside", textfont_color=MUTED, cliponaxis=False,
                             hovertemplate=f"{money(lo, cur)} to {money(hi, cur)}<extra>{n}</extra>"))
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")
    fig.update_xaxes(range=[0, max(max(r[2] for r in rows), price) * 1.32], tickprefix=ui.SYMBOL.get(cur, ""))
    fig = style(fig, "", 110 + 48 * len(rows), legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=34))
    show(fig)


# The headline is drawn first but filled last, so it reflects any slider moved below.
headline = st.container()
tab_mix, tab_dcf, tab_peers = st.tabs(["Fair value range", "Cash flow model (DCF)" if not s.is_bank else "Bank model", "Peers"])

# ================================================================== DCF or bank model
why_not = loaders.can_value(s)
scenario = {}
with tab_dcf:
    if why_not:
        st.info(why_not)
    elif s.is_bank:
        d = loaders.bank_defaults(s)
        label("Excess return model", "book", heading=True)
        st.caption("Banks and insurers use debt as raw material, so free cash flow and WACC don't describe them. "
                   "This starts from what owners have put in and adds the value of earning more than they require.")
        x = st.columns(3, gap="large")
        x[0].slider("Return on equity", 0.0, 35.0, step=0.1, format="%.1f%%", key=keep(f"bank_roe_{T}", d["roe"]))
        x[1].slider("Share of profit paid out", 0.0, 100.0, step=5.0, format="%.0f%%", key=keep(f"bank_pay_{T}", d["pay"]))
        x[2].slider("Return shareholders require", 5.0, 18.0, step=0.1, format="%.1f%%", key=keep(f"bank_ke_{T}", min(max(d["ke"], 5.0), 18.0)))
        v = loaders.bank_value(s)
        roe, pay, ke, bv = v["roe"], v["pay"], v["ke"], v["book"]
        r = st.columns(3)
        stat(r[0], "Value per share", "intrinsic", money(v["per_share"], cur), f"{pct(v['per_share'] / price - 1, 0, True)} against today's price")
        stat(r[1], "Book value per share", None, money(bv, cur), f"price is {price / bv:.1f}x book" if bv > 0 else "")
        stat(r[2], "Return above the requirement", None, f"{(roe - ke) * 100:+.1f} pts", "fades to zero over 10 years")
        ks, rs = [ke + a for a in (-.01, -.005, 0, .005, .01)], [roe + a for a in (-.04, -.02, 0, .02, .04)]
        grid = pd.DataFrame([[dcf.excess_return_value(bv, b, pay, a)["per_share"] for a in ks] for b in rs], index=rs, columns=ks)
        scenario = {"Bear": grid.iloc[1, 4], "Bull": grid.iloc[3, 0]}
        label("How much the answer moves", "sensitivity", heading=True)
        sens_table(grid, "Return on equity (down) and required return (across)")
        with st.expander("Year by year"):
            st.dataframe(v["table"].style.format({"ROE": "{:.1%}", "Book value/share": "{:.2f}", "Excess profit/share": "{:.2f}", "Present value": "{:.2f}"}))
    else:
        base, w, notes = loaders.dcf_setup(s)
        d = loaders.dcf_defaults(base)
        lim = {"g": (-10.0, 40.0), "m": (-20.0, 80.0), "w": (4.0, 20.0), "tg": (0.0, 4.0), "s2c": (0.3, 5.0), "roic": (5.0, 40.0)}

        def dkey(k):
            return keep(f"dcf_{k}_{T}", float(np.clip(d[k], *lim[k])))

        def reset():
            for k in lim:
                st.session_state[f"keep_dcf_{k}_{T}"] = float(np.clip(d[k], *lim[k]))
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(width="content"):
                label("Your assumptions", "intrinsic", heading=True)
            st.button("Reset", icon=":material/restart_alt:", on_click=reset)
        x = st.columns(3, gap="large")
        with x[0]:
            label("Revenue growth, years 1 to 5", "rev_growth")
            st.slider("Growth", *lim["g"], step=0.1, format="%.1f%%", key=dkey("g"), label_visibility="collapsed")
            st.caption(f"Starts at {notes['growth']}. Past growth: {pct(notes['cagr'])} a year.")
        with x[1]:
            label("Operating margin by year 5", "margin")
            st.slider("Margin", *lim["m"], step=0.1, format="%.1f%%", key=dkey("m"), label_visibility="collapsed")
            st.caption(f"Starts at the {notes['margin']}. Latest: {pct(base.margin_now)}.")
        with x[2]:
            label("Discount rate (WACC)", "wacc")
            st.slider("WACC", *lim["w"], step=0.1, format="%.1f%%", key=dkey("w"), label_visibility="collapsed")
            st.caption(f"{w['equity_weight']:.0%} equity at {pct(w['cost_equity'])}, {1 - w['equity_weight']:.0%} debt at {pct(w['cost_debt'])} before tax.")
        with st.expander("Long-term assumptions"):
            x = st.columns(3, gap="large")
            x[0].slider("Growth after year 10", *lim["tg"], step=0.1, format="%.1f%%", key=dkey("tg"),
                        help="Above about the bond yield, the company would eventually outgrow the whole economy.")
            x[1].slider("Sales gained per \\$1 reinvested", *lim["s2c"], step=0.1, key=dkey("s2c"), help="Higher means growth needs less investment.")
            x[2].slider("Return on new investment after year 10", *lim["roic"], step=0.1, format="%.1f%%", key=dkey("roic"))
        i = loaders.dcf_inputs(s)
        try:
            v = dcf.value(i)
        except ValueError as e:
            st.error(str(e))
            v = None
        if v:
            ps, ig = v["per_share"], dcf.implied_growth(i, price)
            r = st.columns(4)
            stat(r[0], "Value per share", "intrinsic", money(ps, cur), f"today's price is {money(price, cur)}")
            stat(r[1], "Margin of safety", "mos", pct(1 - price / ps, 0, True) if ps > 0 else "n/a",
                 "price is below the estimate" if ps > price else "price is above the estimate")
            stat(r[2], "From terminal value", "terminal", pct(v["terminal_share"], 0), "of the business value")
            stat(r[3], "Growth the price assumes", "reverse_dcf", pct(ig), "a year for 5 years, at your margin and rate",
                 f"To justify {money(price, cur)}, revenue has to grow {pct(ig)} a year. It grew {pct(notes['cagr'])} a year recently." if ok(ig) else None)
            if ps == 0:
                st.warning("The estimate is zero because these assumptions never produce enough cash to cover the debt.")
            elif v["terminal_share"] > 0.75:
                st.warning(f"{v['terminal_share']:.0%} of this value comes from after year 10, so treat it as rough.")
            if ok(v["exit_ev_ebit"]):
                st.caption(f"Sense check: the terminal value works out to {v['exit_ev_ebit']:.0f} times year-10 operating profit. "
                           "Compare that with what mature companies in the industry sell for.")
            # ---- how often do companies this size grow that fast?
            grp = baserates.group_for(i.revenue * loaders.usd_rate(s))
            if grp:
                gname, gp = grp
                label("Has that kind of growth been common?", "base_rate", heading=True)
                mine = baserates.share_at_least(i.growth, gp)
                msg = f"**Your {pct(i.growth)} a year:** {baserates.in_words(mine)} companies this size grew that fast for five years."
                if ok(ig):
                    need = baserates.share_at_least(ig, gp)
                    msg += f"  \n**The {pct(ig)} today's price assumes:** {baserates.in_words(need)} did."
                st.markdown(esc(msg))
                names, share_, edges = baserates.bands(gp)

                def band_of(g):
                    return next(k for k, (a, b) in enumerate(edges) if a <= g < b)
                me, px_ = band_of(i.growth), band_of(ig) if ok(ig) else None
                note = {me: "yours"}
                if px_ is not None:
                    note[px_] = "yours and the price's" if px_ == me else "the price's"
                fig = go.Figure(go.Bar(x=names, y=share_, marker_color=[BLUE if k in note else GREY for k in range(len(names))], width=0.7,
                                       text=[f"{v:.0%}" + (f"<br>{note[k]}" if k in note else "") for k, v in enumerate(share_)],
                                       textposition="outside", cliponaxis=False, hovertemplate="%{x} a year: %{y:.1%} of companies<extra></extra>"))
                fig.update_yaxes(visible=False, range=[0, share_.max() * 1.25])
                show(style(fig, "Yearly sales growth over five years, share of companies", 280, legend=False), msg.replace("*", ""))
                st.caption(esc(f"Companies with {gname} in sales in today's money, 1950 to 2015, adjusted here for 2% inflation. "
                               "Source: The Base Rate Book, Credit Suisse, 2016. Buying other companies counts as growth."))
            sc = dcf.scenarios(i)
            scenario = {n: a["per_share"] for n, a in sc.items()}
            label("Scenarios", None, heading=True)
            st.dataframe(pd.DataFrame({n: {"Growth": pct(a["inputs"].growth), "Margin by year 5": pct(a["inputs"].margin_target),
                                           "Discount rate": pct(a["inputs"].wacc), "Value per share": money(a["per_share"], cur),
                                           "Against today's price": pct(a["per_share"] / price - 1, 0, True)} for n, a in sc.items()}))
            label("How much the answer moves", "sensitivity", heading=True)
            t1, t2 = st.columns(2, gap="large")
            step = (-.01, -.005, 0, .005, .01)
            tgs = [i.terminal_growth + a for a in step] if i.terminal_growth >= .01 else [i.terminal_growth + .005 * k for k in range(5)]
            with t1:
                sens_table(dcf.grid(i, "wacc", [i.wacc + a for a in step], "terminal_growth", tgs), "Long-term growth (down) and discount rate (across)")
            with t2:
                step = (-.04, -.02, 0, .02, .04)
                sens_table(dcf.grid(i, "margin_target", [i.margin_target + a for a in step], "growth", [i.growth + a for a in step]),
                           "Revenue growth (down) and margin (across)")
            with st.expander("The full calculation, year by year"):
                rc = c["report_currency"]
                st.dataframe(v["table"].style.format({k: "{:.1%}" for k in ("Growth", "Operating margin")} | {"Discount factor": "{:.3f}"}
                             | {k: (lambda a: money(a, rc)) for k in ("Revenue", "After-tax profit", "Reinvestment", "Free cash flow", "Present value")}))
                st.markdown(esc(f"Ten years of cash {money(v['pv_fcf'], rc)} + terminal value {money(v['pv_terminal'], rc)} = business value "
                                f"{money(v['enterprise'], rc)}. Minus debt and other claims {money(i.debt + i.minority, rc)}, plus cash {money(i.cash, rc)} "
                                f"= {money(v['equity'], rc)} for shareholders, over {i.shares / 1e9:.2f}B shares."
                                + (f" Converted at {s.fx:.4f} {cur} per {rc}." if s.fx != 1 else "")))
                label("What free cash flow means", "fcf")

# ================================================================== peers
with tab_peers:
    label("Next to its competitors", "peers", heading=True)
    st.text_input("Peers, separated by commas", key=keep(f"peers_{T}", ", ".join(s.peers[:4])),
                  help="Choosing good peers is part of the analysis. Swap in any tickers you think are a fairer comparison.")
    tks = loaders.peer_list(s)
    with st.spinner("Loading peers"):
        ps_ = loaders.load_peers(s, tks)
    peer_df = None
    if not tks:
        st.caption("Type a few competitors' tickers above.")
    elif not ps_:
        st.info(loaders.NO_FACTS)
    else:
        missing = set(tks) - {p["ticker"] for p in ps_}
        if missing:
            st.caption(f"No data for {', '.join(sorted(missing))}.")
        peer_df = df = comps.peer_table(c, ps_)
        med = comps.peer_medians(df)
        for line in comps.reading(df):
            st.markdown(f"- {line}")
        disp = pd.DataFrame(index=[*df.index, "Peer median"])
        disp["Name"] = [*df["Name"], ""]
        disp["Market cap"] = [*(money(float(a), cur) for a in df["Market cap"]), ""]
        for lab, (_, kind, _) in comps.COLUMNS.items():
            disp[lab] = [(times if kind == "x" else pct)(float(a)) for a in [*df[lab], med[lab]]]
        st.dataframe(disp.style.apply(lambda r: ["font-weight:600; background-color:#e8f0fa" if r.name == T else
                                                 "font-weight:600; background-color:#f5f7f9" if r.name == "Peer median" else ""] * len(r), axis=1))
        terms(("P/E", "pe"), ("Forward P/E", "fwd_pe"), ("EV/EBITDA", "ev_ebitda"), ("Growth", "rev_growth"), ("Margins", "margin"))
        st.caption(f"Market caps are in {cur}. The median leaves this company out. n/a on a multiple usually means the company lost money.")
        for col, lab in zip(st.columns(2, gap="large"), ("Forward P/E", "Operating margin")):
            a = df[lab].dropna()
            if len(a) < 2:
                continue
            f = times if "P/E" in lab else (lambda q: pct(q, 0))
            fig = go.Figure(go.Bar(x=a.index, y=a.values, marker_color=[BLUE if t == T else GREY for t in a.index], width=0.5,
                                   text=[f(q) for q in a], textposition="outside", cliponaxis=False, hovertemplate="%{x}: %{text}<extra></extra>"))
            if ok(float(med[lab])):
                fig.add_hline(y=med[lab], line=dict(color=MUTED, dash="dot", width=1.5))
            with col:
                show(style(fig, f"{lab} (dotted line: peer median, {f(float(med[lab]))})", 290, ".0%" if "margin" in lab else None, legend=False))

# ================================================================== blended fair value
with tab_mix:
    left, right = st.columns([2, 3], gap="large")
    with left:
        label("How much do you trust each method?", "fair_value", heading=True)
        hints = {"Cash flow model": "What its future cash is worth today. Best for steady, profitable companies.",
                 "Peer multiples": "What similar companies cost. Quick, but wrong if the whole group is overpriced.",
                 "Analyst targets": "The average professional forecast. Often too optimistic."}
        for k, dflt in loaders.METHODS.items():
            st.slider(k, 0, 10, key=keep(f"mix_{k}", dflt), help=hints[k])
    fair, share, vals = loaders.blended(s)
    with right:
        label("What each method says", None, heading=True)
        st.dataframe(pd.DataFrame({"Value per share": [money(a, cur) for a in vals.values()],
                                   "Against price": [pct(a / price - 1, 0, True) if ok(a) else "n/a" for a in vals.values()],
                                   "Share of the blend": [pct(share.get(k, 0), 0) for k in vals]}, index=list(vals)))
        gone = [k for k, a in vals.items() if not ok(a)]
        if gone:
            st.caption(f"No answer from {', '.join(gone).lower()}, so its weight goes to the others.")
        good = [a for a in vals.values() if ok(a) and a > 0]
        if len(good) > 1 and max(good) / min(good) > 1.6:
            st.warning("The methods disagree a lot. Find out which assumption causes the gap before relying on the average.")
    rows = []
    if "Bear" in scenario and "Bull" in scenario:
        rows.append(("Cash flow, bear to bull" if not s.is_bank else "Bank model, low to high", scenario["Bear"], scenario["Bull"]))
    if peer_df is not None and c["currency"] == c["report_currency"] and ok(c["eps_fwd"]) and c["eps_fwd"] > 0:
        q = peer_df.iloc[1:]["Forward P/E"].dropna()
        if len(q) >= 2:
            rows.append(("Lowest to highest peer P/E", float(q.min() * c["eps_fwd"]), float(q.max() * c["eps_fwd"])))
    tg = s.analyst.get("targets") or {}
    if tg.get("low") and tg.get("high"):
        rows.append(("Analyst targets", tg["low"], tg["high"]))
    f = loaders.get_forecast(s, 252)
    rows.append(("Simulated price in 1 year", price * np.exp(f["q10"]), price * np.exp(f["q90"])))
    rows.append(("52-week trading range", float(s.prices.iloc[-252:].min()), float(s.prices.iloc[-252:].max())))
    label("Every method against today's price", "target", heading=True)
    value_ranges(rows)
    read_this("when the ranges overlap, the estimate is sturdier. When they don't, work out which assumption disagrees. Bankers call this a football field.")

with headline:
    if ok(fair):
        r = st.columns([1, 1, 1])
        stat(r[0], "Blended fair value", "fair_value", money(fair, cur), "using your weights", big=True)
        stat(r[1], "Against today's price", "mos", pct(fair / price - 1, 0, True), f"price is {money(price, cur)}", big=True)
        good = [a for a in vals.values() if ok(a)]
        stat(r[2], "Spread between methods", None, f"{money(min(good), cur)} – {money(max(good), cur)}" if len(good) > 1 else "one method only", "lowest to highest")
    else:
        st.info("No method with any weight has an answer for this company.")
