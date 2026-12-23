"""Stock analysis that shows its work.   Run with:  streamlit run app.py"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui
from stockapp import backtest as bt
from stockapp import dcf, fundamentals, learn, lessons, peers as comps, risk
from stockapp.glossary import GROUPS, TERMS
from stockapp.market import erp_asof, rate_asof
from stockapp.model import ModelConfig, adjusted_beta, capm, forecast, raw_beta
from stockapp.tickers import CROSS_LISTED, PEERS, TOP_50, benchmark_for, is_canadian
from ui import AQUA, BLUE, INK, MUTED, ORANGE, esc, info, label, money, ok, pct, read_this, show, stat, style, times

st.set_page_config(page_title="Stock analysis that shows its work", page_icon=":material/query_stats:", layout="wide")
st.html(ui.CSS)
ui.reset_ids()
# Streamlit forgets a control's value when it leaves the screen. This keeps the DCF inputs.
for k in list(st.session_state):
    if str(k).startswith("keep_"):
        st.session_state[k] = st.session_state[k]

DAY = 86400


# ================================================================== data (cached for a day)

@st.cache_resource(show_spinner=False)
def demo_data():
    from stockapp.synthetic import fake_universe
    return fake_universe()


def _live():
    from stockapp import data
    return data


@st.cache_data(ttl=DAY, show_spinner=False)
def live_prices(tk):
    return _live().get_prices(tk)


@st.cache_data(ttl=DAY, show_spinner=False)
def live_company(tk):
    c = _live().get_company(tk)
    if c is None:
        raise LookupError(tk)      # errors aren't cached, so the next click tries again
    return c


@st.cache_data(ttl=DAY, show_spinner=False)
def live_statements(tk):
    s = _live().get_statements(tk)
    if s is None:
        raise LookupError(tk)
    return s


@st.cache_data(ttl=DAY, show_spinner=False)
def live_earnings(tk):
    e = _live().get_earnings(tk)
    if e is None:
        raise LookupError(tk)
    return e


@st.cache_data(ttl=DAY, show_spinner=False)
def live_analyst(tk):
    return _live().get_analyst(tk)


@st.cache_data(ttl=DAY, show_spinner=False)
def live_rates(canadian):
    r = _live().get_rates(canadian)
    if r is None:
        raise LookupError("rates")
    return r


@st.cache_data(ttl=DAY, show_spinner=False)
def live_fx(a, b):
    return _live().get_fx(a, b)


@st.cache_data(ttl=DAY, show_spinner=False)
def live_many(tks):
    return _live().get_many_prices(list(tks))


def maybe(fn, *args):
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001
        return None


# ================================================================== sidebar

with st.sidebar:
    st.markdown("### Pick a stock")
    demo = st.toggle("Demo mode", value=False, help="Invented companies, no internet needed. Use it if Yahoo is down.")
    if demo:
        D = demo_data()
        ticker = st.selectbox("Company", list(D["prices"]), format_func=lambda t: f"{t}  {D['company'][t]['name']}")
    else:
        D = None
        choice = st.selectbox("Company", TOP_50 + ["Other..."])
        ticker = choice
        if choice == "Other...":
            ticker = st.text_input("Ticker", "RY.TO", help="Toronto listings end in .TO").upper().strip()
    HORIZONS = {"1 month": 21, "3 months": 63, "6 months": 126, "1 year": 252}
    h_name = st.select_slider("Look ahead", list(HORIZONS), value="3 months")
    horizon = HORIZONS[h_name]
    st.toggle("Explain as I go", value=True, key="teach", help="Adds a short reading guide under each chart.")
    st.caption("Press any ⓘ to see what a term means, why it matters and what to watch out for.")
    st.caption("For learning. Not financial advice, and it never tells you to buy or sell.")

bench_tk, bench = ("INDEX", "the demo index") if demo else benchmark_for(ticker)
try:
    with st.spinner(f"Loading {ticker}..."):
        prices = D["prices"][ticker] if demo else live_prices(ticker)
        market = D["market"] if demo else live_prices(bench_tk)
except Exception as e:  # noqa: BLE001
    st.error(f"Couldn't load prices for {ticker} ({e}). Check the ticker, wait a few minutes if Yahoo is "
             "limiting requests, or turn on Demo mode.")
    st.stop()
if len(prices) < 510:
    st.error(f"{ticker} has less than two years of price history, which this tool needs.")
    st.stop()

with st.spinner("Loading company facts..."):
    rates = D["rates"] if demo else maybe(live_rates, is_canadian(ticker))
    company = D["company"][ticker] if demo else maybe(live_company, ticker)
    earnings = D["earnings"][ticker] if demo else maybe(live_earnings, ticker)

asof, price = prices.index[-1], float(prices.iloc[-1])
rate, erp = rate_asof(rates, asof), erp_asof(asof)
beta_raw = raw_beta(prices, market)
beta = adjusted_beta(beta_raw)
cost_equity = capm(rate, beta, erp)
cur = (company or {}).get("currency") or ("CAD" if is_canadian(ticker) else "USD")
name = (company or {}).get("name") or ticker
next_e = None
if earnings is not None:
    upcoming = earnings.index[earnings.index > asof]
    next_e = upcoming[0] if len(upcoming) else None

# The range correction is only on after the 50-stock test has shown that it helps.
learned = st.session_state.get("learned", {}).get((demo, bench_tk), {})
scale = learned.get("scale", 1.0)


@st.cache_data(ttl=DAY, show_spinner=False)
def run_forecast(tk, day, h, exp_ret, k, _p, _m, _r, _e, _n):
    cfg = ModelConfig(n_sims=5000, expected_return=exp_ret, range_scale=k)
    return forecast(_p, _m, _p.index[-1], h, cfg, _r, _e, _n, seed=42, keep_paths=True)


def get_forecast(h, exp_ret=None):
    return run_forecast(ticker + str(demo), str(asof), h, exp_ret, scale, prices, market, rates, earnings, next_e)


# ================================================================== header and navigation

st.markdown(f"## {esc(name)}")
bits = [ticker, (company or {}).get("exchange"), (company or {}).get("industry"),
        f"{money(price, cur)} at the close on {asof:%b %d, %Y}"]
with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
    st.caption(esc("  ·  ".join(b for b in bits if b)), width="content")
    info("ticker")
if demo:
    st.warning("Demo mode: this company and all its numbers are made up.", icon=":material/science:")
if not demo and ticker in CROSS_LISTED:
    other = CROSS_LISTED[ticker]
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
        st.markdown(esc(f"Also trades as **{other}** in {'US' if is_canadian(ticker) else 'Canadian'} dollars. Same company, "
                        f"different currency. This page uses {cur} and compares with {bench}."), width="content")
        info("currency")

SECTIONS = ["Overview", "Financials", "Peers", "DCF", "Forecast & risk", "Backtest", "Assumptions", "Learn"]
section = st.segmented_control("Section", SECTIONS, default="Overview", required=True, key="section",
                               label_visibility="collapsed")
NO_FACTS = ("Yahoo didn't return company data just now. It often limits requests, so try again in a few minutes. "
            "The Forecast and Backtest sections only need prices and still work.")


# ================================================================== overview

def growth_chart(days, title):
    w = pd.concat([prices, market], axis=1, join="inner").dropna().iloc[-(days + 1):]
    g = w / w.iloc[0] * 10_000
    fig = go.Figure()
    for i, (n, c) in enumerate(((ticker, BLUE), (bench, ORANGE))):
        fig.add_trace(go.Scatter(x=g.index, y=g.iloc[:, i], name=n, line=dict(color=c, width=2),
                                 hovertemplate="$%{y:,.0f}"))
    show(style(fig, title, 340, "$,.0f"))
    return g


def overview():
    c = company
    if c:
        r1 = st.columns(4)
        stat(r1[0], "Share price", "price", money(price, cur),
             f"52-week range {money(c['low52'], cur)} to {money(c['high52'], cur)}" if ok(c["low52"]) else "")
        stat(r1[1], "Market cap", "market_cap", money(c["market_cap"], cur), "what the whole company costs",
             f"{money(price, cur)} × {c['shares'] / 1e9:.2f}B shares = {money(c['market_cap'], cur)}" if ok(c["shares"]) else None)
        stat(r1[2], "P/E ratio", "pe", times(c["pe"]), "price ÷ last 12 months of EPS",
             f"You'd pay about ${c['pe']:.0f} for each $1 {name} earned last year." if ok(c["pe"]) else
             "No P/E usually means the company lost money.")
        stat(r1[3], "Forward P/E", "fwd_pe", times(c["pe_fwd"]), "price ÷ expected EPS",
             (f"Forward is {'lower' if c['pe_fwd'] < c['pe'] else 'higher'} than trailing, so analysts expect earnings to "
              f"{'grow' if c['pe_fwd'] < c['pe'] else 'shrink'}.") if ok(c["pe"]) and ok(c["pe_fwd"]) else None)
        r2 = st.columns(4)
        stat(r2[0], "EPS", "eps", money(c["eps"], cur), "last 12 months")
        stat(r2[1], "Revenue growth", "rev_growth", pct(c["rev_growth"], sign=True), "latest quarter vs a year earlier")
        stat(r2[2], "Net profit margin", "margin", pct(c["net_margin"]), "of each $1 in sales",
             f"{name} keeps about {c['net_margin'] * 100:.0f} cents of each $1 in sales." if ok(c["net_margin"]) else None)
        stat(r2[3], "Dividend yield", "div_yield", pct(c["div_yield"]) if ok(c["div_yield"]) else "None", "per year")
    else:
        st.info(NO_FACTS)

    st.divider()
    label(f"Against simply holding {bench}", "benchmark", heading=True)
    span = st.segmented_control("Period", ["1 year", "2 years", "5 years"], default="2 years", required=True,
                                label_visibility="collapsed")
    g = growth_chart({"1 year": 252, "2 years": 504, "5 years": 1260}[span], f"What $10,000 became over {span}")
    a, b = g.iloc[-1, 0], g.iloc[-1, 1]
    st.markdown(esc(f"$10,000 in {ticker} became **${a:,.0f}**. In {bench} it became **${b:,.0f}**. "
                    f"Holding the index would have left you **${abs(a - b):,.0f} {'worse' if a > b else 'better'} off**."))
    read_this("both lines start at the same amount, so the gap at the end is what choosing this stock gained or cost. Dividends are included.")

    st.divider()
    left, right = st.columns(2, gap="large")
    with left:
        label("Earnings surprises", "surprise", heading=True)
        past = earnings.dropna(subset=["surprise_pct"]).tail(8) if earnings is not None and "surprise_pct" in earnings else None
        if past is None or past.empty:
            st.write("No earnings history available.")
        else:
            n = int((past["surprise_pct"] > 0).sum())
            st.markdown(f"Beat the estimate in **{n} of the last {len(past)}** reports.")
            x = [d.strftime("%b %Y") for d in past["report_date"]]
            fig = go.Figure(go.Bar(x=x, y=past["surprise_pct"], marker_color=[BLUE if v > 0 else ORANGE for v in past["surprise_pct"]],
                                   text=[f"{v:+.0f}%" for v in past["surprise_pct"]], textposition="outside", cliponaxis=False,
                                   hovertemplate="%{y:+.1f}% vs estimate<extra></extra>"))
            fig.update_yaxes(ticksuffix="%")
            show(style(fig, "EPS above or below the estimate", 280, legend=False))
            with st.expander("Estimate and actual for each report"):
                t = past[["eps_estimate", "eps_reported", "surprise_pct"]].iloc[::-1]
                t.index = x[::-1]
                st.dataframe(t.rename(columns={"eps_estimate": "Estimate", "eps_reported": "Actual", "surprise_pct": "Surprise %"})
                             .style.format("{:.2f}"), width="stretch")
            label("The estimate is an average of analysts' forecasts", "estimate")
            if next_e is not None:
                st.caption(f"Next report expected around {earnings.loc[next_e, 'report_date']:%b %d, %Y}. Listen for the company's own forecast.")
                label("Guidance often moves the price more than the results", "guidance")
    with right:
        label("What analysts say today", "ratings", heading=True)
        an = D["analyst"][ticker] if demo else (maybe(live_analyst, ticker) or {})
        rt = an.get("ratings")
        if rt and sum(rt.values()):
            names = {"strongBuy": "Strong buy", "buy": "Buy", "hold": "Hold", "sell": "Sell", "strongSell": "Strong sell"}
            fig = go.Figure(go.Bar(y=[names[k] for k in rt][::-1], x=list(rt.values())[::-1], orientation="h", marker_color=BLUE,
                                   text=list(rt.values())[::-1], textposition="outside", cliponaxis=False,
                                   hovertemplate="%{x} analysts<extra></extra>"))
            fig.update_xaxes(visible=False)
            show(style(fig, f"Ratings from {sum(rt.values())} analysts", 240, legend=False, ygrid=False))
        else:
            st.write("No ratings available.")
        tg = an.get("targets")
        if tg and tg.get("mean"):
            stat(st.container(), "Average price target", "target", money(tg["mean"], cur),
                 f"{pct(tg['mean'] / price - 1, sign=True)} from today. Range {money(tg.get('low'), cur)} to {money(tg.get('high'), cur)}")
        read_this("this is opinion, not data. It's here for context, and none of the tool's own calculations use ratings or targets.")


# ================================================================== financials

def financials():
    s = D["statements"][ticker] if demo else maybe(live_statements, ticker)
    if s is None:
        st.info(NO_FACTS)
        return
    fin = bool(company and dcf.is_financial(company))
    rc = (company or {}).get("report_currency") or cur
    label("Three-statement check", "checks", heading=True)
    st.caption(f"Fiscal year ending {s.columns[-1]:%b %Y}, reported in {rc}.")
    if fin:
        st.info("This is a bank or insurer. Debt and cash flow work differently there, so only the tie-out checks apply.")
    res = fundamentals.statement_checks(s, fin)
    cols = st.columns(2, gap="large")
    terms = {"Profit turns into cash": "cash_conv", "Can pay its interest": "interest_cov", "Debt is manageable": "net_debt"}
    for col, kind in zip(cols, dict.fromkeys(r["kind"] for r in res)):
        with col:
            st.markdown(f"**{kind}**")
            for r in (r for r in res if r["kind"] == kind):
                ic = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]",
                      "na": ":gray[:material/help:]"}[r["status"]]
                with st.container(gap="xxsmall"):
                    label(f"{ic} **{r['name']}**", terms.get(r["name"]))
                    st.caption(esc(r["text"]))
    st.caption("A warning isn't a verdict. It's a place to start reading the annual report.")
    r = fundamentals.ratios(s)
    yrs = [f"{d:%Y}" for d in s.columns]
    if not fin:
        st.divider()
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
                    fig.add_trace(go.Scatter(x=yrs, y=r.loc[key], name=key, mode="lines+markers",
                                             line=dict(color=col, width=2), marker=dict(size=8), hovertemplate="%{y:.1%}"))
            show(style(fig, "What's left of each $1 of sales", 320, ".0%"))
            read_this("steady or rising lines suggest the company can hold its prices and control its costs.")
        st.divider()
        label("Key ratios by year", None, heading=True)
        row = st.columns(5)
        for c, (t, k) in zip(row, (("ROIC", "roic"), ("Net debt / EBITDA", "net_debt"), ("Interest coverage", "interest_cov"),
                                   ("Free cash flow", "fcf"), ("Stock pay", "sbc"))):
            with c:
                label(t, k)
        show_r = r.copy().astype(object)
        for n in r.index:
            f = ((lambda v: money(v, rc)) if n == "Free cash flow" else (lambda v: f"{v / 1e9:.2f}B") if n == "Diluted shares"
                 else times if n in ("Cash conversion", "Interest coverage", "Net debt / EBITDA") else pct)
            show_r.loc[n] = [f(float(v)) if ok(float(v)) else "n/a" for v in r.loc[n]]
        show_r.columns = yrs
        st.dataframe(show_r.astype(str), width="stretch", height=460)


# ================================================================== peers

def load_peers(tks):
    out = []
    for t in tks:
        c = D["company"].get(t) if demo else maybe(live_company, t)
        if c:
            c = dict(c)
            fx = 1.0 if demo else live_fx(c["currency"], cur)
            c["cap_common"] = c["market_cap"] * fx
            out.append(c)
    return out


def peers_section():
    if not company:
        st.info(NO_FACTS)
        return
    label("Next to its competitors", "peers", heading=True)
    default = D["peers"][ticker] if demo else PEERS.get(ticker, [])
    txt = st.text_input("Peers (edit these: choosing them is part of the analysis)", ", ".join(default[:4]), key=f"keep_peers_{ticker}")
    tks = [t.strip().upper() for t in txt.split(",") if t.strip() and t.strip().upper() != ticker][:6]
    if not tks:
        st.write("Type a few competitors' tickers above, separated by commas.")
        return
    with st.spinner("Loading peers..."):
        ps = load_peers(tks)
    missing = set(tks) - {p["ticker"] for p in ps}
    if missing:
        st.caption(f"No data for {', '.join(sorted(missing))}.")
    if not ps:
        st.info(NO_FACTS)
        return
    df = comps.peer_table(company, ps)
    med = comps.peer_medians(df)
    for line in comps.reading(df):
        st.markdown(f"- {line}")
    row = st.columns(5)
    for c, (t, k) in zip(row, (("P/E", "pe"), ("Forward P/E", "fwd_pe"), ("EV/EBITDA", "ev_ebitda"),
                               ("Revenue growth", "rev_growth"), ("Margins", "margin"))):
        with c:
            label(t, k)
    disp = pd.DataFrame(index=[*df.index, "Peer median"])
    disp["Name"] = [*df["Name"], ""]
    disp["Market cap"] = [*(money(float(v), cur) for v in df["Market cap"]), ""]
    for lab, (_, kind, _) in comps.COLUMNS.items():
        f = times if kind == "x" else pct
        disp[lab] = [f(float(v)) for v in [*df[lab], med[lab]]]
    st.dataframe(disp.style.apply(lambda r: ["font-weight:600; background-color:#e9f1fc" if r.name == ticker else
                                             "font-weight:600; background-color:#f4f6f8" if r.name == "Peer median" else ""] * len(r), axis=1),
                 width="stretch")
    st.caption(f"Market caps converted to {cur}. The median leaves this company out. n/a on a multiple usually means the company lost money.")

    c1, c2 = st.columns(2, gap="large")
    for col, lab, fmt in ((c1, "Forward P/E", "%{y:.1f}x"), (c2, "Operating margin", "%{y:.1%}")):
        d = df[lab].dropna()
        if len(d) < 2:
            continue
        with col:
            fig = go.Figure(go.Bar(x=d.index, y=d.values, marker_color=[BLUE if t == ticker else "#b9c0c8" for t in d.index],
                                   text=[times(v) if "P/E" in lab else pct(v, 0) for v in d], textposition="outside", cliponaxis=False,
                                   hovertemplate=fmt + "<extra></extra>", width=0.55))
            if ok(float(med[lab])):
                fig.add_hline(y=med[lab], line=dict(color=MUTED, dash="dot", width=1.5))
            mv = times(float(med[lab])) if "P/E" in lab else pct(float(med[lab]), 0)
            show(style(fig, f"{lab} (dotted line: peer median, {mv})", 300, ".0%" if "margin" in lab else None, legend=False))
    imp = comps.implied_prices(company, med)
    if imp and company["currency"] == company["report_currency"]:
        st.markdown(esc("**If the market priced it like its peers:** " + ", ".join(
            f"at the median {k.replace('Forward', 'forward')} a share would be {money(v, cur)} ({pct(v / price - 1, 0, True)})" for k, v in imp.items()) + "."))
        read_this("this is a comparison, not a target. A company growing faster than its peers usually deserves a higher multiple.")


# ================================================================== DCF

def value_ranges(rows):
    """'Football field': every valuation method as a range against today's price."""
    fig = go.Figure()
    for n, lo, hi in rows[::-1]:
        fig.add_trace(go.Bar(y=[n], x=[hi - lo], base=[lo], orientation="h", marker_color=BLUE, width=0.42, showlegend=False,
                             text=[f"{money(lo, cur)} to {money(hi, cur)}"], textposition="outside", textfont_color=MUTED, cliponaxis=False,
                             hovertemplate=f"{money(lo, cur)} to {money(hi, cur)}<extra>{n}</extra>"))
    fig.add_vline(x=price, line=dict(color=INK, width=1.5, dash="dash"), annotation_text=f"Price {money(price, cur)}", annotation_position="top")
    top = max(r[2] for r in rows)
    fig.update_xaxes(range=[0, max(top, price) * 1.32], tickprefix=ui.SYMBOL.get(cur, ""))
    fig = style(fig, "", 110 + 52 * len(rows), legend=False, ygrid=False)
    fig.update_layout(hovermode="closest", margin=dict(t=34))
    show(fig)


