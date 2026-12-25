"""Track record: were the forecasts right, did the stock beat the index, and can a rule pick winners?"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import backtest as bt
from stockapp import risk
from stockapp.market import FUNDS
from stockapp.tickers import is_canadian
from stockapp.weights import round_100
from ui import AQUA, BLUE, INK, ORANGE, answer, equation, esc, hundred, keep, label, money, pct, read_this, show, style

s = loaders.current()
T, index = s.ticker, s.bench if s.sample else f"the {s.bench}"
ev, pick = loaders.evidence(), loaders.index_study()
old, new, rule = pick["old"], pick["new"], pick["rule"]
beat = new["rule"]["a_year"] > new["index"]["a_year"]

label("Can you trust the forecasts?", "backtest", heading=True)
answer(f"The one-year forecast range was right <b>{ev['252']['caught'] * 100:.0f} times out of 100</b>, and the goal is 80, because it's an 80% range. "
       + ("Our stock-picking rule has beaten the S&P 500 so far." if beat else "Our stock-picking rule came close to the S&P 500, but didn't beat it."))
st.caption(f"So trust the range, but don't expect a formula to pick winners. Most professionals can't either: {FUNDS['behind']:.0%} of large US stock funds did worse than the S&P 500 "
           f"over {FUNDS['years']} years. Both of our results are for years that weren't used to choose the formulas, which is called an out-of-sample test.")
t_acc, t_why, t_idx, t_pick = st.tabs(["Forecast accuracy", "What drives the range", "Against the index", "Can it pick winners?"])

# ================================================================== forecast accuracy
with t_acc:
    label("How often was the 80% range right?", "accuracy", heading=True)
    a, b = st.columns(2, gap="large")
    names = {"21": "1 month", "63": "3 months", "126": "6 months", "252": "1 year"}

    def goal(fig):
        fig.add_hline(y=.8, line=dict(color=INK, width=1.5, dash="dot"), annotation_text="Goal 80%", annotation_position="top right", annotation_font_color=INK, annotation_bgcolor="white")
        fig.update_yaxes(visible=False, range=[0, 1.08])
        fig.update_layout(hovermode="closest", bargap=.3, bargroupgap=.08, margin=dict(t=64), uniformtext=dict(minsize=9, mode="show"))
        return fig
    with a:
        fig = go.Figure()
        for k, n, c in (("caught", "Our formula", BLUE), ("textbook_caught", "Textbook formula", "#b7c0ca")):
            v = [ev[h][k] for h in names]
            fig.add_trace(go.Bar(x=list(names.values()), y=v, name=n, marker_color=c, text=[f"{x * 100:.0f}" for x in v], textposition="inside", insidetextanchor="start", textangle=0,
                                 hovertemplate="%{y:.1%}<extra>" + n + "</extra>"))
        show(goal(style(fig, "By how far ahead it looks (%)", 320)),
             "Share of prices inside the range: " + ", ".join(f"{n} {ev[h]['caught']:.0%}" for h, n in names.items()) + ".")
    with b:
        y = ev["252"]["by_year"]
        fig = go.Figure(go.Bar(x=list(y), y=list(y.values()), marker_color=BLUE, text=[f"{x * 100:.0f}" for x in y.values()], textposition="inside", insidetextanchor="start",
                               textangle=0, hovertemplate="made in %{x}: %{y:.0%} right<extra></extra>"))
        fig.update_xaxes(type="category")
        worst = min(y, key=y.get)
        show(goal(style(fig, "1-year range, by the year it was made (%)", 320, legend=False)), f"The weakest year was {worst}, at {y[worst]:.0%}.")
    e1 = ev["252"]
    o1, half = e1["older"], [round(e1[k] * 100) for k in ("width", "textbook_width")]
    st.markdown(f"**A simple textbook formula does nearly as well.** Over one year it was right {e1['textbook_caught']:.0%} of the time, against {e1['caught']:.0%} for ours. "
                f"Our ranges were also a bit narrower, typically {half[0]} percentage points from end to end against {half[1]}. Counting both, ours scored {e1['better_than_textbook']:.0%} better over one year "
                f"and only {ev['21']['better_than_textbook']:.0%} better over one month.")
    st.caption(f"This is {e1['tests']:,} one-year forecasts made from {e1['from']} to {e1['to']}, for companies in the S&P 500 at the time. On the older years we chose the formula from, {o1['from']} to {o1['to']}, it was right "
               f"{o1['caught']:.0%} of the time. The textbook formula assumes the average and volatility of the last 3 years continue. Some companies that later disappeared are missing from free price data, "
               f"so the real figures could be a little lower.{' We only tested US companies, so for Canadian ones it is less certain.' if is_canadian(T) else ''} [See the full study]({loaders.STUDY}).")

    label(f"Every forecast for {T}, last 5 years", "lookahead", heading=True)
    hh = {"1 month": 21, "3 months": 63}[st.segmented_control("Looking ahead", ["1 month", "3 months"], key=keep("test_h", "1 month"), required=True)]
    with st.spinner("Testing"):
        df = loaders.one_stock_test(s, hh)
    if df.empty or df["asof"].nunique() < 8:
        st.info("There isn't enough price history to test this stock.")
    else:
        r = bt.score_range(df)
        st.markdown(f"**{int(df['inside'].sum())} of {r['n']}** forecasts were right, or {r['coverage']:.0%}. "
                    f"With so few tests, luck alone could put it anywhere from {r['ci'][0]:.0%} to {r['ci'][1]:.0%}.")
        d = df.sort_values("end")
        fig = go.Figure(go.Bar(x=d["end"], y=np.expm1(d["q90"]) - np.expm1(d["q10"]), base=np.expm1(d["q10"]), marker_color="#cce3fd", name="80% range",
                               hovertemplate="%{base:.1%} to %{customdata:.1%}", customdata=np.expm1(d["q90"])))
        for flag, n, c, sy in ((1, "Right", BLUE, "circle"), (0, "Missed", ORANGE, "x")):
            q = d[d["inside"] == flag]
            fig.add_trace(go.Scatter(x=q["end"], y=np.expm1(q["actual"]), mode="markers", name=n, marker=dict(size=8, color=c, symbol=sy), hovertemplate="%{y:+.1%}"))
        show(style(fig, "", 340, "+.0%"), f"{r['n']} past forecasts for {T}, {r['coverage']:.0%} right.")
        read_this("each bar is the range we would have given, and the mark is what the price really did."
                  + (" This uses your own formula from the Forecast page." if loaders.is_custom() else ""))

        why = risk.explain_misses(df, s.prices, s.market, s.earnings, s.beta_raw)
        if len(why):
            label("Why did it miss?", "market_risk", heading=True)
            n = why["reason"].value_counts()
            words = {"market": "the whole market", "earnings": "an earnings report", "other": f"{T} itself or its industry"}
            said = [f"{words[k]} **{v} time{'s' if v > 1 else ''}**" for k, v in n.items()]
            st.markdown("The main cause was " + (", ".join(said[:-1]) + " and " if len(said) > 1 else "") + said[-1] + ".")
            last = why.sort_values("end", ascending=False).head(6)
            rows = []
            for x in last.itertuples():
                move = round(np.expm1(x.actual) * 100)
                share = {k: round(getattr(x, k) / x.actual * np.expm1(x.actual) * 100) for k in ("market", "earnings")}
                share["other"] = move - sum(share.values())                       # so the row adds up
                rows.append([f"{x.end:%b %Y}", f"{np.expm1(x.low) * 100:+.0f} to {np.expm1(x.high) * 100:+.0f}%", f"{move:+d}%",
                             *(f"**{v:+d}%**" if k == x.reason else f"{v:+d}%" if v else "0%" for k, v in share.items())])
            st.table(pd.DataFrame(rows, columns=["Ended", "Our range", "Real move", "Market", "Earnings days", "The rest"]).set_index("Ended"))
            st.caption(f"The last {len(last)} misses, with the main cause in bold. The market's part is the index's move × {T}'s beta of {s.beta_raw:.2f}. The three parts add up to the real move.")

    label("What it would have said about today", None, heading=True)
    tm = bt.time_machine(s.prices, s.market, s.rates, s.earnings, cfg=loaders.formula(s))
    if tm.empty:
        st.caption("There isn't enough price history.")
    else:
        fig = go.Figure()
        for k, x in tm.iterrows():
            fig.add_trace(go.Scatter(x=[x["Range low"], x["Range high"]], y=[x["When"]] * 2, mode="lines", line=dict(color="#9dc8f7", width=12),
                                     name="80% range", legendgroup="r", showlegend=k == 0, hovertemplate="%{x:,.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=tm["Price then"], y=tm["When"], mode="markers", name="Price then",
                                 marker=dict(size=11, color="white", line=dict(color=INK, width=2)), hovertemplate="then %{x:,.2f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=tm["Price now"], y=tm["When"], mode="markers", name="Price now", marker=dict(size=12, color=ORANGE, symbol="diamond"),
                                 hovertemplate="now %{x:,.2f}<extra></extra>"))
        fig = style(fig, "", 230, xfmt=",.0f")
        fig.update_layout(hovermode="closest", margin=dict(t=40))
        fig.update_yaxes(range=[-0.6, len(tm) - 0.4])
        lo, hi = tm[["Range low", "Price then", "Price now"]].min().min(), tm[["Range high", "Price then", "Price now"]].max().max()
        fig.update_xaxes(range=[lo - .04 * (hi - lo), hi + .04 * (hi - lo)])
        show(fig, f"Today's price is inside {int(tm['Inside range'].sum())} of {len(tm)} past ranges.")
        read_this(f"each blue bar is where the formula thought {T} would be today. The orange diamond is today's price. "
                  "Older prices are adjusted for splits and dividends, so they can look lower than you remember.")

# ================================================================== what makes the range wide
with t_why:
    f1 = loaders.get_forecast(s, 252)
    lo, mid, hi = (s.price * np.exp(f1[k]) for k in ("q10", "q50", "q90"))
    label(f"Where do {T}'s swings come from?", "market_risk", heading=True)
    fund = loaders.sector_prices(s)
    part = risk.swing_sources(s.prices, s.market, fund[1] if fund else None)
    if not part:
        st.info("There isn't enough price history for this.")
    else:
        pc = round_100(part)
        sector = (s.company or {}).get("sector", "")
        st.markdown(esc(f"The one-year range is **{money(lo, s.cur)} to {money(hi, s.cur)}**. It's this wide because we expect {T}'s price to swing about **{f1['vol']:.0%}** in the year ahead, and those swings have different causes:"))
        rows = [("The whole market", pc["market"], BLUE)] + ([(f"Its sector, {sector.lower()}", pc["sector"], AQUA)] if fund else []) + [(f"{T} itself", pc["own"], ORANGE)]
        fig = go.Figure(go.Bar(y=[r[0] for r in rows], x=[r[1] for r in rows], orientation="h", marker_color=[r[2] for r in rows], width=.55, text=[f"{r[1]}%" for r in rows],
                               textposition="outside", cliponaxis=False, hoverinfo="skip"))
        fig.update_xaxes(visible=False, range=[0, max(r[1] for r in rows) * 1.18])
        fig.update_yaxes(autorange="reversed")
        show(style(fig, "Share of its swings", 90 + 46 * len(rows), legend=False, ygrid=False), ", ".join(f"{r[0]} {r[1]}%" for r in rows) + ".")
        k = np.sqrt(part["market"])
        st.markdown(f"**{T} has hardly moved with the market lately.** Its swings come from its industry and the company, and owning many different companies cancels most of that out." if pc["market"] < 5 else
                    esc(f"**If only the market moved {T},** the range would be about {money(mid * (lo / mid) ** k, s.cur)} to {money(mid * (hi / mid) ** k, s.cur)}. "
                        "The rest comes from its industry and the company, and owning many different companies cancels most of that out."))
        bits = [f"The market's part is beta² × the {s.bench}'s variance, from 2 years of weekly moves. Variance is volatility squared, and it's used because the parts add up to 100%."]
        if fund:
            bits.append(f"The sector is measured with the fund {fund[0]}, after taking out the market" + (f". Big companies like {T} are part of that fund, so its share is a bit high." if (s.company or {}).get("market_cap", 0) > 3e11 else "."))
        with st.expander("How this is measured"):
            st.markdown(" ".join(bits))
        days, big = len(f1["earnings_steps"]), f1["earnings_mult"]
        if days and big > 1.05:
            label("Earnings days", None, heading=True)
            st.markdown(f"{T} has moved about **{big:.1f} times as much** on earnings days as on a normal day. So {days} of the 252 trading days ahead carry about "
                        f"**{risk.report_day_share(days, big, 252):.0%}** of the swings in our forecast.")

    label("Does it work for risky stocks too?", "volatility", heading=True)
    R = ev["252"]["by_risk"]
    c1, c2 = R["cuts"]
    mine = "calm" if f1["vol"] <= c1 else "normal" if f1["vol"] <= c2 else "wild"
    names = {k: f"<b>{k.title()}</b><br>{v}<br>right {R[k]['80'] * 100:.0f} in 100" for k, v in (("calm", f"under {c1:.0%}"), ("normal", f"{c1:.0%} to {c2:.0%}"), ("wild", f"over {c2:.0%}"))}
    st.markdown(f"**Yes, but the range says less.** We split the {ev['252']['tests']:,} one-year forecasts into three groups by expected volatility, and the range was right about as often in each. "
                f"That's because wilder stocks get wider ranges: typically {R['wild']['width'] * 100:.0f} percentage points from end to end, against {R['calm']['width'] * 100:.0f} for calm ones. "
                f"At {f1['vol']:.0%}, {T} is in the **{mine}** group.")
    fig = go.Figure(go.Bar(x=list(names.values()), y=[R[k]["80"] for k in names], marker_color=[BLUE if k == mine else "#b7c0ca" for k in names], width=.5, hoverinfo="skip"))
    fig.add_hline(y=.8, line=dict(color=INK, width=1.5, dash="dot"), annotation_text="Goal 80%", annotation_position="top right", annotation_font_color=INK)
    fig.update_yaxes(visible=False, range=[0, 1])
    show(style(fig, "One-year ranges, by volatility", 270, legend=False), "Right " + ", ".join(f"{R[k]['80']:.0%} for {k} stocks" for k in names) + ".")

    X = R["very_wild"]
    if f1["vol"] > X["from"]:
        st.markdown(f"**{T} is one of the wildest, so be careful.** Only {X['tests']} of those forecasts were for stocks above {X['from']:.0%}. The range was right {X['80'] * 100:.0f} times in 100, "
                    f"but it was typically {X['width'] * 100:.0f} percentage points wide. When it missed, the price nearly always rose above it: {X['above'] * 100:.0f} times in 100, against {X['below'] * 100:.0f} below.")

    label("What it can't know", None, heading=True)
    st.markdown("- **News that hasn't happened.** Lawsuits, takeovers and new products only show up as a miss.\n"
                f"- **A crash worse than the recent past.** The shape of the range comes from {T}'s last 3 years.\n"
                "- **A company that has changed.** Beta and volatility describe the business it used to be.\n"
                "- **Your costs.** Returns are before tax and trading fees.")

# ================================================================== against the index
with t_idx:
    w = pd.concat([s.prices, s.market], axis=1, join="inner").dropna().iloc[-1261:]
    p, m = w.iloc[:, 0], w.iloc[:, 1]
    yrs = (len(w) - 1) / 252
    span = f"{yrs:.0f} years"
    end_p, end_m = 10_000 * p.iloc[-1] / p.iloc[0], 10_000 * m.iloc[-1] / m.iloc[0]
    label(f"{T} or {index}?", "benchmark", heading=True)
    st.markdown(esc(f"**$10,000 put into {T} {span} ago would be ${end_p:,.0f} today.** In {index}, it would be ${end_m:,.0f}."))
    d = bt.versus_index(s.prices, s.market, s.rates).set_index("Period")
    st.table(pd.DataFrame({T: d["Stock"].map(lambda v: pct(v, 0, True)), "Index": d["Index"].map(lambda v: pct(v, 0, True)),
                           "Gap": d["Difference"].map(lambda v: f"{v * 100:+.0f} pts"),
                           f"{T} fall": d["Stock worst drop"].map(lambda v: pct(v, 0)), "Index fall": d["Index worst drop"].map(lambda v: pct(v, 0))}))
    st.caption("These are total returns, with dividends included. The gap is in percentage points. Fall means maximum drawdown, the biggest drop from a high point.")

    rs = s.rates.loc[w.index[0]:] if s.rates is not None else []
    safe = float(rs.mean()) if len(rs) else s.rate
    mine, theirs = risk.sharpe_parts(p, safe), risk.sharpe_parts(m, safe)
    label("Sharpe ratio: was the ride worth it?", "sharpe", heading=True)
    st.caption(f"It divides the extra return you earned by how bumpy the ride was. Higher is better. These are yearly averages over the last {span}.")
    for col, n, x in zip(st.columns(2, gap="large"), (T, index[0].upper() + index[1:]), (mine, theirs)):
        with col:
            st.markdown(f"**{n}**")
            equation(("Extra return", pct(x["extra"]), "above a safe bond"), "÷", ("Volatility", pct(x["volatility"]), "how much it swings"), "=", ("Sharpe ratio", f"{x['sharpe']:.2f}"))
    gap = mine["sharpe"] - theirs["sharpe"]
    st.markdown("**About the same.** Both paid about as much for each bump." if abs(gap) < .1 else
                f"**{T} paid {'more' if gap > 0 else 'less'} for its bumps than {index} did.** "
                + (f"For every 1% of volatility, it earned {mine['sharpe']:.2f}% above a safe bond. The index earned {theirs['sharpe']:.2f}%." if min(mine["sharpe"], theirs["sharpe"]) > 0 else ""))

    at = risk.attribution(p, m, safe)
    label("Alpha: how much came from the stock itself?", "alpha", heading=True)
    st.caption(f"Attribution splits {T}'s average yearly return into three parts: what a safe bond paid, what came from moving with the market, and what's left over. The leftover is alpha.")
    equation(("Safe bond", pct(at["from_cash"], sign=True), "no risk needed"), "+", ("Moving with the market", pct(at["from_market"], sign=True), f"{yrs:.0f}-year beta of {at['beta']:.2f} × the index's extra return"),
             "+", ("Alpha", pct(at["alpha"], sign=True), "the stock itself"), "=", ("Average return", pct(at["total"], sign=True), "a year"))
    st.markdown("**This alpha is bigger than luck usually explains.** That still doesn't mean it will continue." if abs(at["alpha_t"]) >= 2 else
                "**This alpha could easily be luck.** The price jumps around too much to tell it apart from zero.")
    st.caption(f"The check is called a t-stat, and it needs to be above 2 or below -2. Here it's {at['alpha_t']:.1f}. "
               "These are simple yearly averages, so they come out a bit higher than compounded growth.")

# ================================================================== can it pick winners?
with t_pick:
    label("Could a rule have beaten the S&P 500?", "oos", heading=True)
    R, I, A = (new[k]["a_year"] for k in ("rule", "index", "all"))
    g = pick["growth"]
    first, last = pd.Timestamp(g["dates"][0]) + pd.Timedelta(days=1), pd.Timestamp(g["dates"][-1])
    st.markdown(esc(f"**{'Yes, so far.' if beat else 'Not quite.'}** From {first:%b %Y} to {last:%b %Y}, our best rule made {R:.1%} a year and the S&P 500 made {I:.1%}. "
                    f"That turned $10,000 into **${g['rule'][-1]:,.0f}** with the rule and **${g['index'][-1]:,.0f}** in the index."))
    fig = go.Figure()
    for k, n, c in (("index", "S&P 500", ORANGE), ("rule", "Our rule", BLUE), ("all", "Every company equally", AQUA)):
        fig.add_trace(go.Scatter(x=g["dates"], y=g[k], name=n, line=dict(color=c, width=2), hovertemplate="$%{y:,.0f}"))
    show(style(fig, "", 340, "$,.0f"), f"$10,000 became ${g['rule'][-1]:,.0f} with the rule and ${g['index'][-1]:,.0f} in the S&P 500.")
    read_this(f"$10,000 invested in {first:%B %Y}, dividends included. The rule also pays {rule['cost']:.1%} in trading costs on everything it buys and sells.")

    label("The rule: buy the strongest momentum", "momentum", heading=True)
    st.markdown(f"At the end of each month, score every company in the S&P 500, then hold the top {rule['share']:.0%} in equal amounts for {rule['hold_months']} month"
                f"{'s' if rule['hold_months'] > 1 else ''}. That was about {new['bought']} companies at a time. Here's {T}'s score today:")
    if len(s.prices) > 253:
        a_, b_ = float(s.prices.iloc[-22]), float(s.prices.iloc[-253])
        equation(("Price 1 month ago", money(a_, s.cur)), "÷", ("Price 12 months ago", money(b_, s.cur), "adjusted for dividends"), "− 1 =", ("Momentum", pct(a_ / b_ - 1, 0, True), "leaves out the latest month"))
    st.markdown(f"**Why this rule?** We tried {rule['versions_tried']} versions of seven well-known ideas, such as momentum, low volatility and buying dips, using only 1996 to 2011. "
                f"This one earned the most after costs. Then we tested it on the years since.")
    st.table(pd.DataFrame({"1996 to 2011 (choosing)": [f"{old[k]['a_year']:.1%} a year" for k in ("rule", "index", "all")],
                           f"2013 to {last:%Y} (testing)": [f"{new[k]['a_year']:.1%} a year" for k in ("rule", "index", "all")],
                           "Biggest fall, testing": [pct(new[k]["worst_drop"], 0) for k in ("rule", "index", "all")]},
                          index=["Our rule", "S&P 500", "Every company equally"]))
    lo, hi = new["gap_ci"]
    st.markdown(f"**What this means:** the rule looked great on the years we chose it from, then {'kept its lead' if beat else 'lost its lead'} on new ones. "
                f"It beat the index in {new['years_won']} of {new['years']} years, and "
                + ("none" if not new["versions_ahead"] else f"{new['versions_ahead']}") + f" of the {rule['versions_tried']} versions finished ahead of the S&P 500. "
                + ("The gap is small enough to be luck, so think of the rule as **about the same as the market, not better**." if lo < 0 < hi else ""))

    label("Do professional fund managers beat it?", "benchmark", heading=True)
    a_, b_ = st.columns(2, gap="large", vertical_alignment="center")
    with a_:
        hundred(1 - FUNDS["behind"], f"{(1 - FUNDS['behind']) * 100:.0f} of 100 large US stock funds beat the S&P 500")
    with b_:
        st.markdown(f"**Most don't.** Over the {FUNDS['years']} years to {FUNDS['to']}, only about {(1 - FUNDS['behind']) * 100:.0f} in 100 large US stock funds beat the S&P 500, after their fees.")
        st.caption(f"Blue squares beat it and orange ones didn't. Over 1 year, {FUNDS['behind_1y']:.0%} fell behind. Source: [S&P Dow Jones Indices, SPIVA scorecard]({FUNDS['url']}).")
    st.markdown("**Why is it so hard?** Prices already include what everyone knows, and every trade and fee takes a little away. "
                "How much a stock usually swings is easier to estimate than which way it will go. That's why this app gives you a range and doesn't tell you what to buy.")
    label("How sure can we be?", "ci", heading=True)
    st.caption(f"Allowing for luck, the rule's true gap to the index could be anywhere from {lo * 100:+.1f} to {hi * 100:+.1f} points a year. Free price data is also missing many companies that failed or were bought, "
               "mostly before 2012. That flatters the rule, and it's a big part of why it looked so good in the early years. Taxes aren't included.")
