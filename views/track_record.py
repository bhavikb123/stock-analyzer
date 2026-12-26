"""Track record: were the forecasts right, did the stock beat the index, and can a formula pick stocks?"""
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
from ui import AQUA, BLUE, INK, ORANGE, answer, equation, esc, keep, label, money, pct, read_this, show, style

s = loaders.current()
T, index = s.ticker, s.bench if s.sample else f"the {s.bench}"
ev, pick = loaders.evidence(), loaders.index_study()
old, new, rule = pick["old"], pick["new"], pick["rule"]
beat = new["rule"]["a_year"] > new["index"]["a_year"]

label("Can you trust the forecasts?", "backtest", heading=True)
answer(f"The one-year forecast range was right <b>{ev['252']['caught'] * 100:.0f} times out of 100</b>, and the goal is 80, because it's an 80% range. "
       + ("Our stock-picking rule has beaten the S&P 500 so far." if beat else "Our stock-picking rule came close to the S&P 500, but didn't beat it."))
st.caption("So the range is a fair guide in most years, but it was relatively inaccurate in a crash like 2008. The range and the stock-picking rule are two different things: the first says how far a price could move, and the second says which stocks to buy.")
t_acc, t_why, t_idx, t_pick = st.tabs(["Forecast accuracy", "What drives the range", "Against the index", "Picking stocks"])