def dcf_bank(s):
    st.info("Banks and insurers get a different model here. Debt is their raw material, so free cash flow and WACC don't describe them.")
    label("Excess return model", "book", heading=True)
    fx = 1.0 if demo else live_fx(company["report_currency"], cur)
    eq = s.loc["equity"]
    pref = s.loc["preferred"].iloc[-1]
    bv = float(eq.iloc[-1] - (pref if ok(float(pref)) else 0)) / company["shares"] * fx
    roe0 = float(np.clip(s.loc["net_income"].iloc[-1] / eq.iloc[-2:].mean(), 0.0, 0.35))
    pay0 = float(np.clip(company["payout"], 0, 1)) if ok(company["payout"]) else 0.35
    c = st.columns(3)
    with c[0]:
        roe = st.slider("Return on equity", 0.0, 35.0, round(roe0 * 100, 1), 0.5, format="%.1f%%", key=f"keep_roe_{ticker}") / 100
    with c[1]:
        pay = st.slider("Share of profit paid out", 0.0, 100.0, round(pay0 * 100), 5.0, format="%.0f%%", key=f"keep_pay_{ticker}") / 100
    with c[2]:
        ke = st.slider("Return shareholders require", 5.0, 16.0, round(cost_equity * 100, 1), 0.1, format="%.1f%%", key=f"keep_ke_{ticker}") / 100
    v = dcf.excess_return_value(bv, roe, pay, ke)
    r = st.columns(3)
    stat(r[0], "Estimated value per share", "intrinsic", money(v["per_share"], cur), f"{pct(v['per_share'] / price - 1, 0, True)} vs today's price")
    stat(r[1], "Book value per share", None, money(bv, cur), f"price is {price / bv:.1f}x book" if bv > 0 else "")
    stat(r[2], "Return above the requirement", None, f"{(roe - ke) * 100:+.1f} pts", "fades to zero over 10 years")
    xs = [ke - .01, ke - .005, ke, ke + .005, ke + .01]
    ys = [roe - .04, roe - .02, roe, roe + .02, roe + .04]
    t = pd.DataFrame([[dcf.excess_return_value(bv, y, pay, x)["per_share"] for x in xs] for y in ys], index=ys, columns=xs)
    label("How much the answer moves", "sensitivity", heading=True)
    sens_table(t, "Return on equity (down) and required return (across)")
    with st.expander("Year by year"):
        st.dataframe(v["table"].style.format({"ROE": "{:.1%}", "Book value/share": "{:.2f}", "Excess profit/share": "{:.2f}", "Present value": "{:.2f}"}), width="stretch")


