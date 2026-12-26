"""Valuation: what a share could be worth, worked out three ways."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
import ui
from stockapp import baserates, dcf, peers as comps
from stockapp.weights import round_100
from ui import (BLUE, GREY, INK, MUTED, ORANGE, answer, equation, esc, exact, keep, label, money, ok, pct, read_this, show, split_100, stat, style,
                times)

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()
c, cur, price, T = s.company, s.cur, s.price, s.ticker
bank, why_not = s.is_bank, loaders.can_value(s)
insurer = loaders.is_insurer(s)
firm = "insurer" if insurer else "bank"
NAMES = {"Cash flow model": "Excess return model" if bank else "DCF", "Peer multiples": "Peer comparison", "Analyst targets": "Analyst targets"}
fair, share, vals = loaders.blended(s)
cases = loaders.scenario_values(s)
shown = round_100(share)                       # what each method really counts for, after any without an answer drop out
kind, sales_growth, avg_margin = loaders.kind(s)
ahead = loaders.next_growth(s)                  # next year's sales growth, from analysts
mix, start = loaders.mix(s), loaders.start_mix(s)
broken = need = None                           # DCF assumptions that can't work together, and what today's price needs
if not bank and not why_not:
    try:
        dcf.value(loaders.dcf_inputs(s))
        need = dcf.price_needs(loaders.dcf_inputs(s), price)
    except ValueError as e:
        broken = str(e)


def own(a):
    """An amount from the company's accounts, in the currency it reports in."""
    m = money(a, c["report_currency"])
    return m.replace("$", "US$") if c["report_currency"] == "USD" != cur else m


def direction(g):
    """A growth rate as part of a sentence."""
    return f"{'grow' if g >= 0 else 'fall'} {pct(abs(g))}"


def against(v):
    d = v / price - 1
    return "about the same as today's price" if abs(d) < .05 else f"{abs(d):.0%} {'above' if d > 0 else 'below'} today's price"


mine = "fair value" in loaders.own_settings(s)
plain = loaders.blended(s, standard=True)[0] if mine else fair
level, reasons = loaders.trust(s, fair, share, vals) if ok(fair) else ("none", [])
name = "Fair value" if mine else "Our fair value"

label("Fair value: what is a share worth?", "fair_value", heading=True)
with st.container():            # one block whatever happens, so the tabs below stay where they are
    if ok(fair):
        answer(f"There's no reliable fair value here. {'Your settings' if mine else 'Our methods'} give <b>{money(fair, cur)}</b> a share." if level == "none" else
               f"Mostly analyst targets: <b>{money(fair, cur)}</b> a share, {against(fair)} of {money(price, cur)}." if level == "opinion" else
               f"{'With your settings, fair value' if mine else 'Our fair value'} is about <b>{money(fair, cur)}</b> a share, {against(fair)} of {money(price, cur)}.")
        if level != "opinion" and fair < price * .9:
            low_model = share.get("Cash flow model") and vals["Cash flow model"] < price * .9
            st.markdown("**That isn't proof it's overpriced.** " + (
                "Buyers are counting on a future that these methods can't see." if level == "none" else
                f"It comes from its peers, which cost less for each \\$1 of profit. Buyers may see {T} as safer or better than they are." if not low_model else
                "Our methods only look at its profit and book value, and buyers may count on more than that." if insurer else
                f"Our model lets {T}'s extra profit fade within 10 years, and buyers may expect it to last longer." if bank else
                f"This is common for large, successful companies{', above all in tech' if c['sector'] in ('Technology', 'Communication Services') else ''}. Our methods are careful about growth, and buyers often pay for more."))
        elif level != "opinion" and fair > price * 1.1:
            st.markdown("**That isn't a sign to buy.** Investors may expect growth or profit margins to fall, or want a higher return for the risk.")
        note = {"none": "Don't lean on this number. ", "shaky": "This one is shaky. ", "rough": "A rough guide, because nobody knows the true value. ", "opinion": ""}[level] + " ".join(reasons)
        if mine and ok(plain):
            note += f" Our standard settings give {money(plain, cur)}."
        missing = [NAMES[k] for k, v in vals.items() if not ok(v) and mix[k] and k != "Peer multiples" and not broken]
        if missing:
            note += f" The {' and '.join(missing)} couldn't give an answer, so the rest share the weight."
        st.caption(esc(note))
    elif not broken:
        st.info("There isn't enough data to value this company right now.")
    if broken:
        st.warning(f"{broken} So the DCF is left out for now. Change them on the DCF tab, or press Reset there.")
t_all, t_cash, t_peers = st.tabs(["Fair value", NAMES["Cash flow model"], NAMES["Peer multiples"]])


def price_line(fig):
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")


