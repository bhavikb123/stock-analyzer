"""Shared look: formatting, the info circles and chart styling."""
from __future__ import annotations

import math
import time

import plotly.graph_objects as go
import streamlit as st

from stockapp.glossary import TERMS
from stockapp.weights import rebalance

import os
LOOK = os.environ.get("LOOK", "a")
FONT = {"a": "Libre Franklin", "b": "Instrument Sans", "c": "Familjen Grotesk"}[LOOK]
BLUE, ORANGE, AQUA, TINT = {"a": ("#00608f", "#a8412c", "#8a7a3b", "#c9dfea"), "b": ("#17694a", "#b9761a", "#4d7f9e", "#cfe3d6"), "c": ("#2f2b7a", "#c2502a", "#3d8a7d", "#d7d6ee")}[LOOK]
INK, MUTED, GRID, GREY = "#17191a", "#565c5f", "#e3e5e4", "#a9afb1"

CSS = """<style>
:root {--ink: INK_; --muted: MUTED_; --line: #d5d8d7; --accent: ACCENT_; --tint: TINT_;}
.block-container {padding-top: 4.4rem; padding-bottom: 3rem; max-width: 1120px;}
/* the menu lines up with the page and marks the open page with a line, not a pill */
[data-testid="stToolbar"] {padding-left: max(1rem, calc((100vw - 1120px) / 2 + 5rem - 8px)) !important;}
[data-testid="stTopNavLink"] {background: none !important; border-radius: 0 !important; padding: 6px 0 !important; margin: 0 20px 0 0 !important; border-bottom: 2px solid transparent;}
[data-testid="stTopNavLink"][aria-current="page"] {border-bottom-color: var(--ink);}
/* the info circle: quiet until pointed at */
[class*="st-key-info"] {flex-shrink: 0 !important; padding-right: 4px;}
[class*="st-key-info"] button {min-height: 0; padding: 0 2px; color: #7b8285; border: 0;}
[class*="st-key-info"] button:hover, [class*="st-key-info"] button:focus-visible {color: var(--accent);}
[class*="st-key-info"] button [data-testid="stIconMaterial"] {font-size: .92rem;}
[class*="st-key-info"] button > div > div:last-child:not(:first-child) {display: none;}
[class*="st-key-head"] {margin-top: 1rem;}
[class*="st-key-head"], [class*="st-key-name"] {max-width: 100%;}
[class*="st-key-head"] > :not(:last-child), [class*="st-key-name"] > :not(:last-child) {flex: 0 1 auto !important; min-width: 0 !important; width: auto !important;}
.val {font-size: 1.3rem; font-weight: 600; line-height: 1.25; font-variant-numeric: tabular-nums;}
.big {font-size: 1.7rem; font-weight: 650; line-height: 1.15; font-variant-numeric: tabular-nums;}
.note {font-size: .85rem; color: var(--muted); line-height: 1.4; margin-bottom: .5rem;}
.co {font-size: 2.3rem; font-weight: 700; line-height: 1.08; letter-spacing: -.015em;}
.px {font-size: 2.3rem; font-weight: 700; line-height: 1.08; letter-spacing: -.015em; font-variant-numeric: tabular-nums; text-align: right;}
.sub {font-size: .88rem; color: var(--muted); margin-top: .3rem;}
.r {text-align: right;}
.answer {font-size: 1.35rem; line-height: 1.4; margin: .2rem 0 .1rem;}
.answer b {font-weight: 650;}
/* the four answers: one line each, like a statement */
.st-key-answers {border-top: 2px solid var(--ink); gap: 0 !important; margin-top: .6rem;}
[class*="st-key-row_"] {border-bottom: 1px solid var(--line); padding: .7rem 0 .65rem;}
[class*="st-key-row_"] .big {white-space: nowrap;}
[class*="st-key-row_"] .note {margin: 0;}
[class*="st-key-row_"] [data-testid="stPageLink"] {display: flex; justify-content: flex-end;}
[data-testid="stPageLink"] a {padding: 0 !important; background: none !important;}
[data-testid="stMain"] [data-testid="stPageLink"] a p {text-decoration: underline; text-decoration-color: #9aa0a2; text-underline-offset: 3px; text-decoration-thickness: 1px;}
[data-testid="stPageLink"] a:hover p {text-decoration-color: currentColor;}
/* today's price, fair value and the one-year range on one line */
.ruler {position: relative; height: 104px; margin: 1.1rem 0 .4rem; font-size: .85rem; line-height: 1.3; font-variant-numeric: tabular-nums;}
.ruler .axis {position: absolute; left: 0; right: 0; top: 55px; height: 1px; background: #9aa0a2;}
.ruler .span {position: absolute; top: 48px; height: 15px; background: var(--tint);}
.ruler .m {position: absolute; top: 40px; width: 3px; height: 31px; margin-left: -1px; background: var(--ink);}
.ruler .m.fair {background: none; width: 13px; height: 13px; top: 49px; margin-left: -6px; border-radius: 50%; border: 3px solid var(--accent); background: white;}
.ruler .t {position: absolute; white-space: nowrap;}
[data-testid="stMain"] hr {margin: 1rem 0 .4rem;}
.ruler .t.mid {text-align: center;} .ruler .t.right {text-align: right;}
.ruler .t b {font-weight: 650;}
.ruler .up {top: 0;}
.ruler .dn {top: 70px; color: var(--muted);}
/* small numbers in rows with a thin line above */
.st-key-twoup_key > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {border-top: 1px solid var(--line); padding-top: .55rem;}
/* a formula, written out: name above, number, meaning below */
.eq {display: flex; flex-wrap: wrap; align-items: flex-start; gap: 12px 11px; margin: .3rem 0 .6rem;}
.eq > .pair {display: flex; align-items: flex-start; gap: 11px;}
.eq span {display: block; font-size: .82rem; color: var(--muted); line-height: 1.35;}
.eq b {display: inline-block; font-size: 1.2rem; font-weight: 600; line-height: 1.4; font-variant-numeric: tabular-nums;}
.eq .out b {border-bottom: 3px double var(--ink);}
.eq em {display: block; font-style: normal; font-size: .78rem; color: var(--muted); line-height: 1.35; max-width: 170px; margin-top: 2px;}
.eq i {font-style: normal; font-size: 1.2rem; color: var(--muted); margin-top: 1.12rem; line-height: 1.4;}
/* fold-outs: a line, not a box */
[data-testid="stExpander"] details {border: 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); border-radius: 0;}
[data-testid="stExpander"] summary {padding-left: 0; background: none !important;}
[data-testid="stExpanderDetails"] {padding-left: 0; padding-right: 0;}
[data-testid="stCaptionContainer"] {color: var(--muted); opacity: 1;}
.hundred {display: grid; grid-template-columns: repeat(20, 1fr); gap: 3px; max-width: 420px; margin: .3rem 0 .6rem;}
.hundred i {aspect-ratio: 1; background: var(--accent);}
.hundred i.miss {background: SECOND_;}
SKIN_
/* a row of links to every page, only on a phone, where the menu at the top folds away */
.st-key-phone_nav {display: none;}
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
SKIN = {
 "a": """.co, .px {font-weight: 800; letter-spacing: -.025em;}
