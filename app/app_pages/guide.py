"""Guide page: the user guide (docs/USER_GUIDE.md) rendered in the app."""
import os

import streamlit as st

GUIDE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                     "docs", "USER_GUIDE.md")


@st.cache_data(show_spinner=False, max_entries=1)
def _guide() -> str:
    with open(GUIDE, encoding="utf-8") as fh:
        return fh.read()


st.image(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets",
                      "co2dash_logo_app.png"), width=420)
st.title("Guide")
try:
    text = _guide()
    if text.startswith("# "):                  # the page title replaces the H1
        text = text.split("\n", 1)[1]
    st.markdown(text)
except OSError:
    st.error("The guide file is missing from this installation "
             "(docs/USER_GUIDE.md).", icon=":material/error:")