# ================================================================== the answer
with t_all:
    left, right = st.columns([2, 3], gap="large")
    with left:
        label("How much should each method count?", "fair_value", heading=True)
        about = {"Cash flow model": "What the owners put in, plus the extra profit the " + firm + " should make." if bank else
                 "Discounted cash flow: adds up the cash the company should make in the future. The steadier the company, the easier that is to guess.",
                 "Peer multiples": "Prices it like similar companies, using their P/E ratio. The more alike they are, the more they count. Quick, but wrong if the whole group is overpriced.",
                 "Analyst targets": "The average price target from professionals. It's an opinion, not a method."}
        split_100({NAMES[m]: k for m, k in loaders.mix_keys(s).items()}, {NAMES[m]: v for m, v in start.items()}, {NAMES[m]: v for m, v in about.items()})
        st.caption("The weights always total 100%. Move one and the others adjust.")
        gone = [NAMES[k] for k in vals if mix[k] and not share.get(k)]
        if gone and share:
            st.caption(f"{' and '.join(gone)} {'has' if len(gone) == 1 else 'have'} no answer for {T}, so {'it counts' if len(gone) == 1 else 'they count'} for 0% and the rest share the weight.")
    with right:
        label("What each method says", None, heading=True)
        st.table(pd.DataFrame({"Value per share": [esc(money(v, cur)) for v in vals.values()],
                               "Against price": [pct(v / price - 1, 0, True) if ok(v) else "n/a" for v in vals.values()],
                               "Counts for": [f"{shown.get(k, 0)}%" for k in vals]}, index=[NAMES[k] for k in vals]))

    grew = f"{T}'s sales {'grew' if sales_growth >= 0 else 'fell'} {pct(abs(sales_growth), 0)} a year over its last reports" if ok(sales_growth) else ""
    st.markdown(f"**We start at {start['Cash flow model']}% {'excess return model' if bank else 'DCF'} and {start['Peer multiples']}% peers,** because " + (
        f"people who value banks mostly compare them with other banks{', and insurers work much the same way' if insurer else ''}." if bank else
        f"that's where we start every company growing {'over' if kind == 'fast' else 'under'} {comps.FAST:.0%} a year. It doesn't suit {T} well, which is one more reason not to lean on the result." if level == "none" else
        f"{grew}{f', and analysts expect {pct(ahead, 0)} next year' if ok(ahead) else ''}. With growth that fast, most of the value is far in the future and hard to guess, so the DCF counts for less." if kind == "fast" else
        f"{grew}, but analysts expect only {pct(ahead, 0)} next year, so we treat it as a slower grower. For those, the coming years are usually easier to guess, so the DCF counts for more." if ok(sales_growth) and sales_growth > comps.FAST else
        f"{grew or 'most companies grow slowly'}. Below {comps.FAST:.0%}, the coming years are usually easier to guess, so the DCF counts for more than it does for a fast grower.")
        + ("" if level == "none" else " The exact split is our judgement."))
    with st.expander("Why these weights?"):
        st.markdown("There's no official formula. Professionals use judgement, so here are our reasons.")
        pros = ("- **What professionals do:** in a [study of analyst reports on banks](https://www.bayes.city.ac.uk/__data/assets/pdf_file/0010/729694/Brownen-Trinh-et-al-2023-How-equity-research-analysts-value-banks.pdf), "
                "multiples like P/E were used 1,704 times, against 174 for models like ours. Some reports use both. So peers count for more.\n"
                + ("- **What we tested:** on 40 US insurers, any mix from 20% to 90% for the model came about equally close to the share price. So 30% is our judgement, leaning on what professionals do.\n" if insurer else
                   "- **What we tested:** on 15 big US banks, almost any mix matched prices about equally well. So 30% for the model is our judgement, leaning on what professionals do.\n")) if bank else (
                "- **What professionals do:** in a [survey of 1,980 analysts and investors](https://econpapers.repec.org/RePEc:wly:revfec:v:37:y:2019:i:2:p:219-233), 93% used multiples like P/E "
                "and 79% used a method like DCF. So most use both, and so do we. It didn't ask how much weight each one gets.\n"
                f"- **What we tested:** we valued 562 US companies in past years with different mixes. When sales grew under {comps.FAST:.0%} a year, anything from 10% to 50% DCF came about equally close to the share price, so 40% is our judgement. "
                "For faster growers, the less the DCF counted, the closer we got, though the differences were small up to about 40%. We keep 20%, because it's the only method here that looks at the business itself.\n")
        pros += "- **What the test left out:** old analyst forecasts aren't free, so it used past sales growth and last year's P/E. " + ("" if bank else f"The step at {comps.FAST:.0%} growth is ours too, so a company close to it could use either split.") + "\n"
        st.markdown(pros + "- **Why analysts start at 0%:** a target is an opinion built from these same methods, so it would count them twice. In a "
                    "[study of analyst reports](https://www.nber.org/digest/apr03/information-equity-analyst-reports), only a little over half of targets were reached within a year. Raise it if you trust them.\n"
                    "- **What this can't do:** close to the price doesn't mean right. In our test, no mix could tell which stocks would do better later.")

    tg = s.analyst.get("targets") or {}
    peer_vals = []
    if ok(vals["Peer multiples"]):
        df, ticks, _ = loaders.peer_prices(s)
        pt = df["Forward P/E"].iloc[1:][comps.counts(df, ticks) > 0]
        peer_vals = list(pt * c["eps_fwd"]) if ok(c["eps_fwd"]) and c["eps_fwd"] > 0 else []
    f = loaders.get_forecast(s, 252)
    year = loaders.real_prices(s).iloc[-252:]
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
        fig.add_vline(x=fair, line=dict(color=ORANGE, width=2), annotation_text=f"{name} {money(fair, cur)}", annotation_position="bottom", annotation_font_color="#b8480f")
    fig = style(fig, "", 130 + 50 * len(rows), legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=34, b=34))
    fig.update_xaxes(range=[0, max([price, *(r[2] for r in rows)]) * 1.06], showticklabels=False)
    fig.update_yaxes(autorange="reversed")
    show(fig, f"{name} is {money(fair, cur)} and today's price is {money(price, cur)}.")
    read_this("each bar runs from a method's low case to its high case, and the dot is its answer. Change the weights and the orange line moves.")
    below = [k for k in ("Cash flow model", "Peer multiples") if ok(vals[k]) and vals[k] < price * .9]
    if below:
        names = {"Cash flow model": f"the {firm} model" if bank else "the DCF", "Peer multiples": "the P/E value"}
        with st.expander(f"Why {'are' if len(below) == 2 else 'is'} {' and '.join(names[k] for k in below)} below the price?"):
            pts = []
            if "Cash flow model" in below and bank:
                b = loaders.bank_value(s)
                pts += [f"**The model assumes the extra profit fades.** {T} earns {pct(b['roe'])} a year on its owners' money, and they need {pct(b['ke'])}. We let that gap close over 10 years, because competitors catch up. "
                        "Buyers today are betting that it lasts longer.",
                        f"**Buyers pay for more than the book value.** The price is {times(price / b['book'])} what the owners have put in, and our model supports {times(b['per_share'] / b['book'])}. "
                        "Things like a trusted name and a huge customer base aren't in the book value."
                        + (" Berkshire also owns whole railways and factories, which can be worth more than their book value." if T.startswith("BRK") else "")]
            elif "Cash flow model" in below:
                now, mix_ = loaders.dcf_inputs(s), need["together"] if need else {}
                slows = now.growth > now.terminal_growth + .005
                pts += [f"**A DCF is careful about growth.** " + (f"A company that already had its boom rarely repeats it, so ours grows sales {pct(now.growth)} a year for 5 years and then slows down." if slows else
                                                                 f"Ours has sales {direction(now.growth)} a year, because that's what its own numbers point to.") + " Buyers today pay for more than that. "
                        + (f"One mix that reaches today's price has sales {'growing' if mix_['growth'] >= 0 else 'falling'} {pct(abs(mix_['growth']))} a year, {pct(mix_['margin_target'])} of sales kept as operating profit and a discount rate of {pct(mix_['wacc'])}. "
                           f"Ours uses {pct(now.growth)}, {pct(now.margin_target)} and {pct(now.wacc)}." if ok(mix_.get("growth")) else f"The {NAMES['Cash flow model']} tab shows how much more."),
                        "**Prices rose faster than profits.** In our test, the typical US giant cost 17 times its yearly profit in 2012 and 31 times in 2025. So a DCF like ours went from above the price to below it "
                        "(11 companies in 2012, 46 in 2025). Higher interest rates are part of it, but not all: in 2021 they were lower than in 2012, and the DCF was already below the price.",
                        "**Buybacks don't close the gap.** Fewer shares means a bigger slice each, but the company spent its cash to get there."]
            if "Peer multiples" in below and ok(c["pe_fwd"]) and ok(c["eps_fwd"]):
                pts.append(f"**P/E prices it like its rivals.** Investors pay {times(c['pe_fwd'])} the next 12 months' profit for {T}, and {times(vals['Peer multiples'] / c['eps_fwd'])} for its peers. "
                           "The gap is what they pay extra for things like a strong brand or steadier profit.")
            pts.append("**So a gap isn't proof that a stock is overpriced.** " + ("" if bank else f"We checked 45 big companies in December 2026, and the typical DCF came out {1 - dcf.TYPICAL_RATIO:.0%} below the price. ")
                       + "We didn't bend the numbers to fit, because then they'd only repeat the price.")
            st.markdown("\n".join(f"- {x}" for x in pts))
    if ok(fair):
        with st.expander("How this is calculated"):
            st.markdown("Fair value is the average of the methods, using your weights. The other tabs show how each method gets its own number.")
            parts = [(NAMES[k], f"{shown[k]}% × {money(v, cur)}") for k, v in vals.items() if ok(v) and share.get(k)]
            equation(*[z for p in parts for z in (p, "+")][:-1], "=", ("Fair value", money(fair, cur), "a share"))

