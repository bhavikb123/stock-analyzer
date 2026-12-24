"""Method: how every number is made, drawn with this stock's own numbers, then the inputs, limits and data checks."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import dcf, scorecard
from stockapp.data import quality_checks
from stockapp.model import WIDTH
from stockapp.tickers import is_canadian
from ui import (BLUE, GREY, INK, MUTED, ORANGE, equation, esc, kept, label, money, ok, pct, read_this, show, style, terms, times)

s = loaders.current()
T, cur, price = s.ticker, s.cur, s.price
f, cfg = loaders.get_forecast(s, 252), loaders.formula(s)

LIMITS = [
    ("News it hasn't seen", "Lawsuits, takeovers, new products, a CEO leaving. The range only knows how the stock has moved before."),
    ("Crashes with no precedent", "The simulation reuses this stock's last 3 years. If nothing terrible happened then, the range is too calm."),
    ("Changes in the business", "Beta and volatility come from the past. A company that has just transformed itself isn't its old self."),
    ("The exact price", "The median comes from a standard formula and is often far off. The range is the part that has been tested."),
    ("Companies that disappeared", "Free price history leaves out many companies that failed or were bought, so past results look a little better than they were. That's survivorship bias."),
    ("Financials as first published", "Yahoo gives accounts as they stand now, not as first published. So the backtests use prices and earnings dates, never old accounts."),
    ("Whether the scorecard works", "For the same reason, it hasn't been backtested. It shows how well a company matches what you want, not what will happen."),
    ("Taxes and trading costs", "Returns are before tax, in the stock's trading currency."),
]


def exact(*formulas):
    """The same thing in proper notation, for anyone who wants it."""
    with st.expander("The exact formula"):
        for x in formulas:
            st.latex(x)


def total_vol() -> tuple[np.ndarray, np.ndarray]:
    w = np.array([cfg.v_recent, cfg.v_year, cfg.v_typical], float)
    w = w / w.sum() if w.sum() else np.array([.5, .2, .3])
    return w, np.array([f["vol_now"], f["vol_long"], f["vol_typical"]])


t_how, t_in, t_lim, t_data = st.tabs(["Formulas", "Inputs", "Limits", "Data checks"])

with t_how:
    st.caption(f"Every formula below uses {s.name}'s real numbers.")
    part = st.segmented_control("Formulas for", ["Forecast", "Valuation", "Scorecard"], default="Forecast", key="method_part", required=True, label_visibility="collapsed")

    # ============================================================== forecast
    if part == "Forecast":
        label("1. Beta: how much it moves with the market", "beta", heading=True)
        a, b = st.columns([3, 2], gap="large", vertical_alignment="center")
        w = np.log(pd.concat([s.prices, s.market], axis=1, join="inner").dropna()).iloc[-521:].iloc[::-5].iloc[::-1].diff().dropna()
        x, y = w.iloc[:, 1], w.iloc[:, 0]
        with a:
            ax = np.array([x.min(), x.max()])
            fig = go.Figure(go.Scatter(x=x, y=y, mode="markers", name="One week", marker=dict(size=7, color=BLUE, opacity=.55), hovertemplate="market %{x:+.1%}, stock %{y:+.1%}<extra></extra>"))
            fig.add_trace(go.Scatter(x=ax, y=y.mean() + s.beta_raw * (ax - x.mean()), mode="lines", name=f"Slope: {s.beta_raw:.2f}", line=dict(color=ORANGE, width=3), hoverinfo="skip"))
            fig = style(fig, "", 300, "+.0%", "+.0%")
            fig.update_layout(hovermode="closest")
            fig.update_xaxes(title="Market's move that week")
            fig.update_yaxes(title=f"{T}'s move")
            show(fig, f"{T}'s weekly moves against the market's over two years. The slope is {s.beta_raw:.2f}.")
        with b:
            st.markdown(f"Each dot is one week from the last 2 years. The line's slope is the **measured beta**: when the market moves 1%, {T} tends to move about {s.beta_raw:.2f}%.")
            st.markdown("Betas drift toward 1 over time, so we pull it a third of the way there.")
        equation(("Measured beta", f"67% × {s.beta_raw:.2f}"), "+", ("The market's beta", "33% × 1.00"), "=", ("Beta used", f"{s.beta:.2f}"))
        exact(r"\beta_{used}=0.67\,\beta_{measured}+0.33", r"\beta_{measured}=\frac{\mathrm{Cov}(r_{stock},\,r_{market})}{\mathrm{Var}(r_{market})}")

        label("2. Expected return: CAPM", "capm", heading=True)
        st.markdown("A safe bond pays something for no risk. Stocks should pay more, and riskier stocks more still.")
        equation(("Risk-free rate", pct(s.rate), "from a government bond"), "+", ("Beta", f"{s.beta:.2f}", "moves with the market"), "×",
                 ("Equity risk premium", pct(s.erp), "extra return for owning stocks"), "=", ("Expected return", pct(f["capm_return"]), "a year, on average"))
        if cfg.w_past or cfg.w_target:
            st.caption(f"Your own formula on the Forecast page mixes in other views, which makes it {pct(f['expected_return'])} a year.")
        exact(r"E(r)=r_f+\beta\,(E(r_m)-r_f)")

        label("3. Expected volatility", "vol_mix", heading=True)
        st.markdown("Volatility is how much the price usually swings in a year. We mix three clues, because recent swings matter most but unusual ones fade.")
        w, v = total_vol()
        names = ["Last 3 months", "Last year", "Typical large stock"]
        fig = go.Figure(go.Bar(y=[f"{n}<br><b>{a:.0%}</b>, counts {b:.0%}" for n, a, b in zip(names, v, w)], x=v, orientation="h", width=.55, marker_color=[BLUE, "#7fb2ee", GREY], hoverinfo="skip"))
        fig.add_vline(x=f["vol"], line=dict(color=ORANGE, width=2), annotation_text=f"Used: {f['vol']:.0%}", annotation_position="top", annotation_font_color="#b8480f")
        fig.update_xaxes(visible=False, range=[0, max(v.max(), f["vol"]) * 1.1])
        fig.update_yaxes(autorange="reversed")
        fig = style(fig, "", 210, legend=False, ygrid=False)
        fig.update_layout(margin=dict(t=30))
        show(fig, f"Expected volatility is {f['vol']:.0%}.")
        st.caption(f"The mix is then trimmed by {1 - WIDTH:.0%}, because in tests on older years the range came out slightly too wide.")
        exact(rf"\sigma={WIDTH}\times\sigma_{{3m}}^{{\,{w[0]:.2g}}}\times\sigma_{{1y}}^{{\,{w[1]:.2g}}}\times {f['vol_typical'] * 100:.0f}\%^{{\,{w[2]:.2g}}}")

        label("4. Monte Carlo simulation", "monte_carlo", heading=True)
        st.markdown("We play out 5,000 possible years. Each day gets a surprise drawn from the ones this stock has really had, scaled to the volatility above. Earnings days get bigger ones.")
        P = f["paths"]
        days = pd.bdate_range(s.asof, periods=P.shape[1])
        fig = go.Figure()
        for k in range(40):
            fig.add_trace(go.Scatter(x=days[::3], y=P[k, ::3], mode="lines", line=dict(color=BLUE, width=1), opacity=.3, name="One possible future", showlegend=k == 0, hoverinfo="skip"))
        for q, nm in ((10, "80% range"), (90, None)):
            fig.add_trace(go.Scatter(x=days, y=np.percentile(P, q, axis=0), mode="lines", line=dict(color=ORANGE, width=2.5), name=nm, showlegend=bool(nm), hoverinfo="skip"))
        fig = style(fig, "", 320, ",.0f")
        fig.update_layout(hovermode=False)
        show(fig, "Forty of the 5,000 simulated years, with the 80% range.")
        read_this("each blue line is one possible year, and 40 of the 5,000 are drawn. 1 in 10 futures end above the top orange line and 1 in 10 end below the bottom one.")
        exact(r"P_t=P_{t-1}\,e^{\,\mu_d-\sigma_d^2/2+\sigma_d z_t}\qquad z_t\sim\text{this stock's own past surprises}")
        st.caption("How the weights were chosen and tested: [the forecast study](https://github.com/bhavikb123/stock-analyzer/blob/version-4/research/README.md).")

    # ============================================================== valuation
    elif part == "Valuation":
        why_not = loaders.can_value(s)
        fair, share, vals = loaders.blended(s)
        if why_not:
            st.info(why_not)
        elif s.is_bank:
            label("1. Excess return model, for banks", "book", heading=True)
            v = loaders.bank_value(s)
            st.markdown("A bank is worth what its owners have put in, plus the extra profit it makes above the return they need.")
            equation(("Return on equity", pct(v["roe"]), "profit on owners' money"), "−", ("Cost of equity", pct(v["ke"]), "the return owners need"), "=",
                     ("Extra return", pct(v["roe"] - v["ke"]), "fades to zero in 10 years"))
            equation(("Book value per share", money(v["book"], cur), "what owners put in"), "+", ("Excess return", money(v["per_share"] - v["book"], cur), "10 years of it, in today's money"), "=",
                     ("Intrinsic value", money(v["per_share"], cur), "a share"))
            exact(r"V=B_0+\sum_{t=1}^{10}\frac{(ROE_t-k_e)\,B_{t-1}}{(1+k_e)^t}")
        else:
            i = loaders.dcf_inputs(s)
            try:
                v = dcf.value(i)
            except ValueError as e:
                st.info(str(e))
                v = None
            if v:
                rc = s.company["report_currency"]
                label("1. Free cash flow", "fcf", heading=True)
                r = v["table"].iloc[0]
                st.markdown("What's left for the owners after costs, tax and the money needed to grow. This is year 1:")
                equation(("Revenue", money(r["Revenue"], rc)), "×", ("Operating margin", pct(r["Operating margin"])), "×", ("Kept after tax", pct(1 - i.tax, 0)), "−",
                         ("Reinvestment", money(r["Reinvestment"], rc), "to grow"), "=", ("Free cash flow", money(r["Free cash flow"], rc)))
                exact(r"FCF_t=Rev_t\times margin_t\times(1-tax)-\frac{Rev_t-Rev_{t-1}}{\text{sales to capital}}")

                label("2. Discounted cash flow (DCF)", "dcf", heading=True)
                st.markdown(f"Cash you get later is worth less today. At a discount rate of {pct(i.wacc)}, \\$1 in 10 years is worth {1 / (1 + i.wacc) ** 10 * 100:.0f} cents now.")
                pv = [*v["table"]["Present value"], v["pv_terminal"]]
                fig = go.Figure(go.Bar(x=[f"Year {k}" for k in range(1, len(pv))] + ["After"], y=pv, marker_color=[BLUE] * (len(pv) - 1) + [ORANGE], width=.65,
                                       text=[money(a, rc) for a in pv], textposition="outside", cliponaxis=False, textfont_size=10, hoverinfo="skip"))
                fig.update_yaxes(visible=False)
                show(style(fig, "What each year's cash is worth today", 300, legend=False), f"{v['terminal_share']:.0%} of the value comes after year 10.")
                read_this(f"the orange bar is the terminal value, everything after year 10. It's {v['terminal_share']:.0%} of the total.")
                equation(("All those bars", money(v["enterprise"], rc)), "+", ("Cash", money(i.cash, rc)), "−", ("Debt", money(i.debt + i.minority, rc), "and other owners' share"), "÷",
                         ("Shares", f"{i.shares / 1e9:.2f}B"), "=", ("Intrinsic value", money(v["per_share"], cur), "a share"))
                if s.fx != 1:
                    st.caption(f"Converted at {s.fx:.4f} {cur} per {rc}.")
                exact(r"EV=\sum_{t=1}^{10}\frac{FCF_t}{(1+WACC)^{t-0.5}}+\frac{TV}{(1+WACC)^{9.5}}", r"TV=\frac{NOPAT_{11}\,(1-g/ROIC)}{WACC-g}")

                label("3. Discount rate (WACC)", "wacc", heading=True)
                w = loaders.dcf_setup(s)[1]
                st.markdown("The average return the company's two groups of investors need, weighted by how much money each has in it.")
                equation(("Cost of equity", f"{w['equity_weight']:.0%} × {pct(w['cost_equity'])}", "shareholders, from CAPM"), "+", ("Cost of debt", f"{1 - w['equity_weight']:.0%} × {pct(w['cost_debt'] * (1 - w['tax']))}", "lenders, after tax"), "=",
                         ("WACC", pct(w["wacc"])))
                if abs(i.wacc - w["wacc"]) > .0006:
                    st.caption(f"You set it to {pct(i.wacc)} on the Valuation page.")
                exact(r"WACC=\frac{E}{E+D}\,k_e+\frac{D}{E+D}\,k_d\,(1-tax)")
        n = 2 if s.is_bank or why_not else 4
        df = None
        if s.company:
            from stockapp import peers as comps
            ps = loaders.load_peers(s, loaders.peer_list(s))
            df = comps.peer_table(s.company, ps) if ps else None
        if df is not None and ok(s.company["eps_fwd"]) and ok(vals["Peer multiples"]):
            label(f"{n}. Peer comparison", "peers", heading=True)
            st.markdown("If similar companies cost a certain price for each \\$1 of profit, this one might too.")
            pe = float(comps.peer_medians(df)["Forward P/E"])
            if ok(pe):
                equation((f"{T}'s forward EPS", money(s.company["eps_fwd"], cur), "profit per share, next year"), "×", ("Peers' forward P/E", times(pe), "the middle one"), "=",
                         ("Implied value", money(vals["Peer multiples"], cur), "a share"))
            n += 1
        if ok(fair):
            label(f"{n}. Fair value: the mix", "fair_value", heading=True)
            st.markdown("The average of the methods, using your weights from the Valuation page.")
            short = {"Cash flow model": "Excess return" if s.is_bank else "DCF", "Peer multiples": "Peer comparison", "Analyst targets": "Analyst targets"}
            parts = [(short[k], f"{share[k]:.0%} × {money(vals[k], cur)}") for k in vals if ok(vals[k]) and share.get(k)]
            equation(*[z for p in parts for z in (p, "+")][:-1], "=", ("Fair value", money(fair, cur), "a share"))

    # ============================================================== scorecard
    else:
        m = loaders.rate_stock(s)
        if m is None:
            st.info(loaders.NO_FACTS)
        else:
            fac, W = scorecard.factor_scores(m), loaders.weights()
            total, share = scorecard.total(fac, W)
            label("1. Score each number", "scorecard", heading=True)
            one = next((r for r in m.itertuples() if ok(r.score) and r.unit == "%" and 0 < r.score < 100), None)
            st.markdown("Every number gets 0 to 100 on a straight line between a weak value and a strong one. You can change those values on the Scorecard page.")
            if one is not None:
                sc = loaders.scale().loc[one.key]
                fig = go.Figure(go.Scatter(x=[sc["Scores 0"] / 100, sc["Scores 100"] / 100], y=[0, 100], mode="lines+markers", line=dict(color=GREY, width=4), marker_size=10, hoverinfo="skip"))
                fig.add_trace(go.Scatter(x=[one.value], y=[one.score], mode="markers+text", marker=dict(size=16, color=BLUE), text=[f"{T}: {one.value:.1%} scores {one.score:.0f}"],
                                         textposition="bottom right" if one.score < 60 else "top left", textfont=dict(color=INK, size=13), hoverinfo="skip"))
                fig.update_layout(hovermode=False)
                fig.update_yaxes(title="Score", range=[-8, 108])
                show(style(fig, f"Example: {one.label.lower()}", 270, None, ".0%", legend=False))
            label("2. Average them into seven qualities, then use your weights", "scorecard", heading=True)
            if ok(total):
                d = pd.DataFrame({"s": fac, "w": share}).query("w > 0").iloc[::-1]
                pts = d["s"] * d["w"]
                fig = go.Figure(go.Bar(y=d.index, x=pts, orientation="h", width=.55, marker_color=BLUE, text=[f"{a:.0f} × {b:.0%} = {c:.0f} points" for a, b, c in zip(d["s"], d["w"], pts)],
                                       textposition="outside", cliponaxis=False, hoverinfo="skip"))
                fig.update_xaxes(visible=False, range=[0, max(pts.max(), 1) * 1.7])
                show(style(fig, f"Score × weight, adding up to {total:.0f} out of 100", 90 + 34 * len(d), legend=False, ygrid=False))
            else:
                st.info("Give at least one quality some weight on the Scorecard page.")
            st.caption("Anything that can't be measured drops out and its weight is shared. Banks and insurers use return on equity and price to book in place of ROIC, cash flow and debt ratios.")

with t_in:
    label(f"What the forecast assumes for {T}", "exp_return", heading=True)
    source = ("Sample value" if s.sample else "Standard value, because the live yield didn't load" if s.rates is None else
              "Bank of Canada" if is_canadian(T) else "10-year Treasury, Yahoo Finance")
    total = cfg.w_capm + cfg.w_past + (cfg.w_target if cfg.target_return is not None else 0)
    mix = ", ".join(f"{w / total:.0%} {n}" for w, n in ((cfg.w_capm, "CAPM"), (cfg.w_past, "past return"),
                    (cfg.w_target if cfg.target_return is not None else 0, "analyst targets")) if w) if total else "100% CAPM"
    st.table(pd.DataFrame([
        ("Expected return", f"{pct(f['expected_return'])} a year", mix),
        ("Risk-free rate", pct(s.rate, 2), source),
        ("Equity risk premium", pct(s.erp, 2), "Aswath Damodaran, NYU Stern"),
        ("Beta", f"{s.beta:.2f}", f"2 years of weekly returns ({s.beta_raw:.2f}), nudged toward 1"),
        ("Expected volatility", f"{pct(f['vol'], 0)} a year", f"{pct(f['vol_now'], 0)} last 3 months, {pct(f['vol_long'], 0)} last year, {pct(f['vol_typical'], 0)} for a typical large stock"),
        ("Prices used", f"{f['window_start']:%b %Y} to {f['asof']:%b %Y}", "Daily closes from Yahoo Finance, adjusted for splits and dividends"),
        ("Earnings days", f"{f['earnings_mult']:.1f}x a normal day", "How the stock moved on past report days"),
    ], columns=["Input", "Value", "Where it comes from"]).set_index("Input"))
    terms(("Risk-free rate", "rf"), ("Equity risk premium", "erp"), ("Beta", "beta"), ("Volatility", "volatility"))

with t_lim:
    label("What this tool can't capture", None, heading=True)
    for t, d in LIMITS:
        st.markdown(esc(f"- **{t}.** {d}"))

with t_data:
    label(f"Is the data for {T} sound?", None, heading=True)
    for good, t, d in quality_checks(s.prices, s.market, s.company, today=s.asof if s.sample else None):
        st.markdown(esc(f"{':green[:material/check_circle:]' if good else ':orange[:material/warning:]'} **{t}:** {d}."))
