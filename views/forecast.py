"""Forecast: where the price could be, why, how much to trust it, and what analysts expect."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import backtest as bt
from stockapp import analysts, risk
from stockapp.data import RATINGS, consensus
from stockapp.market import IMPLIED_ERP
from stockapp.model import RANGES
from stockapp.tickers import CROSS_LISTED, is_canadian
from ui import (BLUE, INK, MUTED, ORANGE, answer, equation, esc, exact, hundred, keep, label, money, ok, pct, read_this, show, split_100,
                stat, style)

s = loaders.current()
price, cur, T = s.price, s.cur, s.ticker
HORIZONS = {"1 month": 21, "3 months": 63, "6 months": 126, "1 year": 252}

with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    with st.container(width="content"):
        label("Where could the price go?", "monte_carlo", heading=True)
    h_name = st.segmented_control("Look ahead", list(HORIZONS), key=keep("horizon", "1 year"), required=True, label_visibility="collapsed")
horizon = HORIZONS[h_name]
f = loaders.get_forecast(s, horizon)
custom, W = loaders.is_custom(), loaders.formula_weights()
lo, mid, hi = (price * np.exp(f[q]) for q in ("q10", "q50", "q90"))
in_h = "a year" if horizon == 252 else h_name
NAME = "your formula" if custom else "the default formula"
view = loaders.analyst_view(s)
answer(f"In {in_h}, one share of {s.name} will most likely be worth <b>{money(lo, cur)} to {money(hi, cur)}</b>. It's {money(price, cur)} today."
       + (f" You'd also get about {money(f['dividends'], cur)} in dividends." if horizon == 252 and f["dividends"] else ""))
st.caption(f"This comes from a Monte Carlo simulation: we play out {len(f['endings']):,} possible futures, and 8 in 10 ended in this range.{' This uses your own formula, not the default one.' if custom else ''}")

with st.container():            # always here, so the tabs below don't jump back to the first one when the warning comes or goes
    if loaders.rosy(s, horizon):
        st.warning(loaders.rosy(s, horizon) + (" In our tests, betting that the past return repeats did worst of all." if W["past"] else ""))

TABS = ["Forecast", "Analyst expectations", "Change the formula", "Risk"]

def same(shown: float, real: float) -> str:
    """"=" if the rounded numbers on screen give the result shown, or "≈" if only the exact ones do."""
    return "=" if round(shown, 3) == round(real, 3) else "≈"


t_main, t_analysts, t_yours, t_risk = st.tabs(TABS, default=TABS[1] if st.query_params.get("show") == "analysts" else None)     # other pages link here with ?show=analysts


def past_line(fig, days):
    hist = loaders.real_prices(s).iloc[-days:]
    fig.add_trace(go.Scatter(x=hist.index, y=hist, name="Past price", line=dict(color=INK, width=2), hovertemplate="%{y:,.2f}"))


# ================================================================== the forecast
with t_main:
    r = st.columns(3)
    stat(r[0], "Bad case (10th percentile)", "pct_range", money(lo, cur), f"{pct(lo / price - 1, 0, True)}. 1 in 10 futures end lower", big=True)
    stat(r[1], "Median outcome", "median", money(mid, cur), f"{pct(mid / price - 1, 0, True)}. Half end higher, half lower", big=True)
    stat(r[2], "Good case (90th percentile)", "pct_range", money(hi, cur), f"{pct(hi / price - 1, 0, True)}. 1 in 10 futures end higher", big=True)
    P, future = f["paths"], pd.bdate_range(s.asof, periods=horizon + 1)
    q = {k: np.percentile(P, k, axis=0) for k in (10, 50, 90)}
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=future, y=q[90], line_width=0, showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=future, y=q[10], fill="tonexty", line_width=0, fillcolor="rgba(37,125,224,.18)", name="80% range", hoverinfo="skip"))
    past_line(fig, max(126, horizon))
    fig.add_trace(go.Scatter(x=future, y=q[50], name="Median", line=dict(color=BLUE, width=2, dash="dash"), hovertemplate="%{y:,.2f}"))
    if custom:
        std = loaders.get_forecast(s, horizon, standard=True)["paths"]
        for k, k2 in ((10, "Default formula"), (90, None)):
            fig.add_trace(go.Scatter(x=future, y=np.percentile(std, k, axis=0), name=k2, showlegend=bool(k2), hoverinfo="skip",
                                     line=dict(color=MUTED, width=1.5, dash="dot")))
    show(style(fig, "", 360, ",.0f"), f"{T} could be worth {money(lo, cur)} to {money(hi, cur)} in {in_h}.")
    read_this("the blue area holds 8 in 10 simulated futures. It gets wider because the further ahead you look, the less anyone knows.")

    # ---- can it be trusted?
    ev = loaders.evidence()[str(horizon)]
    new, old = ev["by_year"], ev["older"]["by_year"]
    worst, worst_old = min(new, key=new.get), min(old, key=old.get)
    label("How accurate has the default formula been?" if custom else "How accurate has this been?", "accuracy", heading=True)
    a, b = st.columns([1, 1], gap="large", vertical_alignment="center")
    with a:
        hundred(ev["caught"], f"{ev['caught']:.0%} of past forecasts were right")
    with b:
        st.markdown(f"**The range was right {ev['caught'] * 100:.0f} times out of 100.** The goal is 80, because this is an 80% range."
                    + (" So it has been a little wider than it needed to be." if ev["caught"] > .82 else ""))
        st.caption(f"We made {ev['tests']:,} forecasts on past dates from {ev['from']} to {ev['to']}, for companies in the S&P 500 at the time, "
                   "and hid what happened next. This is called a backtest. The numbers that set the width come from older years only."
                   + f" The worst year tested since {ev['from']} was {worst}, at {new[worst] * 100:.0f} in 100. Ranges made in {worst_old}, just before the 2008 crash, were right only {old[worst_old] * 100:.0f} times."
                   + (" We only tested US companies, so for Canadian ones like this it's less certain." if is_canadian(T) else ""))
        st.page_link("views/track_record.py", label="See every test", icon=":material/arrow_forward:", icon_position="right")
    st.markdown(f"**Trust the range more than the median.** The median was typically {ev['middle_miss']:.0%} away from the real price, "
                "because nobody can predict exact prices." + (" These results are for the default formula, not yours." if custom else ""))

    # ---- why 80%
    label("Why 80%, and not 100%?", "conf_level", heading=True)
    st.markdown("**80% is the middle ground between a range that's often wrong and one that says too little.** A 50% range is a coin flip. A 95% range is rarely wrong, but it's very wide. "
                "And to be right 100% of the time, it would have to run from $0 to almost any price.")
    ends = {n: tuple(price * np.exp(f[k]) for k in RANGES[n]) for n in RANGES}
    fig = go.Figure()
    for (n, (a_, b_)), c in zip(ends.items(), ("#9dc8f7", BLUE, "#9dc8f7")):
        nm = f"<b>{money(a_, cur)} to {money(b_, cur)}</b>" + ("" if custom else f"<br>right {ev['levels'][str(n)] * 100:.0f} times in 100, all companies")
        fig.add_trace(go.Bar(y=[nm], x=[b_ - a_], base=[a_], orientation="h", marker_color=c, width=.5, text=[f"{n}%"], textposition="inside", insidetextanchor="middle", textangle=0,
                             textfont=dict(color="white" if n == 80 else INK, size=13), showlegend=False, hoverinfo="skip"))
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top", layer="below")
    fig = style(fig, "", 230, legend=False, ygrid=False)
    fig.update_layout(margin=dict(t=30))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(showticklabels=False, range=[ends[95][0] - .05 * (ends[95][1] - ends[95][0]), ends[95][1] + .05 * (ends[95][1] - ends[95][0])])
    show(fig, "The 50% range is narrow and often wrong. The 95% range is rarely wrong, and too wide to say much.")
    short = [n for n in RANGES if ev["levels"][str(n)] < n / 100 - .005]
    older = ev["older"]
    st.markdown("So 80% leaves out the most extreme 1 in 10 futures at each end, and about 20 misses in 100 are expected. "
                + (f"The {short[0]}% range was right a bit less often than it promised, so it was slightly overconfident." if short else
                   f"In our tests from {ev['from']} on, all three were right at least as often as they promised."
                   + (" The 80% range was a bit wider than it had to be." if ev["levels"]["80"] > .82 else "")))
    st.caption("80% is a common choice: a [standard forecasting textbook](https://f0nzie.github.io/hyndman-bookdown-rsuite/sec-PI.html) usually shows 80% and 95%."
               + (" The success rates in this section are for the default formula, not yours." if custom else ""))

    # ---- how it works, with this stock's numbers
    add, fac = f["factors"], f["factor_return"]
    with_f = " with size, value and momentum added" if add else ""
    st.markdown("**In short:** " + ("your own weights set the direction" if custom else f"CAPM{with_f} sets most of the direction" + (f", and analysts' price targets count for {W['target']}%" if view else ""))
                + ". Recent volatility sets the width. A Monte Carlo simulation turns them into thousands of possible prices.")
    with st.expander("How this is calculated"):
        label("**1. Expected return:** which way will it go?", "exp_return")
        label("CAPM: what riskier stocks should pay", "capm")
        equation(("Risk-free rate", pct(f["rate"]), "from a government bond"), "+", ("Beta", f"{f['beta']:.2f}", "moves with the market"), "×",
                 ("Equity risk premium", pct(f["erp"]), "extra return for owning stocks"), same(round(f["rate"], 3) + round(f["beta"], 2) * round(f["erp"], 3), f["capm_return"]), ("CAPM", pct(f["capm_return"]), "a year"))
        with st.expander("Where beta comes from"):
            a, b = st.columns([3, 2], gap="large", vertical_alignment="center")
            w = np.log(pd.concat([s.prices, s.market], axis=1, join="inner").dropna()).iloc[-521:]
            w = (w - w.shift(5)).dropna()               # the same weeks raw_beta uses, so the line is the best fit through these dots
            x, y = w.iloc[:, 1], w.iloc[:, 0]
            with a:
                ax = np.array([x.min(), x.max()])
                fig = go.Figure(go.Scatter(x=x, y=y, mode="markers", name="One week", marker=dict(size=5, color=BLUE, opacity=.4), hovertemplate="market %{x:+.1%}, stock %{y:+.1%}<extra></extra>"))
                fig.add_trace(go.Scatter(x=ax, y=y.mean() + s.beta_raw * (ax - x.mean()), mode="lines", name=f"Slope: {s.beta_raw:.2f}", line=dict(color=ORANGE, width=3), hoverinfo="skip"))
                fig = style(fig, "", 300, "+.0%", "+.0%")
                fig.update_layout(hovermode="closest")
                fig.update_xaxes(title="Market's move over 5 days")
                fig.update_yaxes(title=f"{T}'s move")
                show(fig, f"{T}'s weekly moves against the market's over two years. The slope is {s.beta_raw:.2f}.")
            with b:
                b_lo, b_hi = risk.beta_range(s.prices, s.market)
                st.markdown(f"Each dot is one 5-day week from the last 2 years, with a week ending on every trading day. The best line through them has a slope of {s.beta_raw:.2f}, the **measured beta**. "
                            + (f"So when the market moves 1%, {T} moves about {s.beta_raw:.1f}% on average." if s.beta_raw > .15 else f"So {T} has hardly followed the market."))
                st.markdown(f"**It's an estimate.** The dots are spread out, so the true beta could be roughly {b_lo:.1f} to {b_hi:.1f}. Betas also drift toward 1 over time, so we pull it a third of the way there.")
            equation(("Measured beta", f"67% × {s.beta_raw:.2f}"), "+", ("The market's beta", "33% × 1.00"), "=", ("Beta used", f"{s.beta:.2f}"))
            exact(r"E(r)=r_f+\beta\,(E(r_m)-r_f)", r"\beta=0.67\,\frac{\mathrm{Cov}(r_{stock},\,r_{market})}{\mathrm{Var}(r_{market})}+0.33")
        if add and W["factor"]:
            label("Size, value and momentum: what CAPM leaves out", "factors")
            st.caption("CAPM only looks at how a stock moves with the whole market. But since 1963, small companies, cheap companies and recent winners have earned extra on top of that. "
                       f"So we check how much {T} moves with each group, and add or take away a little.")
            names = {"size": "Size", "value": "Value", "momentum": "Momentum"}
            words = {"size": ("moves with small companies", "moves with big companies"), "value": ("moves with cheap stocks", "moves with expensive stocks"), "momentum": ("has moved with recent winners", "has moved against recent winners")}
            say = lambda k: words[k][add["loadings"][k] < 0] if abs(add["loadings"][k]) >= .1 else "hardly any link"  # noqa: E731
            equation(("CAPM", pct(f["capm_return"])), *(x for k in names for x in ("+" if add["parts"][k] >= 0 else "−", (names[k], pct(abs(add["parts"][k])), say(k)))), same(round(f["capm_return"], 3) + sum(round(add["parts"][k], 3) for k in names), fac), ("CAPM + the three", pct(fac), "a year"))
            year = float(s.prices.iloc[-1] / s.prices.iloc[-253] - s.market.iloc[-1] / s.market.iloc[-253]) if len(s.prices) > 253 else 0.0
            if abs(add["loadings"]["momentum"]) >= .1 and add["loadings"]["momentum"] * year < 0 and abs(year) > .1:
                st.caption(f"{T} itself {'trailed' if year < 0 else 'beat'} the index over the last year. The momentum number looks back 2 years and stops two months ago, so it catches up slowly.")
            with st.expander("Where these numbers come from"):
                F = loaders.factor_study()
                st.table(pd.DataFrame({"Paid a year since 1963": [pct(add["premiums"][k] * 2) for k in names], "We count half": [pct(add["premiums"][k]) for k in names],
                                       f"× {T}'s loading": [f"{add['loadings'][k]:+.2f}" for k in names], "= Adds": [pct(add["parts"][k], sign=True) for k in names]}, index=list(names.values())))
                st.markdown(f"**A loading works like a beta.** +1 means the stock moves fully with that group, and below 0 means it moves the other way. We measure it on {T}'s weekly returns over 2 years, and pull it a third of the way to 0, because part of it is noise.")
                st.markdown("**Why only half?** These extra returns have shrunk since researchers published them. [One study of 97 such patterns](https://doi.org/10.1111/jofi.12365) found they paid 58% less afterwards.")
                a_, b_ = (F[k]["ways"] for k in ("1999-2011", "2013-2025"))
                k0, k1 = list(a_)[:2]
                st.markdown(f"**Does it help? Hardly.** On S&P 500 companies from 2013 to 2025, the average miss was {b_[k1]['miss'] * 100:.2f}% with the three and {b_[k0]['miss'] * 100:.2f}% with CAPM alone. "
                            f"From 1999 to 2011 it was {a_[k1]['miss'] * 100:.2f}% against {a_[k0]['miss'] * 100:.2f}%. And the 80% range came out about the same, or a touch worse in the older years. We include them because the reasons are well documented, not because they make forecasts sharper.")
                st.caption("Data: [Ken French's library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html). It comes out a month or two late, so we stop two months before today. This is a simpler version of the Carhart four-factor model."
                           + (" For Canadian stocks it's US data up to 1990, and the US and Canada together after that. We only tested it on US companies." if is_canadian(T) else ""))
                exact(r"E(r)=r_f+\beta\,(E(r_m)-r_f)+\tfrac12\,(s\cdot SMB+h\cdot HML+u\cdot UMD)")
        elif W["factor"]:
            st.caption("We usually also add a little for size, value and momentum, but that data didn't load just now. So this uses CAPM alone.")
        said = f["target_return"]
        parts = [(n, v, W[k]) for k, n, v in (("factor", "CAPM + the three" if add else "CAPM", fac if add else f["capm_return"]), ("capm", "CAPM alone", f["capm_return"]),
                                              ("past", "Past return", f["past_return"]), ("target", "Analysts' targets", said)) if W[k] and v is not None]
        if len(parts) > 1:
            label("Mixing them", "target")
            if view and W["target"]:
                st.caption(esc(f"Analysts' {'weighted ' if view['firms'] is not None else ''}average target is {money(view['target'], cur)}. That's {pct(view['target'] / price - 1, 0, True)}"
                               + (f", and dividends make it {pct(said, 0, True)}" if round(said, 2) != round(view["target"] / price - 1, 2) else "") + "." + (" The Analyst expectations tab shows how each firm is weighted." if view["firms"] is not None else "")))
            tot = sum(w for _, _, w in parts)
            equation(*(x for i, (n, v, w) in enumerate(parts) for x in ((["&"] if i else []) + [(n, pct(v), f"counts {w / tot:.0%}")])), "=", ("Expected return", pct(f["expected_return"]), "a year, on average"))
        st.caption("This is the average of all the futures. The median outcome is lower, because a few big winners pull an average up."
                   + (f" It also counts dividends. {T} pays about {pct(loaders.dividend_yield(s))} a year, and a share price falls by each payment, so we take that out to get a share price." if f["dividends"] else ""))
        label("**2. Expected volatility**", "vol_mix")
        st.caption("Volatility is how much a price usually swings in a year. More volatile stocks get a wider range.")
        w, v = [W[k] / 100 for k in ("recent", "year", "typical")], [f["vol_now"], f["vol_long"], f["vol_typical"]]
        equation(("Last 3 months", pct(v[0]), f"counts {w[0]:.0%}"), "&", ("Last year", pct(v[1]), f"counts {w[1]:.0%}"),
                 "&", ("Typical large stock", pct(v[2]), f"counts {w[2]:.0%}"), "=", ("Expected volatility", pct(f["vol"]), "for the year ahead"))
        plain = sum(a * b for a, b in zip(v, w))
        if round(plain, 3) != round(f["vol"], 3):
            st.caption("This is a weighted average of the three. It lets very high numbers count less, so it comes out below a plain average.")
        with st.expander("Why these three, and the exact sum"):
            st.markdown("Recent swings say the most about the near future, but unusually calm or wild times fade. So we mix in the last year and what's typical for a large stock.")
            st.markdown(f"We tested this on {older['tests']:,} forecasts from {older['from']} to {older['to']}. The mix did better than any one of the three alone. Counting all three equally did about as well, "
                        "so the exact weights matter less than using all of them.")
            st.markdown(f"It's a geometric average, which multiplies the numbers instead of adding them. A plain average would give {plain:.1%}. The small raised numbers are the weights:")
            st.markdown(" × ".join(f"{pct(a)}<sup>{b:.2g}</sup>" for a, b in zip(v, w)) + f" = **{pct(f['vol'])}**", unsafe_allow_html=True)
            exact(rf"\sigma=\sigma_{{3m}}^{{\,{w[0]:.2g}}}\times\sigma_{{1y}}^{{\,{w[1]:.2g}}}\times {f['vol_typical'] * 100:.0f}\%^{{\,{w[2]:.2g}}}")

        label("**3. Monte Carlo simulation**", "monte_carlo")
        st.caption(f"We play out {len(f['endings']):,} possible futures, day by day, using surprises {T} has really had before."
                   + (f" Earnings days get bigger moves, about {f['earnings_mult']:.1f} times a normal day. The accuracy test above leaves those out, and in a separate test they hardly changed the result." if f["earnings_mult"] > 1.05 else "")
                   + " Dropping the lowest 10% and the highest 10% of the endings leaves the 80% range.")
        with st.expander("See some of the simulated futures"):
            fig, step = go.Figure(), max(1, horizon // 84)
            for k in range(40):
                fig.add_trace(go.Scatter(x=future[::step], y=P[k, ::step], mode="lines", line=dict(color=BLUE, width=1), opacity=.3, name="One possible future", showlegend=k == 0, hoverinfo="skip"))
            for k, nm in ((10, "80% range"), (90, None)):
                fig.add_trace(go.Scatter(x=future, y=q[k], mode="lines", line=dict(color=ORANGE, width=2.5), name=nm, showlegend=bool(nm), hoverinfo="skip"))
            fig = style(fig, "", 320, ",.0f")
            fig.update_layout(hovermode=False)
            show(fig, "Forty of the simulated futures, with the 80% range.")
            read_this(f"each blue line is one possible future, and 40 of the {len(f['endings']):,} are drawn. 1 in 10 end above the top orange line and 1 in 10 end below the bottom one.")
            exact(r"P_t=P_{t-1}\,e^{\,\mu_d-\sigma_d^2/2+\sigma_d z_t}\qquad z_t\sim\text{this stock's own past surprises}")
        with st.expander("Where each number comes from"):
            bond = ("Sample value" if s.sample else "A standard value, because the live yield didn't load" if s.rates is None else
                    "Canada's government bond yield, from the Bank of Canada" if is_canadian(T) else "The 10-year US Treasury yield, from Yahoo Finance")
            st.table(pd.DataFrame([
                ("Risk-free rate", bond),
                ("Equity risk premium", f"Aswath Damodaran, NYU Stern, {IMPLIED_ERP.loc[:s.asof].index[-1]:%B %Y}" + (". It's for the US market, and we use it for Canada too" if is_canadian(T) else "")),
                ("Beta", f"Weekly returns against the {s.bench} over 2 years"),
                *([("Size, value and momentum", "Ken French's data library, Dartmouth")] if add else []),
                *([("Analysts' price targets", "Yahoo Finance")] if view else []),
                ("Volatility", f"{T}'s daily prices. The 32% for a typical stock is the middle S&P 500 stock from 1996 to 2011"),
                ("Past surprises", f"{T}'s daily prices from {f['window_start']:%b %Y} to {f['asof']:%b %Y}, adjusted for splits and dividends"),
                ("Earnings days", "How much it moved on past report days"),
            ], columns=["Number", "Source"]).set_index("Number"))
        st.caption(f"How the formula was chosen and tested: [the forecast study]({loaders.STUDY}).")

# ================================================================== analysts
with t_analysts:
    A = s.analyst
    tg, ratings, hist = A.get("targets") or {}, A.get("ratings"), A.get("ratings_history") or []
    if not tg and not ratings:
        st.info("Yahoo Finance didn't return analyst data just now. Try again in a few minutes.")
    if tg:
        label("Analyst price targets", "target", heading=True)
        m = tg["mean"]
        st.markdown(esc(f"On average, analysts think {T} will be worth **{money(m, cur)}** in a year, "
                        f"**{abs(m / price - 1):.0%} {'above' if m >= price else 'below'}** today's price."))
        fig, end = go.Figure(), s.asof + pd.Timedelta(days=365)
        past_line(fig, 252)
        for key, name, color in (("high", "Highest", BLUE), ("mean", "Average", INK), ("low", "Lowest", ORANGE)):
            if key in tg:
                fig.add_trace(go.Scatter(x=[s.asof, end], y=[price, tg[key]], mode="lines", line=dict(color=color, width=2, dash="dash"), name=name, hoverinfo="skip", showlegend=False))
                fig.add_annotation(x=end, y=tg[key], text=f"{name}<br>{money(tg[key], cur)}<br>{pct(tg[key] / price - 1 + 0.0, 0, True).replace('-0%', '0%')}", showarrow=False, xanchor="left", xshift=6,
                                   align="left", font=dict(color=color, size=12))
        fig = style(fig, "", 330, ",.0f", legend=False)
        fig.update_xaxes(range=[s.prices.index[-252], end + pd.Timedelta(days=190)])
        show(fig, f"Analyst targets run from {money(tg.get('low'), cur)} to {money(tg.get('high'), cur)}.")
        inside = lo <= m <= hi
        if horizon == 252:
            st.markdown(esc(f"**Next to our forecast:** their average is {'inside' if inside else 'above' if m > hi else 'below'} our range of {money(lo, cur)} to {money(hi, cur)}."
                            + (f" That's more hopeful than {NAME}." if m > mid * 1.03 else f" That's more careful than {NAME}." if m < mid * .97 else "")))
        R = loaders.analyst_study()
        st.caption(f"Don't read a target as a promise. We checked {R['with_outcome']:,} past targets, and a typical one was {R['typical_miss']:.0%} away from the real price a year later.")

        # ---- whose target counts
        firms = view["firms"] if view else None
        label("Whose target counts the most?", "target", heading=True)
        if firms is None:
            st.markdown(esc(f"For {T} every target counts the same, and the plain average is **{money(view['target'], cur)}**. ")
                        + ("Its shares trade in two currencies, and Yahoo doesn't say which one each firm's target is in, so we can't weigh them one by one." if T in CROSS_LISTED or is_canadian(T) else
                           "Yahoo didn't send enough targets with a date to weigh them one by one."))
        else:
            uses = f"It counts for {W['target']}% of the forecast's direction." if W["target"] else "Your formula doesn't use it."
            weighted, plain, gap = view["target"], view["plain"], firms["trust"].max() / firms["trust"].min()
            st.markdown(esc("**Newer targets, and firms with a longer and better record, count for more.** " + (
                f"That gives **{money(weighted, cur)}** instead of the plain average of {money(plain, cur)}. {uses}" if ok(plain) else f"That gives **{money(weighted, cur)}**. {uses}")))
            st.caption((f"On its record alone, the most trusted firm here counts {gap:.1f} times as much as the least trusted one. " if gap >= 1.15 else "") + "The top firms are close together, because big firms have been about equally accurate."
                       + (f" Yahoo's list of firms ends on {view['old']:%b %d, %Y}, but its plain average is newer. So we take how far the weighting moves the list's average ({pct(weighted / plain - 1, 0, True)}) and move today's plain average by the same." if view["old"] is not None else ""))
            scale = R["typical_miss"] / analysts.record_asof(R["records"], s.asof)[0]
            def firm_table(t):
                return pd.DataFrame({"Firm": t["firm"], "Price target": [esc(money(v, cur)) for v in t["target"]], "Set on": [f"{d:%b %d, %Y}" for d in t["date"]],
                                     "Usually off by": [f"{m * scale:.1%}" if n else "no record" for m, n in zip(t["miss"], t["past"])], "Past targets": [f"{n:,}" if n else "under 20" for n in t["past"]],
                                     "Counts for": [f"{x:.1%}" for x in t["share"]]})
            st.table(firm_table(firms.head(6)), hide_index=True)
            if len(firms) > 6:
                with st.expander(f"See all {len(firms)} firms"):
                    st.table(firm_table(firms.iloc[6:]), hide_index=True)
            with st.expander("How the weights work"):
                st.markdown("Three things multiply together:\n"
                            "- **How new it is.** A target loses half its weight every 90 days, and it's dropped after a year.\n"
                            "- **How many past targets we could check.** A firm with no record gets half the weight of one with thousands. So a small, unknown firm can't move the average much.\n"
                            "- **How close they were.** We compare each firm with others that covered the same company at the same time. Firms that were usually closer count for more.")
                o, n = (R["study"][k]["miss"] for k in ("2013-2018", "2019-2025"))
                k0, kf, ka = "all the same", "only freshness", list(o)[-1]
                best, worst = min(R["best"].values()), max(R["worst"].values())
                st.markdown(f"**What we found on {R['with_outcome']:,} past targets:** counting newer ones for more cut the average miss by {1 - o[kf] / o[k0]:.0%} in 2013 to 2018 and by {1 - n[kf] / n[k0]:.0%} in 2019 to 2025. "
                            f"A firm's record hardly changed it. Even the best big firms were only about {abs(best) * 100:.0f} point closer than the others and the worst about {worst * 100:.0f} points further off, and a good record only partly carried over to later years.")
                st.markdown(f"**Why {loaders.FORMULA['target']}% in the default formula?** In 2019 to 2025 a weight of 20% gave the smallest average miss. In 2013 to 2018 anything from 0% to 20% did about the same, and over 40% did worse in both. "
                            "The differences are small, and targets weren't good at telling which stocks would do best. So analysts get a say, but not the biggest one.")
                st.caption(f"Records cover S&P 500 companies since 2012, and only targets whose year is over. [See the full study]({loaders.STUDY}).")
    if ratings:
        n, word = sum(ratings.values()), consensus(ratings)
        label("Analyst ratings", "ratings", heading=True)
        st.markdown(f"The consensus, or average rating, from {n} analysts is **{word.lower()}**.")
        colors = dict(zip(RATINGS, ("#1a56b0", "#7fb2ee", "#c9d1d9", "#f8b48f", "#e0601f")))
        rows = sorted(hist or [{"months_ago": 0, **ratings}], key=lambda x: -x["months_ago"])
        names = [f"{s.asof - pd.DateOffset(months=x['months_ago']):%b %Y}" for x in rows]
        fig = go.Figure()
        for key, name in RATINGS.items():
            v = [x[key] for x in rows]
            fig.add_trace(go.Bar(y=names, x=v, name=name, orientation="h", marker_color=colors[key], width=.6, text=[a or "" for a in v], textposition="inside",
                                 insidetextanchor="middle", textangle=0, textfont_color="white" if key in ("strongBuy", "strongSell") else INK, hovertemplate="%{x}<extra>" + name + "</extra>"))
        fig = style(fig, "", 90 + 44 * len(rows), ygrid=False)
        fig.update_layout(barmode="stack", hovermode="closest", legend_traceorder="normal", margin=dict(t=44))
        fig.update_xaxes(visible=False)
        fig.update_yaxes(autorange="reversed")
        show(fig, f"The average of {n} ratings is {word}.")
    est = A.get("estimates") or {}
    if est:
        label("Revenue and EPS estimates", "estimate", heading=True)
        rc = (s.company or {}).get("report_currency") or cur
        rows = {}
        done = (s.company or {}).get("last_year_end")
        by = [f"year to {done + pd.DateOffset(years=k):%b %Y}" for k in (1, 2)] if pd.notna(done) else ["this financial year", "next financial year"]
        for key, name in (("revenue", "Revenue"), ("eps", "EPS")):
            for per, when in (("0y", by[0]), ("+1y", by[1])):
                e = est.get(key, {}).get(per)
                if e and ok(e.get("avg")):
                    rows[f"{name}, {when}"] = {"Average estimate": esc(money(e["avg"], rc)), "Growth": pct(e.get("growth"), 0, True),
                                                      "Lowest to highest": esc(f"{money(e.get('low'), rc)} to {money(e.get('high'), rc)}")}
        if rows:
            st.table(pd.DataFrame(rows).T)
            st.caption("Revenue is total sales. EPS, or earnings per share, is profit divided by the number of shares. Some companies' financial years don't end in December. A wide gap between lowest and highest means analysts disagree.")
    if A.get("changes"):
        with st.expander("Latest rating changes"):
            two = T in CROSS_LISTED              # these firms' targets can be in either currency
            st.table(pd.DataFrame([{"Date": f"{x['date']:%b %d, %Y}", "Firm": x["firm"], "Rating": x["rating"]} | ({} if two else {
                                    "Price target": esc((f"{money(x['was'], cur)} → " if x["was"] and x["was"] != x["target"] else "") + (money(x["target"], cur) if x["target"] else "n/a"))})
                                   for x in A["changes"]]), hide_index=True)
            if two:
                st.caption("Each firm's own target is left out, because some are in US dollars and some in Canadian ones, and Yahoo doesn't say which.")

# ================================================================== the user's formula
with t_yours:
    label("Build your own formula", "exp_return", heading=True)
    st.markdown("The sliders start at the default formula. Each side is 100% that you split between views, so when you move one, the others make room.")
    for k, v in W.items():
        if st.session_state.get(keep(f"f_{k}", loaders.FORMULA[k])) != v:
            st.session_state[f"keep_f_{k}"] = v
    c1, c2 = st.columns(2, gap="large")
    has_t, dated = view is not None, loaders.firm_targets(s) is not None
    miss_f = loaders.factors(s) is None
    with c1:
        st.markdown("**Expected return:** which way will it go?")
        names = {"factor": "CAPM + size, value and momentum", "capm": "CAPM alone", "past": "Past return", "target": "Analyst price targets"}
        split_100({n: f"f_{k}" for k, n in names.items()}, {n: loaders.FORMULA[k] for k, n in names.items()},
                  {names["factor"]: "Riskier stocks should pay more, and so should small companies, cheap companies and recent winners. In our tests it did about as well as CAPM alone.",
                   names["capm"]: "Only looks at how the stock moves with the market. It misses size, value and momentum.",
                   names["past"]: "Assumes the last 3 years continue. This did worst in our tests, so it starts at 0.",
                   names["target"]: "The average price target, plus the dividend. Newer targets and firms with a better record count for more. In our tests, up to 20% did about as well as none or slightly better, and over 40% did worse."})
        if W["target"] and not has_t:
            st.caption(f"There's no price target for {T} right now, so the others share its weight.")
        if W["factor"] and miss_f:
            st.caption(f"There's no size, value and momentum data for {T} right now. So that part is CAPM alone.")
    with c2:
        st.markdown("**Volatility:** how much will it swing?")
        split_100({"Last 3 months": "f_recent", "Last year": "f_year", "Typical large stock": "f_typical"}, {"Last 3 months": 50, "Last year": 20, "Typical large stock": 30},
                  {"Last 3 months": "Calm and wild periods tend to last a while, so recent months are a good clue.",
                   "Last year": "A longer look, so one strange month doesn't decide everything.",
                   "Typical large stock": "Unusually calm or wild stocks tend to drift back toward normal."})
    if not custom:
        st.caption("Move a slider and we'll check your formula against the default one.")
    elif loaders.same_backtest(s):
        label("Backtest: is your formula better?", "backtest", heading=True)
        st.markdown(f"**We can't test this one.** What you changed needs data we don't have for {T}'s past, and the rest of your formula is the same as the default one. So there's nothing to compare.")
    else:
        label("Backtest: is your formula better?", "backtest", heading=True)
        test_h = 63 if horizon >= 63 else 21
        with st.spinner("Replaying the last 5 years"):
            m_df, s_df = loaders.one_stock_test(s, test_h), loaders.one_stock_test(s, test_h, standard=True)
        mine, std = bt.score_range(m_df), bt.score_range(s_df)
        cmp = bt.compare_scores(m_df, s_df)
        st.markdown(f"We went back over the last 5 years and let both formulas forecast {T}, {mine['n']} times each, without seeing what came next.")
        verdict = ("**Yes, on this stock.** Your ranges were clearly better." if cmp["clear"] and cmp["gain"] > 0 else
                   "**No.** The default formula was clearly better on this stock." if cmp["clear"] else
                   f"**No.** Yours was right only {mine['coverage'] * 100:.0f} times in 100, far below the goal of 80." + (" The default one missed the goal here too." if std["coverage"] < .7 else "") if mine["coverage"] < .7 else
                   "**Too close to call.** The difference is small enough to be luck.")
        r = st.columns(3)
        stat(r[0], "Your accuracy", "accuracy", f"{mine['coverage'] * 100:.0f} in 100", "the goal is 80")
        stat(r[1], "Default accuracy", "accuracy", f"{std['coverage'] * 100:.0f} in 100", "the goal is 80")
        stat(r[2], "Your range is", "range_score", f"{abs(mine['width'] / std['width'] - 1):.0%} {'wider' if mine['width'] > std['width'] else 'narrower'}", "narrow and right is best")
        st.markdown(verdict)
        st.caption("Careful: if you keep changing sliders until this looks good, you're fitting the past. That's called overfitting, and it probably won't work next year."
                   + (f" Analyst targets are left out of this test, because we have no dated ones for {T}." if W["target"] and has_t and not dated else ""))

# ================================================================== risk
with t_risk:
    end = np.expm1(f["endings"])
    five = s.prices.iloc[-1260:]
    var, dd = max(risk.value_at_risk(end), 0), max(risk.max_drawdown(five), 0)
    label(f"If you put $1,000 into {T}", "var", heading=True)
    r = st.columns(3)
    stat(r[0], "Value at risk (VaR)", "var", f"-${var * 1000:,.0f} or worse", f"a bad {'year' if horizon == 252 else h_name}, about a 1 in 20 chance")
    stat(r[1], "Maximum drawdown", "drawdown", f"-{pct(dd, 0)}", f"biggest fall in 5 years: $1,000 became ${1000 * (1 - dd):,.0f}")
    stat(r[2], "Beta", "beta", f"{s.beta:.2f}", f"our estimate: if the market falls 10%, {T} falls about {s.beta * 10:.0f}%")
    if s.beta_raw < .3:
        st.caption(f"Over the last 2 years {T} has barely followed the market: its measured beta is {s.beta_raw:.2f}. We use {s.beta:.2f} because betas tend to drift back toward 1.")
    a, b = st.columns([3, 2], gap="large")
    with a:
        d = risk.drawdown_series(five)
        label("How far below its last high", "drawdown")
        fig = go.Figure(go.Scatter(x=d.index, y=d, fill="tozeroy", line=dict(color=BLUE, width=1.5), fillcolor="rgba(37,125,224,.15)",
                                   hovertemplate="%{y:.1%}<extra></extra>"))
        show(style(fig, "", 280, ".0%", legend=False), f"{T} was {pct(-d.iloc[-1], 0)} below its last high at the latest close, and {pct(dd, 0)} below it at worst.")
        read_this("0% means a new high. The deepest dip is the maximum drawdown." + (" Dividends are counted in." if f["dividends"] else ""))
    with b:
        label("If a past crash happened again", "stress")
        crashes = loaders.crash_table(s)
        guess = {k: max(fall * s.beta, -1) for k, (fall, _) in crashes.items()}
        real = {} if s.sample else {k: x for k, (_, x) in crashes.items() if ok(x)}
        cols = {("S&P/TSX" if is_canadian(T) else "S&P 500"): [pct(v, 0) for v, _ in crashes.values()], f"{T}, our estimate": [pct(v, 0) for v in guess.values()]}
        if not s.sample:
            cols[f"{T}, what it did"] = ["not listed yet" if x is None else pct(x, 0, True) if ok(x) else "didn't load" for _, x in crashes.values()]
        st.table(pd.DataFrame(cols, index=list(crashes)))
        far = min(real, key=lambda k: real[k] - guess[k], default=None)
        st.caption(f"Our estimate is the {'S&P/TSX' if is_canadian(T) else 'S&P 500'}'s fall × {T}'s beta of {s.beta:.2f}. " + (
            f"**It can be far too low.** In the {far.split(',')[0].replace('Rate', 'rate')} {T} really fell {-real[far]:.0%}. "
            + ("In a panic almost everything falls together, even stocks that don't usually follow the market." if s.beta < .9 else "A company can have its own reasons to fall on top of the market's.")
            if far and real[far] < guess[far] - .10 else "It's rough, and real crashes hit some companies much harder."))