# ================================================================== future cash
with t_cash:
    if why_not:
        st.info(why_not)
    elif bank:
        d = loaders.bank_defaults(s)
        label(f"Excess return model, for {firm}s", "book", heading=True)
        st.markdown(("A DCF doesn't suit insurers, because they hold customers' money to pay future claims. " if insurer else "A DCF doesn't suit banks, because lending money is their business. ") + "So we start with **book value**, which is what the owners have put in, "
                    "then add the **excess return**, which is the profit it makes on top of what they need.")
        x = st.columns(3, gap="large")
        x[0].slider("Return on equity (ROE)", 0.0, 35.0, step=0.1, format="%.1f%%", key=keep(f"bank_roe_{T}", d["roe"]))
        x[0].caption(f"Profit made on each \\$1 of owners' money. **Why {d['roe']:.1f}%?** It's what it made last year for ordinary shareholders. It fades over 10 years, because competitors catch up.")
        x[1].slider("Payout ratio", 0.0, 100.0, step=1.0, format="%.0f%%", key=keep(f"bank_pay_{T}", d["pay"]))
        x[1].caption(f"The share of profit paid out as dividends. **Why {d['pay']:.0f}%?** It's what it paid in its last financial year. Buybacks aren't counted.")
        x[2].slider("Cost of equity", 5.0, 18.0, step=0.1, format="%.1f%%", key=keep(f"bank_ke_{T}", min(max(d["ke"], 5.0), 18.0)))
        x[2].caption(esc(f"The yearly return shareholders need. **Why {d['ke']:.1f}%?** It's CAPM: {pct(s.rate)} risk-free rate + {s.beta:.2f} beta × {pct(s.erp)} equity risk premium."))
        v = loaders.bank_value(s)
        label("How this is calculated", None, heading=True)
        equation(("Return on equity", pct(v["roe"]), "profit on owners' money"), "−", ("Cost of equity", pct(v["ke"]), "the return owners need"), "=",
                 ("Extra return", pct(v["roe"] - v["ke"]), "fades to zero in 10 years"))
        equation(("Book value per share", money(v["book"], cur), f"what owners put in, {v['date']:%b %Y}"), "+", ("Excess return", money(v["excess"], cur), "10 years of it, in today's money"),
                 *(("+", ("Time since then", money(v["since"], cur), "the return owners need, less dividends paid")) if v["age"] else ()), "=",
                 ("Intrinsic value", money(v["per_share"], cur), "a share"))
        with st.expander("The exact formula"):
            st.latex(r"V_0=B_0+\sum_{t=1}^{10}\frac{(ROE_t-k_e)\,B_{t-1}}{(1+k_e)^t}\qquad V=V_0(1+k_e)^{a}-a\,D")
            st.caption(f"*a* is the {v['age']:.1f} years since that balance sheet, and *D* is a year of dividends. Return on equity is the profit for ordinary shareholders ÷ their average share of the equity, so preferred shares are left out.")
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
        this = base.revenue * (1 + (base.growth if base.first is None else base.first))
        when = f"the year to {notes['year']:%b %Y}" if notes["year"] is not None else "this financial year"
        st.markdown(esc(f"**It starts from this year's sales:** {own(this)} for {when}, "
                        + (f"{'up' if base.first >= 0 else 'down'} {pct(abs(base.first))}. That's the analysts' estimate" if base.first is not None else "our estimate, because there are no analyst estimates") + "."))
        if notes["young"]:
            st.warning(f"{T} lost money in one of its last few annual reports. A DCF needs a steady record to build on, so don't lean on this answer.")
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(width="content"):
                label("Three assumptions decide the answer", None, heading=True)
            st.button("Reset", icon=":material/restart_alt:", on_click=reset)
        x = st.columns(3, gap="large")
        with x[0]:
            label("Revenue growth", "rev_growth")
            st.slider("Growth", *lim["g"], step=0.1, format="%.1f%%", key=dkey("g"), label_visibility="collapsed")
            st.caption("How fast sales grow each year, for the next 5 years.")
            why_g = (f"**Revenue growth, {d['g']:.1f}%:** " + (f"Analysts expect sales to {direction(notes['near'])} next year" if notes["from_analysts"] else f"Sales {'grew' if notes['near'] >= 0 else 'fell'} {pct(abs(notes['near']))} a year recently")
                     + f", but fast or slow growth rarely lasts. So that counts for a third, and the {dcf.TYPICAL_GROWTH:.0%} of a typical big company counts for two thirds."
                     + (" A fall can also come from selling part of the business, which sales alone can't show." if notes["near"] < 0 and not notes["swing"] else "")
                     + (f" We count only the first {dcf.NEAR_CAP:.0%} of the {pct(notes['near'])}, because companies growing faster than that usually managed about 15% a year over 5 years."
                          if notes["near"] > dcf.NEAR_CAP else " In past company filings, this came closest."))
        with x[1]:
            label("Operating margin", "margin")
            st.slider("Margin", *lim["m"], step=0.1, format="%.1f%%", key=dkey("m"), label_visibility="collapsed")
            st.caption(f"Profit kept from each \\$1 of sales, before interest and tax. Latest: {pct(base.margin_now)}.")
            why_m = (f"**Operating margin, {d['m']:.1f}%:** " + (
                "It's the last 12 months. Sales jumped this year and analysts expect some of that to reverse, which usually means prices moved, such as oil or gas. Margins move with them, so older years don't fit" if notes["swing"] else
                "It's the average of its last 3 annual reports, which predicted later margins better than the latest one alone" if notes["kept"] == 3 else
                f"It's the average of its last {notes['kept']} annual reports. We leave out years with less than half today's margin, because the business has changed since then" if notes["kept"] == 2 else
                "It's the latest annual report alone. The years before had less than half today's margin, and the business has changed since then") + ".")
        with x[2]:
            label("Discount rate (WACC)", "wacc")
            st.slider("WACC", *lim["w"], step=0.1, format="%.1f%%", key=dkey("w"), label_visibility="collapsed")
            st.caption("The yearly return investors need for this much risk.")
            why_w = (f"**Discount rate, {d['w']:.1f}%:** It blends {pct(w['cost_equity'])} for shareholders "
                       f"({w['equity_weight']:.0%} of the money) and {pct(w['cost_debt'])} for lenders ({1 - w['equity_weight']:.0%}), less the tax saved on interest."
                     + (f" It starts from the US bond yield of {pct(loaders.dcf_rate(s))}, because {T} reports in US dollars." if loaders.dcf_rate(s) != s.rate else ""))
        if loaders.low_rate(s):
            st.warning(f"**A discount rate of {pct(loaders.dcf_inputs(s).wacc)} is very low.** A government bond pays {pct(loaders.dcf_rate(s))}. It's this low {loaders.why_low(s)}. That may not last. "
                       "One point more would lower the value a lot, as the chart below shows.")
        with st.expander(f"Why {d['g']:.1f}%, {d['m']:.1f}% and {d['w']:.1f}%?"):
            st.markdown("\n".join(f"- {x_}" for x_ in (why_g, why_m, why_w)))
        with st.expander("Long-term assumptions"):
            x = st.columns(3, gap="large")
            x[0].slider("Growth after year 10", *lim["tg"], step=0.1, format="%.1f%%", key=dkey("tg"),
                        help="Also called terminal growth. " + ("It starts at about how fast the whole economy grows, because nothing outgrows that forever." if d["tg"] >= 3.9 else
                             "The economy grows about 4% a year. This starts lower, because growth too close to the discount rate gives silly answers."))
            x[0].caption("Starts at about the economy's own growth." if d["tg"] >= 3.9 else "Starts below the economy's growth of 4%.")
            x[1].slider("Sales gained per \\$1 reinvested", *lim["s2c"], step=0.1, key=dkey("s2c"),
                        help="Also called sales to capital. Higher means growth needs less money. It starts at the company's sales divided by the money the business uses, "
                             "without goodwill (what it overpaid for past purchases), and is kept between 1 and 4.")
            x[1].caption("New yearly sales from each \\$1 it invests. Starts at what the company gets today" + (", capped at 4." if d["s2c"] >= 4 else "."))
            x[2].slider("Return on new investment after year 10", *lim["roic"], step=0.1, format="%.1f%%", key=dkey("roic"),
                        help="Also called ROIC: the yearly profit from each $1 put back into the business. Higher means growth costs less. In US company filings, companies keeping over 20 cents of "
                             "each $1 of sales earned 18% to 32% on new money 6 to 10 years later, and others 13% to 24%. We start a little above the low end, because companies that failed are missing from that data.")
            hi = base.margin_target >= dcf.HIGH_MARGIN
            x[2].caption("Yearly profit from each \\$1 it invests by then. " + ("Starts 3 points above the discount rate." if base.terminal_roic > dcf.LASTING_RETURN["high" if hi else "other"] + 1e-9 else
                         f"Starts at {d['roic']:.0f}%, a little above the low end of what {'high-margin' if hi else 'other big'} companies really earned."))
        i = loaders.dcf_inputs(s)
        v = None if broken else dcf.value(i)
        if broken:
            st.warning(f"{broken} Raise the discount rate, lower the growth after year 10, or press Reset.")
        if v and v["per_share"] == 0:
            st.warning("The answer is zero, because with these assumptions the company never makes enough cash to cover its debt.")
        elif v:
            label("Intrinsic value: what a share is worth", "intrinsic", heading=True)
            r = st.columns(3)
            for col, k in zip(r, ("Bear", "Base", "Bull")):
                if k in cases:
                    stat(col, f"{k} case", None, money(cases[k], cur), against(cases[k]).capitalize(), big=True)
            (g0, m0, w0), (g1, m1, w1) = dcf.BEAR, dcf.BULL
            three = lambda g_, m_, w_: f"{pct(i.growth + g_)} growth, {pct(i.margin_target * m_)} margin, {pct(i.wacc + w_)} discount rate"  # noqa: E731
            st.caption(f"**Bear:** {three(g0, m0, w0)}. **Bull:** {three(g1, m1, w1)}."
                       + (" Being below the price isn't a warning by itself. The Fair value tab says why it's common." if v["per_share"] < price * .9 else
                          f" Being above the price isn't a sign to buy. It means investors expect less than this: slower growth, a margin below {pct(i.margin_target, 0)}, or a higher discount rate." if v["per_share"] > price * 1.1 else ""))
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
            fig.update_xaxes(visible=False, range=[-m * 1.6, m * 1.6])
            fig.add_vline(x=0, line=dict(color=GREY, width=1.5))
            show(fig, f"{wm[0][0].split('<')[0]} changes the value most.")
            read_this(f"each bar shows how much the {money(v['per_share'], cur)} would change if that one assumption is wrong. The top one deserves the most thought.")
            alone, both = need["alone"], need["together"]
            grp = baserates.group_for(i.revenue * loaders.usd_rate(s))
            label("Reverse DCF: what does today's price assume?", "reverse_dcf", heading=True)
            if ok(both["growth"]):
                st.markdown(esc(f"For {money(price, cur)} to be fair, sales would need to {direction(both['growth']).split()[0]} **{pct(abs(both['growth']))} a year** for the next five years, with an operating margin of **{pct(both['margin_target'])}** "
                                f"and a discount rate of **{pct(both['wacc'])}**, all at once."))
            else:
                st.markdown("Even with all three assumptions much better, this model can't reach today's price. Investors must expect a very different business." if v["per_share"] < price else
                            "Even with all three assumptions much worse, this model stays above today's price.")
            if any(ok(a) for a in (*alone.values(), *both.values())):
                show_ = lambda a: pct(a) if ok(a) else "not enough"  # noqa: E731
                st.table(pd.DataFrame({"Recent": [pct(notes["cagr"]), pct(base.margin_now), pct(w["wacc"])],
                                       "Needed, all together": [show_(both[k]) for k in alone], "Needed, only this one": [show_(a) for a in alone.values()]},
                                      index=["Revenue growth, a year", "Operating margin", "Discount rate"]))
                odds = f" In the past, {baserates.in_words(baserates.share_at_least(both['growth'], grp[1]))} companies this size grew {pct(both['growth'])} a year or more for five years (The Base Rate Book, Credit Suisse, 2016)." \
                    if grp and ok(both["growth"]) and both["growth"] > 0 else ""
                st.caption(f"**Recent** growth is the average of its last {notes['years']} years of reports. Many other mixes would reach the price too.{odds}")
            with st.expander("How this is calculated"):
                M = own
                r1 = v["table"].loc[1]
                label("**1. Free cash flow**", "fcf")
                st.markdown("What's left for the owners after costs, tax and the money needed to grow. This is year 1, the first full year after this one:")
                equation(("Revenue", M(r1["Revenue"])), "×", ("Operating margin", pct(r1["Operating margin"])), "×", ("Kept after tax", pct(1 - i.tax, 0)), "−",
                         ("Reinvestment", M(r1["Reinvestment"]), "to grow"), "=", ("Free cash flow", M(r1["Free cash flow"])))
                label("**2. What that cash is worth today**", "terminal")
                st.markdown(f"Cash you get later is worth less. At a discount rate of {pct(i.wacc)}, \\$1 in 10 years is worth {1 / (1 + i.wacc) ** 10 * 100:.0f} cents now."
                            + (f" This year is {i.age:.0%} over, so only the rest of its cash counts." if i.age > .02 else ""))
                pv = [*v["table"]["Present value"], v["pv_terminal"]]
                fig = go.Figure(go.Bar(x=["Now", *map(str, range(1, 11)), "After"], y=pv, marker_color=[BLUE] * 11 + [ORANGE], width=.65,
                                       text=[M(a) for a in pv], textposition="outside", cliponaxis=False, textfont_size=10, hoverinfo="skip"))
                fig.update_yaxes(visible=False)
                fig.update_xaxes(title="Year", type="category", tickangle=0)
                show(style(fig, "", 280, legend=False), f"{v['terminal_share']:.0%} of the value comes after year 10.")
                read_this(f"“Now” is what's left of this year. The orange bar is the terminal value, everything after year 10. It's {v['terminal_share']:.0%} of the total."
                          + (" So this answer leans heavily on the far future." if v["terminal_share"] > .75 else ""))
                label("**3. Value per share**", "intrinsic")
                equation(("All those bars", M(v["enterprise"])), "+", ("Cash", M(i.cash), f"in the bank, {notes['balance']:%b %Y}" if notes["balance"] is not None else "already in the bank"), *(("+", ("Investments", M(i.investments), "bonds and shares it owns")) if i.investments else ()), "−", ("Debt", M(i.debt + i.minority), "and other owners' share"), "÷",
                         ("Shares", f"{i.shares / 1e9:.2f}B"), *(("×", ("Exchange rate", f"{i.fx:.4f}", f"{c['report_currency']} to {cur}")) if c["report_currency"] != cur else ()), "=", ("Intrinsic value", money(v["per_share"], cur), "a share"))
                label("**4. Where the discount rate comes from**", "wacc")
                st.markdown("It's the average return the company's two groups of investors need, weighted by how much money each has in it.")
                equation(("Cost of equity", f"{w['equity_weight']:.0%} × {pct(w['cost_equity'])}", "shareholders, from CAPM"), "+",
                         ("Cost of debt", f"{1 - w['equity_weight']:.0%} × {pct(w['cost_debt'] * (1 - w['tax']))}", "lenders, after tax"), "=", ("WACC", pct(w["wacc"])))
                if abs(i.wacc - w["wacc"]) > .0006:
                    st.caption(f"You set it to {pct(i.wacc)} above.")
                exact(r"FCF_t=Rev_t\times margin_t\times(1-tax)-\frac{\Delta Rev_t}{\text{sales per \$1}}",
                      r"EV=\frac{r\,FCF_0}{(1+WACC)^{r/2}}+\sum_{t=1}^{10}\frac{FCF_t}{(1+WACC)^{r+t-0.5}}+\frac{TV}{(1+WACC)^{r+9.5}}", r"TV=\frac{NOPAT_{11}\,(1-g/ROIC)}{WACC-g}",
                      r"WACC=\frac{E}{E+D}\,k_e+\frac{D}{E+D}\,k_d\,(1-tax)")
                st.caption(f"Year 0 is this financial year, and *r* is the part of it still to come ({1 - i.age:.2f}).")
                st.markdown("**Every year**")
                tb = v["table"][["Growth", "Revenue", "Operating margin", "Free cash flow", "Present value"]]
                st.dataframe(tb.style.format({"Growth": "{:.1%}", "Operating margin": "{:.1%}"} | {k: M for k in ("Revenue", "Free cash flow", "Present value")}))
                st.caption("Present value is what each year's cash is worth today, after discounting.")