# ================================================================== forecast accuracy
with t_acc:
    label("How often was the 80% range right?", "accuracy", heading=True)
    a, b = st.columns(2, gap="large")
    names = {"21": "1 month", "63": "3 months", "126": "6 months", "252": "1 year"}

    def goal(fig):
        fig.add_hline(y=.8, line=dict(color=INK, width=1.5, dash="dot"))
        fig.add_annotation(x=1, xref="paper", y=.8, text="Goal<br>80%", showarrow=False, xanchor="left", xshift=4, font=dict(color=INK, size=11))       # beside the bars, not on them
        fig.update_yaxes(visible=False, range=[0, 1.08])
        fig.update_layout(hovermode="closest", bargap=.3, bargroupgap=.08, margin=dict(t=64, r=38), uniformtext=dict(minsize=9, mode="show"))
        return fig
    with a:
        fig = go.Figure()
        for k, n, c in (("caught", "Default formula", BLUE), ("textbook_caught", "Textbook formula", "#b7c0ca")):
            v = [ev[h][k] for h in names]
            fig.add_trace(go.Bar(x=list(names.values()), y=v, name=n, marker_color=c, text=[f"{x * 100:.0f}" for x in v], textposition="inside", insidetextanchor="start", textangle=0,
                                 hovertemplate="%{y:.1%}<extra>" + n + "</extra>"))
        show(goal(style(fig, "By how far ahead it looks (%)", 320)),
             "Share of prices inside the range: " + ", ".join(f"{n} {ev[h]['caught']:.0%}" for h, n in names.items()) + ".")
    with b:
        e1 = ev["252"]
        o1 = e1["older"]
        bad = sorted(sorted(o1["by_year"], key=o1["by_year"].get)[:2])
        fig = go.Figure()
        for y, n, c in ((o1["by_year"], "Older years", "#b7c0ca"), (e1["by_year"], "New years", BLUE)):
            fig.add_trace(go.Bar(x=[int(k) for k in y], y=list(y.values()), name=n, marker_color=[ORANGE if k in bad else c for k in y],
                                 hovertemplate="made in %{x}: %{y:.0%} right<extra></extra>"))
        fig.update_layout(barmode="overlay")
        show(goal(style(fig, "1-year range, by the year it was made (%)", 320)), f"The weakest years were {bad[0]} and {bad[1]}, at {o1['by_year'][bad[0]]:.0%} and {o1['by_year'][bad[1]]:.0%}.")
    st.markdown(f"**It was relatively inaccurate in a crash.** One-year forecasts made in {bad[0]} and {bad[1]}, around the 2008 financial crisis, were right only **{o1['by_year'][bad[0]] * 100:.0f} and "
                f"{o1['by_year'][bad[1]] * 100:.0f} times in 100**. Nearly every miss was a price that fell below the range.")
    st.caption(f"This is {e1['tests']:,} one-year forecasts made from {e1['from']} to {e1['to']}, for companies in the S&P 500 at the time. On the older years we chose the formula from, {o1['from']} to {o1['to']}, it was right "
               f"{o1['caught']:.0%} of the time, bad years included. The textbook formula assumes the average and volatility of the last 3 years continue. At one year it was right closer to 80% of the time, but its range was {e1['textbook_width'] / e1['width'] - 1:.0%} wider, so it told you less. "
               f"Yahoo's analyst targets start in 2012, so they count in {e1['with_analysts']:.0%} of the new forecasts and none of the older ones. Their weight was set with these years in view, but it hardly matters here: with CAPM alone the range was right {e1['capm_alone']['caught']:.0%} of the time. Some companies that later disappeared are missing from free price data, "
               f"so the real figures could be a little lower. Dividends are counted in both the ranges and the results.{' We only tested US companies, so for Canadian ones it is less certain.' if is_canadian(T) else ''} [See the full study]({loaders.STUDY}).")

    label(f"Every forecast for {T}, last 5 years", "lookahead", heading=True)
    hh_name = st.segmented_control("Looking ahead", ["1 month", "3 months"], key=keep("test_h", "1 month"), required=True)
    hh, each = {"1 month": (21, "1-month"), "3 months": (63, "3-month")}[hh_name]
    with st.spinner("Testing"):
        df = loaders.one_stock_test(s, hh)
    if df.empty or df["asof"].nunique() < 8:
        st.info("There isn't enough price history to test this stock.")
    else:
        r = bt.score_range(df)
        luck = bt.true_rate(int(df["inside"].sum()), r["n"])
        st.markdown(f"**{int(df['inside'].sum())} of {r['n']}** {each} forecasts for {T} were right, or {r['coverage']:.0%}. For all companies together it was {ev[str(hh)]['caught']:.0%}. "
                    f"With so few tests, its true rate could be anywhere from {luck[0]:.0%} to {luck[1]:.0%}.")
        d = df.sort_values("end")
        fig = go.Figure(go.Bar(x=d["end"], y=np.expm1(d["q90"]) - np.expm1(d["q10"]), base=np.expm1(d["q10"]), marker_color="#cce3fd", name="80% range",
                               hovertemplate="%{base:.1%} to %{customdata:.1%}", customdata=np.expm1(d["q90"])))
        for flag, n, c, sy in ((1, "Right", BLUE, "circle"), (0, "Missed", ORANGE, "x")):
            q = d[d["inside"] == flag]
            fig.add_trace(go.Scatter(x=q["end"], y=np.expm1(q["actual"]), mode="markers", name=n, marker=dict(size=8, color=c, symbol=sy), hovertemplate="%{y:+.1%}"))
        show(style(fig, "", 340, "+.0%"), f"{r['n']} past forecasts for {T}, {r['coverage']:.0%} right.")
        read_this("each bar is the range we would have given, and the mark is what the stock really did, dividends included."
                  + (" This uses your own formula from the Forecast page, not the default one." if loaders.is_custom() else ""))

        fund = loaders.sector_prices(s)
        why = risk.explain_misses(df, s.prices, s.market, s.earnings, fund[1] if fund else None, risk.weight_in(T, fund[0]) if fund else 0.0)
        if len(why):
            label(f"Why did the {each} forecasts miss?", "market_risk", heading=True)
            words = {"own": f"{T} itself" if fund else f"{T} itself or its industry", "sector": f"its industry ({fund[2]})" if fund else "", "market": "the whole market"}
            n = {k: int((why["reason"] == k).sum()) for k in words if k in why}
            misses = f"There {'was 1 miss' if len(why) == 1 else f'were {len(why)} misses'}"
            said = [f"{words[k]} **{v} time{'s' * (v != 1)}**" for k, v in sorted(n.items(), key=lambda x: -x[1])]
            rep = int((why["report"] & (why["reason"] == "own")).sum())
            st.markdown(f"{misses}. The main cause was " + ", ".join(said[:-1]) + " and " + said[-1] + "."
                        + (f" In {rep} of the {n['own']} it was mostly {T}'s earnings report." if rep else ""))
            last = why.sort_values("end", ascending=False).head(6)
            rows = []
            for x in last.itertuples():
                move = round(np.expm1(x.actual) * 100, 1)
                share = {k: round(getattr(x, k) / x.actual * np.expm1(x.actual) * 100, 1) for k in ("market", "sector") if k in n}
                share["own"] = round(move - sum(share.values()), 1)             # so the row adds up
                near = min(abs(np.expm1(x.actual) - np.expm1(e)) for e in (x.low, x.high)) < .0015         # so a narrow miss doesn't look like a hit
                dp = 2 if near else 1
                rows.append([f"{x.end:%b %Y}", f"{np.expm1(x.low) * 100:+.{dp}f} to {np.expm1(x.high) * 100:+.{dp}f}%", f"{np.expm1(x.actual) * 100:+.{dp}f}%",
                             *(f"**{v:+.1f}%**" if k == x.reason else f"{v:+.1f}%" if v else "0%" for k, v in share.items())])
            st.table(pd.DataFrame(rows, columns=["Ended", "The range", "Real move", "Whole market", *(["Its industry"] if fund else []), f"{T} itself" if fund else f"{T} or its industry"]).set_index("Ended"))
            st.caption(f"The last {len(last)} misses, with the main cause in bold. The market's part is the index's move × {T}'s measured beta at the time. "
                       + (f"The industry's part comes from what {fund[0]}, a fund that covers {fund[2]}, did beyond the market. {T} itself is everything left, such as its own news." if fund else
                          "Everything left is the company or its industry. We can't split those two, because there's no fund for its industry to compare with.")
                       + " The parts add up to the real move.")

