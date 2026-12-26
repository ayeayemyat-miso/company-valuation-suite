"""Football field in enterprise-value terms, built from whatever the step-by-step pages have saved."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from valuation import case_study as cs  # noqa: E402

st.set_page_config(page_title="Football Field", layout="wide")

st.markdown("""
<style>
/* Main background - LIGHT GREEN */
.stApp {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
}

/* Force ALL text to be dark */
body, .stApp, .main, .stMarkdown, .stText, p, div, span, li, ul, ol, h1, h2, h3, h4, h5, h6 {
    color: #1e293b !important;
}

/* Force bold text to be dark blue */
strong, b {
    color: #0d47a1 !important;
}

/* Section Header */
.section-header {
    font-size: 28px;
    font-weight: 700;
    color: #0d47a1;
    margin: 30px 0 20px 0;
    padding-bottom: 10px;
    border-bottom: 3px solid #0d47a1;
    display: inline-block;
}

/* Card styling */
.info-card, .success-card, .warning-card, .verdict-card {
    background-color: white;
    border-radius: 15px;
    padding: 20px;
    margin-bottom: 20px;
    box-shadow: 0 2px 5px rgba(0,0,0,0.1);
}

.info-card {
    border-left: 5px solid #2196f3;
}

.success-card {
    border-left: 5px solid #4caf50;
}

.warning-card {
    border-left: 5px solid #ff9800;
}

.verdict-card {
    border-left: 5px solid #0d47a1;
}

/* Button styling */
.stButton button {
    background: #0d47a1;
    color: white !important;
}

/* Headers */
h1, h2, h3 {
    color: #0d47a1 !important;
}
.stButton button p {
    color: white !important;
}
</style>
""", unsafe_allow_html=True)

st.title("🎯 Football Field - Valuation Ranges")
st.markdown("*Compare enterprise value ranges from the step-by-step pages. For a per-share version on current data, "
            "use the Company Valuation page.*")

# Results live in this browser session only, so visitors never see each other's numbers.
state = st.session_state.setdefault("valuation_state", {})
# (state prefix, label, counts as a valuation method?)
METHODS = [("comps", "Comparable companies", True), ("dcf", "DCF", True),
           ("ev_52wk", "52-week trading range", False)]


def load_case_study():
    s = {k: cs.stats(p[k] for p in cs.sample_peers()) for k in ("EV/Rev LTM", "EV/EBITDA LTM")}
    ends = [m * v for k, m in (("EV/Rev LTM", cs.REVENUE), ("EV/EBITDA LTM", cs.EBITDA))
            for v in (s[k]["Low"], s[k]["High"])]
    st.session_state["valuation_state"] = {
        "comps_low": min(ends), "comps_high": max(ends), "comps_company": cs.NAME,
        "dcf_low": cs.DCF_EV_LOW, "dcf_high": cs.DCF_EV_HIGH, "dcf_company": cs.NAME,
        "ev_52wk_low": cs.EV_52W_LOW, "ev_52wk_high": cs.EV_52W_HIGH, "ev_52wk_company": cs.NAME,
        "current_ev": cs.enterprise_value(cs.PRICE)}


b1, b2 = st.columns(2)
b1.button("📋 Load the Tesla FY2023 case study", on_click=load_case_study, width="stretch")
b2.button("🗑️ Clear saved results", on_click=lambda: st.session_state.pop("valuation_state", None), width="stretch")
state = st.session_state.get("valuation_state", {})

bars, missing = [], []
for prefix, label, is_method in METHODS:
    lo, hi = state.get(f"{prefix}_low"), state.get(f"{prefix}_high")
    if lo is None or hi is None:
        missing.append(label)
    else:
        bars.append((label, float(lo), float(hi), is_method, state.get(f"{prefix}_company") or "not named"))

if missing:
    st.info("Not available yet: " + ", ".join(missing) + ". Run the matching page first, or load the case study.")
if not bars:
    st.stop()
companies = sorted({b[4] for b in bars})
if len(companies) > 1:
    st.warning("⚠️ These results belong to different companies or dates (" + "; ".join(companies)
               + "), so they should not be compared. Rerun the pages for one company.")
    if not st.checkbox("The names differ but it is the same company and date: show the chart"):
        st.stop()
st.caption(f"Company: {'; '.join(companies)}. Amounts in millions.")

current_ev = state.get("current_ev")
current_ev = st.number_input("Current enterprise value for reference (m)", min_value=0.0, step=1000.0,
                             value=max(float(current_ev or 0), 0.0), help="0 hides the reference line.")

fig = go.Figure()
for label, lo, hi, is_method, _ in reversed(bars):
    fig.add_trace(go.Bar(y=[label], x=[hi - lo], base=[lo], orientation="h", showlegend=False,
                         marker_color="#1f4e79" if is_method else "#b0bec5",
                         text=f"{lo:,.0f} – {hi:,.0f}", textposition="auto",
                         hovertemplate=f"{label}<br>{lo:,.0f} – {hi:,.0f}<extra></extra>"))
if current_ev:
    fig.add_vline(x=current_ev, line_dash="dash", line_color="#c00000",
                  annotation_text=f"Current EV {current_ev:,.0f}", annotation_position="top")
fig.update_layout(height=120 + 70 * len(bars), xaxis_title="Enterprise value (millions)",
                  margin=dict(l=10, r=10, t=40, b=10))
st.plotly_chart(fig, width="stretch")


def position(lo, hi):
    if not current_ev:
        return "n/a"
    return "below the range" if current_ev < lo else "above the range" if current_ev > hi else "inside the range"


st.dataframe(pd.DataFrame([{"Method": b[0], "Low (m)": f"{b[1]:,.0f}", "High (m)": f"{b[2]:,.0f}",
                            "Midpoint (m)": f"{(b[1] + b[2]) / 2:,.0f}", "Current EV is": position(b[1], b[2])}
                           for b in bars]), width="stretch", hide_index=True)

st.subheader("How to read it")
valued = [b for b in bars if b[3]]
if current_ev and valued:
    st.markdown("\n".join(f"- **{b[0]}:** the market values the company **{position(b[1], b[2])}** this method gives."
                          for b in valued))
st.markdown("""
- A market value above a range means investors expect more than that method assumes; below means less.
  It does not say which side is right.
- The 52-week range (grey) shows where the market has priced the company. It is not a valuation method,
  so it is not counted as evidence of cheap or expensive.
- A wide bar means the method is uncertain for this company.
""")
st.caption("For education only, not investment advice.")