def sens_table(t, caption):
    d = t.copy()
    d.index, d.columns = [f"{v:.1%}" for v in t.index], [f"{v:.1%}" for v in t.columns]

    def paint(v):
        if not ok(float(v)):
            return ""
        x = max(-1, min(1, (v / price - 1) / 0.5))
        rgb = (37, 125, 224) if x > 0 else (236, 70, 71)
        return f"background-color: rgba({rgb[0]},{rgb[1]},{rgb[2]},{abs(x) * 0.35:.2f})"
    st.caption(f"{caption}. Blue is above today's price, red is below.")
    st.dataframe(d.style.map(paint).format(lambda v: money(float(v), cur)), width="stretch")


def dcf_section():
    s = D["statements"][ticker] if demo else maybe(live_statements, ticker)
    if not company or s is None:
        st.info(NO_FACTS)
        return
    if not ok(company["shares"]) or not ok(company["market_cap"]):
        st.info("Yahoo didn't return a share count, so value per share can't be worked out.")
        return
    if dcf.is_financial(company):
        dcf_bank(s)
        return
    fx = 1.0 if demo else live_fx(company["report_currency"], cur)
    if not ok(fx):
        st.error(f"This company reports in {company['report_currency']} but trades in {cur}, and the exchange rate didn't load. "
                 "Stopping here, because mixing currencies would give a wrong value.")
        return
    an = D["analyst"][ticker] if demo else (maybe(live_analyst, ticker) or {})
    base, w, notes = dcf.default_inputs(s, company, cost_equity, rate, an.get("growth", float("nan")), fx)

    label("What is it worth?", "intrinsic", heading=True)
    st.markdown("Move the three sliders. Each starts from the company's own numbers.")
    K = f"{ticker}_{demo}"
    c = st.columns(3, gap="large")
    with c[0]:
        label("Revenue growth, years 1 to 5", "rev_growth")
        g = st.slider("Growth", -10.0, 40.0, round(base.growth * 100, 1), 0.5, format="%.1f%%", key=f"keep_g_{K}", label_visibility="collapsed")
        st.caption(f"Starts at {notes['growth']}. Past growth: {pct(notes['cagr'])} a year.")
    with c[1]:
        label("Operating margin by year 5", "margin")
        m = st.slider("Margin", -10.0, 75.0, round(base.margin_target * 100, 1), 0.5, format="%.1f%%", key=f"keep_m_{K}", label_visibility="collapsed")
        st.caption(f"Starts at the {notes['margin']}. Latest: {pct(base.margin_now)}.")
    with c[2]:
        label("Discount rate (WACC)", "wacc")
        d = st.slider("WACC", 4.0, 18.0, round(base.wacc * 100, 1), 0.1, format="%.1f%%", key=f"keep_w_{K}", label_visibility="collapsed")
        st.caption(f"{w['equity_weight']:.0%} equity at {pct(w['cost_equity'])}, {1 - w['equity_weight']:.0%} debt at {pct(w['cost_debt'])} before tax.")
    with st.expander("More assumptions"):
        a = st.columns(3)
        tg = a[0].slider("Growth after year 10", 0.0, 4.0, round(base.terminal_growth * 100, 1), 0.1, format="%.1f%%", key=f"keep_tg_{K}",
                         help="Above about the bond yield, the company would eventually outgrow the whole economy.")
        s2c = a[1].slider("Sales gained per $1 reinvested".replace("$", "\\$"), 0.3, 5.0, round(base.sales_to_capital, 1), 0.1, key=f"keep_s_{K}",
                          help="Higher means growth needs less investment.")
        roic = a[2].slider("Return on new investment after year 10", 5.0, 40.0, round(base.terminal_roic * 100, 1), 0.5, format="%.1f%%", key=f"keep_r_{K}")
    i = dcf.replace(base, growth=g / 100, margin_target=m / 100, wacc=d / 100, terminal_growth=tg / 100, sales_to_capital=s2c, terminal_roic=roic / 100)
    try:
        v = dcf.value(i)
    except ValueError as e:
        st.error(str(e))
        return
    ps = v["per_share"]
    r = st.columns(4)
    stat(r[0], "Estimated value per share", "intrinsic", money(ps, cur), f"today's price is {money(price, cur)}")
    stat(r[1], "Margin of safety", "mos", pct(1 - price / ps, 0, True) if ps > 0 else "n/a",
         "the price is below the estimate" if ps > price else "the price is above the estimate")
    stat(r[2], "From terminal value", "terminal", pct(v["terminal_share"], 0), "of the business value")
    ig = dcf.implied_growth(i, price)
    stat(r[3], "Growth the price assumes", "reverse_dcf", pct(ig), "a year for 5 years, at your margin and rate",
         f"To justify {money(price, cur)}, revenue has to grow {pct(ig)} a year. It grew {pct(notes['cagr'])} a year recently." if ok(ig) else None)
    if ps == 0:
        st.warning("The estimate is zero because these assumptions never produce enough cash to cover the debt.")
    if ok(v["terminal_share"]) and v["terminal_share"] > 0.75:
        st.warning(f"{v['terminal_share']:.0%} of this value comes from after year 10, so treat it as very rough.")
    if ok(v["exit_ev_ebit"]):
        st.caption(f"Sense check: the terminal value works out to {v['exit_ev_ebit']:.0f} times year-10 operating profit. "
                   "Compare that with what mature companies in the industry sell for today.")

    st.divider()
    label("Every method on one chart", "target", heading=True)
    sc = dcf.scenarios(i)
    rows = []
    if len(sc) == 3:
        rows.append(("DCF, bear to bull", sc["Bear"]["per_share"], sc["Bull"]["per_share"]))
    if company["currency"] == company["report_currency"]:
        pk = D["peers"][ticker] if demo else PEERS.get(ticker, [])
        ps_ = load_peers(pk[:4])
        if len(ps_) >= 2:
            t = comps.peer_table(company, ps_).iloc[1:]
            q = t["Forward P/E"].dropna()
            if len(q) >= 2 and ok(company["eps_fwd"]) and company["eps_fwd"] > 0:
                rows.append(("Peers' forward P/E", float(q.min() * company["eps_fwd"]), float(q.max() * company["eps_fwd"])))
    tgts = an.get("targets") or {}
    if tgts.get("low") and tgts.get("high"):
        rows.append(("Analyst targets", tgts["low"], tgts["high"]))
    f = get_forecast(252)
    rows.append(("Simulated price in 1 year", price * np.exp(f["q10"]), price * np.exp(f["q90"])))
    rows.append(("52-week trading range", float(prices.iloc[-252:].min()), float(prices.iloc[-252:].max())))
    value_ranges(rows)
    read_this("bankers call this a football field. When the methods overlap, the estimate is sturdier. When they don't, find out which assumption disagrees.")
    if len(sc) == 3:
        st.dataframe(pd.DataFrame({n: {"Growth": pct(x["inputs"].growth), "Margin by year 5": pct(x["inputs"].margin_target),
                                       "Discount rate": pct(x["inputs"].wacc), "Value per share": money(x["per_share"], cur),
                                       "Against today's price": pct(x["per_share"] / price - 1, 0, True)} for n, x in sc.items()}), width="stretch")

    st.divider()
    label("How much the answer moves", "sensitivity", heading=True)
    t1, t2 = st.columns(2, gap="large")
    with t1:
        sens_table(dcf.grid(i, "wacc", [i.wacc + x for x in (-.01, -.005, 0, .005, .01)], "terminal_growth",
                            [max(0, i.terminal_growth + x) for x in (-.01, -.005, 0, .005, .01)] if i.terminal_growth >= .01
                            else [i.terminal_growth + x for x in (0, .005, .01, .015, .02)]),
                   "Long-term growth (down) and discount rate (across)")
    with t2:
        sens_table(dcf.grid(i, "margin_target", [i.margin_target + x for x in (-.04, -.02, 0, .02, .04)], "growth",
                            [i.growth + x for x in (-.04, -.02, 0, .02, .04)]), "Revenue growth (down) and margin (across)")
    with st.expander("The full calculation, year by year"):
        rc = company["report_currency"]
        tb = v["table"].copy()
        st.dataframe(tb.style.format({c: "{:.1%}" for c in ("Growth", "Operating margin")} | {"Discount factor": "{:.3f}"}
                                     | {c: (lambda x: money(x, rc)) for c in ("Revenue", "After-tax profit", "Reinvestment", "Free cash flow", "Present value")}),
                     width="stretch")
        st.markdown(esc(f"Ten years of cash {money(v['pv_fcf'], rc)} + terminal value {money(v['pv_terminal'], rc)} = business value "
                        f"{money(v['enterprise'], rc)}. Minus debt and other claims {money(i.debt + i.minority, rc)}, plus cash {money(i.cash, rc)} "
                        f"= {money(v['equity'], rc)} for shareholders, over {i.shares / 1e9:.2f}B shares."
                        + (f" Converted at {fx:.4f} {cur} per {rc}." if fx != 1 else "")))
        label("What free cash flow means", "fcf")


