import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uuid

import numpy as np
import pandas as pd
import streamlit as st

from shared_utils import keep_inputs  # noqa: E402
from valuation import case_study as cs  # noqa: E402

st.set_page_config(page_title="Comparable Company Analysis", layout="wide")

# ============================================================================
# CUSTOM CSS - MATCHING BEGINNER DASHBOARD
# ============================================================================
st.markdown("""
<style>
/* Main background - LIGHT GREEN */
.stApp {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
}

/* ========== SIDEBAR STYLING (WHITE TEXT) ========== */
.css-1d391kg, [data-testid="stSidebar"] {
    background: linear-gradient(180deg, #1e3a5f 0%, #0d47a1 100%);
}
.css-1d391kg .stMarkdown, 
.css-1d391kg label, 
.css-1d391kg p,
.css-1d391kg .stTextInput label,
.css-1d391kg .stNumberInput label,
.css-1d391kg .stSelectbox label,
.css-1d391kg .stRadio label,
[data-testid="stSidebar"] .stMarkdown,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] p {
    color: white !important;
}
.css-1d391kg h1, .css-1d391kg h2, .css-1d391kg h3,
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
    color: white !important;
}
.css-1d391kg .stSuccess,
[data-testid="stSidebar"] .stSuccess {
    color: #c8e6c9 !important;
}
.css-1d391kg .stButton button p,
[data-testid="stSidebar"] .stButton button p {
    color: white !important;
}

/* ========== MAIN CONTENT STYLING (DARK TEXT) ========== */
.stMarkdown, .stText, .stCaption, p, span, div {
    color: #1e293b;
}

/* Modern Card Style */
.modern-card {
    background: rgba(255, 255, 255, 0.95);
    backdrop-filter: blur(10px);
    border-radius: 20px;
    padding: 20px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.2);
    margin-bottom: 20px;
    transition: transform 0.2s, box-shadow 0.2s;
    color: #1e293b;
}
.modern-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 12px 40px rgba(0, 0, 0, 0.12);
}
.modern-card b, .modern-card strong {
    color: #0d47a1;
}

/* Value Card */
.value-card {
    background: linear-gradient(135deg, #1e3a5f 0%, #0d47a1 100%);
    border-radius: 20px;
    padding: 25px;
    text-align: center;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
}
.value-card .value-label {
    font-size: 16px;
    color: rgba(255, 255, 255, 0.9);
}
.value-card .value-number {
    font-size: 42px;
    font-weight: 800;
    color: #ffd700;
    margin: 15px 0;
}
.value-card .value-formula {
    font-size: 14px;
    color: rgba(255, 255, 255, 0.7);
}

/* Section Header */
.section-header {
    font-size: 24px;
    font-weight: 700;
    color: #0d47a1;
    margin: 20px 0 15px 0;
    padding-bottom: 10px;
    border-bottom: 3px solid #0d47a1;
    display: inline-block;
}

/* Info Box */
.info-box {
    background: linear-gradient(135deg, #e3f2fd 0%, #bbdefb 100%);
    padding: 12px 16px;
    border-radius: 12px;
    border-left: 4px solid #2196f3;
    margin: 10px 0;
    color: #0d47a1;
}
.info-box b {
    color: #0d47a1;
}

/* Success Box */
.success-box {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
    padding: 12px 16px;
    border-radius: 12px;
    border-left: 4px solid #4caf50;
    margin: 10px 0;
    color: #1b5e20;
}

/* Warning Box */
.warning-box {
    background: linear-gradient(135deg, #fff3e0 0%, #ffe0b2 100%);
    padding: 12px 16px;
    border-radius: 12px;
    border-left: 4px solid #ff9800;
    margin: 10px 0;
    color: #e65100;
}

/* Expander styling */
.streamlit-expanderHeader {
    background-color: rgba(13, 71, 161, 0.05);
    border-radius: 10px;
    font-weight: 600;
    color: #0d47a1;
}
.streamlit-expanderContent {
    background-color: rgba(255, 255, 255, 0.95);
    border-radius: 0 0 10px 10px;
    padding: 15px;
}

/* Button styling */
.stButton button {
    background: linear-gradient(135deg, #0d47a1 0%, #1565c0 100%);
    color: white;
    border: none;
    border-radius: 10px;
    padding: 8px 20px;
    font-weight: 600;
    transition: all 0.3s ease;
}
.stButton button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(13, 71, 161, 0.3);
}

/* Headers */
h1, h2, h3, h4 {
    color: #0d47a1;
}

/* Dataframe */
.stDataFrame {
    background-color: white;
    border-radius: 12px;
}
[data-testid="stSidebar"] :is(h1, h2, h3) :is(span, div) {
    color: white !important;
}
.stButton button p {
    color: white !important;
}
</style>
""", unsafe_allow_html=True)

