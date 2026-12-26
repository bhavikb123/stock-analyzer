"""Dividends: what the company pays, whether it can keep paying and whether it beats inflation."""
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import dividends as dv
from stockapp.market import CPI_SOURCE
from ui import AQUA, BLUE, GREY, INK, ORANGE, answer, equation, esc, info, keep, label, money, ok, pct, read_this, show, stat, style

s = loaders.current()
history = loaders.dividends(s)
CLOSE_CALL = .0025          # a quarter of a point a year either way counts as keeping pace, not as winning or losing


def per(x: float) -> str:
    """A dividend under $1 is often in fractions of a cent, so $0.2775 keeps its digits."""
    digits = f"{x:.4f}".rstrip("0") if x < 1 else f"{x:.2f}"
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
    r = st.container(key="twoup_div").columns(4)
    stat(r[0], "Payout ratio", "payout", pct(payout, 0) if ok(payout) else "n/a", "of profit goes to dividends" if ok(payout) else "no profit to compare with" if m or s.company else "company data didn't load",
         f"In its {m['year'].year} year it paid {money(m['paid'], rep)} from {money(m['profit'], rep)} of profit."
         + (" The total includes dividends on preferred shares." if m["with_preferred"] else "") if m else None, big=True)
    start, end = a["yearly"].get(a["grew_from"]), a["yearly"].get(a["grew_to"])
    stat(r[1], f"{a['span']}-year growth" if a["span"] else "Growth", "div_growth", f"{pct(a['growth'], sign=True)} a year" if a["span"] else "n/a",
         f"{per(start)} in {a['grew_from']}, {per(end)} in {a['grew_to']}" if a["span"] else "needs two full years in a row", big=True)
    real, cut = dv.after_inflation(a, cpi), dv.before_the_cut(a, cpi, s.asof)
    stat(r[2], "Growth after inflation", "real", f"{pct(real['real'], sign=True)} a year" if real else "n/a",
         f"since {a['grew_from']}, but it's still far below {cut['year']}" if real and cut and cut["below"] > .25 else f"since {a['grew_from']}, but still below {cut['year']}" if real and cut else f"prices rose {pct(real['prices'])} a year" if real else "needs two full years and price data", big=True)
    stat(r[3], "Raised in a row", "div_growth", f"{a['streak']}{'+' if a['streak_from_start'] and a['streak'] else ''} year{'s' * (a['streak'] != 1)}",
         f"at least, as the data starts in {a['since']}" if a["streak_from_start"] and a["streak"] else "calendar years with a higher dividend" if a["streak"] else "no raise in the latest year",
         big=True)
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
        st.caption(f"To get the next payment, buy before the ex-dividend date: **{a['next_ex']:%b %d, %Y}**." if a["next_known"] else
                   f"The next ex-dividend date is around **{a['next_ex']:%B %Y}**, our estimate from past dates. You'd have to buy before it to get that payment.", width="content")
        info("ex_div")

    # ================================================================== can it keep paying?
    status, sentence, facts = dv.verdict(a, m, s.is_bank, s.asof)
    label("Can it keep paying?", "payout", heading=True)
    ICON = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]", "na": ":gray[:material/help:]"}
    st.markdown(esc(f"{ICON[status]} **{sentence}**"))
    st.caption(esc(" ".join(facts + ["The board can change the dividend at any time."])))

    # ================================================================== history, as paid and in today's dollars
    label("Did it keep up with inflation?", "real", heading=True)
    if real:
        won = real["real"] > CLOSE_CALL
        same = abs(real["real"]) <= CLOSE_CALL
        if cut:
            st.markdown(esc(f"**Not since its cut.** To buy what {per(cut['was'])} bought in {cut['year']}, the dividend had to reach {per(cut['needed'])} by {a['grew_to']}. It was {per(end)}, so it buys {cut['below']:.0%} less."))
            if won:
                st.caption(f"It has grown {pct(real['real'], sign=True)} a year after inflation since {a['grew_from']}, but that starts from the low point.")
        else:
            st.markdown(esc(f"**{('Just about' if real['real'] >= 0 else 'Not quite') if same else 'Yes' if won else 'No'}.** To buy what {per(start)} bought in {a['grew_from']}, the dividend had to reach {per(real['needed'])} by {a['grew_to']}. "
                            f"It was {per(end)}, so it buys {'about the same' if same else 'more than before' if won else 'less than before'}."))
        with st.expander("How growth after inflation is calculated"):
            equation(("1 + dividend growth", f"{1 + a['growth']:.4f}", "a year"), "÷", ("1 + inflation", f"{1 + real['prices']:.4f}", "a year"), "− 1 =",
                     ("Growth after inflation", f"{pct(real['real'], 1, True)} a year", f"{a['grew_from']} to {a['grew_to']}"))
    y = a["yearly"]
    y = y.reindex(range(max(y.index[0], s.asof.year - 14), y.index[-1] + 1), fill_value=0.0)
    paid_now = int((dv.split_special(history)[0].index.year == s.asof.year).sum())
    part = y.index[-1] == s.asof.year and paid_now < n
    special = a["special"].reindex(y.index, fill_value=0.0)
    today = y * cpi.iloc[-1] / cpi.reindex(y.index) if cpi is not None else y * float("nan")
    lined = bool(today.notna().sum() > 1)
    fig = go.Figure(go.Bar(x=y.index, y=y, name="As paid", marker_color=[BLUE] * (len(y) - part) + ["#9cc4f2"] * part, hovertemplate="%{y:,.3f}"))
    if special.any():
        fig.add_trace(go.Bar(x=y.index, y=special, name="One-time special", marker_color=ORANGE, hovertemplate="%{y:,.3f}"))
    if lined:
        fig.add_trace(go.Scatter(x=today.index, y=today.where(today > 0), name=f"In {cpi.index[-1]} dollars", mode="lines+markers", line=dict(color=INK, width=2), marker=dict(size=6),
                                 hovertemplate="%{y:,.3f}"))
    fig.update_layout(barmode="stack")
    fig.update_yaxes(range=[0, max(float((y + special).max()), float(today.max()) if lined else 0) * 1.08])
    fig.update_xaxes(dtick=1 if len(y) <= 8 else 2)
    show(style(fig, "Regular dividend per share each year", 330, ",.2f", legend=True), f"Yearly dividend per share of {s.name}, {y.index[0]} to {y.index[-1]}, as paid and in today's dollars")
    read_this((f"the line shows what each year's dividend is worth in {cpi.index[-1]} dollars. If it rises, the dividend beat inflation. If it's flat, it only kept up. " if lined else "")
              + "Each bar is that year's average payment × payments a year."
              + (f" The pale bar is {s.asof.year}, worked out from {paid_now} of {n} payments." if part else "")
              + (f" The {per(rate)} at the top uses the latest payment, so it's a little higher than the last bar." if rate > y.iloc[-1] * 1.004 else ""))
    if lined:
        who, url = CPI_SOURCE[s.cur]
        st.caption((f"This dividend changes a little each time, because it's set in another currency or follows profits. So part of its growth can be the exchange rate. " if a["varies"] else "")
                   + f"Prices: {'Canadian' if s.cur == 'CAD' else 'US'} consumer price index, yearly averages, from [{who}]({url})." + (f" {cpi.index[-1]} is the average so far." if cpi.index[-1] == s.asof.year else ""))
    if ok(back) and back > 0:
        with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
            st.caption(esc(f"Besides the dividend, it spent {money(back, rep)} buying back its own shares in its {s.statements.columns[-1].year} year."), width="content")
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
cpi = loaders.consumer_prices(s)
if history is None:
    st.info("Yahoo Finance didn't return dividend data just now. Try again in a few minutes.")
else:
    a = dv.analyse(history, s.price, s.asof, (s.company or {}).get("ex_dividend"))
    if a is None:
        pays_nothing()
    else:
        pays()