# ================================================================== forecast and risk

def forecast_section():
    label(f"Where could the price be in {h_name}?", "monte_carlo", heading=True)
    override = None
    with st.expander("Change the expected return"):
        if st.checkbox("Use my own number instead of the CAPM one", key="keep_own"):
            override = st.slider("Expected return per year", -20.0, 40.0, round(cost_equity * 100, 1), 0.5, format="%.1f%%", key="keep_er") / 100
            st.caption("Try your optimistic guess. Over a month the range barely moves, because short-term volatility swamps the average.")
    f = get_forecast(horizon, override)
    lo, mid, hi = (price * np.exp(f[q]) for q in ("q10", "q50", "q90"))
    st.markdown(esc(f"### 80% range: {money(lo, cur)} to {money(hi, cur)}"))
    r = st.columns(4)
    stat(r[0], "Range", "pct_range", f"{pct(lo / price - 1, 0, True)} to {pct(hi / price - 1, 0, True)}", "10th to 90th percentile")
    stat(r[1], "Median outcome", "median", money(mid, cur), f"{pct(mid / price - 1, sign=True)}, not a target")
    stat(r[2], "Chance of ending higher", "monte_carlo", pct(f["prob_up"], 0), "of simulated futures")
    stat(r[3], "Volatility now", "garch", pct(f["vol_now"], 0), f"a year. Its 3-year average is {pct(f['vol_long'], 0)}",
         f"{ticker} is {'calmer' if f['vol_now'] < f['vol_long'] * .95 else 'wilder' if f['vol_now'] > f['vol_long'] * 1.05 else 'about as bumpy'} "
         f"{'than' if abs(f['vol_now'] / f['vol_long'] - 1) > .05 else 'as'} usual.")
    P = f["paths"]
    future = pd.bdate_range(asof, periods=horizon + 1)
    q = {k: np.percentile(P, k, axis=0) for k in (10, 25, 50, 75, 90)}
    hist = prices.iloc[-max(126, horizon):]
    fig = go.Figure()
    for a, b, op, n in ((10, 90, .16, "80% range"), (25, 75, .30, "Middle half")):
        fig.add_trace(go.Scatter(x=future, y=q[b], line_width=0, showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=future, y=q[a], fill="tonexty", line_width=0, fillcolor=f"rgba(37,125,224,{op})", name=n, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=hist.index, y=hist, name="Past price", line=dict(color=INK, width=2), hovertemplate="$%{y:,.2f}"))
    fig.add_trace(go.Scatter(x=future, y=q[50], name="Median", line=dict(color=BLUE, width=2, dash="dash"), hovertemplate="$%{y:,.2f}",
                             customdata=np.c_[q[10], q[90]]))
    if f["earnings_steps"]:
        for e in f["earnings_steps"]:
            fig.add_vline(x=future[min(e, horizon)], line=dict(color=MUTED, dash="dot", width=1))
        fig.add_annotation(x=future[min(f["earnings_steps"][0], horizon)], y=1, yref="paper", text="earnings", showarrow=False,
                           xanchor="left", xshift=4, font=dict(color=MUTED, size=11))
    show(style(fig, "5,000 simulated futures, summarised", 400, "$,.0f"))
    read_this("the shaded area is where 80% of simulated prices ended up. One in five lands outside it. The Backtest section checks whether that promise holds.")
    if scale != 1.0:
        st.success(f"The range includes a correction of {scale:.2f}x, learned from past misses and checked on newer data.")
    if f["earnings_steps"]:
        st.caption(f"The window includes {len(f['earnings_steps'])} expected earnings report{'s' if len(f['earnings_steps']) > 1 else ''}. On past report days this stock has moved about "
                   f"{f['earnings_mult']:.1f} times its normal amount, and the simulation allows for that.")

    st.divider()
    label("What could go wrong", "var", heading=True)
    end = np.expm1(f["endings"])
    r = st.columns(4)
    stat(r[0], "Value at risk, 95%", "var", f"-{pct(max(risk.value_at_risk(end), 0))}", f"or worse, 1 time in 20 over {h_name}",
         f"On $10,000, that's a loss of ${max(risk.value_at_risk(end), 0) * 10_000:,.0f} or more.")
    stat(r[1], "Expected shortfall", "cvar", f"-{pct(max(risk.conditional_var(end), 0))}", "average of the worst 5%")
    stat(r[2], "Beta", "beta", f"{beta:.2f}", f"against {bench}. Unadjusted: {beta_raw:.2f}",
         f"If {bench} falls 10%, {ticker} tends to fall about {beta * 10:.0f}%.")
    five = prices.iloc[-1260:]
    stat(r[3], "Worst drop, 5 years", "drawdown", f"-{pct(risk.max_drawdown(five), 0)}", "from a high to a later low",
         f"Recovering from that takes a {pct(1 / (1 - risk.max_drawdown(five)) - 1, 0)} gain.")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        dd = risk.drawdown_series(five)
        fig = go.Figure(go.Scatter(x=dd.index, y=dd, fill="tozeroy", line=dict(color=BLUE, width=1.5), fillcolor="rgba(37,125,224,.15)",
                                   hovertemplate="%{y:.1%}<extra></extra>"))
        show(style(fig, "How far below its last high", 300, ".0%", legend=False))
        read_this("0% means a new high. The deep stretches are what an owner had to sit through.")
    with c2:
        label("If a past crash happened again", "stress")
        st.dataframe(pd.DataFrame({"S&P 500": [pct(v, 0) for v in risk.STRESS.values()],
                                   "This stock": [pct(max(v * beta, -1), 0) for v in risk.STRESS.values()]}, index=list(risk.STRESS)), width="stretch")
        st.caption("The stock column is rough: beta times the index's fall, price only. Real falls vary a lot.")