# ============================================================================
# HEADER
# ============================================================================
col_logo, col_title = st.columns([1, 5])
with col_logo:
    st.markdown("## 🏢")
with col_title:
    st.markdown('<h1 style="color: #0d47a1;">Comparable Company Analysis</h1>', unsafe_allow_html=True)
    st.markdown('<p style="color: #1e293b; font-size: 16px;"><i>Value any company using peer multiples</i></p>', unsafe_allow_html=True)

st.markdown("---")

# ============================================================================
# INITIALIZE SESSION STATE WITH DEFAULT SAMPLE DATA
# ============================================================================
def with_id(peer, uid=None):
    """Widgets are keyed by this id, so deleting a peer cannot shift values onto its neighbour."""
    return {**peer, "id": uid or uuid.uuid4().hex[:8]}


def get_default_peers():
    return [with_id(p) for p in cs.sample_peers()]


def x(v):
    """Multiple for display; missing or not meaningful -> n/a."""
    return "n/a" if v is None or v != v else f"{v:.2f}x"


# Initialize session state
if "manual_peers" not in st.session_state:
    st.session_state.manual_peers = get_default_peers()

TARGET = {"target_name": cs.NAME, "target_revenue": cs.REVENUE, "target_ebitda": cs.EBITDA}
keep_inputs("comps", lambda key: key in TARGET)
for key, value in TARGET.items():
    st.session_state.setdefault(key, value)

# ============================================================================
# SIDEBAR - PEER DATA INPUT METHODS
# ============================================================================
with st.sidebar:
    st.markdown("## 📊 Peer Data Input")
    st.markdown("---")
    
    # Display current peer count
    st.markdown(f"**Current Peers:** {len(st.session_state.manual_peers)} companies")
    
    st.markdown("---")
    
    input_method = st.radio(
        "Choose input method:",
        ["✏️ Manual Entry (Add/Edit Peers)", "📁 Upload CSV File"],
        horizontal=False
    )
    
    st.markdown("---")
    
    # ========================================================================
    # MANUAL ENTRY FORM (ALWAYS VISIBLE)
    # ========================================================================
    st.markdown("### ➕ Add New Peer")
    
    with st.form("add_peer_form"):
        company_name = st.text_input("Company Name", key="new_peer_name")
        
        col1, col2 = st.columns(2)
        with col1:
            market_cap = st.number_input("Market Cap (M)", value=0, step=1000, key="new_mc")
            total_debt = st.number_input("Total Debt (M)", value=0, step=1000, key="new_debt")
            cash = st.number_input("Cash (M)", value=0, step=1000, key="new_cash")
        with col2:
            revenue = st.number_input("LTM Revenue (M)", value=0, step=1000, key="new_rev")
            ebitda = st.number_input("LTM EBITDA (M)", value=0, step=1000, key="new_ebitda")
        
        submitted = st.form_submit_button("➕ Add Peer Company")
        
        if submitted and company_name:
            st.session_state.manual_peers.append(
                with_id(cs.make_peer(company_name, market_cap, total_debt, cash, revenue, ebitda)))
            st.success(f"✅ Added {company_name}")
            st.rerun()
    
    st.markdown("---")
    
    # ========================================================================
    # CSV UPLOAD
    # ========================================================================
    if input_method == "📁 Upload CSV File":
        st.markdown("### 📁 Upload CSV")
        st.markdown("Required columns:")
        st.caption("Company Name, Market Cap (M), Total Debt (M), Cash (M), LTM Revenue (M), LTM EBITDA (M)")
        
        uploaded_file = st.file_uploader("Choose CSV file", type="csv")
        
        # A button, not "on upload": the file stays attached, so loading it on every run would loop forever.
        if uploaded_file and st.button("📥 Replace peers with this file", width="stretch"):
            required = ["Company Name", "Market Cap (M)", "Total Debt (M)", "Cash (M)", "LTM Revenue (M)", "LTM EBITDA (M)"]
            try:
                df = pd.read_csv(uploaded_file, thousands=",")
                absent = [c for c in required if c not in df.columns]
                if absent:
                    raise ValueError("missing columns: " + ", ".join(absent))
                df = df[required].dropna(how="all")
                if df.empty:
                    raise ValueError("the file has no rows")
                if df.isna().any().any():
                    raise ValueError("some cells are empty")
                numbers = df[required[1:]].apply(pd.to_numeric)  # raises on text
                if not np.isfinite(numbers).all().all():
                    raise ValueError("some numbers are infinite")
                if (numbers[required[1]] <= 0).any() or (numbers[required[4]] <= 0).any() or (numbers[required[2:4]] < 0).any().any():
                    raise ValueError("market cap and revenue must be above zero; debt and cash cannot be negative "
                                     "(EBITDA can be)")
                df[required[1:]] = numbers.astype(float)
                new_peers = [with_id(cs.make_peer(str(r[0]), *r[1:])) for r in df.itertuples(index=False, name=None)]
            except Exception as e:
                st.error(f"Could not load the file: {e}")
            else:
                st.session_state.manual_peers = new_peers
                st.rerun()
    
    st.markdown("---")
    
    # ========================================================================
    # MANAGE PEERS
    # ========================================================================
    st.markdown("### 🗑️ Manage Peers")
    
    if st.button("🗑️ Delete All Peers", width="stretch"):
        st.session_state.manual_peers = []
        st.success("Deleted all peers")
        st.rerun()
    
    if st.button("📋 Reset to Sample Peers (2 companies)", width="stretch"):
        st.session_state.manual_peers = get_default_peers()
        st.success("Reset to sample peers")
        st.rerun()

