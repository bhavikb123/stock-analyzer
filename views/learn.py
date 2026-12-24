"""Learn: a short course, practice on past prices, three calculators and the full glossary."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from stockapp import lessons
from stockapp.glossary import GROUPS, TERMS
from ui import BLUE, GREY, ORANGE, esc, kept, label, show, style
from views import practise_tab

st.title("Learn to analyse a stock", anchor=False)
tab_course, tab_play, tab_calc, tab_terms = st.tabs(["Course", "Practise", "Calculators", "Glossary"])

with tab_course:
    done = sum(kept(f"quiz_{k}", None) == L["options"][L["answer"]] for k, L in enumerate(lessons.LESSONS))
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

with tab_play:
    practise_tab.draw()

with tab_calc:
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
        fig = go.Figure(go.Bar(x=L_, y=G, marker_color=[ORANGE if v == loss else GREY for v in L_], hovertemplate="%{y:.0%} gain needed<extra></extra>"))
        fig.update_xaxes(title="Loss", ticksuffix="%")
        show(style(fig, "Gain needed to recover", 300, ".0%", legend=False))
    with c:
        st.markdown("One thousand people pick stocks **at random** for some years. Nobody has any skill. How many beat the market every year?")
        n = st.slider("Years in a row", 1, 10, 5)
        wins = np.random.default_rng(7).random((1000, 10)) < 0.5
        alive = [int(wins[:, :k].all(1).sum()) for k in range(1, 11)]
        st.markdown(f"### {alive[n - 1]} of them")
        fig = go.Figure(go.Bar(x=list(range(1, 11)), y=alive, marker_color=[ORANGE if k == n else GREY for k in range(1, 11)],
                               text=alive, textposition="outside", cliponaxis=False, hovertemplate="%{y} people<extra></extra>"))
        fig.update_xaxes(title="Years in a row", dtick=1)
        show(style(fig, "Simulated: people who beat the market every year by pure luck", 300, legend=False))
        st.markdown("Those people look like geniuses, and some would sell you a course. That's why this tool checks whether a result can be told apart from luck.")

with tab_terms:
    q = st.text_input("Search", placeholder="beta, margin, bias...", label_visibility="collapsed").lower().strip()
    for grp in GROUPS:
        hits = [t for t in TERMS.values() if t["group"] == grp and (not q or q in " ".join(t.values()).lower())]
        if hits:
            with st.expander(f"{grp} ({len(hits)})", expanded=bool(q)):
                for t in hits:
                    st.markdown(esc(f"**{t['term']}**  \n**What it is:** {t['what']}  \n**Why it matters:** {t['why']}  \n**Watch out:** {t['watch']}"))