# ================================================================== what makes the range wide
with t_why:
    f1 = loaders.get_forecast(s, 252)
    lo, mid, hi = (s.price * np.exp(f1[k]) for k in ("q10", "q50", "q90"))
    label(f"Where do {T}'s swings come from?", "market_risk", heading=True)
    fund = loaders.sector_prices(s)
    mine_in = risk.weight_in(T, s.bench_tk), risk.weight_in(T, fund[0]) if fund else 0.0
    part = risk.swing_sources(s.prices, s.market, fund[1] if fund else None, weights=mine_in)
    if not part:
        st.info("There isn't enough price history for this.")
    else:
        pc = round_100(part)
        st.markdown(esc(f"The one-year range is **{money(lo, s.cur)} to {money(hi, s.cur)}**. It's this wide because {'your formula' if loaders.is_custom() else 'the default formula'} expects {T}'s price to swing about **{f1['vol']:.0%}** in the year ahead, and those swings have different causes:"))
        rows = [("The whole market", pc["market"], BLUE)] + ([(f"Its industry, {fund[2]}" + ("<br>(nothing beyond the market)" if pc["sector"] == 0 else ""), pc["sector"], AQUA)] if fund else []) + [(f"{T} itself", pc["own"], ORANGE)]
        fig = go.Figure(go.Bar(y=[r[0] for r in rows], x=[r[1] for r in rows], orientation="h", marker_color=[r[2] for r in rows], width=.55, text=[f"{r[1]}%" for r in rows],
                               textposition="outside", cliponaxis=False, hoverinfo="skip"))
        fig.update_xaxes(visible=False, range=[0, max(r[1] for r in rows) * 1.18])
        fig.update_yaxes(autorange="reversed")
        show(style(fig, "Share of its swings", 90 + 46 * len(rows), legend=False, ygrid=False), ", ".join(f"{r[0]} {r[1]}%" for r in rows) + ".")
        k = np.sqrt(part["market"])
        rest = "the company itself" if fund and pc["sector"] == 0 else "its industry and the company"
        st.markdown(f"**{T} has hardly moved with the market lately.** Its swings come from {rest}, and owning many different companies cancels most of that out." if pc["market"] < 5 else
                    esc(f"**If only the market moved {T},** the range would be about {money(mid * (lo / mid) ** k, s.cur)} to {money(mid * (hi / mid) ** k, s.cur)}. "
                        f"The rest comes from {rest}, and owning many different companies cancels most of that out."))
        if pc["market"] >= 5:
            st.caption(f"Beta says how far {T} moves when the market moves. This chart says how much of its movement the market explains."
                       + (f" {T} is part of the index, so we take it out before comparing. That makes the market's share lower than the correlation on Financials suggests." if mine_in[0] > .02 else ""))
        with st.expander("How this is measured"):
            st.markdown(f"We compare {T}'s weekly moves over 2 years with the {s.bench}'s" + (f", and then with {fund[0]}, a fund that covers {fund[2]}. The industry only gets what the market doesn't already explain." if fund else "."))
            if max(mine_in) > 0:
                held = [f"{w:.0%} of {n}" for w, n in ((mine_in[0], f"the {s.bench}"), (mine_in[1], fund[0] if fund else "")) if w]
                st.markdown(f"{T} is itself {' and '.join(held)}, so we take it out of {'both' if len(held) > 1 else 'that'} first. Otherwise we'd be comparing it with itself. Beta on the other pages uses the whole index.")
            st.markdown("The percentages split up the **variance**, which is volatility × volatility. Volatilities themselves don't add up to 100%.")
        days, big = len(f1["earnings_steps"]), f1["earnings_mult"]
        if days and big > 1.05:
            label("Earnings days", None, heading=True)
            st.markdown(f"{T} has moved about **{big:.1f} times as much** on earnings days as on a normal day. So {days} of the 252 trading days ahead carry about "
                        f"**{risk.report_day_share(days, big, 252):.0%}** of the swings in our forecast.")
            st.caption(f"The big accuracy test leaves earnings days out, because old dates aren't free. In a separate test on 50 companies since 2019 they hardly changed the result. [See the study]({loaders.STUDY}).")

    label("Does it work for risky stocks too?", "volatility", heading=True)
    R = ev["252"]["by_risk"]
    c1, c2 = R["cuts"]
    mine = "calm" if f1["vol"] <= c1 else "normal" if f1["vol"] <= c2 else "wild"
    names = {k: f"<b>{k.title()}</b><br>{v}<br>right {R[k]['80'] * 100:.0f} in 100" for k, v in (("calm", f"under {c1:.0%}"), ("normal", f"{c1:.0%} to {c2:.0%}"), ("wild", f"over {c2:.0%}"))}
    st.markdown(f"**Yes, but the range says less.** We split the {ev['252']['tests']:,} one-year forecasts into three groups by expected volatility, and the range was right about as often in each. "
                f"That's because wilder stocks get wider ranges, typically {R['wild']['width'] / R['calm']['width']:.1f} times as wide as for calm ones. "
                f"At {f1['vol']:.0%}, {T} is in the **{mine}** group.")
    fig = go.Figure(go.Bar(x=list(names.values()), y=[R[k]["80"] for k in names], marker_color=[BLUE if k == mine else "#b7c0ca" for k in names], width=.5, hoverinfo="skip"))
    show(goal(style(fig, "One-year ranges, by volatility", 270, legend=False)), "Right " + ", ".join(f"{R[k]['80']:.0%} for {k} stocks" for k in names) + ".")

    X = R["very_wild"]
    if f1["vol"] > X["from"]:
        st.markdown(f"**{T} is one of the wildest, so be careful.** Only {X['tests']} of those forecasts were for stocks above {X['from']:.0%}. The range was right {X['80'] * 100:.0f} times in 100, "
                    f"but it was typically {X['width'] / R['calm']['width']:.1f} times as wide as for a calm stock. When it missed, the price nearly always rose above it: {X['above'] * 100:.0f} times in 100, against {X['below'] * 100:.0f} below.")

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
                           "Gap": [f"{round(a * 100) - round(b * 100):+d} pts" for a, b in zip(d["Stock"], d["Index"])],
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
    luck = abs(at["alpha_t"]) < 2
    st.markdown(f"**{T} returned {abs(at['alpha']):.1%} a year {'more' if at['alpha'] > 0 else 'less'} than its beta explains, " + ("but that could easily be luck.** The price jumps around too much to tell it apart from zero." if luck else
                "which is more than luck usually explains.** That still doesn't mean it will continue."))
    with st.expander("How this is calculated"):
        st.markdown(f"Attribution splits {T}'s average yearly return into three parts: what a safe bond paid, what came from moving with the market, and what's left over. The leftover is alpha.")
        equation(("Safe bond", pct(at["from_cash"], sign=True), "no risk needed"), "+", ("Moving with the market", pct(at["from_market"], sign=True), f"{yrs:.0f}-year beta of {at['beta']:.2f} × the index's extra return"),
                 "+", ("Alpha", pct(at["alpha"], sign=True), "the stock itself"), "=", ("Average return", pct(at["total"], sign=True), "a year"))
        st.markdown(f"To check for luck, we divide alpha by its usual error. The answer is called a **t-stat**. Beyond 2 either way, luck is unlikely. Here it's {at['alpha_t']:.1f}.")
        st.caption("These are simple yearly averages, the same ones the Sharpe ratio uses, so they come out a bit higher than compounded growth.")

