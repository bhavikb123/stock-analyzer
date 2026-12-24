"""Dividends: what the company pays, how it has changed and whether it can keep paying."""
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import dividends as dv
from ui import AQUA, BLUE, GREY, ORANGE, answer, equation, esc, info, keep, label, money, ok, pct, read_this, show, stat, style

s = loaders.current()
history = loaders.dividends(s)


def per(x: float) -> str:
    """Dividends are often fractions of a cent, so $0.2775 keeps its digits."""
    digits = f"{x:.4f}".rstrip("0")
    return money(0, s.cur).replace("0.00", digits if len(digits.split(".")[1]) >= 2 else f"{x:.2f}")


def pays_nothing():
    if history.empty:
        answer(f"{s.name} <b>doesn't pay a dividend</b>, and Yahoo Finance has no record of one.")
    else:
        answer(f"{s.name} <b>doesn't pay a dividend now</b>. Its last one was {per(float(history.iloc[-1]))} a share in {history.index[-1]:%B %Y}.")
    label("What that means for you", "dividend", heading=True)
    st.markdown("You'd only make money if the share price rises. Companies that skip dividends usually put the cash into growing the business, "
                "paying down debt or buying back their own shares.")
    if ok(back) and back > 0:
        with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
            st.markdown(esc(f"{s.name} spent **{money(back, rep)}** buying back its own shares in its {s.statements.columns[-1].year} year."), width="content")
            info("buyback")


