"""Shared look: formatting, the info circles and chart styling."""
from __future__ import annotations

import math
import time

import plotly.graph_objects as go
import streamlit as st

from stockapp.glossary import TERMS
from stockapp.weights import rebalance

# Colour-blind-safe set, always used in this order
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID, GREY = "#16202c", "#5b6774", "#e8ecf0", "#b7c0ca"

CSS = """<style>
.block-container {padding-top: 4.2rem; padding-bottom: 3rem; max-width: 1180px;}
/* the info circle: small, round, no arrow */
[class*="st-key-info"] {flex-shrink: 0 !important; padding-right: 4px;}
[class*="st-key-info"] button {min-height: 0; padding: 0 2px; color: #1a56b0; border: 0;}
[class*="st-key-info"] button [data-testid="stIconMaterial"] {font-size: 1rem;}
[class*="st-key-info"] button > div > div:last-child:not(:first-child) {display: none;}
[class*="st-key-head"] {margin-top: .6rem;}
/* a long name wraps, so its info circle is never pushed off a narrow column */
[class*="st-key-head"], [class*="st-key-name"] {max-width: 100%;}
[class*="st-key-head"] > :not(:last-child), [class*="st-key-name"] > :not(:last-child) {flex: 0 1 auto !important; min-width: 0 !important; width: auto !important;}
.val {font-size: 1.3rem; font-weight: 600; line-height: 1.25; font-variant-numeric: tabular-nums;}
.big {font-size: 1.7rem; font-weight: 650; line-height: 1.15; font-variant-numeric: tabular-nums;}
.note {font-size: .82rem; color: #5b6774; line-height: 1.4; margin-bottom: .5rem;}
.co {font-size: 1.65rem; font-weight: 650; line-height: 1.2;}
.px {font-size: 1.65rem; font-weight: 650; line-height: 1.2; font-variant-numeric: tabular-nums; text-align: right;}
.sub {font-size: .85rem; color: #5b6774;}
.r {text-align: right;}
.answer {font-size: 1.35rem; line-height: 1.4; margin: .2rem 0 .1rem;}
.answer b {font-weight: 650;}
/* a row of links to every page, only on a phone, where the menu at the top folds away */
.st-key-phone_nav {display: none;}
/* a formula as boxes: name on top, number below */
.eq {display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; margin: .3rem 0 .5rem;}
.eq > div:not(.pair), .eq > .pair > div {border: 1px solid #dbe1e8; border-radius: 6px; padding: 8px 14px; min-width: 104px;}
.eq > .pair {display: flex; align-items: stretch; gap: 8px;}
.eq > .pair > div.out {background: #e8f0fa; border-color: #bcd3f2;}
.eq span {display: block; font-size: .85rem; color: #16202c; line-height: 1.35;}
.eq b {font-size: 1.15rem; font-weight: 600; font-variant-numeric: tabular-nums;}
.eq em {display: block; font-style: normal; font-size: .78rem; color: #5b6774; line-height: 1.35; max-width: 170px;}
.eq i {font-style: normal; font-size: 1.2rem; color: #5b6774; align-self: center;}
.hundred {display: grid; grid-template-columns: repeat(20, 1fr); gap: 3px; max-width: 420px; margin: .3rem 0 .6rem;}
.hundred i {aspect-ratio: 1; border-radius: 2px; background: #257de0;}
.hundred i.miss {background: #f47230;}
.katex-display { overflow-x: auto; overflow-y: hidden; padding: .2rem 0; }
@media (max-width: 640px) {
  /* on a phone the score stays in view while the sliders below it move */
  [data-testid="stLayoutWrapper"]:has(> .st-key-score_top) {position: sticky; top: 3.6rem; z-index: 90; background: white; border-bottom: 1px solid #dbe1e8;}
}
@media (max-width: 767px) {
  .st-key-phone_nav {display: flex; column-gap: 4px !important; row-gap: 2px !important; border-bottom: 1px solid #dbe1e8; padding-bottom: 6px;}
  [data-testid="stExpandSidebarButton"] {display: none;}
  .st-key-phone_nav a {padding: 4px 8px; border-radius: 6px;}
}
@media (max-width: 640px) {
  /* small numbers sit two in a row on a phone, not one */
  [class*="st-key-twoup"] [data-testid="stHorizontalBlock"] {row-gap: .4rem;}
  [class*="st-key-twoup"] [data-testid="stColumn"] {min-width: calc(50% - .5rem) !important; flex: 1 1 calc(50% - .5rem) !important; width: calc(50% - .5rem) !important;}
  [class*="st-key-twoup"] [data-testid="stColumn"]:not(:has([data-testid="stElementContainer"])) {display: none;}
  [class*="st-key-twoup"] .big {font-size: 1.3rem;}
}
@media (max-width: 640px) {
  .katex-display { font-size: .74em; }
  [data-testid="stTable"] :is(th, td) {padding: .3rem .25rem !important; font-size: .74rem !important;}
}
</style>"""


