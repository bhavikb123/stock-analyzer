"""Valuation: what a share could be worth, worked out three ways."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
import ui
from stockapp import baserates, dcf, peers as comps
from ui import (BLUE, GREY, INK, MUTED, ORANGE, answer, equation, esc, keep, kept, label, money, ok, pct, read_this, show, stat, style,
                terms, times)

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()
c, cur, price, T = s.company, s.cur, s.price, s.ticker
bank, why_not = s.is_bank, loaders.can_value(s)
NAMES = {"Cash flow model": "Excess return model" if bank else "DCF", "Peer multiples": "Peer comparison", "Analyst targets": "Analyst targets"}
fair, share, vals = loaders.blended(s)
cases = loaders.scenario_values(s)


def against(v):
    d = v / price - 1
    return "about the same as today's price" if abs(d) < .05 else f"{abs(d):.0%} {'above' if d > 0 else 'below'} today's price"


label("Fair value: what is a share worth?", "fair_value", heading=True)
if ok(fair):
    answer(f"Our fair value is about <b>{money(fair, cur)}</b> a share, {against(fair)} of {money(price, cur)}.")
    good = [a for a in vals.values() if ok(a) and a > 0]
    note = "This is the average of three methods. Nobody knows the true value, so treat it as a rough guide."
    if len(good) > 1 and max(good) / min(good) > 1.6:
        note = f"Be careful: the methods disagree a lot, from {money(min(good), cur)} to {money(max(good), cur)}, so this estimate is shaky."
    st.caption(esc(note))
else:
    st.info("There isn't enough data to value this company right now.")
t_all, t_cash, t_peers = st.tabs(["Fair value", NAMES["Cash flow model"], NAMES["Peer multiples"]])


def price_line(fig):
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")


# ================================================================== the answer
with t_all:
    tg = s.analyst.get("targets") or {}
    peer_vals = []
    if ok(vals["Peer multiples"]):
        pt = comps.peer_table(c, loaders.load_peers(s, loaders.peer_list(s))).iloc[1:]["Forward P/E"].dropna()
        peer_vals = list(pt * c["eps_fwd"]) if ok(c["eps_fwd"]) and c["eps_fwd"] > 0 else []
    span = {"Cash flow model": (cases.get("Bear"), cases.get("Bull")), "Analyst targets": (tg.get("low"), tg.get("high")),
            "Peer multiples": (min(peer_vals), max(peer_vals)) if len(peer_vals) > 1 else (None, None)}
    about = {"Cash flow model": "What the owners put in, plus the extra profit it should make." if bank else "Discounted cash flow: adds up the cash it should make in the future.",
             "Peer multiples": "Prices it like similar companies, using their P/E ratio.",
             "Analyst targets": "The average price target from professionals."}
    for col, k in zip(st.columns(3, gap="large"), vals):
        stat(col, NAMES[k], {"Cash flow model": "book" if bank else "dcf", "Peer multiples": "peers", "Analyst targets": "target"}[k], money(vals[k], cur),
             f"{against(vals[k]).capitalize()}. {about[k]}" if ok(vals[k]) else "No answer for this company, so it's left out.", big=True)
    fig, top = go.Figure(), price
    for k in list(vals)[::-1]:
        lo, hi = span[k]
        if ok(lo) and ok(hi) and hi > lo:
            fig.add_trace(go.Scatter(x=[lo, hi], y=[NAMES[k]] * 2, mode="lines", line=dict(color="#9dc8f7", width=16), showlegend=False,
                                     hovertemplate="%{x:,.2f}<extra>" + NAMES[k] + "</extra>"))
            top = max(top, hi)
        if ok(vals[k]):
            fig.add_trace(go.Scatter(x=[vals[k]], y=[NAMES[k]], mode="markers+text", marker=dict(size=13, color=BLUE), text=[money(vals[k], cur)], textposition="top center",
                                     textfont=dict(color=INK, size=13), showlegend=False, hoverinfo="skip"))
            top = max(top, vals[k])
    price_line(fig)
    fig = style(fig, "", 270, legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=40))
    fig.update_xaxes(range=[0, top * 1.08], tickprefix=ui.SYMBOL.get(cur, ""))
    fig.update_yaxes(range=[-.5, 2.6])
    show(fig, f"Three estimates of value against today's price of {money(price, cur)}.")
    read_this("each dot is one method's answer, and the light bar runs from its low case to its high case. If the dashed line is left of the dots, the stock looks cheap.")
    with st.expander("Change how much each method counts"):
        st.caption("They start equal. Averaging several estimates usually beats picking one, and no single method is best for every company.")
        for col, k in zip(st.columns(3, gap="large"), vals):
            col.slider(NAMES[k], 0, 10, key=keep(f"mix_{k}", loaders.METHODS[k]))

# ================================================================== future cash
with t_cash:
    if why_not:
        st.info(why_not)
    elif bank:
        d = loaders.bank_defaults(s)
        label("Excess return model, for banks", "book", heading=True)
        st.markdown("A DCF doesn't suit banks, because lending money is their business. So we start with **book value**, which is what the owners have put in, "
                    "then add the **excess return**, which is the profit the bank makes on top of what they need.")
        x = st.columns(3, gap="large")
        x[0].slider("Return on equity (ROE)", 0.0, 35.0, step=0.1, format="%.1f%%", key=keep(f"bank_roe_{T}", d["roe"]))
        x[0].caption(f"Profit made on each \\$1 of owners' money. **Why {d['roe']:.1f}%?** It's what the bank made last year. It fades over 10 years, because competitors catch up.")
        x[1].slider("Payout ratio", 0.0, 100.0, step=5.0, format="%.0f%%", key=keep(f"bank_pay_{T}", d["pay"]))
        x[1].caption(f"The share of profit paid out as dividends. **Why {d['pay']:.0f}%?** It's what the bank pays today.")
        x[2].slider("Cost of equity", 5.0, 18.0, step=0.1, format="%.1f%%", key=keep(f"bank_ke_{T}", min(max(d["ke"], 5.0), 18.0)))
        x[2].caption(esc(f"The yearly return shareholders need. **Why {d['ke']:.1f}%?** It's CAPM: a {pct(s.rate)} risk-free rate + {s.beta:.2f} beta × {pct(s.erp)} equity risk premium."))
        v = loaders.bank_value(s)
        equation(("Book value per share", money(v["book"], cur), "what owners put in"), "+", ("Excess return", money(v["per_share"] - v["book"], cur), "value of the extra profit"), "=",
                 ("Intrinsic value", money(v["per_share"], cur), "a share"))
    else:
        base, w, notes = loaders.dcf_setup(s)
        d = loaders.dcf_defaults(base)
        lim = {"g": (-10.0, 40.0), "m": (-20.0, 80.0), "w": (4.0, 20.0), "tg": (0.0, 4.0), "s2c": (0.3, 5.0), "roic": (5.0, 40.0)}

        def dkey(k):
            return keep(f"dcf_{k}_{T}", float(np.clip(d[k], *lim[k])))

        def reset():
            for k in lim:
                st.session_state[f"keep_dcf_{k}_{T}"] = float(np.clip(d[k], *lim[k]))
        label("Discounted cash flow (DCF)", "dcf", heading=True)
        st.markdown("A company is worth the cash it will make for its owners. We estimate 10 years of **free cash flow**, add a **terminal value** for everything after, "
                    "and **discount** it all, because cash you get later is worth less than cash today.")
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(width="content"):
                label("Three assumptions decide the answer", None, heading=True)
            st.button("Reset", icon=":material/restart_alt:", on_click=reset)
        x = st.columns(3, gap="large")
        with x[0]:
            label("Revenue growth", "rev_growth")
            st.slider("Growth", *lim["g"], step=0.1, format="%.1f%%", key=dkey("g"), label_visibility="collapsed")
            st.caption(f"How fast sales grow each year, for 5 years. **Why {d['g']:.1f}%?** " + (f"Analysts expect {pct(notes['near'])} next year" if notes["from_analysts"] else f"Revenue grew {pct(notes['near'])} a year recently")
                       + f", but fast or slow growth rarely lasts. So that counts for a third, and the {dcf.TYPICAL_GROWTH:.0%} of a typical big company counts for two thirds. "
                       "In real company filings, this cut the miss by up to half.")
        with x[1]:
            label("Operating margin", "margin")
            st.slider("Margin", *lim["m"], step=0.1, format="%.1f%%", key=dkey("m"), label_visibility="collapsed")
            st.caption(f"Profit kept from each \\$1 of sales, before interest and tax. **Why {d['m']:.1f}%?** It's the average of the last 3 years, which predicted later margins better than the latest year alone "
                       f"({pct(base.margin_now)}).")
        with x[2]:
            label("Discount rate (WACC)", "wacc")
            st.slider("WACC", *lim["w"], step=0.1, format="%.1f%%", key=dkey("w"), label_visibility="collapsed")
            st.caption(f"The yearly return investors need for this much risk. **Why {d['w']:.1f}%?** It blends {pct(w['cost_equity'])} for shareholders "
                       f"({w['equity_weight']:.0%} of the money) and {pct(w['cost_debt'])} for lenders ({1 - w['equity_weight']:.0%}), less the tax saved on interest.")
        with st.expander("More assumptions"):
            x = st.columns(3, gap="large")
            x[0].slider("Terminal growth", *lim["tg"], step=0.1, format="%.1f%%", key=dkey("tg"))
            x[0].caption(f"Growth every year after year 10. **Why {d['tg']:.1f}%?** " + ("It's about how fast the whole economy grows. Nothing outgrows that forever." if d["tg"] >= 3.9 else
                         "The economy grows about 4%. This starts lower, because growth too close to the discount rate gives silly answers."))
            x[1].slider("Sales to capital", *lim["s2c"], step=0.1, key=dkey("s2c"))
            x[1].caption(f"New sales from each \\$1 invested. **Why {d['s2c']:.1f}?** It's today's figure: sales divided by the money the business uses, without goodwill (what it overpaid for past purchases)"
                         + (", and kept at 4 or less." if d["s2c"] >= 4 else "."))
            x[2].slider("Return on new capital (ROIC)", *lim["roic"], step=0.1, format="%.1f%%", key=dkey("roic"))
            x[2].caption(f"Profit on new projects after year 10. **Why {d['roic']:.1f}%?** Three points above the discount rate. A good company keeps a small edge, but rivals wear most of it away.")
        i = loaders.dcf_inputs(s)
        try:
            v = dcf.value(i)
        except ValueError as e:
            st.error(str(e))
            v = None
        if v and v["per_share"] == 0:
            st.warning("The answer is zero, because with these assumptions the company never makes enough cash to cover its debt.")
        elif v:
            label("Intrinsic value: what a share is worth", "intrinsic", heading=True)
            r = st.columns(3)
            for col, (k, nm, txt) in zip(r, (("Bear", "Bear case", "slower growth, thinner margin"), ("Base", "Base case", "the assumptions above"), ("Bull", "Bull case", "faster growth, fatter margin"))):
                if k in cases:
                    stat(col, nm, None, money(cases[k], cur), against(cases[k]).capitalize() + (f": {txt}" if txt else ""), big=True)
            st.caption(f"Being below the price isn't a warning by itself. For the typical one of the 50 big companies on this list, this method came out {1 - dcf.TYPICAL_RATIO:.0%} below "
                       "the price in December 2026, because investors expect a lot from them.")
            label("Sensitivity: what changes the answer most?", "sensitivity", heading=True)
            wm = dcf.what_matters(i)
            fig = go.Figure()
            for nm, worse, better in wm[::-1]:
                for a, col_ in ((worse, ORANGE), (better, BLUE)):
                    gap = a - v["per_share"]
                    fig.add_trace(go.Bar(y=[nm], x=[gap], orientation="h", marker_color=col_, width=.5, showlegend=False, text=[f"{'+' if gap >= 0 else '-'}{money(abs(gap), cur)}"],
                                         textposition="outside", cliponaxis=False, hoverinfo="skip"))
            m = max(max(abs(a - v["per_share"]) for a in x[1:]) for x in wm)
            fig = style(fig, "", 90 + 52 * len(wm), legend=False, ygrid=False)
            fig.update_layout(barmode="overlay", hovermode="closest")
            fig.update_xaxes(visible=False, range=[-m * 1.35, m * 1.35])
            fig.add_vline(x=0, line=dict(color=GREY, width=1.5))
            show(fig, f"{wm[0][0].split('<')[0]} changes the value most.")
            read_this(f"each bar shows how much the {money(v['per_share'], cur)} would change if that one assumption is wrong. The top one deserves the most thought.")
            ig = dcf.implied_growth(i, price)
            grp = baserates.group_for(i.revenue * loaders.usd_rate(s))
            label("Reverse DCF: what does today's price assume?", "reverse_dcf", heading=True)
            if not ok(ig):
                st.markdown("Faster revenue growth alone can't explain today's price here. Investors must also expect much higher margins, or growth that lasts longer than ten years."
                            if v["per_share"] < price else "Even shrinking revenue would justify today's price, using the other assumptions above.")
            else:
                msg = f"For {money(price, cur)} to be fair, revenue would need to grow about **{pct(ig)} a year** for five years. It grew {pct(notes['cagr'])} a year recently."
                if grp:
                    msg += f" In the past, **{baserates.in_words(baserates.share_at_least(ig, grp[1]))}** companies this size grew that fast."
                st.markdown(esc(msg))
                if grp:
                    st.caption("From The Base Rate Book (Credit Suisse, 2016), which covers US companies from 1950 to 2015.")
            with st.expander("See the full calculation"):
                rc = c["report_currency"]
                M = lambda a: money(a, rc)  # noqa: E731
                equation(("Free cash flow", M(v["pv_fcf"]), "next 10 years, in today's money"), "+", ("Terminal value", M(v["pv_terminal"]), "every year after, in today's money"), "+",
                         ("Cash", M(i.cash), "already in the bank"), "−", ("Debt", M(i.debt + i.minority), "and other owners' share"), "÷",
                         ("Shares", f"{i.shares / 1e9:.2f}B"), "=", ("Intrinsic value", money(v["per_share"], cur), "a share"))
                terms(("Free cash flow", "fcf"), ("Terminal value", "terminal"))
                if s.fx != 1:
                    st.caption(f"Converted at {s.fx:.4f} {cur} per {rc}.")
                if v["terminal_share"] > .75:
                    st.caption(f"{v['terminal_share']:.0%} of the value is terminal value, so it leans heavily on the far future.")
                tb = v["table"][["Growth", "Revenue", "Operating margin", "Free cash flow", "Present value"]]
                st.dataframe(tb.style.format({"Growth": "{:.1%}", "Operating margin": "{:.1%}"} | {k: M for k in ("Revenue", "Free cash flow", "Present value")}))
                st.caption("Present value is what each year's cash is worth today, after discounting.")

# ================================================================== similar companies
with t_peers:
    label("Peer comparison", "peers", heading=True)
    st.markdown("If two companies are alike, their shares should cost about the same for each \\$1 of profit. That price is the **P/E ratio**. **Forward P/E** uses next year's expected profit.")
    st.text_input("Companies to compare", key=keep(f"peers_{T}", ", ".join(s.peers[:4])), help="Tickers separated by commas. Swap in any that you think are a fairer match.")
    tks = loaders.peer_list(s)
    with st.spinner("Loading companies"):
        ps_ = loaders.load_peers(s, tks)
    if not tks:
        st.caption("Type a few competitors' tickers above.")
    elif not ps_:
        st.info(loaders.NO_FACTS)
    else:
        missing = set(tks) - {p["ticker"] for p in ps_}
        if missing:
            st.caption(f"No data for {', '.join(sorted(missing))}.")
        df = comps.peer_table(c, ps_)
        med = comps.peer_medians(df)
        pe = float(med["Forward P/E"])
        if ok(vals["Peer multiples"]) and ok(pe) and ok(c["eps_fwd"]):
            equation((f"{T}'s forward EPS", money(c["eps_fwd"], cur), "profit per share, next year"), "×", ("Peers' forward P/E", times(pe), "the middle one"), "=", ("Implied value", money(c["eps_fwd"] * pe, cur), "a share"))
        a, b = st.columns(2, gap="large")
        for col, lab, term, title in ((a, "Forward P/E", "fwd_pe", "price for each $1 of next year's profit"), (b, "Operating margin", "margin", "profit kept from each $1 of sales")):
            q = df[lab].dropna()
            if len(q) < 2:
                continue
            fmt = times if "P/E" in lab else (lambda z: pct(z, 0))
            q = q.sort_values()
            fig = go.Figure(go.Bar(y=q.index, x=q.values, orientation="h", marker_color=[BLUE if t == T else GREY for t in q.index], width=.6, text=[fmt(z) for z in q],
                                   textposition="outside", cliponaxis=False, hoverinfo="skip"))
            fig.update_xaxes(visible=False, range=[min(0, q.min() - .25 * (q.max() - q.min())), q.max() + .2 * (q.max() - min(0, q.min()))])
            with col:
                label(f"**{lab}:** {title}", term)
                show(style(fig, "", 70 + 42 * len(q), legend=False, ygrid=False), f"{lab}: {T} {fmt(df[lab].iloc[0])}, middle of the others {fmt(float(med[lab]))}.")
        for line in comps.reading(df):
            st.markdown(f"- {line}")
        with st.expander("All the numbers"):
            disp = pd.DataFrame({"Name": df["Name"], "Market cap": [money(float(z), cur) for z in df["Market cap"]],
                                 **{lab: [(times if comps.COLUMNS[lab][1] == "x" else pct)(float(z)) for z in df[lab]] for lab in ("Forward P/E", "Revenue growth", "Operating margin")}})
            st.dataframe(disp)
            st.caption(f"Market caps are in {cur}. n/a usually means the company lost money.")
