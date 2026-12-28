"""Summary: the answers from every other page, on one screen."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import drivers, scorecard
from stockapp.data import RATINGS, consensus
from stockapp.fundamentals import after_reports
from stockapp.market import BEATS, RATINGS_MIX
from ui import BLUE, DOWN, RATING_COLORS, UP, equation, esc, info, label, money, ok, pct, read_this, show, stat, style, table, times

s = loaders.current()
c = s.company
eps_cur = (c or {}).get("report_currency") or s.cur       # Yahoo gives EPS in the currency of the accounts

# ---- your own settings
own = loaders.own_settings(s)
if own:
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="own_settings"):
        st.markdown(f":orange[:material/tune:] **You're using your own settings** for the {' and '.join([', '.join(own[:-1]), own[-1]] if own[1:] else own)}.", width="content")
        st.button("Reset to default", icon=":material/restart_alt:", on_click=loaders.reset_own)
main, side = st.columns([1.75, 1], gap="large")
side = side.container(key="answers")
bench = s.bench if s.sample else f"the {s.bench}"

# ---- against the index
with main.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    with st.container(width="content"):
        label(f"Against {bench}", "benchmark", heading=True)
    span = st.segmented_control("Period", ["1 year", "2 years", "5 years"], default="5 years", required=True,
                                label_visibility="collapsed")
w = pd.concat([s.prices, s.market], axis=1, join="inner").dropna().iloc[-({"1 year": 252, "2 years": 504, "5 years": 1260}[span] + 1):]
g = w / w.iloc[0] * 10_000
fig = go.Figure()
floor = g.min().min() - .06 * (g.max().max() - g.min().min())
fig.add_trace(go.Scatter(x=g.index, y=[floor] * len(g), line_width=0, hoverinfo="skip"))
fig.add_trace(go.Scatter(x=g.index, y=g.iloc[:, 0], name=s.ticker, line=dict(color=BLUE, width=2), fill="tonexty", fillcolor="rgba(35,96,196,.09)", hovertemplate="$%{y:,.0f}"))
fig.add_trace(go.Scatter(x=g.index, y=g.iloc[:, 1], name=s.bench[0].upper() + s.bench[1:], line=dict(color="#7c8695", width=1.6), hovertemplate="$%{y:,.0f}"))
x, y = g.iloc[-1]
close = abs(x - y) < .08 * (g.max().max() - g.min().min())         # the names sit at the ends of the lines, pushed apart when they'd overlap
for v, t, color, above in ((x, fig.data[1], BLUE, x >= y), (y, fig.data[2], "#5a6473", y > x)):
    fig.add_annotation(x=g.index[-1], y=v, text=f"<b>{t.name}</b>", xanchor="left", xshift=5, yshift=(9 if above else -9) if close else 0, showarrow=False, font=dict(color=color, size=12))
fig = style(fig, "Growth of $10,000, dividends included", 400, "$,.0f", legend=False)
fig.update_yaxes(range=[floor, g.max().max() * 1.03])
fig.update_xaxes(range=[g.index[0], g.index[-1]])
with main:
    show(fig.update_layout(margin_r=16 + 7 * max(len(s.ticker), len(s.bench))))
    read_this(f"both start at $10,000. {s.ticker} ended at ${x:,.0f} and the index at ${y:,.0f}, a gap of ${abs(x - y):,.0f} "
              f"{'in the stock' if x > y else 'in the index'}'s favour.")

# ---- four headline answers, next to the chart
def tile(k, title, term, value, note, page, link, picture=""):
    with side.container(key=f"row_{k}"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            with st.container(width="content"):
                label(title, term)
            st.html(f"<div class='big'>{value}</div>", width="content")
        st.html(f"{picture}<div class='note'>{note}</div>")
        st.page_link(f"views/{page}.py", label=link)


sc, word, weak, _ = loaders.judge(s) if c else (float("nan"), "", [], 0)
note = "company data didn't load"
if ok(sc):
    plain = scorecard.styles(scorecard.factor_scores(loaders.rate_stock(s, True)))["Balanced"]
    held = bool(weak) and round(sc) >= scorecard.HIGH           # only the weak spots keep it from being a high match
    line = abs(sc - scorecard.HIGH) < 1 and not weak
    note = f"{word}{', right on the line,' if line else ''} with {'your own settings' if 'score' in own else 'the default Balanced weights'}" + (f", held back by {', '.join(weak).lower()}." if held else "." + (f" Weak spot{'s' * (len(weak) > 1)}: {', '.join(weak).lower()}." if weak else "")) \
        + (" Much of this score comes from your settings and not the company." if "score" in own and sc - plain >= 10 else "")
tile(0, "Your score" if "score" in own else "Score", "scorecard", "n/a" if not ok(sc) else f"{sc:.0f} yours, {plain:.0f} default" if "score" in own else f"{sc:.0f} / 100", note, "scorecard", "Change what matters",
     f"<div class='meter'><i style='left:0;width:{sc:.0f}%'></i></div>" if ok(sc) else "")
with st.spinner("Valuing"):
    fair, share, values = loaders.blended(s)
big, note = money(fair, s.cur), "not enough data"
if not ok(fair) and "fair value" in own and ok(plain := loaders.blended(s, standard=True)[0]):
    note = f"Your settings can't work together. Press Reset above. The default gives {money(plain, s.cur)}."
if ok(fair):
    level, reasons = loaders.trust(s, fair, share, values)
    gap = fair / s.price - 1
    note = f"{pct(gap, 0, True)} against today's price. "
    if level == "none":
        big, note = "Not reliable", f"{'Your settings' if 'fair value' in own else 'The methods'} give {big}. {reasons[0]}"
    elif level == "opinion":
        note += "Mostly analyst targets, because of your weights."
    else:
        note += {"shaky": "Shaky", "rough": "A rough guide"}[level] + (", and not proof it's overpriced: our methods are careful." if gap < -.1 else ", and not a sign to buy." if gap > .1 else ", because the methods disagree." if level == "shaky" and any("disagree" in x for x in reasons) else ".")
    if "fair value" in own and ok(plain := loaders.blended(s, standard=True)[0]):
        note += f" The default gives {money(plain, s.cur)}."
tile(1, "Fair value, your settings" if "fair value" in own else "Fair value", "fair_value", big, note, "valuation", "See why")
f, f0 = loaders.get_forecast(s, 252), loaders.get_forecast(s, 252, standard=True)
ends = [np.expm1(f["q10"]), np.expm1(f["q90"])]                     # the range drawn to scale, with a mark for today's price
edge = min(ends[0], 0) - .12, max(ends[1], 0) + .12
at = [(x - edge[0]) / (edge[1] - edge[0]) * 100 for x in (*ends, 0)]
span_ = f"<div class='meter'><i class='span' style='left:{at[0]:.1f}%;width:{at[1] - at[0]:.1f}%'></i><u style='left:{at[2]:.1f}%'></u></div>"
tile(2, "Likely range in 1 year", "pct_range", f"{pct(np.expm1(f['q10']), 0, True)} to {pct(np.expm1(f['q90']), 0, True)}",
     f"{money(s.price * np.exp(f['q10']), s.cur)} to {money(s.price * np.exp(f['q90']), s.cur)}, 80% of simulations" + (", before dividends" if f["dividends"] > .01 * s.price else "") + (f". The default formula gives {pct(np.expm1(f0['q10']), 0, True)} to {pct(np.expm1(f0['q90']), 0, True)}" if "forecast" in own else "") + (f". {rosy}" if (rosy := loaders.rosy(s, 252)) else ""), "forecast", "See the forecast", span_)
ev = loaders.evidence()["252"]
tile(3, "Past accuracy", "accuracy", f"{ev['caught'] * 100:.0f} in 100", ("one-year ranges were right in our tests" if "forecast" not in own else "is for the default formula, not yours") + ". The goal is 80", "track_record", "Check the record")

# ---- key numbers
label("Key numbers", None, heading=True)
if c:
    key_numbers = st.container(key="twoup_key")
    r = key_numbers.columns(4)
    rank = loaders.size_rank(s)
    stat(r[0], "Market cap", "market_cap", money(c["market_cap"], s.cur), f"#{rank[0]} {rank[1]}" if rank else "",
         f"{money(s.price, s.cur)} × {c['shares'] / 1e9:.2f}B shares = {money(c['market_cap'], s.cur)}" if ok(c["shares"]) else None)
    stat(r[1], "P/E ratio", "pe", times(c["pe"]), "last 12 months",
         f"You'd pay about ${c['pe']:.0f} for each $1 {s.name} earned last year." if ok(c["pe"]) else "No P/E usually means the company lost money.")
    stat(r[2], "Forward P/E", "fwd_pe", times(c["pe_fwd"]), "next 12 months, forecast")
    pays = loaders.dividend_yield(s)
    stat(r[3], "Dividend yield", "div_yield", pct(pays) if pays else "None", "a year, paid in cash" if pays else "it doesn't pay a dividend")
    r = key_numbers.columns(4)
    stat(r[0], "Revenue growth", "rev_growth", pct(c["rev_growth"], sign=True), "latest quarter, year over year")
    stat(r[1], "Net profit margin", "margin", pct(c["net_margin"]), "of sales, last 12 months",
         f"{s.name} keeps about {c['net_margin'] * 100:.0f} cents of each $1 in sales." if ok(c["net_margin"]) else None)
    swings, calm = loaders.volatility(s)
    stat(r[2], "Volatility", "volatility", pct(swings, 0), f"over the last year, against {pct(calm, 0)} for {bench}" if ok(swings) else "")
    stat(r[3], "Beta", "beta", f"{s.beta:.2f}", f"adjusted. It measured {s.beta_raw:.2f}, so lately it has barely followed the market" if abs(s.beta_raw) < .25 else
         f"if the market falls 10%, we'd expect it to fall about {s.beta * 10:.0f}%" if s.beta > 0 else "it has moved against the market")
else:
    st.info(loaders.NO_FACTS)

# ---- what it does
what = loaders.about(s)
if what:
    label(f"About {s.name}", None, heading=True)
    st.markdown(esc(what["text"]) + (f" [Wikipedia]({what['url']})" if what["url"] else ""))
    if what["source"] and not what["url"]:
        st.caption(f"Source: {what['source']}")

# ---- earnings and analysts
st.divider()
a, b = st.columns(2, gap="large")
with a:
    label("Earnings against estimates", "surprise", heading=True)
    past = after_reports(s.earnings, s.prices)
    if past.empty:
        st.caption("No earnings history available.")
    else:
        now, recent = past.iloc[-1], past.tail(8)
        st.markdown("Before each report, analysts estimate the profit per share (**EPS**). The chart shows how far the real number landed from their average.")
        q = [d.strftime("%b %Y") for d in recent["report_date"]]
        fig = go.Figure(go.Bar(width=.62, x=[x.replace(" ", "<br>") for x in q], y=recent["surprise_pct"], marker_color=[UP if v > 0 else DOWN for v in recent["surprise_pct"]],
                               text=[f"{v + 0.0:+.0f}%".replace("-0%", "0%").replace("+0%", "0%") for v in recent["surprise_pct"]], textposition="outside", cliponaxis=False,
                               hovertemplate="%{y:+.1f}% vs estimate<extra></extra>"))
        fig.update_yaxes(ticksuffix="%")
        show(style(fig, f"Beat the estimate in {int((recent['surprise_pct'] > 0).sum())} of the last {len(recent)} reports", 270, legend=False))
        if now["eps_estimate"] > 0:
            eps = lambda x: money(x, eps_cur) if round(now["eps_estimate"], 2) and abs(round(now["eps_reported"], 2) / round(now["eps_estimate"], 2) - 1 - now["surprise_pct"] / 100) < .005 else money(x, eps_cur).split("$")[0] + f"${x:.3f}"  # noqa: E731
            equation((f"Actual EPS, {now['report_date']:%b %Y}", eps(now["eps_reported"])), "÷", ("Average estimate", eps(now["eps_estimate"])), "− 1 =",
                     ("Surprise", f"{now['surprise_pct']:+.0f}%"))
            if eps_cur != s.cur:
                st.caption(f"EPS is in {eps_cur}, the currency of its accounts.")
        last4 = past["eps_reported"].dropna().sort_index().iloc[-4:]
        if c and eps_cur == s.cur and len(last4) == 4 and ok(c["eps"]) and abs(last4.sum() - c["eps"]) > .05 * abs(c["eps"]):
            st.caption(esc(f"This is **adjusted EPS**. Analysts usually leave out costs or gains they see as unusual, and often stock pay. Its last 4 reports add up to {money(last4.sum(), eps_cur)}, but its accounts show {money(c['eps'], eps_cur)}."))
        moves = past.dropna(subset=["move"])
        with st.expander("Why does this matter?"):
            st.markdown("The share price already includes the estimate. So what moves it is the **surprise**, and what the company says about the months ahead, called **guidance**.")
            if len(moves) >= 8:
                beat = moves[moves["surprise_pct"] > 0]
                usual = s.prices.pct_change().iloc[-252 * 5:].abs().median()
                rose = int((beat["move"] > 0).sum())
                st.markdown(f"{s.ticker} beat the estimate in {len(beat)} of its last {len(moves)} reports, {'and' if rose > .6 * len(beat) else 'but'} its price rose after {'' if rose > .6 * len(beat) else 'only '}**{rose}** of those {len(beat)}. "
                            f"It usually moved about **{moves['move'].abs().median():.1%}** that day, against {usual:.1%} on a normal day.")
                st.caption(f"{len(moves)} reports is a small sample, so treat this as history and not a pattern.")
            st.caption(f"Beating is normal: over the last {BEATS['years']} years, {BEATS['share']:.0%} of S&P 500 companies did ([FactSet, {BEATS['asof']}]({BEATS['url']})).")
            table(pd.DataFrame([(d, f"{x['eps_estimate']:.2f}", f"{x['eps_reported']:.2f}", f"{x['surprise_pct']:+.1f}%", pct(x["move"], 1, True))
                                   for d, (_, x) in zip(q[::-1], recent.iloc[::-1].iterrows())], columns=["Report", "Estimate", "Real", "Surprise", "Price"]).set_index("Report"))
            st.caption("Price is the move that day, or the next day if the report came out after the market closed.")
        if s.next_earnings is not None:
            with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
                st.caption(f"Next report around {s.earnings.loc[s.next_earnings, 'report_date']:%b %d, %Y}. Watch for guidance.", width="content")
                info("guidance")
    # how the estimate is made, and what goes into it
    tg, rt = s.analyst.get("targets") or {}, s.analyst.get("ratings")
    nxt = ((s.analyst.get("estimates") or {}).get("eps") or {}).get("+1y") or {}
    if nxt or tg.get("mean") or rt:
        industry = ((c or {}).get("industry") or "")
        health = industry.lower() == "healthcare plans"             # UnitedHealth: an insurer, though Yahoo files it under health care
        insurer = "insurance" in industry.lower() or health
        by = f"year to {c['last_year_end'] + pd.DateOffset(years=2):%b %Y}" if c and pd.notna(c.get("last_year_end")) else "next financial year"
        has_eps = ok(nxt.get("avg", float("nan"))) and nxt["avg"] > 0
        label("How an EPS estimate is made", "eps", heading=True)
        st.markdown("Analysts forecast " + ("income, then take off costs, losses and tax" if s.is_bank else "sales, then take off costs, interest and tax") + ". What's left is profit. Profit ÷ number of shares is the **EPS estimate**.")
        sales = (((s.analyst.get("estimates") or {}).get("revenue") or {}).get("+1y") or {}).get("avg", float("nan"))
        if c and not s.is_bank and eps_cur == s.cur and ok(sales) and has_eps and ok(c["shares"]):
            equation(("Sales estimate", money(sales, s.cur), by), "×", ("Kept as profit", pct(nxt["avg"] * c["shares"] / sales), "what their EPS implies"), "÷", ("Shares", f"{c['shares'] / 1e9:.2f}B", "today's number"), "=" if abs(sales * round(nxt["avg"] * c["shares"] / sales, 3) / (round(c["shares"] / 1e9, 2) * 1e9) / nxt["avg"] - 1) < .002 else "≈",
                     ("EPS estimate", money(nxt["avg"], s.cur), by))
        with st.expander("What they look at, and why it matters"):
            rows = lambda x: table(pd.DataFrame(x, columns=["Factor", "Why it matters"]).set_index("Factor"))  # noqa: E731
            st.markdown("**To estimate the profit.** " + ("Premiums and claims decide most of an insurer's profit, so they matter most." if insurer else
                        "Loans, the interest margin and credit losses decide most of a bank's profit, so they matter most." if s.is_bank else
                        "Profit is sales × margin, so those two drive most of an estimate."))
            rows(drivers.profit_factors(industry, s.is_bank, insurer, health))
            st.markdown("**To turn that profit into a price target**")
            rows(drivers.price_factors(s.is_bank))
            if tg.get("mean") and has_eps and eps_cur == s.cur:
                st.markdown(f"Divide {s.name}'s average target by the EPS estimate to see the P/E analysts are counting on:")
                equation(("Average target", money(tg["mean"], s.cur), "a year from now"), "÷", ("EPS estimate", money(nxt["avg"], s.cur), by), "=", ("P/E they count on", f"{tg['mean'] / nxt['avg']:.1f}x"))
with b:
    label("What analysts expect", "target", heading=True)
    if tg.get("mean") or rt:
        st.markdown("**Analysts** work at banks and research firms. Each one studies a few companies, builds a forecast, and publishes a price target and a rating.")
        r = st.columns(2)
        if tg.get("mean"):
            stat(r[0], "Average price target", "target", money(tg["mean"], s.cur), f"{pct(tg['mean'] / s.price - 1, 0, True)} from today's price, for a year from now" + (f". Set by {s.analyst['n_targets']:.0f} analysts" if ok(s.analyst.get("n_targets", float("nan"))) else "") + (f" of its US listing, {s.analyst['targets_on']}" if s.analyst.get("targets_on") and s.cur == "CAD" else f" of {s.analyst['targets_on']}" if s.analyst.get("targets_on") else ""), big=True)
        if rt and sum(rt.values()):
            total = sum(rt.values())
            stat(r[1], "Consensus rating", "ratings", consensus(rt), f"the average of {total} analysts", big=True)
            label("Analyst ratings", "ratings")
            names = [RATINGS[k] for k in RATINGS][::-1]
            fig = go.Figure(go.Bar(width=.62, y=names, x=[rt.get(k, 0) for k in RATINGS][::-1], orientation="h", marker_color=list(RATING_COLORS)[::-1], text=[f"{rt.get(k, 0)}" for k in RATINGS][::-1],
                                   textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x} analysts<extra></extra>"))
            fig.update_xaxes(visible=False)
            show(style(fig, f"{total} analysts", 260, legend=False).update_yaxes(showgrid=False))
            st.caption(f"Both lean positive: {RATINGS_MIX['buy']:.0%} of ratings on S&P 500 stocks are buys and only {RATINGS_MIX['sell']:.0%} are sells ([FactSet, {RATINGS_MIX['asof']}]({RATINGS_MIX['url']})), and [targets tend to be too high](https://www.nber.org/digest/apr03/information-equity-analyst-reports)."
                       + (f" A buy with a target {'this close to' if tg['mean'] >= s.price * .95 else 'below'} the price can mean the price has moved since they set it." if tg.get("mean") and "buy" in consensus(rt).lower() and tg["mean"] / s.price - 1 < .05 else ""))
        st.page_link("views/forecast.py", label="Analyst expectations in Forecast", query_params={"ticker": s.ticker, "show": "analysts"}, icon=":material/arrow_forward:", icon_position="right")
    else:
        st.caption("No analyst data available.")