def ok(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def esc(s: str) -> str:
    """Streamlit reads $...$ as maths, so dollar signs need escaping."""
    return s.replace("$", "\\$")


def pct(x, d=1, sign=False):
    return f"{x:{'+' if sign else ''}.{d}%}" if ok(x) else "n/a"


def times(x):
    return f"{x:.1f}x" if ok(x) else "n/a"


SYMBOL = {"USD": "$", "CAD": "C$", "EUR": "€", "GBP": "£", "JPY": "¥"}


def money(x, cur="USD"):
    if not ok(x):
        return "n/a"
    s, sign = SYMBOL.get(cur, f"{cur} "), "-" if x < 0 else ""
    x = abs(x)
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if x >= div:
            return f"{sign}{s}{x / div:,.2f}{unit}"
    return f"{sign}{s}{x:,.2f}"


def reset_ids():
    st.session_state["_ids"] = 0


def _next_id() -> int:
    """Numbers for this visitor only. A shared counter would clash when two people load a page together."""
    st.session_state["_ids"] = st.session_state.get("_ids", 0) + 1
    return st.session_state["_ids"]


def info(term: str, live: str | None = None):
    """The ⓘ circle. `live` adds a sentence about the stock on screen."""
    t = TERMS[term]
    with st.container(key=f"info{_next_id()}", width="content"):
        with st.popover("", icon=":material/info:", type="tertiary", help=esc(t["what"])):          # hover for what it is, press for the rest
            st.markdown(esc(f"**{t['term']}**\n\n**What it is:** {t['what']}\n\n"
                            f"**Why it matters:** {t['why']}\n\n**Watch out:** {t['watch']}"))
            if live:
                st.info(esc(live))


def label(text: str, term: str | None = None, live: str | None = None, heading: bool = False):
    with st.container(horizontal=True, vertical_alignment="center", gap="xxsmall", wrap=False, key=f"{'head' if heading else 'name'}{_next_id()}"):
        if heading:
            st.subheader(text, anchor=False, width="content")
        else:
            st.markdown(esc(text), width="content")
        if term:
            info(term, live)


def stat(col, text: str, term: str | None, value: str, note: str = "", live: str | None = None, big: bool = False):
    """A number with its name, its info circle and an optional small note."""
    with col:
        with st.container(gap="xxsmall"):
            label(text, term, live)
            st.html(f"<div class='{'big' if big else 'val'}'>{value}</div><div class='note'>{note}</div>")


def answer(html: str):
    """The page's one-sentence answer."""
    st.html(f"<div class='answer'>{html}</div>")


def equation(*parts):
    """A formula drawn as boxes. Each part is an operator ("+") or (name, number, plain meaning). The last box is the result."""
    boxes, sign = [], ""
    for k, p in enumerate(parts):
        if isinstance(p, str):
            sign = p
            continue
        # The operator stays with the box after it, so a narrow screen never leaves one alone at the end of a line
        boxes.append(f"<div class=pair>{f'<i>{sign}</i>' if sign else ''}<div{' class=out' if k == len(parts) - 1 else ''}><span>{p[0]}</span><b>{p[1]}</b>{f'<em>{p[2]}</em>' if len(p) > 2 else ''}</div></div>")
        sign = ""
    st.html(f"<div class='eq'>{''.join(boxes)}</div>")


def exact(*formulas):
    """The same thing in proper notation, for anyone who wants it."""
    st.markdown("**The exact formula**")
    for x in formulas:
        st.latex(x)


ECHO = 3.0          # seconds a browser can lag behind


def held_key(keys: dict[str, str]) -> str:
    """Where split_100 remembers which sliders the user has set. Remove it when a button sets them all."""
    return "held_" + "_".join(keys.values())


def split_100(keys: dict[str, str], start: dict[str, int], notes: dict[str, str], cap: int = 100):
    """Sliders that share out 100%. Moving one moves the ones the user hasn't set. keys: name -> setting, start: name -> default %."""
    group = held_key(keys)

    def moved(name):
        clock = time.time()
        m = st.session_state.get(group) or {"now": {n: st.session_state.get(f"keep_{k}", start[n]) for n, k in keys.items()}, "held": [], "base": None, "was": {}}
        new = st.session_state[f"keep_{keys[name]}"]
        # Two quick moves can arrive together. The other one has its own turn after this, so leave its slider alone until then.
        waiting = {n for n, k in keys.items() if n != name and st.session_state.get(f"keep_{k}", start[n]) != m["now"][n]}
        # When someone moves two sliders quickly, the browser still sends the old value of a slider we just moved. That isn't a choice, so skip it.
        if not (m["held"][:1] != [name] and new != m["now"][name] and clock - m["was"].get((name, new), 0) < ECHO):
            # While one slider keeps moving, share out from where the others stood when it started. Going step by step would let rounding pile up.
            base = m["base"] if m["held"][:1] == [name] else m["now"]
            held = [n for n in m["held"] if n != name]
            out = rebalance({**base, name: new}, name, cap, held)
            was = {k: at for k, at in m["was"].items() if clock - at < ECHO} | {(n, v): clock for n, v in m["now"].items() if n != name and out[n] != v}
            m = {"now": out, "held": [name, *held], "base": base, "was": was}
            st.session_state[group] = m
            back = m["now"]
        else:
            back = {name: m["now"][name]}       # only this one: another slider may be moving, and its own turn comes next
        for n, v in back.items():
            if n not in waiting and st.session_state.get(f"keep_{keys[n]}") != v:        # setting a slider that's still moving would make it jump back
                st.session_state[f"keep_{keys[n]}"] = v

    def reset():
        for n, k in keys.items():
            st.session_state[f"keep_{k}"] = start[n]
        st.session_state.pop(group, None)
    for n, k in keys.items():
        st.slider(n, 0, cap, format="%d%%", key=keep(k, start[n]), help=notes[n], on_change=moved, args=(n,))
    if any(kept(k, start[n]) != start[n] for n, k in keys.items()):
        st.button("Reset the weights", icon=":material/restart_alt:", key=f"reset_{group}", on_click=reset)


def hundred(share: float, alt: str):
    """100 squares: how many times out of 100."""
    n = round(share * 100)
    st.html(f"<div class='hundred' role='img' aria-label='{alt}'>{'<i></i>' * n}{'<i class=miss></i>' * (100 - n)}</div>")


def terms(*pairs):
    """A row of terms with info circles, for explaining a table's columns."""
    with st.container(horizontal=True, gap="medium"):
        for text, term in pairs:
            with st.container(width="content"):
                label(text, term)


def keep(key: str, default):
    """Key for a control whose value survives changing pages. app.py copies every keep_ key to saved_."""
    if f"keep_{key}" not in st.session_state:
        st.session_state[f"keep_{key}"] = st.session_state.get(f"saved_{key}", default)
    return f"keep_{key}"


def kept(key: str, default):
    return st.session_state.get(f"keep_{key}", st.session_state.get(f"saved_{key}", default))


def style(fig: go.Figure, title: str = "", height: int = 340, yfmt: str | None = None,
          xfmt: str | None = None, legend: bool = True, ygrid: bool = True) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=INK), x=0, xanchor="left"), height=height,
        margin=dict(l=8, r=16, t=64 if legend and title else 44 if title else 24, b=8),
        plot_bgcolor="white", paper_bgcolor="white", font=dict(color=MUTED, size=12, family="Inter, sans-serif"),
        hovermode="x unified", showlegend=legend,
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, title=None))
    fig.update_xaxes(gridcolor=GRID, showgrid=False, zeroline=False, tickformat=xfmt, automargin=True)
    fig.update_yaxes(gridcolor=GRID, showgrid=ygrid, zeroline=False, tickformat=yfmt, automargin=True)
    return fig


def show(fig: go.Figure, alt: str | None = None):
    """Draw a chart. `alt` is what a screen reader says. Without one, the chart's title is used."""
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False}, alt=alt or fig.layout.title.text or None)


def read_this(text: str):
    """One-line reading guide under a chart. Hidden when reading guides are off."""
    if kept("guides", True):
        st.caption(esc(f"**How to read this:** {text}"))