# ================================================================== backtest

@st.cache_data(ttl=DAY, show_spinner=False)
def one_stock_test(tk, day, h, _p, _m, _e, _r):
    return bt.backtest({tk: _p}, _m, h, 1260, {tk: _e}, _r)


@st.cache_data(ttl=DAY, show_spinner=False)
def universe_test(is_demo, day, h):
    bar = st.progress(0.0, text="Loading 50 stocks...")
    if is_demo:
        px, em, m, r = D["prices"], D["earnings"], D["market"], D["rates"]
    else:
        px, m, r = live_many(tuple(TOP_50)), live_prices("SPY"), maybe(live_rates, False)
        em = {}
        for k, t in enumerate(px):
            em[t] = maybe(live_earnings, t)
            bar.progress((k + 1) / len(px) / 2, text=f"Loading earnings dates: {t}")
    df = bt.backtest(px, m, h, 1260, em, r, progress=lambda f, t: bar.progress(0.5 + f / 2, text=f"Testing {t}"))
    bar.empty()
    return df


def backtest_section():
    label(f"1. Against holding {bench}", "benchmark", heading=True)
    vi = bt.versus_index(prices, market, rates)
    d = vi.set_index("Period")
    st.dataframe(d.style.format({c: "{:.2f}" if "Sharpe" in c else (lambda v: f"{v * 100:+.1f} pts") if c == "Difference" else "{:+.1%}" for c in d}), width="stretch")
    row = st.columns(4)
    for c, (t, k) in zip(row, (("Returns", "total_return"), ("Worst drop", "drawdown"), ("Sharpe", "sharpe"), ("Alpha", "alpha"))):
        with c:
            label(t, k)
    w = pd.concat([prices, market], axis=1, join="inner").dropna().iloc[-1261:]
    at = risk.attribution(w.iloc[:, 0], w.iloc[:, 1], float(rates.loc[w.index[0]:].mean()) if rates is not None and len(rates.loc[w.index[0]:]) else rate)
    st.markdown(f"**Where the return came from** (average per year, last {at['weeks'] / 52:.0f} years): {pct(at['from_cash'])} is what a safe bond paid, "
                f"{pct(at['from_market'], sign=True)} came from moving with the market (beta {at['beta']:.2f}), and "
                f"{pct(at['alpha'], sign=True)} was the stock's own. That last part is "
                + ("**larger than luck alone would usually explain**" if abs(at["alpha_t"]) >= 2 else "**not distinguishable from luck**")
                + f" (t-stat {at['alpha_t']:.1f}). The market explains {at['r2']:.0%} of its ups and downs.")

    st.divider()
    label("2. Time machine", "lookahead", heading=True)
    st.markdown("The range this tool would have given for today's price, using only what was known on each date.")
    tm = bt.time_machine(prices, market, rates, earnings)
    fig = go.Figure()
    for _, x in tm.iterrows():
        fig.add_trace(go.Scatter(x=[x["Range low"], x["Range high"]], y=[x["When"]] * 2, mode="lines", line=dict(color="#9dc8f7", width=12),
                                 name="80% range", legendgroup="r", showlegend=bool(_ == 0), hovertemplate="$%{x:,.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=tm["Price then"], y=tm["When"], mode="markers", name="Price then",
                             marker=dict(size=11, color="white", line=dict(color=INK, width=2)), hovertemplate="then $%{x:,.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=tm["Price now"], y=tm["When"], mode="markers", name="Price now", marker=dict(size=12, color=ORANGE, symbol="diamond"),
                             hovertemplate="now $%{x:,.2f}<extra></extra>"))
    fig = style(fig, "", 250, xfmt="$,.0f")
    fig.update_layout(hovermode="closest", margin=dict(t=44))
    fig.update_yaxes(range=[-0.6, len(tm) - 0.4])
    show(fig)
    tt = tm.assign(Date=tm["Date"].dt.strftime("%b %d, %Y"), **{"Inside range": np.where(tm["Inside range"], "Yes", "No")}).set_index("When")
    st.dataframe(tt.style.format({c: "{:,.2f}" for c in ("Price then", "Range low", "Range middle", "Range high", "Price now")}
                                 | {"Stock return": "{:+.1%}", "Index return": "{:+.1%}"}), width="stretch")
    st.caption("Past prices are adjusted for later splits and dividends, so they can differ from what the screen showed at the time. "
               "Three dates is a story, not evidence. The accuracy score below is the evidence.")

    st.divider()
    label("3. Accuracy score", "accuracy", heading=True)
    c1, c2 = st.columns([3, 2])
    scope = c1.radio("Test on", ["This stock", "All 50 stocks"], horizontal=True)
    hh = {"1 month": 21, "3 months": 63}[c2.radio("How far ahead", ["1 month", "3 months"], horizontal=True)]
    many = scope != "This stock"
    if many and not demo and is_canadian(ticker):
        st.caption("The 50-stock list is US companies, so this test uses the S&P 500.")
    if many:
        key = (demo, hh)
        if st.button("Run the 50-stock test", type="primary"):
            st.session_state["ran50"] = st.session_state.get("ran50", set()) | {key}
        if key not in st.session_state.get("ran50", set()):
            st.info("Tests every stock once per period over 5 years. The first run downloads data for a few minutes, then it's saved for a day.")
            return
        df = universe_test(demo, str(asof), hh)
    else:
        with st.spinner("Testing..."):
            df = one_stock_test(ticker, str(asof), hh, prices, market, earnings, rates)
    if df.empty or df["asof"].nunique() < 8:
        st.warning("Not enough history to test.")
        return
    new, old = bt.score_range(df), bt.score_range(df, "tb")
    st.markdown(f"### The price landed inside the 80% range {new['coverage']:.0%} of the time")
    lo, hi = new["ci"]
    verdict = ("That's consistent with the 80% it promises." if lo <= 0.8 <= hi else
               "That's below the 80% it promises: the range is too narrow, so real risk is higher than shown." if hi < 0.8 else
               "That's above 80%: the range is wider than it needs to be.")
    st.markdown(f"{verdict} Based on {new['n']:,} forecasts on {new['dates']} dates over about 5 years.")
    r = st.columns(4)
    stat(r[0], "Allowing for luck", "ci", f"{lo:.0%} to {hi:.0%}", "95% confidence interval")
    stat(r[1], "Fell below the range", "pct_range", pct(new["below"], 0), "should be 10%")
    stat(r[2], "Rose above the range", "pct_range", pct(new["above"], 0), "should be 10%")
    better = 1 - new["score"] / old["score"]
    stat(r[3], "Against the old formula", "range_score", f"{abs(better):.0%} {'better' if better > 0 else 'worse'}",
         f"range score; the old one caught {old['coverage']:.0%}",
         "The old formula is the textbook one: flat volatility and a bell curve, drifting at the stock's past return.")
    if not many:
        fig = go.Figure()
        d = df.sort_values("end")
        fig.add_trace(go.Bar(x=d["end"], y=np.expm1(d["q90"]) - np.expm1(d["q10"]), base=np.expm1(d["q10"]), marker_color="#cce3fd",
                             name="80% range", hovertemplate="%{base:.1%} to %{customdata:.1%}", customdata=np.expm1(d["q90"])))
        for flag, n, c, sy in ((1, "Landed inside", BLUE, "circle"), (0, "Missed", ORANGE, "x")):
            q = d[d["inside"] == flag]
            fig.add_trace(go.Scatter(x=q["end"], y=np.expm1(q["actual"]), mode="markers", name=n,
                                     marker=dict(size=8, color=c, symbol=sy), hovertemplate="%{y:+.1%}"))
        show(style(fig, "Every forecast and what happened", 360, "+.0%"))
        read_this("each bar is a range given at the time and the mark is what really happened. Notice the bars widen after rough patches.")
        if new["n"] < 100:
            st.caption(f"{new['n']} tests of one stock is a small sample. Run all 50 for a sturdier score.")
    else:
        cc = bt.coverage_curve(df)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect", line=dict(color=MUTED, dash="dot", width=1.5), hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=cc["promised"], y=cc["actual"], mode="lines+markers", name="This tool", line=dict(color=BLUE, width=2),
                                 marker=dict(size=9), hovertemplate="caught %{y:.0%}"))
        fig.update_xaxes(title="Range promised", range=[0.1, 1])
        fig.update_yaxes(title="Actually caught", range=[0.1, 1.02])
        show(style(fig, "Does every range keep its promise?", 360, ".0%", ".0%"))
        read_this("on the dotted line, a 50% range catches 50% and a 90% range catches 90%. Below the line means overconfident.")

    st.divider()
    label("4. Where the assumptions break", "volatility", heading=True)
    ws = learn.weak_spots(df, 20 if many else 8)
    if len(ws):
        worst = ws.loc[ws["Landed inside"].idxmin()]
        st.markdown(f"Weakest condition: **{worst['Condition'].lower()}**, where {worst['Landed inside']:.0%} landed inside ({int(worst['Tests'])} tests).")
        st.dataframe(ws.set_index("Condition").style.format({"Landed inside": "{:.0%}", "Fell below": "{:.0%}", "Rose above": "{:.0%}"}), width="stretch",
                     height=35 * (len(ws) + 1) + 3)

    st.divider()
    label("5. Learning from wrong calls", "oos", heading=True)
    if not many:
        st.info("Choose **All 50 stocks** above. One stock doesn't have enough past calls to learn anything reliable.")
        return
    try:
        lr = learn.learn_range(df)
        lc = learn.learn_calls(df, hh)
    except ValueError as e:
        st.info(f"Skipped: {e}.")
        return
    st.markdown(f"It learns from tests up to **{lr['train']['end'].max():%b %Y}**, then gets judged on tests from "
                f"**{lr['test']['asof'].min():%b %Y}** onward, which it has never seen.")
    b, a = lr["before"], lr["after"]
    st.markdown(f"**Range width.** Older misses suggested making the range {lr['scale_tested']:.2f}x as wide. On the newer data, accuracy went from "
                f"{b['coverage']:.0%} to {a['coverage']:.0%}, and the range score went from {b['score']:.3f} to {a['score']:.3f} (lower is better).")
    store = st.session_state.setdefault("learned", {})
    k50 = (demo, "INDEX" if demo else "SPY")
    if hh == 21:
        store[k50] = {"scale": lr["scale_today"]}
    if lr["helped"]:
        st.success(f"It helped on data it hadn't seen, so Forecast & risk now uses a {lr['scale_today']:.2f}x correction." if hh == 21 else
                   "It helped on data it hadn't seen. (The forecast uses the correction from the 1-month test, which has the most data.)")
    else:
        st.info("It didn't clearly help on data it hadn't seen, so the forecast stays as it was. That's the test doing its job.")
    st.markdown(f"**Who beats the index?** Over {lc['n']:,} newer calls, {lc['base']:.0%} of stocks beat it. A fixed rule (\"past winners keep winning\") was right "
                f"**{lc['rule']['accuracy']:.0%}** of the time. After learning from past mistakes: **{lc['learned']['accuracy']:.0%}** "
                f"(95% interval {lc['learned']['ci'][0]:.0%} to {lc['learned']['ci'][1]:.0%}). "
                + ("The interval sits above 50%, which is unusual. Look for a flaw before believing it." if lc["learned"]["ci"][0] > 0.5 else
                   "That can't be told apart from a coin flip."))
    pf = lc["portfolio"]
    gr = pf["growth"] * 10_000
    fig = go.Figure()
    for n, nm, c in (("Calls", "Stocks it picked", BLUE), ("Index", "Index", ORANGE), ("All stocks", "All 50 equally", AQUA)):
        fig.add_trace(go.Scatter(x=gr.index, y=gr[n], name=nm, line=dict(color=c, width=2), hovertemplate="$%{y:,.0f}"))
    show(style(fig, "$10,000 following its picks, newer data only, after 0.1% trading costs", 340, "$,.0f"))
    st.dataframe(pf["stats"].rename(index={"Calls": "Stocks it picked", "All stocks": "All 50 equally"}).style.format({"Return per year": "{:+.1%}", "Volatility": "{:.1%}", "Worst drop": "{:.1%}"}), width="stretch")
    label("Why \"All 50 equally\" is the fairer comparison", "survivor")
    st.markdown(f"Against owning all 50, its picks have a t-stat of {pf['t_vs_all']:.1f} over {pf['periods']} periods. Below about 2, assume luck.")
    with st.expander("What it learned"):
        st.dataframe(lc["weights"].rename("Weight").to_frame().style.format("{:+.2f}"), width="stretch")
        st.caption("Positive means that a higher value made beating the index more likely in the older data. Weights this small are mostly noise.")
    label("Why it can look clever on old data and fail on new", "overfit")