# ================================================================== can it pick winners?
with t_pick:
    label("Can a formula pick which stocks to buy?", "oos", heading=True)
    st.markdown("**This is a different question from the range.** The range says how far one stock's price could move. It doesn't say which stocks will do better than the rest. "
                "So here we don't use the range at all. We test a rule that picks stocks: every month it buys some S&P 500 companies, and we check if you'd have ended up with more money than by just buying the whole index.")
    R, I, A = (new[k]["a_year"] for k in ("rule", "index", "all"))
    g = pick["growth"]
    first, last = pd.Timestamp(g["dates"][0]) + pd.Timedelta(days=1), pd.Timestamp(g["dates"][-1])
    st.markdown(esc(f"**{'Yes, so far.' if beat else 'Not really.'}** From {first:%b %Y} to {last:%b %Y}, our best rule made {R:.1%} a year and the S&P 500 made {I:.1%}. "
                    f"That turned $10,000 into **${g['rule'][-1]:,.0f}** with the rule and **${g['index'][-1]:,.0f}** in the index."))
    fig = go.Figure()
    for k, n, c in (("index", "S&P 500", ORANGE), ("rule", "Our rule", BLUE), ("all", "Every company equally", AQUA)):
        fig.add_trace(go.Scatter(x=g["dates"], y=g[k], name=n, line=dict(color=c, width=2), hovertemplate="$%{y:,.0f}"))
    show(style(fig, "", 340, "$,.0f"), f"$10,000 became ${g['rule'][-1]:,.0f} with the rule and ${g['index'][-1]:,.0f} in the S&P 500.")
    read_this(f"$10,000 invested in {first:%B %Y}, dividends included. The rule also pays {rule['cost']:.1%} in trading costs on everything it buys and sells.")

    label("How the rule picks: buy recent winners", "momentum", heading=True)
    st.markdown(f"**Momentum** is how much a stock went up over the past year, leaving out the latest month. The rule says stocks that went up a lot tend to keep going for a while. "
                f"So at the end of each month it ranks every company in the S&P 500 by momentum and buys the top {rule['share']:.0%}, about {new['bought']} companies, with the same amount in each. "
                f"A month later it does it again. Here's {T}'s momentum today:")
    if len(s.prices) > 253:
        a_, b_ = float(s.prices.iloc[-22]), float(s.prices.iloc[-253])
        equation(("Price 1 month ago", money(a_, s.cur)), "÷", ("Price 12 months ago", money(b_, s.cur), "adjusted for dividends"), "− 1 =", ("Momentum", pct(a_ / b_ - 1, 0, True), "leaves out the latest month"))
    lo, hi = new["gap_ci"]
    st.markdown(f"**What this means:** the rule made {old['rule']['a_year']:.1%} a year in 1996 to 2011, against {old['index']['a_year']:.1%} for the S&P 500. But we picked it because it did well then. On the years after, it {'kept its lead' if beat else 'lost its lead'}. "
                + ("The gap is small enough to be luck, so it did **about the same as the market, not better**." if lo < 0 < hi else ""))
    with st.expander("How we chose this rule, and tested it"):
        st.markdown(f"**Step 1, choosing.** We tried {rule['versions_tried']} rules, using only 1996 to 2011. They came from seven well-known ideas, such as buying recent winners, calm stocks or stocks that just dipped. Buying recent winners earned the most after costs.")
        st.markdown("**Step 2, testing.** Any rule can look good on the years it was picked from. So we checked it on later years that played no part in the choice. That's called an out-of-sample test, and it's the only result that counts.")
        st.table(pd.DataFrame({"1996 to 2011 (choosing)": [f"{old[k]['a_year']:.1%} a year" for k in ("rule", "index", "all")],
                               f"2013 to {last:%Y} (testing)": [f"{new[k]['a_year']:.1%} a year" for k in ("rule", "index", "all")],
                               "Biggest fall, testing": [pct(new[k]["worst_drop"], 0) for k in ("rule", "index", "all")]},
                              index=["Our rule", "S&P 500", "Every company equally"]))
        st.markdown(f"In the testing years it beat the index in {new['years_won']} of {new['years']} years, and "
                    + ("none" if not new["versions_ahead"] else f"{new['versions_ahead']}") + f" of the {rule['versions_tried']} versions finished ahead of the S&P 500. "
                    f"Allowing for luck, the rule's true gap to the index could be anywhere from {lo * 100:+.1f} to {hi * 100:+.1f} points a year.")
        st.markdown("Free price data is missing many companies that failed or were bought, mostly before 2012. That flatters the rule, and it's a big part of why it looked so good in the early years. Taxes aren't included.")

    label("Can professional fund managers beat the S&P 500?", "benchmark", heading=True)
    st.markdown(f"**Most don't.** Over the {FUNDS['years']} years to {FUNDS['to']}, only about {(1 - FUNDS['behind']) * 100:.0f} in 100 large US stock funds beat the S&P 500, after their fees. "
                f"Over 1 year, {FUNDS['behind_1y']:.0%} fell behind. Source: [S&P Dow Jones Indices, SPIVA scorecard]({FUNDS['url']}).")
    st.markdown("**Why is it so hard?** Prices already include what everyone knows, and every trade and fee takes a little away. "
                "How much a stock usually swings is easier to estimate than which way it will go. That's why this app gives you a range and doesn't tell you what to buy.")
