"""Thesis: turn the numbers into an argument, then keep it."""
import numpy as np
import streamlit as st

import loaders
from stockapp import baserates, dcf, fundamentals, report
from ui import esc, info, keep, kept, label, money, ok, pct, stat, times

s = loaders.current()
T, cur = s.ticker, s.cur


def k(name):
    return keep(f"th_{name}_{T}", None if name == "view" else False if name == "owns" else "")


def words(name, text, hint="", tall=0, **kw):
    if tall:
        return st.text_area(text, key=k(name), placeholder=hint, height=tall, max_chars=report.MAX_TEXT, **kw)
    return st.text_input(text, key=k(name), placeholder=hint, max_chars=300, **kw)


def open_saved():
    """Runs before the page redraws, so the boxes below pick up the saved words."""
    up = st.session_state.get("th_file")
    if up is None:
        return
    try:
        d = report.from_json(up.getvalue())
    except ValueError as e:
        st.session_state["th_note"] = ("error", str(e))
        return
    if d["ticker"] != T:
        st.session_state["th_note"] = ("error", f"That thesis is about {d['ticker']}. Choose {d['ticker']} at the top, then open the file again.")
        return
    for name in ("view", "owns", *report.TEXT):
        v = d["fields"].get(name)
        st.session_state[f"keep_th_{name}_{T}"] = v if name in ("view", "owns") else v or ""
    msg = f"Opened your thesis from {d['saved']}."
    if d["price"]:
        msg += f" The price was {money(d['price'], cur)} then and is {money(s.price, cur)} now ({pct(s.price / d['price'] - 1, 0, True)}). Does your reasoning still hold?"
    st.session_state["th_note"] = ("info", msg)


# ---- numbers from the other pages
with st.spinner("Collecting the numbers"):
    fair = loaders.blended(s)[0]
    cases = loaders.scenario_values(s)
    f1 = loaders.get_forecast(s, 252)
numbers = [("Price", money(s.price, cur))]
if s.company:
    numbers += [("Market cap", money(s.company["market_cap"], cur)), ("Forward P/E", times(s.company["pe_fwd"]))]
if ok(fair):
    numbers.append(("Blended fair value", f"{money(fair, cur)} ({pct(fair / s.price - 1, 0, True)})"))
driver = None
if s.statements is not None and not s.is_bank:
    r = fundamentals.ratios(s.statements).iloc[:, -1]
    numbers += [("Operating margin", pct(float(r["Operating margin"]))), ("ROIC", pct(float(r["ROIC"])))]
    if loaders.can_value(s) is None:
        i = loaders.dcf_inputs(s)
        try:
            ig, driver = dcf.implied_growth(i, s.price), dcf.biggest_driver(i)
        except ValueError:
            ig = None
        if ok(ig):
            numbers.append(("Sales growth the price assumes", f"{pct(ig)} a year"))
            grp = baserates.group_for(i.revenue * loaders.usd_rate(s))
            if grp:
                numbers.append(("Companies this size that managed it", baserates.in_words(baserates.share_at_least(ig, grp[1]))))
numbers.append(("Likely price range in 1 year", f"{money(s.price * np.exp(f1['q10']), cur)} to {money(s.price * np.exp(f1['q90']), cur)}"))
numbers = [(a, b) for a, b in numbers if b != "n/a"]
values = [(n, money(v, cur), pct(v / s.price - 1, 0, True)) for n, v in cases.items()]

label(f"Your case for or against {s.name}", "thesis", heading=True)
st.caption("The tool fills in the numbers. The argument is yours. Nothing here is a recommendation from the tool.")
note = st.session_state.pop("th_note", None)
if note:
    (st.error if note[0] == "error" else st.info)(esc(note[1]))

main, side = st.columns([5, 3], gap="large")
with main:
    st.segmented_control("My view, against today's price", report.VIEWS, key=k("view"))
    words("claim", "What is the market missing?", "One or two sentences. If everyone already agrees with you, it's in the price.", 90)
    words("business", "What does the company do, and how does it make money?", "Plain words, as if to a friend.", 90)
    label("Why you think so", None, heading=True)
    for n, hint in ((1, "Give a fact and where you found it."), (2, "A second, separate reason."), (3, "Optional.")):
        words(f"reason{n}", f"Reason {n}", hint)
    label("What could change minds", "catalyst", heading=True)
    if s.next_earnings is not None:
        st.caption(f"The next earnings report is around {s.earnings.loc[s.next_earnings, 'report_date']:%b %d, %Y}.")
    for n in (1, 2):
        a, b = st.columns([3, 1])
        with a:
            words(f"cat{n}", f"Event {n}", "What do you expect that others don't?")
        with b:
            words(f"cat{n}_when", f"When {n}", "Month or date")
    label("What could go wrong", "stress", heading=True)
    if driver:
        st.caption(f"In your cash flow model, {driver} moves the value most. A risk to that deserves a line here.")
    for n in (1, 2, 3):
        a, b = st.columns(2)
        with a:
            words(f"risk{n}", f"Risk {n}", "What could hurt the business?" if n < 3 else "Optional.")
        with b:
            words(f"sign{n}", f"First sign of risk {n}", "What would you see first?" if n < 3 else "Optional.")
    label("Keep yourself honest", None, heading=True)
    words("wrong", "What would prove you wrong?", "Something you could check, like: margins below 20% for two quarters.", 90)
    words("review", "When will you check again?", "After the next earnings report, for example.")
    st.checkbox(f"I own {T}", key=k("owns"), help="Readers should know. It's printed at the bottom of the page.")

fields = {name: kept(f"th_{name}_{T}", None) for name in ("view", "owns", *report.TEXT)}
with side:
    with st.container(border=True):
        done = report.parts_done(fields)
        n_done = sum(done.values())
        st.progress(n_done / len(done), text=f"{n_done} of {len(done)} parts written")
        for part, d in done.items():
            st.markdown(f"{':green[:material/check_circle:]' if d else ':gray[:material/radio_button_unchecked:]'} {part}")
        day = f"{s.asof:%Y-%m-%d}"
        page = report.html_page(s.name, T, f"{s.asof:%B %d, %Y}", fields, numbers, values,
                                ("Every company number here is invented." if s.sample else "Numbers from Yahoo Finance and the Bank of Canada, delayed and sometimes incomplete.")
                                + " Values come from the author's own assumptions.")
        safe = "".join(ch if ch.isalnum() else "-" for ch in T)
        st.download_button("Download the one-page report", page, f"{safe}-thesis-{day}.html", "text/html", type="primary",
                           icon=":material/download:", width="stretch", on_click="ignore")
        st.caption("Opens in any browser. Print it and choose Save as PDF to get a PDF.")
        st.download_button("Save my work", report.to_json(T, fields, s.price, cur, day), f"{safe}-thesis-{day}.json", "application/json",
                           icon=":material/save:", width="stretch", on_click="ignore")
        st.caption("Your words aren't stored online. They disappear when you close this tab, so save the file and open it here next time.")
        st.file_uploader("Open saved work", type="json", key="th_file", on_change=open_saved, max_upload_size=1)
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
        st.markdown("**The numbers in your report**", width="content")
        info("fair_value")
    st.table({"": [a for a, _ in numbers], "Value": [esc(b) for _, b in numbers]}, hide_index=True)
    if values:
        st.table({"Case": [v[0] for v in values], "Value per share": [esc(v[1]) for v in values], "Against price": [v[2] for v in values]}, hide_index=True)
        st.page_link("views/valuation.py", label="Change the assumptions", icon=":material/arrow_forward:", icon_position="right")
