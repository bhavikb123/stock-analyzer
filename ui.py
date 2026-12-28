"""Shared look: formatting, the info circles and chart styling."""
from __future__ import annotations

import math
import re
import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from stockapp.glossary import TERMS
from stockapp.weights import rebalance

# Chart colours, always used in this order. UP and DOWN are only for good or bad news, and always come with a sign or a word.
BLUE, ORANGE, AQUA = "#2360c4", "#e07b1a", "#1c998c"
UP, DOWN = "#0a7d55", "#cc2f3a"
INK, MUTED, GRID, GREY = "#141a24", "#5a6473", "#e6e9ee", "#aab3bf"
PALE = "#a9c4ef"                    # the lighter blue next to BLUE
RATING_COLORS = ("#0a7d55", "#6bbd98", "#b9c1cc", "#ee9a94", "#cc2f3a")          # strong buy to strong sell
FONT = "IBM Plex Sans"

CSS = """<style>
:root {--ink: #141a24; --muted: #5a6473; --line: #dde2e9; --blue: #2360c4; --navy: #0f1f38; --up: #0a7d55; --down: #cc2f3a;}
.block-container {padding-top: 0; padding-bottom: 3rem; max-width: 1240px;}
[data-testid="stHeader"] {background: transparent; pointer-events: none;}
[data-testid="stHeader"] * {pointer-events: auto;}
[data-testid="stHeader"] > *, [data-testid="stToolbar"], [data-testid="stToolbar"] > div {pointer-events: none;}
/* Streamlit's own Fork and GitHub buttons: light on the dark bar, and gone where they would cover Settings */
[data-testid="stBaseButton-header"], [data-testid="stBaseButton-header"] * {color: #b3bfd0 !important;}
@media (max-width: 1350px) {[data-testid="stBaseButton-header"] {display: none !important;}}
/* the bar at the top: site name, company search, settings */
.st-key-bar {background: var(--navy); box-shadow: 0 0 0 100vmax var(--navy); clip-path: inset(0 -100vmax); padding: .65rem 0; gap: 1rem 1.4rem !important; margin-bottom: .5rem;}
.brand {color: white; font-size: 1.15rem; font-weight: 600; letter-spacing: -.01em; white-space: nowrap;}
.hint {color: #b3bfd0; font-size: .82rem;}
.st-key-bar [data-testid="stPopoverButton"] {background: transparent; color: white; border-color: #47587a;}
.st-key-bar [data-testid="stPopoverButton"]:hover {border-color: white;}
/* the company and its price */
.st-key-quote {min-height: 5.4rem;}
.co {font-size: 1.6rem; font-weight: 600; line-height: 1.25; letter-spacing: -.01em;}
.sub {font-size: .85rem; color: var(--muted);}
.px {font-size: 2rem; font-weight: 600; line-height: 1.2; letter-spacing: -.015em; font-variant-numeric: tabular-nums;}
.px small {font-size: 1.05rem; font-weight: 600; letter-spacing: 0; margin-left: .45rem;}
.up {color: var(--up);} .down {color: var(--down);}
/* page tabs under the price. On a phone they wrap, so every page stays in sight */
.st-key-tabs {border-bottom: 1px solid var(--line); padding-bottom: 3px; gap: 1.6rem !important; margin-bottom: .4rem;}
.st-key-tabs > * {flex-shrink: 0 !important;}
.st-key-tabs a {padding: .45rem 0 .5rem !important; border-radius: 0 !important; background: none !important; border-bottom: 3px solid transparent !important;}
.st-key-tabs a p {color: var(--muted); font-weight: 500;}
.st-key-tabs a:hover p {color: var(--ink);}
.st-key-tabs a:has(strong) {border-bottom-color: var(--blue) !important;}
.st-key-tabs a strong {color: var(--ink); font-weight: 600;}
/* the info circle: small and quiet until pointed at */
[class*="st-key-info"] {flex-shrink: 0 !important; padding-right: 4px;}
[class*="st-key-info"] button {min-height: 0; padding: 0 2px; color: #7c8695; border: 0;}
[class*="st-key-info"] button:is(:hover, :focus-visible) {color: var(--blue);}
[class*="st-key-info"] button [data-testid="stIconMaterial"] {font-size: .95rem;}
[class*="st-key-info"] button > div > div:last-child:not(:first-child) {display: none;}
[class*="st-key-head"] {margin-top: .9rem;}
/* a long name wraps, so its info circle is never pushed off a narrow column */
[class*="st-key-head"], [class*="st-key-name"] {max-width: 100%;}
[class*="st-key-head"] > :not(:last-child), [class*="st-key-name"] > :not(:last-child) {flex: 0 1 auto !important; min-width: 0 !important; width: auto !important;}
[class*="st-key-stat"] [class*="st-key-name"] p {color: var(--muted); font-size: .9rem;}
.val {font-size: 1.2rem; font-weight: 600; line-height: 1.3; font-variant-numeric: tabular-nums;}
.big {font-size: 1.6rem; font-weight: 600; line-height: 1.2; letter-spacing: -.01em; font-variant-numeric: tabular-nums;}
.note {font-size: .82rem; color: var(--muted); line-height: 1.4; margin-bottom: .5rem;}
.answer {font-size: 1.25rem; line-height: 1.45; margin: .2rem 0 .1rem;}
.answer b {font-weight: 600;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * {color: var(--muted); opacity: 1;}
[data-testid="stCaptionContainer"] a {color: var(--blue);}
[data-testid="stMain"] hr {margin: 1.2rem 0 .6rem;}
/* links to other pages look like links */
[data-testid="stPageLink"] a {padding: 0; background: none !important;}
[data-testid="stElementContainer"]:not(.st-key-tabs *) > [data-testid="stPageLink"] a p {color: var(--blue); font-weight: 500;}
[data-testid="stElementContainer"]:not(.st-key-tabs *) > [data-testid="stPageLink"] a:hover p {text-decoration: underline;}
/* the four answers next to the chart */
.st-key-answers {border: 1px solid var(--line); border-radius: 6px; padding: .2rem 1.15rem; gap: 0 !important;}
[class*="st-key-row_"] {padding: .75rem 0 .7rem; gap: .15rem !important;}
[class*="st-key-row_"]:not(.st-key-row_0) {border-top: 1px solid var(--line);}
.st-key-answers > :not(:first-child) > [class*="st-key-row_"] {border-top: 1px solid var(--line);}
[class*="st-key-row_"] .big {font-size: 1.35rem; white-space: nowrap;}
[class*="st-key-row_"] .note {margin: 0;}
.meter {position: relative; height: 8px; border-radius: 4px; background: #e6e9ee; margin: .3rem 0 .35rem;}
.meter i {position: absolute; top: 0; bottom: 0; border-radius: 4px; background: var(--blue);}
.meter i.span {background: #a9c4ef;}
.meter u {position: absolute; top: -4px; width: 3px; height: 16px; margin-left: -1px; background: var(--ink); border-radius: 1px;}
/* key numbers: rows with a thin line between them */
.st-key-twoup_key {gap: 0 !important;}
.st-key-twoup_key > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {border-top: 1px solid var(--line); padding: .7rem 0 .35rem;}
/* a quality's name on the left, its numbers on the right */
[class*="st-key-twoup_part"] {border-top: 1px solid var(--line); padding: .8rem 0 .2rem;}
.st-key-twoup_part_Value {border-top: 0;}
.part {font-weight: 600;} .part span {display: block; font-weight: 400; font-size: .88rem; color: var(--muted);}
/* tables: lines between rows only, and numbers line up on the right */
[data-testid="stTable"] table {border: 0 !important; font-variant-numeric: tabular-nums;}
[data-testid="stTable"] :is(th, td) {border-left: 0 !important; border-right: 0 !important; padding: .5rem .7rem !important;}
[data-testid="stTable"] thead th {background: #f4f6f9; color: var(--muted) !important; font-weight: 600; font-size: .84rem; border-top: 1px solid var(--line) !important;}
[data-testid="stTable"] tbody th {color: var(--ink) !important; font-weight: 500;}
[data-testid="stTable"] tbody tr:hover {background: #f8f9fb;}
RIGHT_
/* fold-outs */
[data-testid="stExpander"] details {border-color: var(--line);}
[data-testid="stExpander"] summary p {font-weight: 500;}
/* a formula, written out: name above, number, meaning below */
.eq {display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px 12px; margin: .3rem 0 .6rem; background: #f4f6f9; border-radius: 6px; padding: .75rem 1rem; width: fit-content; max-width: 100%;}
.eq > .pair {display: flex; align-items: flex-start; gap: 12px;}
.eq span {display: block; font-size: .82rem; color: var(--muted); line-height: 1.35;}
.eq b {display: block; font-size: 1.12rem; font-weight: 600; line-height: 1.4; font-variant-numeric: tabular-nums;}
.eq .out b {color: var(--blue);}
.eq em {display: block; font-style: normal; font-size: .78rem; color: var(--muted); line-height: 1.35; max-width: 170px;}
.eq i {font-style: normal; font-size: 1.12rem; color: var(--muted); margin-top: 1.1rem; line-height: 1.4;}
.hundred {display: grid; grid-template-columns: repeat(20, 1fr); gap: 3px; max-width: 420px; margin: .3rem 0 .6rem;}
.hundred i {aspect-ratio: 1; border-radius: 2px; background: #2360c4;}
.hundred i.miss {background: #e07b1a;}
.katex-display { overflow-x: auto; overflow-y: hidden; padding: .2rem 0; }
@media (max-width: 640px) {
  /* name and settings on one line, the search below them */
  .st-key-bar {gap: .5rem .8rem !important;}
  .st-key-bar > :nth-child(2) {order: 5; width: 100% !important; max-width: none !important; flex: 1 0 100% !important;}
  .st-key-bar > :nth-child(3) {display: none;}
  .st-key-bar > :nth-child(4) {margin-left: auto;}
  .st-key-tabs {gap: 0 1.15rem !important;}
  [class*="st-key-twoup_part"] [data-testid="stColumn"]:first-child {min-width: 100% !important;}
  .px {font-size: 1.7rem;}
  [data-testid="stTable"] thead th {font-size: .72rem;}
  /* on a phone the score stays in view while the sliders below it move */
  [data-testid="stLayoutWrapper"]:has(> .st-key-score_top) {position: sticky; top: 0; z-index: 90; background: white; border-bottom: 1px solid var(--line);}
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
# Columns 2 to 9 can hold numbers. table() names them in its key, like tab4_n2_n3.
CSS = CSS.replace("RIGHT_", ", ".join(f'[class*="st-key-tab"][class*="_n{k}"] :is(th, td):nth-child({k})' for k in range(2, 10)) + " {text-align: right !important;}\n"
                  + ", ".join(f'[class*="st-key-tab"][class*="_n{k}"]:not([class*="_n{k + 1}"]) :is(th, td):nth-child({k + 1})' for k in range(2, 10)) + " {padding-left: 2.4rem !important;}")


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
        with st.container(gap="xxsmall", key=f"stat{_next_id()}"):
            label(text, term, live)
            st.html(f"<div class='{'big' if big else 'val'}'>{value}</div><div class='note'>{note}</div>")


def table(data: pd.DataFrame, **options):
    """st.table with number columns lined up on the right and text on the left."""
    first = 1 if options.get("hide_index") else 2
    one = r"[^A-Za-z]*\d[^A-Za-z]*([TBMx]|bn)?"
    number = re.compile(rf"^{one}( to {one})?$|^(n/a|None|-|)$")
    right = [k for k, c in enumerate(data.columns, first) if k > 1 and all(number.match(str(v).replace("\\", "").replace("**", "").replace("C$", "$")) for v in data[c])]
    with st.container(key=f"tab{_next_id()}" + "".join(f"_n{k}" for k in right)):
        st.table(data, **options)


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
        title=dict(text=f"<b>{title}</b>" if title else "", font=dict(size=14, color=INK), x=0, xanchor="left"), height=height,
        margin=dict(l=8, r=16, t=64 if legend and title else 44 if title else 24, b=8),
        plot_bgcolor="white", paper_bgcolor="white", font=dict(color=MUTED, size=12, family=f"{FONT}, sans-serif"),
        hovermode="x unified", showlegend=legend, hoverlabel=dict(bgcolor="white", bordercolor=GRID, font_color=INK),
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, title=None))
    fig.update_xaxes(gridcolor=GRID, showgrid=False, zeroline=False, tickformat=xfmt, automargin=True)
    fig.update_yaxes(gridcolor=GRID, showgrid=ygrid, zeroline=False, tickformat=yfmt, automargin=True, ticklabelstandoff=5)
    return fig


def show(fig: go.Figure, alt: str | None = None):
    """Draw a chart. `alt` is what a screen reader says. Without one, the chart's title is used."""
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False}, alt=alt or re.sub('<.*?>', ' ', fig.layout.title.text or '').strip() or None)


def read_this(text: str):
    """One-line reading guide under a chart. Hidden when reading guides are off."""
    if kept("guides", True):
        st.caption(esc(f"**How to read this:** {text}"))
