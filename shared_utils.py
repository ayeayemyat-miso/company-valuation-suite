"""Small Streamlit helper shared by the pages."""
import streamlit as st


def keep_inputs(page, belongs):
    """Keep a page's inputs when the visitor opens another page and comes back.

    Streamlit forgets a widget's value as soon as a page is left. Call this before the page draws
    its widgets: it copies their current values aside, and puts them back if Streamlit dropped them.
    `belongs(key)` says which widget keys are this page's inputs (never buttons or file uploaders,
    whose values cannot be set).
    """
    saved = st.session_state.setdefault(f"_inputs_{page}", {})
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and not key.startswith("_inputs_") and belongs(key):
            saved[key] = st.session_state[key]
    for key, value in saved.items():
        if key not in st.session_state:
            st.session_state[key] = value