def pays():
    n, rate = a["times"], a["rate"]
    answer(f"{s.name} pays <b>{per(rate)} a year</b> for each share, a dividend yield of <b>{pct(a['yield'])}</b>.")
    how = f"the last two payments added up, {per(rate)}" if n == 2 else f"the latest payment of {per(a['latest'])} × {n} payments a year" if n > 1 else f"the latest yearly payment, {per(rate)}"
    st.caption(esc(f"The yearly dividend is {how}. Yield is that ÷ the share price of {money(s.price, s.cur)}."))
    if a["last_special"]:
        day, amount = a["last_special"]
        st.caption(esc(f"It also paid a one-time special dividend of {per(amount)} a share in {day:%B %Y}. That isn't in the yield, because it may not happen again."))

    m = dv.afford(s.statements)
    payout = m["of_profit"] if m else (s.company or {}).get("payout")
    r = st.columns(4)
    stat(r[0], "Payout ratio", "payout", pct(payout, 0) if ok(payout) else "n/a", "of profit goes to dividends" if ok(payout) else "no profit to compare with" if m or s.company else "company data didn't load",
         f"In its {m['year'].year} year it paid {money(m['paid'], rep)} from {money(m['profit'], rep)} of profit."
         + (" The total includes dividends on preferred shares." if m["with_preferred"] else "") if m else None, big=True)
    start, end = a["yearly"].get(a["grew_from"]), a["yearly"].get(a["grew_to"])
    stat(r[1], f"{a['span']}-year growth" if a["span"] else "Growth", "div_growth", f"{pct(a['growth'], sign=True)} a year" if a["span"] else "n/a",
         f"{per(start)} in {a['grew_from']}, {per(end)} in {a['grew_to']}" if a["span"] else "needs two full years in a row", big=True)
    stat(r[2], "Raised in a row", "div_growth", f"{a['streak']}{'+' if a['streak_from_start'] and a['streak'] else ''} year{'s' * (a['streak'] != 1)}",
         f"at least, as the data starts in {a['since']}" if a["streak_from_start"] and a["streak"] else "years with a higher dividend" if a["streak"] else "no raise in the latest year",
         big=True)
    stat(r[3], "Next ex-dividend date", "ex_div", f"{a['next_ex']:%b %d, %Y}" if a["next_known"] else f"~ {a['next_ex']:%b %Y}",
         f"{'buy before this day to get the next one' if a['next_known'] else 'our estimate from past dates'}. Last: {a['last_ex']:%b %d, %Y}", big=True)

    # ================================================================== history
    label("Dividends per share by year", "div_growth", heading=True)
    y = a["yearly"]
    y = y.reindex(range(max(y.index[0], s.asof.year - 14), y.index[-1] + 1), fill_value=0.0)
    paid_now = int((dv.split_special(history)[0].index.year == s.asof.year).sum())
    part = y.index[-1] == s.asof.year and paid_now < n
    special = a["special"].reindex(y.index, fill_value=0.0)
    fig = go.Figure(go.Bar(x=y.index, y=y, name="Regular", marker_color=[BLUE] * (len(y) - part) + ["#9cc4f2"] * part, text=[money(v, s.cur) if v else "none" for v in y],
                           textposition="outside" if not special.any() else "none", cliponaxis=False, hovertemplate="%{y:,.3f}"))
    if special.any():
        fig.add_trace(go.Bar(x=y.index, y=special, name="One-time special", marker_color=ORANGE, hovertemplate="%{y:,.3f}"))
    fig.update_layout(barmode="stack")
    fig.update_yaxes(range=[0, float((y + special).max()) * 1.1])
    fig.update_xaxes(dtick=1 if len(y) <= 8 else 2)
    show(style(fig, "", 320, ",.2f", legend=bool(special.any())), f"Yearly dividend per share of {s.name}, {y.index[0]} to {y.index[-1]}")
    read_this("each bar is the regular dividend for one year: that year's average payment × payments a year."
              + (f" The pale bar is {s.asof.year}, worked out from {paid_now} of {n} payments." if part else "")
              + (f" The {per(rate)} at the top uses the latest payment, so it's a little higher than the last bar." if rate > y.iloc[-1] * 1.004 else "")
              + (" Payments are set in another currency or follow profits, so small ups and downs are normal." if a["varies"] else ""))

    # ================================================================== can it keep paying?
    checks = dv.safety(a, m, s.is_bank, s.asof)
    known = [c for c in checks if c["status"] != "na"]
    good = sum(c["status"] == "ok" for c in known)
    label("Is the dividend safe?", "payout", heading=True)
    if known:
        st.markdown(f"**{good} of {len(known)} checks look fine.** These describe the past. The board can change a dividend at any time.")
    ICON = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]", "na": ":gray[:material/help:]"}
    for k, c in enumerate(checks):
        if k % 2 == 0:
            cols = st.columns(2, gap="medium")
        with cols[k % 2].container(border=True, height="stretch"):
            label(f"{ICON[c['status']]} **{c['name']}**", c["term"])
            st.markdown(esc(c["text"]))
    if s.is_bank:
        st.caption("Free cash flow and debt aren't checked for banks, because taking deposits and lending is their business.")
    if ok(back) and back > 0:
        with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
            st.caption(esc(f"It also spent {money(back, rep)} buying back its own shares in its {s.statements.columns[-1].year} year."), width="content")
            info("buyback")

    # ================================================================== compare, and try it
    left, right = st.columns(2, gap="large")
    with left:
        label("How the yield compares", "div_yield", heading=True)
        peers = loaders.load_peers(s, loaders.peer_list(s))
        rows = [(s.ticker, a["yield"], BLUE)] + [(p["ticker"], p["div_yield"] if ok(p["div_yield"]) else 0.0, GREY) for p in peers] + \
               [(f"{'Canada' if s.cur == 'CAD' else 'US'} 10-year bond", s.rate, AQUA)]
        rows = rows[::-1]
        fig = go.Figure(go.Bar(y=[x[0] for x in rows], x=[x[1] for x in rows], orientation="h", marker_color=[x[2] for x in rows], width=.6,
                               text=[pct(x[1]) if x[1] else "pays none" for x in rows], textposition="outside", cliponaxis=False, hoverinfo="skip"))
        fig.update_xaxes(visible=False, range=[0, max(x[1] for x in rows) * 1.25])
        show(style(fig, "", 60 + 38 * len(rows), legend=False, ygrid=False), "Dividend yield of " + ", ".join(f"{x[0]} {pct(x[1])}" for x in rows[::-1]))
        read_this("a government bond's interest is fixed and very safe. A dividend can grow, but it can also be cut, and the share price moves.")
    with right:
        label("If you owned some", "dividend", heading=True)
        amount = st.number_input(f"Amount invested ({s.cur})", 10, 10_000_000, step=100, key=keep("div_amount", 1000))
        shares = amount / s.price
        equation(("Your shares", f"{shares:,.2f}", f"{money(amount, s.cur)} ÷ {money(s.price, s.cur)}"), "×", ("Dividend a year", per(rate), "per share"), "=",
                 ("Cash a year", money(shares * rate, s.cur), "before tax"))
        if n > 1:
            st.caption(esc(f"It's paid {dv.FREQ[n]}, so that's about {money(shares * rate / n, s.cur)} each time, if the dividend and the number of shares stay the same."))


rep = (s.company or {}).get("report_currency") or s.cur
back = dv.buybacks(s.statements)
if history is None:
    st.info("Yahoo Finance didn't return dividend data just now. Try again in a few minutes.")
else:
    a = dv.analyse(history, s.price, s.asof, (s.company or {}).get("ex_dividend"))
    if a is None:
        pays_nothing()
    else:
        pays()