# ================================================================== similar companies
with t_peers:
    label("Peer comparison", "peers", heading=True)
    st.markdown("If two companies are alike, their shares should cost about the same for each \\$1 of profit. That price is the **P/E ratio**. **Forward P/E** uses the profit analysts expect over the next 12 months.")
    st.text_input("Companies to compare", key=keep(f"peers_{T}", ", ".join(s.peers[:3])), help="Tickers separated by commas. Swap in any that you think are a fairer match.")
    tks = loaders.peer_list(s)
    with st.spinner("Loading companies"):
        ps_ = loaders.load_peers(s, tks)
    typed = [t for t in st.session_state[f"keep_peers_{T}"].split(",") if t.strip()]
    if len(typed) > loaders.MOST_PEERS:
        st.caption(f"Only the first {loaders.MOST_PEERS} are used.")
    if not tks:
        st.caption("Type a few competitors' tickers above.")
    elif not ps_:
        st.info(f"Yahoo has nothing for {', '.join(tks)} right now. Check the ticker{'s' * (len(tks) > 1)}, or try again in a minute.")
    else:
        missing = set(tks) - {p["ticker"] for p in ps_}
        if missing:
            st.caption(f"Yahoo has nothing for {', '.join(sorted(missing))} right now. Check the ticker{'s' * (len(missing) > 1)}, or try again in a minute.")
        df, ticks = comps.peer_table(c, ps_), {p["ticker"]: comps.ticks(c, p) for p in ps_}
        votes = {p["ticker"]: comps.votes(c, p) for p in ps_}
        typ, use = comps.typical(df, votes), comps.counts(df, votes)
        alone = len(ps_) < 2
        if alone:
            st.info("Add at least one more company. An average needs two or more, so this doesn't count in the fair value yet.")
        elif not ok(typ["Forward P/E"]):
            st.info(f"Fewer than two of these are alike enough to {T} to count, so there's no peer value. A company with no ticks below doesn't count. Try closer rivals.")
        pe = float(typ["Forward P/E"])
        if ok(vals["Peer multiples"]) and ok(pe) and ok(c["eps_fwd"]):
            equation((f"{T}'s forward EPS", money(c["eps_fwd"], cur), "expected over the next 12 months"), "×", ("Peers' forward P/E", times(pe), "average, the most alike count more" if use[use > 0].nunique() > 1 else "their average"), "=", ("Implied value", money(c["eps_fwd"] * pe, cur), "a share"))
        label("How alike are they?", "peers", heading=True)
        marks = {p["ticker"]: comps.alike(c, p) for p in ps_}
        near = {p["ticker"] for p in ps_ if comps.is_close(c, p)}
        tick = lambda m: " ✓" if m else ""  # noqa: E731
        fourth, field = ("Return on equity", "roe") if bank else ("Margin", "op_margin")
        far = [f"{p['ticker']}'s forward P/E is {times(df.at[p['ticker'], 'Forward P/E'])}" for p in ps_ if df.at[p["ticker"], "Forward P/E"] > comps.MAX_MULTIPLE]
        rows = {T: ["", esc(money(c["market_cap"], cur)), pct(round(c["rev_growth"], 2) + 0.0, 0), pct(c[field], 0), ""]}
        for p in ps_:
            m = marks[p["ticker"]]
            shared = comps.rivalry(c, p)
            biz = f"Rival in {shared} ✓" if shared else "Same ✓" if m["Business"] else "Other"
            rows[p["ticker"]] = [biz, esc(money(p["cap_common"], cur)) + tick(m["Size"]), pct(round(p["rev_growth"], 2) + 0.0, 0) + tick(m["Growth"]), pct(round(p[field], 2) + 0.0, 0) + tick(m["Margin"]),
                                 f"{ticks[p['ticker']]} of 4" + (", close" if p["ticker"] in near else "")]
        st.table(pd.DataFrame(rows, index=["Business", "Size", "Growth", fourth, "Alike"]).T)
        used = [t for t in use.index if use[t] > 0]
        n = {t: votes[t] for t in used}
        if ok(pe) and not alone:
            st.markdown(f"**The more alike a peer is, the more it counts:** once for each tick{', and not at all without one' if any(not votes[t] for t in votes) else ''}{f', and only once if it is very different in size or {fourth.lower()}' if any(votes[t] < ticks[t] for t in used) else ''}. ({' + '.join(f'{n[t]} × {times(df.at[t, "Forward P/E"])}' for t in used)}) ÷ {sum(n.values())} = **{times(pe)}**."
                        + (f" {' and '.join(far)}, which says its profit is close to zero, so we leave it out." if far else ""))
        pts = f"{comps.POINTS_LIMIT * 100:.0f} points"
        st.caption(f"**A tick means:** the same industry or a direct rival (the table says in what), between half and twice the size, growth within {pts}, and {fourth.lower()} within {pts}. "
                   f"**A close match** has {comps.CLOSE} ticks and isn't more than {comps.TOO_FAR} times bigger or smaller, or {comps.MARGIN_FAR * 100:.0f} points apart in {fourth.lower()}. A peer beyond that counts once at most.")
        st.caption(", ".join(f"{p['ticker']} is {esc(p['name']).removesuffix('.').removesuffix(', Inc')}" for p in ps_) + f". Growth is the latest quarter's sales against a year earlier, so buying another company can lift it. {fourth} covers the last 12 months.")
        if not near and comps.why_not_close(c, ps_):
            st.markdown(f"**No company here is really like {T}.** {comps.why_not_close(c, ps_)} So read this value loosely. You can swap the peers above.")
        with st.expander("Why these peers and these four checks?"):
            st.markdown("\n".join(f"- **{fourth if k == 'Margin' else k}:** {comps.ROE_CHECK if bank and k == 'Margin' else t}" for k, t in comps.ALIKE.items())
                        + "\n\nThe starting peers are two or three direct rivals, picked for being alike on these checks and never for their share price. In our test on 562 companies, counting the most alike ones for more came as close to prices as taking the middle one. "
                        "McKinsey [advises](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) "
                        "using a few rivals with similar growth and return on capital. " + ("" if bank else "We check margin instead, because return on capital needs every rival's full accounts. ")
                        + "It also warns that debt can distort a P/E" + (", but debt is part of this business." if bank else ", so we check it with EV/EBITDA below."))
        a, b = st.columns(2, gap="large")
        for col, lab, term, title in ((a, "Forward P/E", "fwd_pe", "price for each $1 of profit"), (b, "Return on equity", "book", "profit on each $1 of the owners' money") if bank else
                                      (b, "Operating margin", "margin", "profit kept from each $1 of sales")):
            q = (pd.Series({x["ticker"]: x["roe"] for x in (c, *ps_)}) if lab == "Return on equity" else df[lab]).dropna()
            if len(q) < 2:
                continue
            fmt = times if "P/E" in lab else (lambda z: pct(z, 0))
            q = q.sort_values()
            fig = go.Figure(go.Bar(y=q.index, x=q.values, orientation="h", marker_color=[BLUE if t == T else GREY for t in q.index], width=.6, text=[fmt(z) for z in q],
                                   textposition="outside", cliponaxis=False, hoverinfo="skip"))
            fig.update_xaxes(visible=False, range=[min(0, q.min() - .25 * (q.max() - q.min())), q.max() + .2 * (q.max() - min(0, q.min()))])
            with col:
                label(f"**{lab}:** {title}", term)
                show(style(fig, "", 70 + 42 * len(q), legend=False, ygrid=False), f"{lab}: " + ", ".join(f"{t} {fmt(z)}" for t, z in q.items()) + ".")
        for line in comps.reading(df, typ, bank):
            st.markdown(f"- {line}")
        ours, theirs = df.at[T, "EV/EBITDA"], typ["EV/EBITDA"]
        if not bank and all(map(ok, (ours, theirs, c["pe_fwd"], pe))):
            gap, same = ours / theirs - 1, (ours > theirs) == (c["pe_fwd"] > pe)
            st.caption(f"**A cross-check:** EV/EBITDA also counts debt, and leaves out tax and interest. It's {times(ours)} for {T} and {times(theirs)} for its peers. "
                       + ("That's about the same." if abs(gap) < .05 else f"So it agrees that {T} costs {'more' if gap > 0 else 'less'}." if same else "That points the other way, so be careful with this comparison."))