# ================================================================== assumptions

def assumptions_section():
    f = get_forecast(horizon)
    label("What this tool assumes", "exp_return", heading=True)
    src = "Bank of Canada" if is_canadian(ticker) else "Yahoo Finance (10-year Treasury)"
    if rates is None:
        src = "Fallback value, because the live yield didn't load"
    rows = [
        ("Expected return", pct(f["expected_return"]) + " a year", "Bond yield + beta × equity risk premium (CAPM)", "Past returns are a poor guide. A stock that doubled isn't due to double again."),
        ("Risk-free rate", pct(rate, 2), "Demo value" if demo else src, "What you'd earn without taking stock market risk."),
        ("Equity risk premium", pct(erp, 2), "Damodaran, NYU Stern, latest entry in market.py", "A published estimate, not a personal guess."),
        ("Beta", f"{beta:.2f}", f"2 years of weekly returns vs {bench} ({beta_raw:.2f}), nudged toward 1", "Raw betas are noisy and tend to drift toward 1."),
        ("Volatility", f"{pct(f['vol_now'], 0)} now, {pct(f['vol_long'], 0)} long run", "GARCH(1,1) on daily returns", "Markets have calm and wild spells."),
        ("Period used", f"{f['window_start']:%b %Y} to {f['asof']:%b %Y}", "Daily closes, adjusted for splits and dividends", "Long enough for good and bad stretches, recent enough to matter."),
        ("Size of shocks", "Redrawn from this stock's own past", "Filtered historical simulation", "Real moves have more extremes than a bell curve."),
        ("Earnings days", f"{f['earnings_mult']:.1f}x a normal day", "How it moved on past report days", "Jumps are predictable in timing, if not direction."),
        ("Range correction", f"{scale:.2f}x", "Learned in Backtest, part 5" if scale != 1 else "None in use", "Only switched on if it helped on unseen data."),
    ]
    st.table(pd.DataFrame(rows, columns=["Assumption", "Value", "Where it comes from", "Why"]).set_index("Assumption"))
    row = st.columns(5)
    for c, (t, k) in zip(row, (("Risk-free rate", "rf"), ("Risk premium", "erp"), ("Beta", "beta"), ("Volatility", "volatility"), ("GARCH", "garch"))):
        with c:
            label(t, k)
    st.markdown(f"**How much it matters:** adding 5 points to the expected return moves the middle of the {h_name.rstrip("s").replace(" ", "-")} range by about "
                f"{0.05 * horizon / 252:.1%}. The range itself spans {np.expm1(f['q90']) - np.expm1(f['q10']):.0%}. Volatility does most of the work.")
    st.divider()
    label("What it can't capture", "monte_carlo", heading=True)
    for t, d in lessons.LIMITS:
        st.markdown(esc(f"- **{t}.** {d}"))
    st.divider()
    label("Data checks for this stock", heading=True)
    from stockapp.data import quality_checks
    for good, t, d in quality_checks(prices, market, company, today=asof if demo else None):
        st.markdown(esc(f"{':green[:material/check_circle:]' if good else ':orange[:material/warning:]'} **{t}**: {d}."))
    st.divider()
    label("Interview practice", heading=True)
    st.caption("Answer out loud first, then open it. Put the answers in your own words, and open the code behind each one so you can explain it.")
    for q, a in lessons.INTERVIEW:
        with st.expander(q):
            st.write(esc(a))