# ============================================================================
# FUNCTIONS
# ============================================================================
def calculate_peer_stats(peers_df):
    """High, mean, median, low per multiple; None if fewer than two peers have a meaningful one."""
    return {m: cs.stats(peers_df[m]) for m in ["EV/Rev LTM", "EV/EBITDA LTM"]}


def value_target_company(target_metrics, peer_stats):
    """Apply peer multiples to the target. Methods without usable multiples or metric are left out."""
    out = {}
    for method, metric, multiple in [("Based on EV/Revenue LTM", "LTM Revenue", "EV/Rev LTM"),
                                     ("Based on EV/EBITDA LTM", "LTM EBITDA", "EV/EBITDA LTM")]:
        if peer_stats[multiple] and target_metrics[metric] > 0:
            out[method] = {k: target_metrics[metric] * v for k, v in peer_stats[multiple].items()}
    return out


valuations = {}

# ============================================================================
# MAIN DISPLAY
# ============================================================================
if st.session_state.manual_peers:
    peers_df = pd.DataFrame(st.session_state.manual_peers)
    
    # ========================================================================
    # PEER TABLE WITH EDIT/DELETE
    # ========================================================================
    st.markdown('<div class="section-header">📊 Peer Companies</div>', unsafe_allow_html=True)
    
    # Display peer table with edit/delete options
    for i, peer in enumerate(st.session_state.manual_peers):
        uid = peer["id"]
        with st.expander(f"✏️ Edit: {peer['Company Name']}"):
            col1, col2, col3 = st.columns([3, 1, 1])
            
            with col1:
                new_name = st.text_input("Company Name", value=peer["Company Name"], key=f"name_{uid}")
                new_mc = st.number_input("Market Cap (M)", value=peer["Market Cap (M)"], step=1000.0, key=f"mc_{uid}")
                new_debt = st.number_input("Total Debt (M)", value=peer["Total Debt (M)"], step=1000.0, key=f"debt_{uid}")
                new_cash = st.number_input("Cash (M)", value=peer["Cash (M)"], step=1000.0, key=f"cash_{uid}")
                new_rev = st.number_input("LTM Revenue (M)", value=peer["LTM Revenue (M)"], step=1000.0, key=f"rev_{uid}")
                new_ebitda = st.number_input("LTM EBITDA (M)", value=peer["LTM EBITDA (M)"], step=1000.0, key=f"ebitda_{uid}")
            
            with col2:
                if st.button("💾 Save", key=f"save_{uid}"):
                    st.session_state.manual_peers[i] = with_id(
                        cs.make_peer(new_name, new_mc, new_debt, new_cash, new_rev, new_ebitda), uid)
                    st.success(f"Saved {new_name}")
                    st.rerun()
            
            with col3:
                if st.button("🗑️ Delete", key=f"delete_{uid}"):
                    st.session_state.manual_peers.pop(i)
                    st.success(f"Deleted {peer['Company Name']}")
                    st.rerun()
    
    # Display summary table
    st.markdown('<div class="section-header">📋 Peer Summary</div>', unsafe_allow_html=True)
    
    display_cols = ["Company Name", "Market Cap (M)", "Enterprise Value (M)", "EV/Rev LTM", "EV/EBITDA LTM"]
    st.dataframe(peers_df[display_cols].style.format({
        "Market Cap (M)": "${:,.0f}M",
        "Enterprise Value (M)": "${:,.0f}M",
        "EV/Rev LTM": x,
        "EV/EBITDA LTM": x
    }), width="stretch", hide_index=True)
    
    # ========================================================================
    # PEER SELECTION FOR ANALYSIS
    # ========================================================================
    st.markdown('<div class="section-header">✅ Select Peers for Analysis</div>', unsafe_allow_html=True)
    
    st.caption("Sample peers: FY2023 statements and prices of 19 April 2024 (Yahoo Finance), BYD converted to USD. "
               "GM's debt includes its financing arm, which raises its multiples. n/a = not meaningful, left out of the statistics.")
    all_peers = list(zip(peers_df["id"], peers_df["Company Name"]))
    selected_peers = []
    
    cols = st.columns(4)
    for i, (uid, peer) in enumerate(all_peers):
        with cols[i % 4]:
            default_selected = True if len(all_peers) <= 5 else False
            if st.checkbox(peer, value=default_selected, key=f"select_{uid}"):
                selected_peers.append(uid)
    
    if len(selected_peers) >= 2:
        st.markdown(f'<div class="success-box">✅ Selected {len(selected_peers)} peers for analysis</div>', unsafe_allow_html=True)
        
        # Filter selected peers
        filtered_df = peers_df[peers_df["id"].isin(selected_peers)]
        
        # Calculate statistics
        stats = calculate_peer_stats(filtered_df)
        
        # Display statistics table
        st.markdown('<div class="section-header">📈 Peer Multiples Statistics</div>', unsafe_allow_html=True)
        
        stats_data = []
        for multiple, values in stats.items():
            stats_data.append({
                "Multiple": multiple,
                **{k: x(values[k]) if values else "n/a" for k in ("High", "Mean", "Median", "Low")}
            })
        
        stats_df = pd.DataFrame(stats_data)
        st.dataframe(stats_df, width="stretch", hide_index=True)
        
        # ====================================================================
        # TARGET COMPANY INPUT
        # ====================================================================
        st.markdown('<div class="section-header">🎯 Company You Want to Value</div>', unsafe_allow_html=True)
        
        col1, col2 = st.columns(2)
        
        with col1:
            target_name = st.text_input("Company Name", key="target_name")
            target_ltm_revenue = st.number_input("LTM Revenue ($M)", step=1000.0, key="target_revenue")
        
        with col2:
            target_ltm_ebitda = st.number_input("LTM EBITDA ($M)", step=500.0, key="target_ebitda")
        
        target_metrics = {
            "LTM Revenue": target_ltm_revenue,
            "LTM EBITDA": target_ltm_ebitda
        }
        
        # Calculate valuations
        valuations = value_target_company(target_metrics, stats)
        
        # ====================================================================
        # VALUATION RESULTS
        # ====================================================================
        st.markdown(f'<div class="section-header">💰 Implied Enterprise Value for {target_name}</div>', unsafe_allow_html=True)
        
        if not valuations:
            st.warning("No method can be applied: at least two peers need a positive multiple and the target needs "
                       "positive revenue or EBITDA.")
        for method, values in valuations.items():
            st.markdown(f"""
            <div class="modern-card">
                <b style="color: #0d47a1; font-size: 18px;">{method}</b><br>
                <table style="width: 100%; margin-top: 10px;">
                    <tr>
                        <td><b>High:</b></td>
                        <td style="color: #0d47a1; font-weight: 800;">${values['High']:,.0f}M</td>
                        <td><b>Mean:</b></td>
                        <td style="color: #0d47a1; font-weight: 800;">${values['Mean']:,.0f}M</td>
                    </tr>
                    <tr>
                        <td><b>Median:</b></td>
                        <td style="color: #0d47a1; font-weight: 800;">${values['Median']:,.0f}M</td>
                        <td><b>Low:</b></td>
                        <td style="color: #0d47a1; font-weight: 800;">${values['Low']:,.0f}M</td>
                    </tr>
                 </table>
            </div>
            """, unsafe_allow_html=True)
        
        # ====================================================================
        # DETAILED CALCULATIONS EXPANDER
        # ====================================================================
        with st.expander("🔍 View Detailed Calculations"):
            st.markdown("### How Peer Multiples Are Calculated")
            st.markdown("""
            **For each peer company:**
            
            | Calculation | Formula |
            |-------------|---------|
            | Enterprise Value (EV) | Market Cap + Total Debt - Cash |
            | EV/Revenue | Enterprise Value ÷ LTM Revenue |
            | EV/EBITDA | Enterprise Value ÷ LTM EBITDA |
            """)
            
            st.markdown(f"### How {target_name} Is Valued")
            st.markdown(f"""
            **Formula:** Implied EV = Peer Multiple × {target_name}'s Financial Metric
            
            """)
            for method, metric, multiple in [("Based on EV/Revenue LTM", target_ltm_revenue, "EV/Rev LTM"),
                                             ("Based on EV/EBITDA LTM", target_ltm_ebitda, "EV/EBITDA LTM")]:
                if method in valuations:
                    st.markdown(f"- {multiple} median: {stats[multiple]['Median']:.2f}x × \\${metric:,.0f}M = "
                                f"**\\${valuations[method]['Median']:,.0f}M**")
            
            # Show individual peer calculations
            st.markdown("### Individual Peer Calculations")
            calc_data = []
            for _, row in filtered_df.iterrows():
                calc_data.append({
                    "Company": row["Company Name"],
                    "Market Cap": f"${row['Market Cap (M)']:,.0f}M",
                    "Total Debt": f"${row['Total Debt (M)']:,.0f}M",
                    "Cash": f"${row['Cash (M)']:,.0f}M",
                    "EV": f"${row['Enterprise Value (M)']:,.0f}M",
                    "EV/Rev": x(row['EV/Rev LTM']),
                    "EV/EBITDA": x(row['EV/EBITDA LTM'])
                })
            st.dataframe(pd.DataFrame(calc_data), width="stretch", hide_index=True)
        
    else:
        st.markdown(f'<div class="warning-box">⚠️ Please select at least 2 peers for meaningful statistics. Currently selected: {len(selected_peers)}</div>', unsafe_allow_html=True)

