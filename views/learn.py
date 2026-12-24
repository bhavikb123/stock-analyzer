"""Learn: every finance term in the app, in plain words."""
import streamlit as st

from stockapp.glossary import GROUPS, TERMS
from ui import esc, label

label("Glossary", None, heading=True)
st.caption(f"All {len(TERMS)} finance terms this app uses, in plain words. They're the same explanations as behind the info signs.")
q = st.text_input("Search", placeholder="Search for a term, like beta or margin", label_visibility="collapsed").lower().strip()
found = 0
for grp in GROUPS:
    hits = [t for t in TERMS.values() if t["group"] == grp and (not q or q in " ".join(t.values()).lower())]
    # A search shows the terms with that name first, then the ones that only mention it
    hits.sort(key=lambda t: (q not in t["term"].lower() if q else False, t["term"].lower()))
    found += len(hits)
    if hits:
        with st.expander(f"{grp} ({len(hits)})", expanded=bool(q)):
            for t in hits:
                st.markdown(esc(f"**{t['term']}**  \n{t['what']}  \n**Why it matters:** {t['why']}  \n**Watch out:** {t['watch']}"))
if not found:
    st.info("No term matches that. Try a shorter word.")
