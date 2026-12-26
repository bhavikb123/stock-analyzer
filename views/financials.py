"""Financials: is the company healthy, how that has changed, and how risky the stock is next to it."""
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import fundamentals, risk
from stockapp.data import quality_checks
from ui import AQUA, BLUE, ORANGE, answer, equation, esc, label, money, ok, pct, read_this, show, style, times

stock = loaders.current()
if stock.statements is None:
    st.info(loaders.NO_FACTS)
    st.stop()
s, fin, T = stock.statements, stock.is_bank, stock.ticker
rc = (stock.company or {}).get("report_currency") or stock.cur
ICON = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]", "na": ":gray[:material/help:]"}
every = fundamentals.statement_checks(s, fin, stock.cost_equity)
res = [r for r in every if r["kind"] == fundamentals.MATTERS]
known = [r for r in res if r["status"] != "na"]

# ================================================================== the answer
label("Is the company in good shape?", "checks", heading=True)
answer(f"{stock.name} passes <b>{sum(r['status'] == 'ok' for r in known)} of {len(known)}</b> checks that matter to an owner{', one of them only partly checked' if any(fundamentals.NO_INTEREST in r['text'] for r in known) else ''}.")
st.caption(f"From its accounts for the fiscal year ending {s.columns[-1]:%b %Y}, reported in {rc}."
           + (" Banks run on deposits and loans, so the usual cash flow and debt checks don't apply. Yahoo doesn't have their bad loans or official capital ratio (CET1), so look for those in the quarterly report." if fin else ""))
EXPLAIN = {"Cash behind the profit": "cash_conv", "Debt": "net_debt", "Margins": "margin", "Return on equity": "book", "Cushion against losses": "cushion"}
for k in range(0, len(res), 2):                # row by row, so both columns always line up
    for r, col in zip(res[k:k + 2], st.columns(2, gap="large")):
        with col.container(gap="xxsmall"):
            label(f"{ICON[r['status']]} **{r['name']}**", EXPLAIN.get(r["name"]))
            st.markdown(esc(r["text"]))
            st.caption(esc(r["why"]))

# ================================================================== the numbers over time
r = fundamentals.ratios(s)
yrs = [f"{d:%Y}" for d in s.columns]


def fmt(name, v):
    if not ok(float(v)):
        return "n/a"
    return (money(v, rc) if name == "Free cash flow" else f"{v / 1e9:.2f}B" if name == "Diluted shares"
            else times(v) if name in ("Cash conversion", "Interest coverage", "Net debt / EBITDA") else pct(v))


def short(name, v):
    """The same number with fewer digits, so four years fit across a phone."""
    if name != "Free cash flow" or not ok(float(v)):
        return fmt(name, v)
    x = abs(v)
    return "-" * (v < 0) + money(0, rc).replace("0.00", "") + (f"{x / 1e9:.0f}B" if x >= 1e10 else f"{x / 1e9:.1f}B" if x >= 1e9 else f"{x / 1e6:.0f}M")


if not fin:
    label("The evidence behind the cash and margin checks", None, heading=True)
    c1, c2 = st.columns(2, gap="large")
    with c1:
        fig = go.Figure()
        for (key, nm), col in zip((("net_income", "Net income"), ("cfo", "Operating cash flow")), (BLUE, ORANGE)):
            fig.add_trace(go.Bar(x=yrs, y=s.loc[key] / 1e9, name=nm, marker_color=col, hovertemplate="%{y:,.2f}B"))
        fig.update_layout(bargap=0.35, bargroupgap=0.06)
        show(style(fig, f"Is the profit backed by cash? ({rc}, billions)", 320, ",.3~g"))
        read_this("in a healthy company the cash bar is about as tall as the profit bar, or taller.")
    with c2:
        fig = go.Figure()
        for key, col in zip(("Gross margin", "Operating margin", "Net margin"), (BLUE, ORANGE, AQUA)):
            if r.loc[key].notna().any():
                fig.add_trace(go.Scatter(x=yrs, y=r.loc[key], name=key.split()[0], mode="lines+markers",
                                         line=dict(color=col, width=2), marker=dict(size=8), hovertemplate="%{y:.1%}"))
        show(style(fig, "Margins: what's left of each $1 of sales", 320, ".0%"))
        read_this("steady or rising lines suggest the company can hold its prices and control its costs.")

    label("The three ratios to start with", None, heading=True)
    needed = loaders.dcf_setup(stock)[0].wacc if loaders.can_value(stock) is None else float("nan")
    KEY = {"Revenue growth": ("rev_growth", "Is it getting bigger? Everything else builds on sales."),
           "ROIC": ("roic", "How much profit each $1 put into the business earns. It should beat what its investors need, the cost of capital" + (f". That's about {needed:.1%} for {T}." if ok(needed) else ", often 8% to 10%.")
                    + (" It's this high partly because buying back shares leaves little of the owners' money on the books." if r.loc["ROIC"].iloc[-1] > .5 and s.loc["buybacks"].iloc[-1] < 0 and s.loc["equity"].iloc[-1] < .3 * s.loc["assets"].iloc[-1] else "")),
           "Free cash flow": ("fcf", "The cash left for owners. It pays for dividends, buybacks and paying down debt.")}

    def row(n, term, why):
        a, b = st.columns([2, 3], gap="medium", vertical_alignment="center")
        with a:
            label(f"**{n}**", term)
            st.caption(esc(why))
        cells = "".join(f"<div style='min-width:0;padding:6px 9px'><span>{y}</span><b style='font-size:1rem'>{short(n, v)}</b></div>" for y, v in zip(yrs, r.loc[n]))
        b.html(f"<div class='eq' style='display:grid;grid-template-columns:repeat({len(yrs)},minmax(0,1fr))'>{cells}</div>")
    for n, (term, why) in KEY.items():
        row(n, term, why)
    MORE = {"Cash conversion": ("cash_conv", "Operating cash for each $1 of profit."),
            "Interest coverage": ("interest_cov", "How many times operating profit could pay the interest."),
            "Net debt / EBITDA": ("net_debt", "Years of EBITDA it would take to pay off its debt, after using its cash. Below zero means more cash than debt."),
            "Diluted shares": ("eps", "Shares outstanding, including ones promised to staff."),
            "Stock pay / revenue": ("sbc", "How much of sales goes to staff as shares.")}
    with st.expander("More ratios"):
        for n, (term, why) in MORE.items():
            if r.loc[n].notna().any():
                row(n, term, why)