# ================================================================== learn

def learn_section():
    done = sum(st.session_state.get(f"keep_quiz_{k}") == L["options"][L["answer"]] for k, L in enumerate(lessons.LESSONS))
    label("A short course in seven steps", heading=True)
    st.progress(done / len(lessons.LESSONS), text=f"{done} of {len(lessons.LESSONS)} questions right")
    for k, L in enumerate(lessons.LESSONS):
        with st.expander(f"{k + 1}. {L['title']}", expanded=k == 0):
            st.write(esc(L["body"]))
            st.markdown(esc(f"**Try it:** {L['try']}"))
            for t, c in zip(L["terms"], st.columns(4)):
                with c:
                    label(TERMS[t]["term"], t)
            a = st.radio(esc(L["q"]), [esc(o) for o in L["options"]], index=None, key=f"quiz_{k}_w")
            if a is not None:
                right = a == esc(L["options"][L["answer"]])
                st.session_state[f"keep_quiz_{k}"] = L["options"][L["answer"]] if right else a
                (st.success if right else st.warning)(esc(("Right. " if right else "Not quite. ") + L["why"]))

    st.divider()
    label("Things to play with", heading=True)
    a, b, c = st.tabs(["Fees and time", "Climbing back from a loss", "Skill or luck?"])
    with a:
        x = st.columns(4)
        start = x[0].number_input("Starting amount", 0, 1_000_000, 1_000, 500)
        add = x[1].number_input("Added each month", 0, 20_000, 100, 50)
        yrs = x[2].slider("Years", 1, 45, 30)
        ret = x[3].slider("Return before fees", 0.0, 12.0, 6.0, 0.5, format="%.1f%%")
        t = np.arange(yrs * 12 + 1)
        fig, ends = go.Figure(), []
        for fee, col in ((0.1, BLUE), (2.0, ORANGE)):
            m = (1 + (ret - fee) / 100) ** (1 / 12) - 1
            v = start * (1 + m) ** t + (add * (((1 + m) ** t - 1) / m) if abs(m) > 1e-12 else add * t)
            ends.append(v[-1])
            fig.add_trace(go.Scatter(x=t / 12, y=v, name=f"{fee}% yearly fee", line=dict(color=col, width=2), hovertemplate="$%{y:,.0f}"))
        fig.update_xaxes(title="Years")
        show(style(fig, "Same investment, different fee", 320, "$,.0f"))
        st.markdown(esc(f"The higher fee costs **${ends[0] - ends[1]:,.0f}** over {yrs} years. A steady return is a simplification: real ones jump around."))
    with b:
        loss = st.slider("You lose", 5, 90, 50, 5, format="%d%%")
        st.markdown(f"### You need a {1 / (1 - loss / 100) - 1:.0%} gain to get back")
        L_ = np.arange(5, 91, 5)
        G = 1 / (1 - L_ / 100) - 1
        fig = go.Figure(go.Bar(x=L_, y=G, marker_color=[ORANGE if v == loss else "#b9c0c8" for v in L_], hovertemplate="%{y:.0%} gain needed<extra></extra>"))
        fig.update_xaxes(title="Loss", ticksuffix="%")
        show(style(fig, "Gain needed to recover", 300, ".0%", legend=False))
    with c:
        st.markdown("One thousand people pick stocks **at random** for some years. Nobody has any skill. How many beat the market every year?")
        n = st.slider("Years in a row", 1, 10, 5)
        wins = np.random.default_rng(7).random((1000, 10)) < 0.5
        alive = [int(wins[:, :k].all(1).sum()) for k in range(1, 11)]
        st.markdown(f"### {alive[n - 1]} of them")
        fig = go.Figure(go.Bar(x=list(range(1, 11)), y=alive, marker_color=[ORANGE if k == n else "#b9c0c8" for k in range(1, 11)],
                               text=alive, textposition="outside", cliponaxis=False, hovertemplate="%{y} people<extra></extra>"))
        fig.update_xaxes(title="Years in a row", dtick=1)
        show(style(fig, "Simulated: people who beat the market every year by pure luck", 300, legend=False))
        st.markdown("Those people look like geniuses, and some would sell you a course. That's why this tool checks whether a result can be told apart from luck.")

    st.divider()
    label("Every term", heading=True)
    q = st.text_input("Search", placeholder="beta, margin, bias...", label_visibility="collapsed").lower().strip()
    for grp in GROUPS:
        hits = [t for t in TERMS.values() if t["group"] == grp and (not q or q in " ".join(t.values()).lower())]
        if hits:
            with st.expander(f"{grp} ({len(hits)})", expanded=bool(q)):
                for t in hits:
                    st.markdown(esc(f"**{t['term']}**  \n**What it is:** {t['what']}  \n**Why it matters:** {t['why']}  \n**Watch out:** {t['watch']}"))


{"Overview": overview, "Financials": financials, "Peers": peers_section, "DCF": dcf_section, "Forecast & risk": forecast_section,
 "Backtest": backtest_section, "Assumptions": assumptions_section, "Learn": learn_section}[section]()
