"""Valuation: what a share could be worth, worked out three ways."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
import ui
from stockapp import baserates, dcf, peers as comps
from ui import (BLUE, GREY, INK, MUTED, ORANGE, answer, equation, esc, exact, keep, kept, label, money, ok, pct, read_this, show, stat, style,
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
    note = "This is the average of the methods, using your weights below. Nobody knows the true value, so treat it as a rough guide."
    if len(good) > 1 and max(good) / min(good) > 1.6:
        note = f"Be careful: the methods disagree a lot, from {money(min(good), cur)} to {money(max(good), cur)}, so this estimate is shaky."
    missing = [NAMES[k] for k, v in vals.items() if not ok(v) and kept(f"mix_{k}", loaders.METHODS[k])]
    if missing:
        note += f" {' and '.join(missing)} couldn't give an answer, so the rest share the weight."
    st.caption(esc(note))
else:
    st.info("There isn't enough data to value this company right now.")
t_all, t_cash, t_peers = st.tabs(["Fair value", NAMES["Cash flow model"], NAMES["Peer multiples"]])


def price_line(fig):
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")


# ================================================================== the answer
with t_all:
    left, right = st.columns([2, 3], gap="large")
    with left:
        label("How much do you trust each method?", "fair_value", heading=True)
        about = {"Cash flow model": "What the owners put in, plus the extra profit the bank should make." if bank else
                 "Discounted cash flow: adds up the cash the company should make in the future. Best for steady, profitable companies.",
                 "Peer multiples": "Prices it like similar companies, using their P/E ratio. Quick, but wrong if the whole group is overpriced.",
                 "Analyst targets": "The average price target from professionals. Often too hopeful."}
        for k, start in loaders.METHODS.items():
            st.slider(NAMES[k], 0, 10, key=keep(f"mix_{k}", start), help=about[k])
        st.caption("They start equal, because averaging several estimates usually beats picking one. Slide one to 0 to leave it out.")
    with right:
        label("What each method says", None, heading=True)
        st.table(pd.DataFrame({"Value per share": [esc(money(v, cur)) for v in vals.values()],
                               "Against price": [pct(v / price - 1, 0, True) if ok(v) else "n/a" for v in vals.values()],
                               "Counts for": [pct(share.get(k, 0), 0) for k in vals]}, index=[NAMES[k] for k in vals]))
        terms(("Excess return", "book") if bank else ("DCF", "dcf"), ("Peer comparison", "peers"), ("Analyst targets", "target"))

    tg = s.analyst.get("targets") or {}
    peer_vals = []
    if ok(vals["Peer multiples"]):
        pt = comps.peer_table(c, loaders.load_peers(s, loaders.peer_list(s))).iloc[1:]["Forward P/E"].dropna()
        peer_vals = list(pt * c["eps_fwd"]) if ok(c["eps_fwd"]) and c["eps_fwd"] > 0 else []
    f = loaders.get_forecast(s, 252)
    year = s.prices.iloc[-252:]
    rows = [(f"{NAMES['Cash flow model']}, bear to bull", cases.get("Bear"), cases.get("Bull"), vals["Cash flow model"]),
            ("Lowest to highest peer P/E", min(peer_vals, default=None), max(peer_vals, default=None), vals["Peer multiples"]),
            ("Lowest to highest analyst", tg.get("low"), tg.get("high"), vals["Analyst targets"]),
            ("Forecast for 1 year from now", price * np.exp(f["q10"]), price * np.exp(f["q90"]), price * np.exp(f["q50"])),
            ("Its prices this past year", float(year.min()), float(year.max()), None)]
    rows = [r for r in rows if ok(r[1]) and ok(r[2]) and r[2] > r[1]]
    label("Every method against today's price", "fair_value", heading=True)
    fig = go.Figure()
    for n, lo, hi, dot in rows:
        n = f"{n}<br><b>{money(lo, cur)} to {money(hi, cur)}</b>"      # in the label, where no line can cross it
        fig.add_trace(go.Bar(y=[n], x=[hi - lo], base=[lo], orientation="h", marker_color="#9dc8f7", width=.4, showlegend=False, 
                             hovertemplate=f"{money(lo, cur)} to {money(hi, cur)}<extra>{n}</extra>"))
        if ok(dot):
            fig.add_trace(go.Scatter(x=[dot], y=[n], mode="markers", marker=dict(size=12, color=BLUE), showlegend=False, hovertemplate=f"{money(dot, cur)}<extra>{n}</extra>"))
    price_line(fig)
    if ok(fair):
        fig.add_vline(x=fair, line=dict(color=ORANGE, width=2), annotation_text=f"Your fair value {money(fair, cur)}", annotation_position="bottom", annotation_font_color="#b8480f")
    fig = style(fig, "", 130 + 50 * len(rows), legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=34, b=34))
    fig.update_xaxes(range=[0, max([price, *(r[2] for r in rows)]) * 1.06], showticklabels=False)
    fig.update_yaxes(autorange="reversed")
    show(fig, f"Your fair value is {money(fair, cur)} and today's price is {money(price, cur)}.")
    read_this("each bar runs from a method's low case to its high case, and the dot is its answer. Move the sliders and the orange line moves. Bankers call this a football field.")
    if ok(fair):
        with st.expander("How this is calculated"):
            st.markdown("Fair value is the average of the methods, using your weights. The other tabs show how each method gets its own number.")
            parts = [(NAMES[k], f"{share[k]:.0%} × {money(v, cur)}") for k, v in vals.items() if ok(v) and share.get(k)]
            equation(*[z for p in parts for z in (p, "+")][:-1], "=", ("Fair value", money(fair, cur), "a share"))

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
        label("How this is calculated", None, heading=True)
        equation(("Return on equity", pct(v["roe"]), "profit on owners' money"), "−", ("Cost of equity", pct(v["ke"]), "the return owners need"), "=",
                 ("Extra return", pct(v["roe"] - v["ke"]), "fades to zero in 10 years"))
        equation(("Book value per share", money(v["book"], cur), "what owners put in"), "+", ("Excess return", money(v["per_share"] - v["book"], cur), "10 years of it, in today's money"), "=",
                 ("Intrinsic value", money(v["per_share"], cur), "a share"))
        with st.expander("The exact formula"):
            st.latex(r"V=B_0+\sum_{t=1}^{10}\frac{(ROE_t-k_e)\,B_{t-1}}{(1+k_e)^t}")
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
        with st.expander("Long-term assumptions"):
            x = st.columns(3, gap="large")
            x[0].slider("Growth after year 10", *lim["tg"], step=0.1, format="%.1f%%", key=dkey("tg"),
                        help="Also called terminal growth. " + ("It starts at about how fast the whole economy grows, because nothing outgrows that forever." if d["tg"] >= 3.9 else
                             "The economy grows about 4% a year. This starts lower, because growth too close to the discount rate gives silly answers."))
            x[0].caption("Starts at about the economy's own growth." if d["tg"] >= 3.9 else "Starts below the economy's growth of 4%.")
            x[1].slider("Sales gained per \\$1 reinvested", *lim["s2c"], step=0.1, key=dkey("s2c"),
                        help="Also called sales to capital. Higher means growth needs less money. It starts at the company's sales divided by the money the business uses, "
                             "without goodwill (what it overpaid for past purchases), and is kept between 1 and 4.")
            x[1].caption("Starts at what the company gets today" + (", capped at 4." if d["s2c"] >= 4 else "."))
            x[2].slider("Return on new investment after year 10", *lim["roic"], step=0.1, format="%.1f%%", key=dkey("roic"),
                        help="Also called ROIC. It starts three points above the discount rate: a good company keeps a small edge, but rivals wear most of it away.")
            x[2].caption("Starts 3 points above the discount rate." if d["roic"] > 10.05 else "Starts at 10%, a normal return for a business.")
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
            with st.expander("How this is calculated"):
                rc = c["report_currency"]
                M = lambda a: money(a, rc)  # noqa: E731
                r1 = v["table"].iloc[0]
                label("**1. Free cash flow**", "fcf")
                st.markdown("What's left for the owners after costs, tax and the money needed to grow. This is year 1:")
                equation(("Revenue", M(r1["Revenue"])), "×", ("Operating margin", pct(r1["Operating margin"])), "×", ("Kept after tax", pct(1 - i.tax, 0)), "−",
                         ("Reinvestment", M(r1["Reinvestment"]), "to grow"), "=", ("Free cash flow", M(r1["Free cash flow"])))
                label("**2. What that cash is worth today**", "terminal")
                st.markdown(f"Cash you get later is worth less. At a discount rate of {pct(i.wacc)}, \\$1 in 10 years is worth {1 / (1 + i.wacc) ** 10 * 100:.0f} cents now.")
                pv = [*v["table"]["Present value"], v["pv_terminal"]]
                fig = go.Figure(go.Bar(x=[*map(str, range(1, 11)), "After"], y=pv, marker_color=[BLUE] * 10 + [ORANGE], width=.65,
                                       text=[M(a) for a in pv], textposition="outside", cliponaxis=False, textfont_size=10, hoverinfo="skip"))
                fig.update_yaxes(visible=False)
                fig.update_xaxes(title="Year", type="category", tickangle=0)
                show(style(fig, "", 280, legend=False), f"{v['terminal_share']:.0%} of the value comes after year 10.")
                read_this(f"the orange bar is the terminal value, everything after year 10. It's {v['terminal_share']:.0%} of the total."
                          + (" So this answer leans heavily on the far future." if v["terminal_share"] > .75 else ""))
                label("**3. Value per share**", "intrinsic")
                equation(("All those bars", M(v["enterprise"])), "+", ("Cash", M(i.cash), "already in the bank"), "−", ("Debt", M(i.debt + i.minority), "and other owners' share"), "÷",
                         ("Shares", f"{i.shares / 1e9:.2f}B"), "=", ("Intrinsic value", money(v["per_share"], cur), "a share"))
                if s.fx != 1:
                    st.caption(f"Converted at {s.fx:.4f} {cur} per {rc}.")
                label("**4. Where the discount rate comes from**", "wacc")
                st.markdown("It's the average return the company's two groups of investors need, weighted by how much money each has in it.")
                equation(("Cost of equity", f"{w['equity_weight']:.0%} × {pct(w['cost_equity'])}", "shareholders, from CAPM"), "+",
                         ("Cost of debt", f"{1 - w['equity_weight']:.0%} × {pct(w['cost_debt'] * (1 - w['tax']))}", "lenders, after tax"), "=", ("WACC", pct(w["wacc"])))
                if abs(i.wacc - w["wacc"]) > .0006:
                    st.caption(f"You set it to {pct(i.wacc)} above.")
                exact(r"FCF_t=Rev_t\times margin_t\times(1-tax)-\frac{\Delta Rev_t}{\text{sales per \$1}}",
                      r"EV=\sum_{t=1}^{10}\frac{FCF_t}{(1+WACC)^{t-0.5}}+\frac{TV}{(1+WACC)^{9.5}}", r"TV=\frac{NOPAT_{11}\,(1-g/ROIC)}{WACC-g}",
                      r"WACC=\frac{E}{E+D}\,k_e+\frac{D}{E+D}\,k_d\,(1-tax)")
                st.markdown("**Every year**")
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