# ================================================================== the stock's own risk
b = fundamentals.beta_parts(stock.prices, stock.market)
mine, index = loaders.volatility(stock)
if b and ok(mine) and ok(index):
    name = "the index" if stock.sample else f"the {stock.bench}"
    label("How risky is the stock?", "volatility", heading=True)
    ratio = mine / index
    st.markdown(f"**{T}'s volatility is {mine:.0%} a year, against {index:.0%} for {name}.** That's from daily moves over the last year, and it means the price swung "
                f"{f'{ratio:.1f} times as much' if ratio >= 1.05 else 'about as much' if ratio > .95 else f'only {ratio:.1f} times as much'}. "
                f"In about 2 of 3 years, a return lands within {mine * 100:.0f} points of its average. "
                "Accounts show how risky the business is. Volatility shows how risky it feels to own the shares.")
    st.caption(f"The forecast expects {loaders.get_forecast(stock, 252)['vol']:.0%} for the year ahead. It mixes the last year with the last 3 months and what's typical for a large stock.")
    label("**How volatility makes beta**", "beta")
    st.markdown("Beta is how much the stock tends to move when the market moves.")
    st.caption("It's usually measured on weekly moves over 2 years. " + (
        f"Above is daily moves over 1 year, so {T}'s volatility is {b['stock']:.0%} on that measure and {mine:.0%} on the one above." if f"{b['stock']:.0%}" != f"{mine:.0%}" else
        "The volatility above used daily moves over 1 year."))
    # Rounded numbers don't always multiply out exactly
    exact = round(round(b["correlation"], 2) * round(b["stock"], 3) / round(b["market"], 3), 2) == round(b["beta"], 2)
    equation(("Correlation", f"{b['correlation']:.2f}", "how closely they move together, from -1 to 1"), "×", (f"{T}'s volatility", f"{b['stock']:.1%}", "2 years of weekly moves"), "÷", ("Market's volatility", f"{b['market']:.1%}", "2 years of weekly moves"), "=" if exact else "≈",
             ("Measured beta", f"{b['beta']:.2f}", "it has barely followed the market" if abs(b["beta"]) < .25 else f"when the market moved 1%, it moved about {b['beta']:.1f}% on average"))
    lo, hi = risk.beta_range(stock.prices, stock.market)
    st.caption(f"It's an estimate, and the true beta could be roughly {lo:.1f} to {hi:.1f}." + (
        f" The app nudges it toward 1, to **{stock.beta:.2f}**, because betas tend to drift that way." if abs(stock.beta - b["beta"]) > .005 else ""))

# ================================================================== the plumbing
tie = [r for r in every if r["kind"] == fundamentals.TIE]
data = quality_checks(stock.prices, stock.market, stock.company, today=stock.asof if stock.sample else None)
bad = sum(r["status"] == "watch" for r in tie) + sum(not x[0] for x in data)
with st.expander("Is the data sound? " + ("Everything checked out" if not bad else f"{bad} thing{'s' * (bad > 1)} to know")):
    st.caption("Free data has gaps. These checks catch missing days, stale prices and accounts that don't add up. They say nothing about whether the company is good.")
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("**Prices and quotes**")
        for good, t, d in data:
            if not good:
                st.markdown(esc(f"{ICON['watch']} **{t}:** {d}."))
        st.caption("Passed: " + (", ".join(t.lower().replace("yahoo", "Yahoo") for good, t, _ in data if good) or "none") + ".")
    with c2:
        st.markdown("**Do the three statements tie together?**")
        for x in tie:
            if x["status"] != "ok":
                st.markdown(esc(f"{ICON[x['status']]} **{x['name']}:** {x['text'][0].lower() + x['text'][1:]}"))
        st.caption("Passed: " + (", ".join(x["name"].lower() for x in tie if x["status"] == "ok") or "none") + ".")
