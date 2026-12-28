"""Financials: is the company healthy, how that has changed, and how risky the stock is next to it."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import loaders
from stockapp import fundamentals, risk, scorecard
from stockapp.data import quality_checks
from ui import AQUA, BLUE, ORANGE, answer, equation, esc, label, ok, pct, read_this, show, stat, style, table, times

stock = loaders.current()
if stock.statements is None:
    st.info(loaders.NO_FACTS)
    st.stop()
s, fin, T = stock.statements, stock.is_bank, stock.ticker
rc = (stock.company or {}).get("report_currency") or stock.cur
ICON = {"ok": ":green[:material/check_circle:]", "watch": ":orange[:material/warning:]", "na": ":gray[:material/help:]"}
every = fundamentals.statement_checks(s, fin, stock.cost_equity, stock.cur == "CAD")
res = [r for r in every if r["kind"] == fundamentals.MATTERS]
known = [r for r in res if r["status"] != "na"]

# ================================================================== the answer
label("Is the company in good shape?", "checks", heading=True)
answer(f"{stock.name} passes <b>{sum(r['status'] == 'ok' for r in known)} of {len(known)}</b> checks that matter to an owner{', one of them only partly checked' if any(fundamentals.NO_INTEREST in r['text'] for r in known) else ''}.")
st.caption(f"From its accounts for the fiscal year ending {s.columns[-1]:%b %Y}, reported in {rc}."
           + (" Banks run on deposits and loans, so the usual cash flow and debt checks don't apply. Yahoo doesn't have their bad loans or official capital ratio (CET1), so look for those in the quarterly report." if fin else ""))
EXPLAIN = {"Cash behind the profit": "cash_conv", "Debt": "net_debt", "Margins": "margin", "Return on equity": "roe", "Cushion against losses": "cushion"}
for k in range(0, len(res), 2):                # row by row, so both columns always line up
    for r, col in zip(res[k:k + 2], st.columns(2, gap="large")):
        with col.container(gap="xxsmall"):
            label(f"{ICON[r['status']]} **{r['name']}**", EXPLAIN.get(r["name"]))
            st.markdown(esc(r["text"]))
            st.caption(esc(r["why"]))

# ================================================================== the numbers over time
r = fundamentals.ratios(s)
yrs = [f"{d:%Y}" for d in s.columns]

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

# ================================================================== the main ratios
mine = fundamentals.key_ratios(stock.company or {}, s, fin)
group = scorecard.group_of(stock.company or {})
usual = scorecard.GOOD["groups"][group]["typical"]
like = {scorecard.BANKS: "bank", scorecard.INSURERS: "insurer", scorecard.ALL: "S&P 500 company"}.get(group, f"{group.lower()} company")
WORDS = {"debt_equity": ("less debt than", "more debt than"), "pe": ("cheaper than", "pricier than"), "pb": ("cheaper than", "pricier than"), "payout": ("lower than", "higher than"), "current": ("higher than", "lower than")}
MISSING = {"pe": "no profit in the last year", "roe": "its equity is below zero", "debt_equity": "its equity is below zero"}
RATIOS = {"Is it growing, and how much does it earn?": ("rev_growth", "op_margin", "net_margin", "fcf_margin", "roe", "roic", "roa"),
          "Is it safe, and what does it cost?": ("current", "debt_equity", "interest_cov", "cushion", "payout", "pe", "pb")}


def against(k: str) -> tuple[str, int]:
    """(how it compares with the typical company, 1 if better, -1 if worse, 0 if about the same or unknown)"""
    x, t, (_, _, unit, higher, _) = mine[k], usual.get(k), fundamentals.KEY_RATIOS[k]
    if not ok(x):
        return MISSING.get(k, "Yahoo doesn't have it") if k == "pe" or s.loc["equity"].iloc[-1] <= 0 else "Yahoo doesn't have it", 0
    if not ok(t):
        return "", 0
    typical = f"typical ({pct(t) if unit == '%' else times(t)})"
    if abs(x - t) <= max(.05 * abs(t), .002 if unit == "%" else .02):
        return f"about {typical}", 0
    if k == "payout" and x < .75 or k == "cushion" and rc == "CAD":        # paying out more isn't worse while there's room, and Canada counts bank capital differently
        return f"{'higher' if x > t else 'lower'} than {typical}", 0
    good = (x > t) == higher
    return f"{WORDS.get(k, ('better than', 'worse than'))[not good]} {typical}", 1 if good else -1


label(f"The {len(mine)} most important ratios", None, heading=True)
# Buybacks shrink the owners' money on the books, so every ratio that divides by it looks bigger than the business deserves.
boosted = not fin and s.loc["buybacks"].iloc[-1] < 0 and s.loc["equity"].iloc[-1] < .3 * s.loc["assets"].iloc[-1] and (mine["roic"] > .5 or mine["roe"] > .5 or not ok(mine["roe"]))
versus = {k: ("pushed up by buybacks", 0) if boosted and k in ("roe", "roic", "debt_equity") and ok(mine[k]) else against(k) for k in mine}
up, down = ([fundamentals.KEY_RATIOS[k][0] for k, (_, x) in versus.items() if x == w] for w in (1, -1))
st.markdown(f"{stock.name} looks better than the typical {like} on **{f"all {len(mine)}" if len(up) == len(mine) else f"{len(up)} of {len(mine)}"}**{f" and worse on **{len(down)}**" if down else ""}. Hover over or press an ⓘ to see what a ratio means.")
st.caption(f"These cover the full fiscal year ending {s.columns[-1]:%b %Y}. Summary uses newer quarters, so some numbers there differ. {'Payout ratio, P/E and price to book' if fin else 'P/E'} also use{'' if fin else 's'} the latest share price or the last 12 months." + (f" **Compared with all {like.replace('company', 'companies')}:** {odd}" if (odd := scorecard.ODD_ONES.get((stock.company or {}).get('industry'))) else ""))
for title, keys in RATIOS.items():
    st.markdown(f"**{title}**")
    keys = [k for k in keys if k in mine]
    for k, col in zip(keys, st.container(key=f"twoup_{title[:8].replace(' ', '_')}").columns(6 if 'roic' in keys else 5)):
        name, term, unit, _, _ = fundamentals.KEY_RATIOS[k]
        stat(col, name, term, pct(mine[k]) if unit == "%" else times(mine[k]), versus[k][0])
notes = []
if ok(mine.get("roic", float("nan"))):
    needed = loaders.dcf_setup(stock)[0].wacc if loaders.can_value(stock) is None else float("nan")
    notes.append("**ROIC** should beat the cost of capital, the return its investors need" + (f", which is about {needed:.1%} for {T}." if ok(needed) else ", often 8% to 10%."))
if boosted:
    notes.append("**Buybacks** have shrunk the owners' money on its books. That pushes up return on equity, ROIC and debt to equity, so we don't count those as better or worse.")
if notes:
    st.caption(esc(" ".join(notes)))
st.caption(f"\"Typical\" is the middle {like}" + (f" of {scorecard.GOOD['groups'][group]['n']} in the S&P 500" if group != scorecard.ALL else "") + f", {scorecard.GOOD['asof'][:4]}.")
with st.expander("How these changed over the last few years"):
    past = {"Revenue growth": pct, "Net margin": pct} if fin else {"Revenue growth": pct, "Operating margin": pct, "Net margin": pct, "ROIC": pct, "FCF margin": pct, "Interest coverage": times}
    tab = pd.DataFrame({y: [f(float(v)) for f, v in zip(past.values(), r.loc[list(past)].iloc[:, n])] for n, y in enumerate(yrs)}, index=pd.Index([x.replace("FCF", "Free cash flow") for x in past], name="Ratio"))
    table(tab.loc[:, (tab != "n/a").any()])

# ================================================================== the stock's own risk
mine, index = loaders.volatility(stock)
b = fundamentals.beta_parts(stock.prices, stock.market)
if b and ok(mine) and ok(index):
    name = "the index" if stock.sample else f"the {stock.bench}"
    ratio = mine / index
    label("How risky is the stock?", "volatility", heading=True)
    st.markdown(f"**{T}'s volatility is {mine:.0%} a year, against {index:.0%} for {name}.** So over the last year its price swung "
                f"{f'{ratio:.1f} times as much' if ratio >= 1.05 else 'about as much' if ratio > .95 else f'only {ratio:.1f} times as much'}. "
                f"In about 2 of 3 years, a return lands within {mine * 100:.0f} points of its average. "
                "The accounts above show how risky the business is. This shows how risky it feels to own the shares.")
    st.caption(f"It's measured on daily moves. The forecast expects {loaders.get_forecast(stock, 252)['vol']:.0%} for the year ahead, which also counts the last 3 months and what's typical for a large stock.")

    label("**Beta: how much it moves when the market moves**", "beta")
    twice, step, beta = b["stock"] / b["market"], b["correlation"], b["beta"]           # 2 years of weekly moves
    st.markdown(f"Some of {T}'s swings come from its own news. If you own many stocks, those mostly cancel out. The rest come from the whole market moving, and you can't avoid those. "
                f"**Beta measures that second part:** how much {T} moves, on average, when the market moves 1%." + (f"\n\n{'**So a stock can swing a lot and still have a beta near 1.**' if .7 < beta < 1.3 else "**So beta is smaller than the swings.**"} Over the last 2 years {T} swung {twice:.1f} times as much as the market, but only some of that was in step with it, so its beta is {beta:.1f}." if twice - beta > .15 else "")
                + (f" (The {ratio:.1f} times above is for the last year only.)" if abs(ratio - twice) >= .1 else ""))
    exact = round(round(twice, 1) * round(step, 2), 1) == round(beta, 1)
    equation(("How much it swings", f"{twice:.1f}x", "its volatility ÷ the market's, over 2 years"), "×", ("How closely it follows the market", f"{step:.2f}", "the correlation: 1 is always together, 0 is no link"), "=" if exact else "≈",
             ("Beta", f"{beta:.1f}", "it barely followed the market" if abs(beta) < .25 else f"when the market moved 1%, it moved about {beta:.1f}% on average"))
    st.markdown(esc(f"**Why it matters:** beta sets the return investors need from a stock. With CAPM, {T}'s is a {pct(stock.rate)} safe rate + {stock.beta:.2f} beta × {pct(stock.erp)} extra for owning stocks = **{pct(stock.cost_equity)} a year**. "
                    "The Forecast page starts from CAPM, and the Valuation page uses it to work out what future profit is worth today."))
    lo, hi = risk.beta_range(stock.prices, stock.market)
    st.caption("Beta is measured on 2 years of weekly moves, because one year can be a fluke. "
               + (f"The app moves it a little toward 1, from {beta:.2f} to {stock.beta:.2f}, because betas tend to drift that way. " if abs(stock.beta - beta) > .005 else "")
               + f"It's still an estimate, and the true one could be roughly {lo:.1f} to {hi:.1f}.")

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
