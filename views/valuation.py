"""Valuation: what a share could be worth, worked out from its cash, its peers and its own past."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
import ui
from stockapp import baserates, dcf, peers as comps
from stockapp.tickers import RESEARCH
from stockapp.weights import round_100
from ui import (BLUE, GREY, INK, ORANGE, PALE, answer, equation, esc, exact, keep, label, money, ok, pct, read_this, show, split_100, stat, style,
                table, times)

s = loaders.current()
if not s.company:
    st.info(loaders.NO_FACTS)
    st.stop()
c, cur, price, T = s.company, s.cur, s.price, s.ticker
bank, why_not = s.is_bank, loaders.can_value(s)
insurer = loaders.is_insurer(s)
firm = "insurer" if insurer else "bank"
REPORTS = "https://www.nber.org/system/files/working_papers/w32942/w32942.pdf"       # Ben-David and Chinco
CFRA = "https://go.cfraresearch.com/hubfs/Events/FUND_LGen_stockreport_AAPL_20260324.pdf"
NAMES = {"Cash flow model": "Excess return model" if bank else "DCF", "Peer multiples": "Peer comparison", "Own history": "Own P/E history",
         "Analyst targets": "Analyst targets"}
fair, share, vals = loaders.blended(s)
cases = loaders.scenario_values(s)
shown = round_100(share)                       # what each method really counts for, after any without an answer drop out
mix, start, past = loaders.mix(), comps.START, loaders.own_history(s)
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
no_own = comps.blend({k: v for k, v in vals.items() if k != "Own history"}, {k: v for k, v in mix.items() if k != "Own history"})[0]      # fair value without its old P/E
name = "Fair value"

label("Fair value: what is a share worth?", "fair_value", heading=True)
with st.container():            # one block whatever happens, so the tabs below stay where they are
    if ok(fair):
        answer(f"There's no reliable fair value here. {'Your' if mine else 'The default'} settings give {money(fair, cur)} a share, which is too far from the price to trust." if level == "none" else
               f"Mostly analyst targets: <b>{money(fair, cur)}</b> a share, {against(fair)} of {money(price, cur)}." if level == "opinion" else
               f"With {'your' if mine else 'the default'} settings, fair value is about <b>{money(fair, cur)}</b> a share, {against(fair)} of {money(price, cur)}.")
        if level != "opinion" and fair < price * .9:
            low_model = share.get("Cash flow model") and vals["Cash flow model"] < price * .9
            low_peers = share.get("Peer multiples") and vals["Peer multiples"] < price * .9
            st.markdown("**That isn't proof it's overpriced.** " + (
                "Buyers are counting on a future that these methods can't see." if level == "none" else
                f"It comes from its peers, which cost less for each \\$1 of profit. Buyers may see {T} as safer or better than they are." if low_peers and not low_model else
                f"The stock costs more than it usually does for each \\$1 of profit, so buyers may expect more of {T} than before." if not low_model else
                "These methods only look at its profit and book value, and buyers may count on more than that." if insurer else
                f"The bank model lets {T}'s extra profit fade within 10 years, and buyers may expect it to last longer." if bank else
                f"This is common for large, successful companies{', above all in tech' if c['sector'] in ('Technology', 'Communication Services') else ''}. These methods are careful about growth, and buyers often pay for more."))
        elif level != "opinion" and fair > price * 1.1:
            old = share.get("Own history") and vals["Own history"] > price * comps.DIFFERENT and not (ok(no_own) and no_own > (fair + price) / 2)
            every = len(share) > 1 and min(vals[k] for k in share) > price * 1.1
            st.markdown("**That isn't a sign to buy.** " + (f"Much of the gap comes from {T}'s old P/E, which buyers no longer pay. Without that method, fair value would be {money(no_own, cur)}." if old and ok(no_own) else
                                                         f"It comes from {T}'s old P/E, which buyers no longer pay." if old else
                                                         f"Every method comes out above the price. They build on what {T} earns now and next year, so buyers seem to expect its growth or profit to drop." if every else
                                                         "Investors may expect growth or profit margins to fall, or want a higher return for the risk."))
        note = {"none": "Don't lean on this number. ", "shaky": "This one is shaky. ", "rough": "A rough guide, because nobody knows the true value. ", "opinion": ""}[level] + " ".join(reasons[:2])
        if mine and ok(plain):
            note += f" The default settings give {money(plain, cur)}."
        missing = [NAMES[k] for k, v in vals.items() if not ok(v) and mix[k] and k not in ("Peer multiples", "Own history") and not broken]
        if missing:
            note += f" The {' and '.join(missing)} couldn't give an answer, so the rest share the weight."
        st.caption(esc(note))
    elif not broken:
        st.info("There isn't enough data to value this company right now.")
    if broken:
        st.warning(f"{broken} So the DCF is left out for now. Change them on the DCF tab, or press Reset there.")
t_all, t_cash, t_peers, t_own = st.tabs(["Fair value", *(NAMES[k] for k in ("Cash flow model", "Peer multiples", "Own history"))])


def price_line(fig):
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")


# ================================================================== the answer
with t_all:
    left, right = st.columns([2, 3], gap="large")
    with left:
        label("How much should each method count?", "fair_value", heading=True)
        about = {"Cash flow model": "What the owners put in, plus the extra profit the " + firm + " should make." if bank else
                 "Discounted cash flow: adds up the cash the company should make in the future. The steadier the company, the easier that is to guess.",
                 "Peer multiples": "Prices it like similar companies, using their P/E" + ("" if bank else " and EV/EBITDA") + ". The more alike they are, the more they count. Quick, but wrong if the whole group is overpriced.",
                 "Own history": "Its usual P/E of the last 5 years, times its latest profit. Quick too, but wrong if the business has changed or the stock was always overpriced.",
                 "Analyst targets": "The average price target from professionals. It's an opinion, not a method."}
        split_100({NAMES[m]: k for m, k in loaders.MIX_KEYS.items()}, {NAMES[m]: v for m, v in start.items()}, {NAMES[m]: v for m, v in about.items()})
        st.caption("The weights always total 100%. Move one and the others adjust.")
        gone = [NAMES[k] for k in vals if mix[k] and not share.get(k)]
        if gone and share:
            st.caption(f"{' and '.join(gone)} {'has' if len(gone) == 1 else 'have'} no answer for {T}, so {'it counts' if len(gone) == 1 else 'they count'} for 0% and the rest share the weight.")
    with right:
        label("What each method says", None, heading=True)
        table(pd.DataFrame({"Value per share": [esc(money(v, cur)) for v in vals.values()],
                               "Against price": [pct(v / price - 1, 0, True) if ok(v) else "n/a" for v in vals.values()],
                               "Counts for": [f"{shown.get(k, 0)}%" for k in vals]}, index=[NAMES[k] for k in vals]))
        st.markdown(f"**Why {start['Cash flow model']}%, {start['Peer multiples']}% and {start['Own history']}%?** We start from what professionals do. In [513 analyst reports]({REPORTS}), "
                    f"74% priced a stock against its peers, 64% against its own past and 30% with a cash flow model, such as a DCF. Many used more than one. Scaled to total 100%, that's about 45%, 35% and 20%.")

    with st.expander("Why these weights, and when to change them"):
        suits = loaders.fits(s) | {k: (None, "") for k, v in vals.items() if not ok(v)}
        best = {"Cash flow model": "Its return on equity is steady" if bank else "Its future is easy to guess", "Peer multiples": "It has close rivals", "Own history": "The business is much like it was"}
        table(pd.DataFrame({"Deserves more weight when": list(best.values()),
                               f"Is that true for {T}?": [f"{ {True: 'Yes', False: 'Not really', None: 'Unclear'}[suits[k][0]]}: {suits[k][1]}" if ok(vals[k]) else "This method has no answer here" for k in best]},
                              index=[NAMES[k] for k in best]))
        st.markdown(
            "There's no official formula. These are the reasons behind each weight, so you can decide whether to change it.\n"
            "- **Peers count the most,** because they show what buyers pay today for a similar business. The risk is that the whole group is overpriced.\n"
            f"- **Its own past comes second,** because some companies always cost more than their rivals, and peers can't show that. In March 2026, for example, [CFRA set its Apple target]({CFRA}) at 32.5 times expected profit, "
            "above Apple's usual 28 to 29 times, and used a DCF as a second opinion. The usual P/E here is higher, because it uses past profit. Old profit forecasts aren't free.\n"
            + (f"- **The {firm} model counts the least,** because it depends on guesses about the next 10 years. It's still the only method here that looks at the business itself.\n" if bank else
               "- **The DCF counts the least,** because most of its value comes from guesses about the distant future. It's still the only method here that looks at the business itself.\n")
            + ("- **What we tested:** on past US insurers, adding the stock's own past made no clear difference. We still use it, because that's what professionals do.\n" if insurer else
               "- **What we tested:** on 13 big US banks in past years, adding the stock's own past made no clear difference. We still use it, because that's what professionals do.\n" if bank else
               "- **What we tested:** we valued 395 US companies in past years. Adding the stock's own past cut the typical gap to the share price from 28% to 23% for slower growers, and from 35% to 29% for companies growing over 10% a year. "
               "Part of that is built in, because a usual P/E comes from the stock's own old prices.\n")
            + ("" if bank else "- **Why peers use two price tags:** P/E ignores debt, and EV/EBITDA counts it. In the same kind of test on 505 companies, averaging the two cut the middle gap between the peer value and the share price from 40% to 37%. "
               "It helped in 2011 to 2018 and in 2019 to 2025. We also tried raising the P/E for faster growth, but that wasn't clearly closer, so we left it out.\n")
            + "- **Why analysts start at 0%:** a target is an opinion built from these same methods, so it would count them twice. In a "
            "[study of analyst reports](https://www.nber.org/digest/apr03/information-equity-analyst-reports), only a little over half of targets were reached within a year. Raise it if you trust them.\n"
            "- **When buyers change their minds,** a company's old P/E can be far off. Leaving those cases out didn't bring our test closer, so we still count it and warn you.\n"
            "- **What this can't do:** the study counts how often each method is used, not how much weight it gets, so scaling it is our own step. And close to the price doesn't mean right. In our test, no mix could tell which stocks would do better later.")

    if ok(fair) and level != "opinion" and not .9 <= fair / price <= 1.1:
        up = fair > price
        label(f"Why is {'your' if mine else 'this'} value {'above' if up else 'below'} the price?", "fair_value", heading=True)
        needs, together = {}, need["together"] if need else {}
        pulls = [k for k in share if ok(vals[k]) and (vals[k] > price) == up]           # the methods on the same side as fair value
        if bank and "Cash flow model" in pulls:
            b = loaders.bank_value(s)
            needs[f"{NAMES['Cash flow model']}: price for each \\$1 of book value"] = [f"\\${b['per_share'] / b['book']:.2f}", f"\\${price / b['book']:.2f}"]
        elif "Cash flow model" in pulls and ok(together.get("growth")):
            now = loaders.dcf_inputs(s)
            for text, f in (("sales growth a year, 5-year average", "growth"), ("operating margin", "margin_target"), ("discount rate (WACC)", "wacc")):
                needs[f"DCF: {text}"] = [pct(getattr(now, f)), pct(together[f])]
        if "Peer multiples" in pulls:
            theirs = loaders.peer_prices(s)[2]
            for lab, f in (("Forward P/E", "pe_fwd"), ("P/E", "pe"), ("EV/EBITDA", "ev_ebitda")):
                if lab in comps.implied_prices(c, theirs):
                    needs[f"Peer comparison: {lab.replace('F', 'f')}"] = [times(theirs[lab]), times(c[f])]
        if "Own history" in pulls:
            needs["Own P/E history: P/E"] = [times(past["usual"]), times(past["now"])]
        table(pd.DataFrame(needs, index=["Your value uses" if mine else "The default uses", "Today's price needs"]).T)
        if not bank and ok(together.get("growth")) and "Cash flow model" in pulls:
            low, booming = vals["Cash flow model"] < price * .9, loaders.dcf_inputs(s).growth > .10
            st.markdown("The three DCF numbers have to happen together. " + (
                "" if not low else "Buyers expect its fast growth to last longer than our DCF does. " if booming else
                "**A DCF often comes out low for a company that already had its boom.** It assumes growth slows down, while buyers may expect a strong brand and steady profit to last much longer. ")
                + ("We could set the numbers to match the price, but then the DCF would only repeat it. Try them on the DCF tab and see if you believe them." if low else "You can try them on the DCF tab."))

    tg = s.analyst.get("targets") or {}
    peer_vals = []
    if ok(vals["Peer multiples"]):
        df, ticks, _ = loaders.peer_prices(s)
        priced = [df.loc[t].where((m := pd.to_numeric(df.loc[t], errors="coerce")).isna() | (m <= comps.MAX_MULTIPLE)) for t in ticks if ticks[t]]
        peer_vals = [x for p in priced for x in comps.implied_prices(c, p).values()]       # each peer and each price tag alone
    year = loaders.real_prices(s).iloc[-252:]
    rows = [(f"{NAMES['Cash flow model']}, bear to bull", cases.get("Bear"), cases.get("Bull"), vals["Cash flow model"]),
            ("Peer prices, low to high", min(peer_vals, default=None), max(peer_vals, default=None), vals["Peer multiples"]),
            ("Its own usual P/E, low to high", past["low"] * past["eps"] if ok(vals["Own history"]) else None, past["high"] * past["eps"] if ok(vals["Own history"]) else None, vals["Own history"]),
            ("Lowest to highest analyst", tg.get("low"), tg.get("high"), vals["Analyst targets"]),
            ("Its prices this past year", float(year.min()), float(year.max()), None)]
    rows = [r for r in rows if ok(r[1]) and ok(r[2]) and r[2] > r[1]]
    label("Every method against today's price", "fair_value", heading=True)
    fig = go.Figure()
    for n, lo, hi, dot in rows:
        n = f"{n}<br><b>{money(lo, cur)} to {money(hi, cur)}</b>"      # in the label, where no line can cross it
        fig.add_trace(go.Bar(y=[n], x=[hi - lo], base=[lo], orientation="h", marker_color=PALE, width=.4, showlegend=False, 
                             hovertemplate=f"{money(lo, cur)} to {money(hi, cur)}<extra>{n}</extra>"))
        if ok(dot):
            fig.add_trace(go.Scatter(x=[dot], y=[n], mode="markers", marker=dict(size=12, color=BLUE), showlegend=False, hovertemplate=f"{money(dot, cur)}<extra>{n}</extra>"))
    price_line(fig)
    if ok(fair):
        fig.add_vline(x=fair, line=dict(color=ORANGE, width=2), annotation_text=f"{name} {money(fair, cur)}", annotation_position="bottom", annotation_font_color="#a85205")
    fig = style(fig, "", 130 + 50 * len(rows), legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=34, b=34))
    fig.update_xaxes(range=[0, max([price, *(r[2] for r in rows)]) * 1.06], showticklabels=False)
    fig.update_yaxes(autorange="reversed")
    show(fig, f"{name} is {money(fair, cur)} and today's price is {money(price, cur)}.")
    read_this("each bar runs from a method's low case to its high case, and the dot is its answer. Change the weights and the orange line moves.")
    below = [k for k in ("Cash flow model", "Peer multiples") if ok(vals[k]) and vals[k] < price * .9]
    if below:
        names = {"Cash flow model": f"the {firm} model" if bank else "the DCF", "Peer multiples": "the peer value"}
        with st.expander(f"More on why {' and '.join(names[k] for k in below)} {'are' if len(below) == 2 else 'is'} below the price"):
            pts = []
            if "Cash flow model" in below and bank:
                b = loaders.bank_value(s)
                pts += [f"**The model assumes the extra profit fades.** {T} earns {pct(b['roe'])} a year on its owners' money, and they need {pct(b['ke'])}. We let that gap close over 10 years, because competitors catch up. "
                        "Buyers today are betting that it lasts longer.",
                        f"**Buyers pay for more than the book value.** The price is {times(price / b['book'])} what the owners have put in, and the model supports {times(b['per_share'] / b['book'])}. "
                        "Things like a trusted name and a huge customer base aren't in the book value."
                        + (" Berkshire also owns whole railways and factories, which can be worth more than their book value." if T.startswith("BRK") else "")]
            elif "Cash flow model" in below:
                now = loaders.dcf_inputs(s)
                slows = now.growth > now.terminal_growth + .005
                pts += [("**A DCF is careful about growth.** " + (f"This one grows sales {pct(now.growth)} a year on average for 5 years and then slows down, because a boom rarely lasts." if slows else
                                                                   f"This one has sales {direction(now.growth)} a year, because that's what its own numbers point to.") + " Buyers today pay for more than that."),
                        "**Prices rose faster than profits.** In our test, the typical US giant cost 17 times its yearly profit in 2014 and 31 times in 2025. So a DCF like this one went from above the price to below it "
                        "(13 companies in 2014, 38 in 2025). Higher interest rates are part of it, but not all: in 2021 they were lower than in 2014, and the DCF was already below the price.",
                        "**Buybacks don't close the gap.** Fewer shares means a bigger slice each, but the company spent its cash to get there."]
            if "Peer multiples" in below and ok(c["pe_fwd"]) and ok(c["eps_fwd"]):
                pts.append(f"**The peer value prices it like its rivals.** Investors pay {times(c['pe_fwd'])} the next 12 months' profit for {T}, and {times(loaders.peer_prices(s)[2]['Forward P/E'])} for its peers. "
                           "The gap is what they pay extra for things like a strong brand or steadier profit.")
            pts.append("**So a gap isn't proof that a stock is overpriced.** " + ("" if bank else f"We checked 45 big companies in December 2026, and the typical DCF came out {1 - dcf.TYPICAL_RATIO:.0%} below the price. ")
                       + "We didn't bend the numbers to fit, because then they'd only repeat the price.")
            st.markdown("\n".join(f"- {x}" for x in pts))
    if ok(fair):
        with st.expander("How this is calculated"):
            st.markdown("Fair value is the average of the methods, using " + ("your" if mine else "the default") + " weights. The other tabs show how each method gets its own number.")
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
            set_, whole = loaders.dcf_inputs(s), lambda gs: f"{', '.join(pct(g, 0) for g in gs[:-1])} and {pct(gs[-1], 0)}"  # noqa: E731
            st.caption(f"How much sales grow a year, on average, for the next 5 years. Year by year: {whole([dcf.growth_in(set_, t) for t in range(1, 6)])}.")
            path, proven = notes["path"], notes["proven"]
            settles = dcf.TYPICAL_GROWTH + dcf.PROVEN_SHARE * proven
            why_g = (f"**Revenue growth, {d['g']:.1f}% a year on average:** " + (f"Analysts expect sales to {direction(notes['near'])} next year, so that's the first year. " if notes["from_analysts"] else
                                                                      f"Sales {'grew' if notes['near'] >= 0 else 'fell'} {pct(abs(notes['near']))} a year recently, so that's the first year. ")
                     + (f"After that, growth fades towards {pct(settles)}, because {'fast growth rarely lasts' if path[0] > settles + .02 else 'very slow years rarely last either' if path[0] < settles - .02 else 'that is where companies like this usually settle'}. "
                        f"That's the {dcf.TYPICAL_GROWTH:.0%} of a typical big company" + (f", plus {pct(settles - dcf.TYPICAL_GROWTH)} for {T}'s own record: it grew at least {pct(proven, 0)} a year, both last year and over {notes['years']} years"
                                                                                        + (" (we count up to 40%)" if proven >= dcf.PROVEN_CAP else "") + "." if proven > .005 else f". {T}'s own sales haven't grown steadily enough lately to add to that."))
                     + (" A fall can also come from selling part of the business, which sales alone can't show." if notes["near"] < 0 and not notes["swing"] else "")
                     + (" In company filings since 2011, those that had already grown over 20% a year went on to grow about 19%, 15%, 14% and 12% in the years after the next one. Those with one sudden good year fell back to almost nothing."
                        if proven > .15 else " This rule was tested on about 2,300 US companies since 2011."))
        with x[1]:
            label("Operating margin", "margin")
            st.slider("Margin", *lim["m"], step=0.1, format="%.1f%%", key=dkey("m"), label_visibility="collapsed")
            st.caption(f"Profit kept from each \\$1 of sales, before interest and tax. Last annual report: {pct(base.margin_now)}.")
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
        if (seen := dcf.happened_before(notes["near"], proven)):
            st.caption(f"**Is that realistic?** We found {seen[1]} past cases of a company that had already grown fast like {T} and grew fast again the next year. The middle one grew {whole(seen[0])} in those five years. "
                       + (f"Most were far smaller, though: {baserates.in_words(baserates.share_at_least(set_.growth, grp[1]))} companies {T}'s size kept up {pct(set_.growth)} a year for five years. So treat this as a hopeful case that rests on analysts being right about next year." if (grp := baserates.group_for(set_.revenue * loaders.usd_rate(s))) and baserates.share_at_least(set_.growth, grp[1]) < .05 else ""))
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
                st.markdown(esc(f"For {money(price, cur)} to be fair, sales would need to {direction(both['growth']).split()[0]} **{pct(abs(both['growth']))} a year** on average for the next five years, with an operating margin of **{pct(both['margin_target'])}** "
                                f"and a discount rate of **{pct(both['wacc'])}**, all at once."))
            else:
                st.markdown("Even with all three assumptions much better, this model can't reach today's price. Investors must expect a very different business." if v["per_share"] < price else
                            "Even with all three assumptions much worse, this model stays above today's price.")
            if any(ok(a) for a in (*alone.values(), *both.values())):
                show_ = lambda a: pct(a) if ok(a) else "not enough"  # noqa: E731
                table(pd.DataFrame({"Recent": [pct(notes["cagr"]), pct(base.margin_now), pct(w["wacc"])],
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
    st.markdown("If two companies are alike, buyers should pay about the same for them. " + ("The price for each \\$1 of profit is the **P/E ratio**. **Forward P/E** uses the profit analysts expect over the next 12 months." if bank else
                "We compare two price tags. **Forward P/E** is the price for each \\$1 of profit analysts expect over the next 12 months. **EV/EBITDA** is the price of the whole business, debt included, for each \\$1 it made in the last 12 months before interest, tax and wear on its equipment."))
    st.text_input("Companies to compare", key=keep(f"peers_{T}", ", ".join(s.peers)), help="Tickers separated by commas. Swap in any that you think are a fairer match.")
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
        elif not (use > 0).any() and not ok(vals["Peer multiples"]):
            st.info(f"Fewer than two of these are alike enough to {T} to count, so there's no peer value. A company with no ticks below doesn't count. Try closer rivals.")
        pe = float(typ["Forward P/E"])
        prices = comps.implied_prices(c, typ)
        if len(prices) > 1 or "EV/EBITDA" in prices:
            table(pd.DataFrame({f"{T} now": [times(df.at[T, k]) for k in prices], "Its peers": [times(typ[k]) for k in prices],
                                   "Share price if it cost as much as they do": [esc(money(x, cur)) for x in prices.values()]}, index=list(prices)))
            if len(prices) > 1:
                equation(("Implied value", money(vals["Peer multiples"], cur), "a share, the average of the two"))
            else:
                st.caption(f"{T} has no usable P/E, so only EV/EBITDA counts here.")
        elif ok(vals["Peer multiples"]) and ok(pe) and ok(c["eps_fwd"]):
            if not bank:
                st.caption("Only P/E counts here, because EV/EBITDA has no usable answer.")
            equation((f"{T}'s forward EPS", money(c["eps_fwd"], cur), "expected over the next 12 months"), "×", ("Peers' forward P/E", times(pe), "average, the most alike count more" if use[use > 0].nunique() > 1 else "their average"), "=", ("Implied value", money(c["eps_fwd"] * pe, cur), "a share"))
        elif ok(vals["Peer multiples"]) and ok(typ["P/E"]) and ok(c["eps"]):
            equation((f"{T}'s EPS", money(c["eps"], cur), "last 12 months, because forecasts are missing"), "×", ("Peers' P/E", times(typ["P/E"]), "average"), "=", ("Implied value", money(c["eps"] * typ["P/E"], cur), "a share"))
        label("How alike are they?", "peers", heading=True)
        marks = {p["ticker"]: comps.alike(c, p) for p in ps_}
        near = {p["ticker"] for p in ps_ if comps.is_close(c, p)}
        tick = lambda m: " ✓" if m else ""  # noqa: E731
        fourth, field = ("Return on equity", "roe") if bank else ("Margin", "op_margin")
        far = [f"{p['ticker']}'s forward P/E is {times(df.at[p['ticker'], 'Forward P/E'])}" for p in ps_ if df.at[p["ticker"], "Forward P/E"] > comps.MAX_MULTIPLE]
        rows = {T: ["", esc(money(c["market_cap"], cur)), pct(round(c["growth_next"], 2) + 0.0, 0), pct(c[field], 0), ""]}
        for p in ps_:
            m = marks[p["ticker"]]
            shared = comps.rivalry(c, p)
            biz = f"{shared[0].upper() + shared[1:]} ✓" if shared else "Same ✓" if m["Business"] else "Other"
            rows[p["ticker"]] = [biz, esc(money(p["cap_common"], cur)) + tick(m["Size"]), pct(round(p["growth_next"], 2) + 0.0, 0) + tick(m["Growth"]), pct(round(p[field], 2) + 0.0, 0) + tick(m["Margin"]),
                                 f"{ticks[p['ticker']]} of 4" + (", close" if p["ticker"] in near else "")]
        table(pd.DataFrame(rows, index=["Business", "Size", "Growth ahead", fourth, "Alike"]).T)
        whys = [(p, comps.research(c, p)) for p in ps_]
        st.markdown("\n".join(f"- **{p['ticker']}**, {esc(p['name']).removesuffix('.').removesuffix(', Inc')}: " + (r["why"] if r and r["why"] else "you added this one." if p["ticker"] not in s.peers else "") for p, r in whys))
        used = [t for t in use.index if use[t] > 0]
        n = {t: votes[t] for t in used}
        if ok(pe) and not alone:
            st.markdown(f"**The more alike a peer is, the more it counts:** once for each tick{', and not at all without one' if any(not votes[t] for t in votes) else ''}{f', and only once if it is very different in size or {fourth.lower()}' if any(comps.far_apart(c, p) and votes[p['ticker']] < ticks[p['ticker']] for p in ps_) else ''}{', and only once if it is a partner too' if any(comps.partners(c, p) and votes[p['ticker']] < ticks[p['ticker']] for p in ps_) else ''}. ({' + '.join(f'{n[t]} × {times(df.at[t, "Forward P/E"])}' for t in used)}) ÷ {sum(n.values())} = **{times(pe)}** for forward P/E."
                        + ("" if bank or "EV/EBITDA" not in prices else " EV/EBITDA is averaged the same way.")
                        + (f" {' and '.join(far)}, which says its profit is close to zero, so that P/E doesn't count." if far else ""))
        if not near and comps.why_not_close(c, ps_):
            st.markdown(f"**No company here is really like {T}.** {comps.why_not_close(c, ps_)} So read this value loosely. You can swap the peers above.")
        with st.expander("Why these peers and these four checks?"):
            r = RESEARCH.get(T)
            if r:
                unnamed = [p["t"] for p in r["peers"] if not p["named"]]
                pick = f" {' and '.join(unnamed)} {'is' if len(unnamed) == 1 else 'are'} our own pick, not named there." if unnamed and len(unnamed) < len(r["peers"]) else ""
                st.markdown(esc("\n".join(f"- {x}" for x in (
                    f"**Where they come from:** [{r['source'].replace('[', '(').replace(']', ')')}]({r['url']}).{pick}" + (" A 10-K is a company's yearly report to US regulators." if "10-K" in r["source"] else "") + (" A proxy statement is what a company sends its owners before they vote." if "proxy" in r["source"].lower() else ""), f"**Who we left out:** {r['considered']}" if r["considered"] else "",
                    f"**Keep in mind:** {r['note']}" if r["note"] else "") if x)))
            st.markdown(f"**A close match** has {comps.CLOSE} ticks and isn't more than {comps.TOO_FAR} times bigger or smaller, {comps.GROWTH_FAR * 100:.0f} points apart in growth or {comps.MARGIN_FAR * 100:.0f} points apart in {fourth.lower()}. "
                        f"A peer that's too far apart in size or {fourth.lower()} counts once at most.")
            st.markdown("**The four checks**\n" + "\n".join(f"- **{fourth if k == 'Margin' else k}:** {comps.ROE_CHECK if bank and k == 'Margin' else t}" for k, t in comps.ALIKE.items())
                        + "\n\nShare prices never play a part in the choice. In our test on 562 companies, counting the most alike ones for more came as close to prices as taking the middle one. "
                        "McKinsey [advises](https://www.mckinsey.com/capabilities/strategy-and-corporate-finance/our-insights/the-right-role-for-multiples-in-valuation) "
                        "using a few rivals with similar growth and return on capital. " + ("" if bank else "We check margin instead, because return on capital needs every rival's full accounts. ")
                        + "It also warns that debt can distort a P/E" + (", but debt is part of this business." if bank else ", so we use EV/EBITDA too."))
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
        if ok(typ["Expected growth"]) and abs(c["growth_next"] - typ["Expected growth"]) > .08:
            st.caption("Buying or selling a business also shows up as sales growth, so a big gap in growth isn't always customers buying more or less.")
        if len(prices) > 1 and max(prices.values()) > 1.3 * min(prices.values()):
            st.caption("**The two price tags disagree.** That's common when one company has more debt than its peers, or when its profit is changing fast, because EV/EBITDA looks at the last 12 months and forward P/E at the next. So read the average loosely.")

# ================================================================== its own past
with t_own:
    label("Its own P/E history", "own_pe", heading=True)
    st.markdown("Some stocks always cost more than others for each \\$1 of profit. So we also ask what buyers **usually** paid for this one. That's its middle P/E of the last 5 years, which we call its usual P/E.")
    if not past:
        st.info(f"{T} reports its profit in {c['report_currency']} but trades in {cur}, so its old P/E can't be worked out safely." if c["report_currency"] != cur else
                f"{T} doesn't have enough years of steady profit for a usual P/E, so this method doesn't count.")
    else:
        if ok(past["value"]):
            equation((f"{T}'s usual P/E", times(past["usual"]), "the middle of the last 5 years"), "×", ("EPS", money(past["eps"], cur), "last 4 reported quarters"), "=", ("Implied value", money(past["value"], cur), "a share"))
        else:
            why = f", and analysts expect {money(c['eps_fwd'], cur)} over the next 12 months" if ok(c["eps_fwd"]) else ", with a loss in at least one of them"
            st.info(f"This method doesn't count for {T} right now. It made {money(past['eps'], cur)} a share over the last 4 quarters{why}. So last year wasn't a normal one.")
        fig = go.Figure(go.Scatter(x=past["pe"].index, y=past["pe"].values, line=dict(color=BLUE, width=2), hovertemplate="%{x|%b %Y}: %{y:.1f}x<extra></extra>", showlegend=False))
        fig.add_hline(y=past["usual"], line=dict(color=ORANGE, width=2, dash="dash"), annotation_text=f"Usual {times(past['usual'])}", annotation_position="top left", annotation_font_color="#a85205")
        fig.update_yaxes(ticksuffix="x", rangemode="tozero")
        show(style(fig, "", 300, legend=False), f"{T}'s P/E over the last 5 years. The usual level is {times(past['usual'])} and today's is {times(past['now'])}.")
        gap = past["now"] / past["usual"] - 1
        read_this(f"the line is what buyers paid for each $1 of yearly profit. Today it's {times(past['now'])}, {'about its usual level' if abs(gap) < .05 else f'{abs(gap):.0%} ' + ('more' if gap > 0 else 'less') + ' than usual'}."
                  + (f" The P/E of {times(c['pe'])} on other pages uses the profit in its accounts, {money(c['eps'], cur)} a share. This one uses adjusted EPS, {money(past['eps'], cur)}, because the old years have only that." if ok(c["pe"]) and abs(c["pe"] / past["now"] - 1) > .03 else ""))
        with st.expander("What can go wrong here?"):
            st.markdown("- **The business may have changed.** A company that used to grow fast and doesn't any more shouldn't get its old P/E back, and the other way around.\n"
                        "- **It may always have been too expensive.** This method can't notice that, because it only looks at the stock's own prices.\n"
                        "- **One odd year of profit can bend it.** Yahoo's figures leave out some one-off items but not all. We skip months with a loss or a P/E above 100, and drop the method if analysts expect over twice last year's profit, or under half.")