[data-testid="stHeader"] {border-top: 6px solid var(--ink);}
[class*="st-key-head"] {border-top: 2px solid var(--ink); padding-top: .5rem; width: 100% !important;}
[data-testid="stLayoutWrapper"]:has(> [data-testid="stHorizontalBlock"] [class*="st-key-head"] ~ *) {}
[class*="st-key-head"] h3 {font-weight: 750 !important;}""",
 "b": """[data-testid="stHeader"] {background: #11382b;}
[data-testid="stTopNavLink"] p, [data-testid="stTopNavLink"] span {color: #cfdcd4 !important;}
[data-testid="stTopNavLink"][aria-current="page"] {border-bottom-color: #f0c75e;}
[data-testid="stTopNavLink"][aria-current="page"] p {color: white !important;}
.block-container {padding-top: 3rem;}
.st-key-mast {background: #11382b; box-shadow: 0 0 0 100vmax #11382b; clip-path: inset(-30px -100vmax 0); padding: 1.6rem 0 1.5rem; margin-bottom: .6rem;}
.st-key-mast .co, .st-key-mast .px {color: white;} .st-key-mast .sub {color: #b9cbc1;}
.st-key-mast [data-testid="stSelectbox"] [data-baseweb="select"] > div, .st-key-mast [data-testid="stSelectbox"] [role="group"], .st-key-mast [data-testid="stSelectbox"] input {background-color: #1d4939 !important; color: white !important; border-color: #3c6554 !important;}
.st-key-mast [data-testid="stSelectbox"] svg, .st-key-mast [data-testid="stSelectbox"] span, .st-key-mast [data-testid="stSelectbox"] button {background: transparent !important; border: 0 !important; color: #dbe6e0 !important;}
.st-key-mast label, .st-key-mast label p, .st-key-mast [data-testid="stTooltipIcon"] * {stroke: #dbe6e0; color: #dbe6e0 !important;}
.st-key-mast [data-testid="stPopoverButton"] {background: transparent; color: #dbe6e0; border-color: #3c6554;}
.st-key-answers {border-top: 0; margin-top: 0;}""",
 "c": """.big, .answer b {display: inline; background: linear-gradient(transparent 52%, #ffe27a 52%, #ffe27a 94%, transparent 94%); padding: 0 .15em; margin-left: -.15em; box-decoration-break: clone; -webkit-box-decoration-break: clone;}
.st-key-answers {border-top: 1px solid var(--line);}
.eq .out b {border: 0; background: linear-gradient(transparent 52%, #ffe27a 52%, #ffe27a 94%, transparent 94%); padding: 0 .15em;}
[data-testid="stTopNavLink"][aria-current="page"] {border-bottom: 0; background: linear-gradient(transparent 58%, #ffe27a 58%, #ffe27a 84%, transparent 84%) !important;}
[class*="st-key-head"] h3 {font-size: 1.5rem !important;}""",
}[LOOK]
for _k, _v in (("SKIN_", SKIN), ("INK_", INK), ("MUTED_", MUTED), ("ACCENT_", BLUE), ("TINT_", TINT), ("SECOND_", ORANGE)):
    CSS = CSS.replace(_k, _v)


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


def ruler(price: float, fair: float, low: float, high: float, cur: str):
    """Today's price, our fair value and the likely one-year range, drawn to scale on one line."""
    marks = [x for x in (price, fair, low, high) if ok(x)]
    pad = (max(marks) - min(marks)) * .06
    lo, hi = min(marks) - pad, max(marks) + pad
    at = lambda x: (x - lo) / (hi - lo) * 100  # noqa: E731

    def text(x, name, cls, side):
        shift = {"left": "translateX(0)", "mid": "translateX(-50%)", "right": "translateX(-100%)"}[side]
        return f"<div class='t {cls} {side}' style='left:{at(x):.2f}%;transform:{shift}'>{name}<br><b>{money(x, cur)}</b></div>"
    near = ok(fair) and abs(at(price) - at(fair)) < 22           # two labels this close would overlap, so they face away from each other
    side = lambda x, other: ("right" if x < other else "left") if near else "left" if at(x) < 8 else "right" if at(x) > 92 else "mid"  # noqa: E731
    st.html(f"<div class='ruler' role='img' aria-label='Price today {money(price, cur)}, likely range in 1 year {money(low, cur)} to {money(high, cur)}"
            + (f", fair value {money(fair, cur)}" if ok(fair) else "") + "'><div class='axis'></div>"
            f"<div class='span' style='left:{at(low):.2f}%;width:{at(high) - at(low):.2f}%'></div>"
            f"<div class='m' style='left:{at(price):.2f}%'></div>" + text(price, "Today", "up", side(price, fair))
            + (f"<div class='m fair' style='left:{at(fair):.2f}%'></div>" + text(fair, "Fair value", "up", side(fair, price)) if ok(fair) else "")
            + text(low, "Low end in 1 year", "dn", "left") + text(high, "High end in 1 year", "dn", "right") + "</div>")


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
        plot_bgcolor="white", paper_bgcolor="white", font=dict(color=MUTED, size=12, family=f"{FONT}, sans-serif"),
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
