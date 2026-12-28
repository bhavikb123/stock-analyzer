"""Stock Analyzer.   Run with:  streamlit run app.py

This file draws the top of every page: navigation, the stock picker and the price line.
Each page lives in views/.
"""
import sys
from pathlib import Path

import streamlit as st
from streamlit.runtime import get_instance

# Python and Streamlit keep code in memory. Streamlit reloads what changed only while somebody has the app open, so an
# update that arrives when nobody does would mix new pages with old modules. Drop everything old and start again.
_code = [p for f in ("*.py", "stockapp/*.py", "views/*.py") for p in Path(__file__).parent.glob(f)]
_stamp = max(p.stat().st_mtime for p in _code)
_before, sys._stock_analyzer_stamp = getattr(sys, "_stock_analyzer_stamp", None), _stamp
_updated = _before not in (None, _stamp)
if _updated:
    for _m in list(sys.modules):
        if _m in ("ui", "loaders") or _m.split(".")[0] == "stockapp":
            sys.modules.pop(_m, None)
    st.cache_data.clear()           # saved results may have the old shape
    try:                            # not a public part of Streamlit, so carry on if it moves
        get_instance()._script_cache.clear()
    except (AttributeError, RuntimeError):
        pass

import loaders  # noqa: E402
import ui  # noqa: E402
from stockapp.tickers import CROSS_LISTED, NAMES, TOP_50, is_canadian  # noqa: E402
from ui import esc, keep, kept, money, pct  # noqa: E402

st.set_page_config(page_title="Stock Analyzer", page_icon=":material/monitoring:", layout="wide")
st.html(ui.CSS)
ui.reset_ids()
# Streamlit forgets a control when its page isn't showing, so copy each one. Writing back to the control
# itself would be shorter, but it erases whatever the user is typing while the page refreshes.
for k in list(st.session_state):
    if str(k).startswith("keep_"):
        st.session_state[f"saved_{k[5:]}"] = st.session_state[k]

PAGES = [("summary", "Summary"), ("scorecard", "Scorecard"), ("financials", "Financials"), ("valuation", "Valuation"),
         ("dividends", "Dividends"), ("forecast", "Forecast"), ("track_record", "Track record"), ("learn", "Learn")]
# The Method page became part of Forecast and Financials. Its old address stays, out of the menu, and leads to Forecast.
old_method = st.Page(lambda: None, title="Method", url_path="method", visibility="hidden")
pages = [st.Page(f"views/{f}.py", title=t, url_path=f.replace("_", "-"), default=f == "summary") for f, t in PAGES]
page = st.navigation(pages + [old_method], position="hidden")
if _updated:
    st.rerun()              # only now, or Streamlit forgets which page a link asked for
if page is old_method:
    st.switch_page("views/forecast.py", query_params=dict(st.query_params))


def find_ticker(text) -> str:
    """Accept 'KO', 'ko' or 'coca-cola'."""
    t = str(text or TOP_50[0]).strip()
    if t.upper() in TOP_50:
        return t.upper()
    hits = [k for k, n in NAMES.items() if n.lower().startswith(t.lower())] if len(t) > 2 else []
    return hits[0] if hits else t.upper()


def use_samples():
    st.session_state["keep_sample"] = True


# ------------------------------------------------------------------ the bar: name, company search, settings

bar = st.container(key="bar", horizontal=True, vertical_alignment="center")
bar.html("<div class='brand'>Stock Analyzer</div>", width="content")
left, hint, right = bar.container(width=340), bar.container(width="stretch"), bar.container(width="content")
with right:
    with st.popover("Settings", icon=":material/tune:"):
        st.toggle("Reading guides under charts", key=keep("guides", True))
        st.toggle("Sample companies", key=keep("sample", False),
                  help="Invented companies that work without internet. Useful when Yahoo Finance is limiting requests.")
        if st.button("Refresh data", icon=":material/refresh:", width="stretch"):
            st.cache_data.clear()
            st.rerun()
sample = kept("sample", False)
with left:
    if sample:
        co = loaders.sample_data()["company"]
        ticker = st.selectbox("Company", list(co), key=keep("sample_ticker", next(iter(co))),
                              format_func=lambda t: f"{co[t]['name']}  ({t})", label_visibility="collapsed")
    else:
        # A shared link (?ticker=KO) sets the first company. After that the box is in charge.
        key = keep("ticker", st.query_params.get("ticker", TOP_50[0]))
        chosen = st.session_state[key] = find_ticker(st.session_state[key])
        ticker = st.selectbox("Company", TOP_50 + [chosen] * (chosen not in TOP_50), key=key, accept_new_options=True,
                              format_func=lambda t: f"{NAMES[t]}  ({t})" if t in NAMES else t,
                              label_visibility="collapsed")
        hint.html("<div class='hint'>Pick a company, or type any ticker. Toronto listings end in .TO, like RY.TO.</div>")
        ticker = find_ticker(ticker)
        st.query_params["ticker"] = ticker

quote = st.empty() if page.title == "Learn" else st.container(key="quote", gap="xxsmall")
with st.container(key="tabs", horizontal=True):
    for p in pages:
        st.page_link(p, label=f"**{p.title}**" if p is page else p.title, width="content")

if page.title == "Learn":
    page.run()                              # the glossary doesn't need live data
    st.stop()

try:
    with st.spinner(f"Loading {ticker}"):
        if not sample:
            loaders.start_downloads(ticker, page.title == "Summary")
        s = loaders.load(ticker, sample)
except Exception as e:  # noqa: BLE001
    # Our own messages are written to be read. Library errors aren't, so they get a plain one.
    st.error(f"Couldn't load {ticker}: {e}." if type(e) is ValueError else f"Couldn't load {ticker}.")
    st.markdown("Check the ticker. If it's right, Yahoo Finance is probably limiting requests, which usually clears in a few minutes.")
    if not sample:
        st.button("Explore with sample companies instead", on_click=use_samples, type="primary")
    st.stop()
st.session_state["_stock"] = s

# ------------------------------------------------------------------ company line

c = s.company or {}
day = float(s.prices.iloc[-1] / s.prices.iloc[-2] - 1)
way = "up" if day >= 0 else "down"
quote.html(f"<div class='co'>{s.name}</div><div class='sub'>" + " · ".join(x for x in (s.ticker, c.get("exchange"), c.get("industry")) if x) + "</div>")
quote.html(f"<div class='px'>{money(s.price, s.cur)}<small class='{way}'>{pct(day, 2, True)} on the day</small></div>"
           f"<div class='sub'>Close of {s.asof:%b %d, %Y} · {s.cur}</div>")
if s.missing:
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.warning(f"Yahoo Finance didn't send {' or '.join(s.missing)} just now, so some numbers below are incomplete. This usually clears in a minute.")
        st.button("Try again", icon=":material/refresh:", on_click=loaders.forget_partial)
if sample:
    st.caption(":material/science: Sample company. The name and every number are invented.")
elif s.ticker in CROSS_LISTED:
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall"):
        st.caption(esc(f"Also trades as {CROSS_LISTED[s.ticker]} in {'US' if is_canadian(s.ticker) else 'Canadian'} dollars. "
                       f"This page uses {s.cur} and compares with the {s.bench}."), width="content")
        ui.info("currency")

page.run()
st.divider()
st.caption("For learning, not financial advice. Data: Yahoo Finance, the Bank of Canada and FRED, delayed and sometimes incomplete.")