else:
    st.markdown('<div class="info-box">💡 No peers added yet. Use the sidebar to add peer companies via manual entry or CSV upload.</div>', unsafe_allow_html=True)
    
    with st.expander("📖 Quick Start Guide"):
        st.markdown("""
        ### Try the Sample Data
        Click **"Reset to Sample Peers"** in the sidebar to load 2 example companies (BYD and General Motors).
        
        ### Then:
        1. Select both peers using checkboxes
        2. Enter your target company's revenue and EBITDA
        3. See the valuation results instantly!
        
        ### To analyze your own companies:
        - **Edit** existing peers by clicking the expander and modifying values
        - **Add** new peers using the form in sidebar
        - **Delete** unwanted peers
        - **Upload CSV** for bulk import
        """)

# Save the comps range for the Football Field (or remove an old one that no longer applies)
state = st.session_state.setdefault("valuation_state", {})
if valuations:
    ends = [v[k] for v in valuations.values() for k in ("Low", "High")]
    state.update(comps_low=min(ends), comps_high=max(ends), comps_company=target_name)
else:
    for key in ("comps_low", "comps_high", "comps_company"):
        state.pop(key, None)

# ============================================================================
# FOOTER
# ============================================================================
st.markdown("---")
st.markdown("""
<div style="text-align: center; padding: 20px;">
    <p style="color: #1b5e20;">💡 <b>Pro Tip:</b> Use 5-10 comparable companies for best results. Exclude outliers with unusually high/low multiples.</p>
    <p style="font-size: 12px; color: #1b5e20;">Built with Streamlit • Comparable Company Analysis Dashboard</p>
</div>
""", unsafe_allow_html=True)
# Add at the very bottom, before the footer
st.markdown("---")
st.markdown("<div style='text-align: center;'>📚 <b>Need help interpreting these results?</b></div>", unsafe_allow_html=True)
col1, col2, col3 = st.columns([1, 2, 1])
with col2:
    if st.button("📖 Open User Guide", width="stretch"):
        st.switch_page("pages/user_guide.py")