import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import streamlit as st

from valuation import case_study as cs  # noqa: E402

st.set_page_config(page_title="User Guide - Valuation Suite", layout="wide")

# ============================================================================
# SIMPLE CSS - FORCES DARK TEXT EVERYWHERE (WORKING VERSION)
# ============================================================================
st.markdown("""
<style>
/* Force ALL text to be dark */
body, .stApp, .main, .stMarkdown, .stText, p, div, span, li, ul, ol, h1, h2, h3, h4, h5, h6 {
    color: #1e293b !important;
}

/* Force bold text to be dark blue */
strong, b {
    color: #0d47a1 !important;
}

/* Make background light green */
.stApp {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
}

/* Card styling with dark text */
.info-card, .success-card, .warning-card {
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

/* Button styling */
.stButton button {
    background: #0d47a1;
    color: white !important;
}

/* Dataframe styling */
.stDataFrame {
    background-color: white;
}

/* Headers */
h1, h2, h3 {
    color: #0d47a1 !important;
}

/* Blockquote styling */
blockquote {
    background-color: #f0f7ff;
    padding: 10px 15px;
    border-radius: 10px;
    border-left: 4px solid #0d47a1;
    margin: 15px 0;
}
.stButton button p {
    color: white !important;
}
</style>
""", unsafe_allow_html=True)

# ============================================================================
# HEADER
# ============================================================================
st.markdown("# 📚 User Guide & Interpretation Guide")
st.markdown("*Learn how to find data, calculate multiples, and interpret valuation results*")
st.markdown("---")

# ============================================================================
# SECTION 1: HOW TO FIND DATA
# ============================================================================
st.markdown("## 🔍 How to Find Financial Data for Any Company")

st.markdown("""
**📊 Best Free Sources:**
- **Yahoo Finance** (finance.yahoo.com) - Most user-friendly
- **SEC EDGAR** (sec.gov/edgar) - Official company filings (10-K, 10-Q)
- **Macrotrends** (macrotrends.net) - Long-term historical data
- **Google Finance** (google.com/finance) - Quick market data
""")

st.markdown("### 📋 Step-by-Step: Finding Data on Yahoo Finance")

st.markdown("""
**Step 1:** Go to **finance.yahoo.com**

**Step 2:** Enter company ticker (e.g., TSLA, AAPL, MSFT)

**Step 3:** Navigate to different sections:
""")

# DataFrame for data sources
data_source_df = pd.DataFrame({
    "Data Point": ["Market Cap", "Shares Outstanding", "Revenue", "EBITDA", "Total Debt", "Cash & Equivalents", "Historical Prices"],
    "Where to Find": ["Key Statistics", "Key Statistics", "Income Statement", "Income Statement", "Balance Sheet", "Balance Sheet", "Historical Data"],
    "Location": [
        "Statistics → Market Cap",
        "Statistics → Shares Outstanding",
        "Financials → Income Statement → Total Revenue",
        "Financials → Income Statement → EBITDA",
        "Financials → Balance Sheet → Total Debt",
        "Financials → Balance Sheet → Cash & Equivalents",
        "Historical Data → 1 year (or use the ticker input on the EV page)"
    ]
})
st.dataframe(data_source_df, width="stretch", hide_index=True)

st.markdown("---")

# ============================================================================
# SECTION 2: UNDERSTANDING THE CALCULATIONS
# ============================================================================
st.markdown("## 🧮 Understanding the Calculations")

col1, col2 = st.columns(2)

with col1:
    st.markdown("""
    <div class="info-card">

    **📊 Enterprise Value (EV)**
    
    **Formula:** EV = Market Cap + Total Debt - Cash and short-term investments
    
    **What it means:** The true cost to buy the entire company.
    
    **Why it matters:** Two companies with same market cap can have different EV due to debt.
    
    > 📝 **Note:** This is a simplified EV formula. A full version also adds minority interest and preferred stock. The EV page of this app includes minority interest.
    
    🔗 **See the Beginner EV Dashboard** for the full working implementation.
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    <div class="info-card">

    **📈 EV / Revenue Multiple**
    
    **Formula:** EV ÷ LTM Revenue
    
    **What it means:** How much you pay for each $1 of sales.
    
    **Best for:** Early-stage, low-profit, or high-growth companies (SaaS, biotech).
    
    > ⚠️ **Limitation:** Does NOT consider profitability.
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="info-card">

    **💰 EV / EBITDA Multiple**
    
    **Formula:** EV ÷ LTM EBITDA
    
    **What it means:** How much you pay for each $1 of operating profit.
    
    **Why preferred:** Removes effects of capital structure, taxes, and depreciation differences.
    
    > ⚠️ **Important:** EBITDA is NOT actual cash flow. It ignores Capital Expenditures (capex) and Working Capital changes.
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    <div class="info-card">

    **📉 Discounted Cash Flow (DCF)**
    
    **Formula:** Σ(FCF ÷ (1+WACC)^t) + Terminal Value ÷ (1+WACC)^n = Enterprise Value
    
    **Where:**
    - **FCF** = Unlevered Free Cash Flow = EBIT × (1 − tax) + D&A − CapEx − increase in working capital (before interest, because WACC already covers the cost of debt)
    - **WACC** = Weighted Average Cost of Capital (discount rate reflecting risk)
    - **Terminal Value** = Value of cash flows beyond projection period
    
    **Why use it:** Most theoretically sound valuation method.
    
    🔗 **Implementation Note:** This is the conceptual formula. For the complete step-by-step implementation including NOPAT, UFCF, discount factors, PV calculations, and sensitivity analysis, **see the Advanced DCF Dashboard**.
    </div>
    """, unsafe_allow_html=True)

st.markdown("---")

# ============================================================================
# SECTION 3: INDUSTRY BENCHMARKS
# ============================================================================
st.markdown("## 📊 Industry Benchmark Multiples (EV/Revenue)")

st.markdown("""
<div class="warning-card">

**⚠️ Important:** These are GENERAL GUIDELINES only. Actual multiples vary by:
- Market cycles (bull vs bear markets)
- Interest rate environment
- Company-specific growth rates and profitability
- **These ranges change over time**

**What "Cheap" and "Expensive" Mean:**
- **"Cheap"** = Multiple is LOWER than typical range → You pay LESS for each $1 of revenue
- **"Expensive"** = Multiple is HIGHER than typical range → You pay MORE for each $1 of revenue

> ⚠️ **Critical:** "Cheap" does NOT mean "buy immediately." A low multiple may reflect poor growth, high risk, or structural problems. Always investigate WHY.
</div>
""", unsafe_allow_html=True)

benchmark_df = pd.DataFrame({
    "Industry": ["Automotive (Traditional)", "Automotive (EV/New Energy)", "Software / SaaS", "Semiconductors", "Retail (General)", "Biotechnology"],
    "Typical EV/Revenue": ["0.3x - 1.0x", "2x - 8x", "5x - 15x", "3x - 10x", "0.3x - 1.0x", "5x - 30x"],
    "What's Cheap": ["< 0.3x", "< 2x", "< 5x", "< 3x", "< 0.3x", "< 5x"],
    "What's Expensive": ["> 1.5x", "> 10x", "> 20x", "> 12x", "> 1.5x", "> 40x"]
})
st.dataframe(benchmark_df, width="stretch", hide_index=True)

st.caption("Illustrative rules of thumb, not sourced market data. Industry averages are a starting point, not a rule.")

st.markdown("---")

# ============================================================================
# SECTION 4: HOW TO INTERPRET RESULTS
# ============================================================================
st.markdown("## 🎯 How to Determine Undervalued vs Overvalued")

st.markdown("""
<div class="success-card">

**✅ Step-by-Step Interpretation Framework:**

**1. Compare to Direct Competitors**
Use the **Comparable Company Analysis (Comps)** dashboard.
- If your multiple is LOWER than peer average = potentially undervalued
- If HIGHER than peer average = potentially overvalued

**2. Compare to Industry Averages**
Use the benchmark table above.
- Below industry range = cheap (but check why)
- Above industry range = expensive (but check if justified by growth)

**3. Compare to Company's Own History**
Look at 5-year historical multiples (Macrotrends).
- Below historical average = potentially undervalued
- Above historical average = potentially overvalued

**4. Compare DCF Value to Current Price**
Use the **DCF Valuation** dashboard.
- DCF > Current Price = undervalued **on your assumptions**
- DCF < Current Price = overvalued **on your assumptions**
- A small gap is within the error of the method: look at the sensitivity table first

**5. Consider Qualitative Factors**
- Is the company growing faster than peers? (justifies higher multiple)
- Is there recent bad news? (temporary discount)
- Is the industry out of favor? (opportunity)
- What do analysts say? (check price targets)
</div>
""", unsafe_allow_html=True)

st.markdown("""
<div class="warning-card">

**⚠️ Critical Warning: Low Multiple Does NOT Automatically Mean "Cheap"**

A stock is NOT undervalued just because its multiple is low. Low multiples may reflect:
- Poor growth prospects
- High risk or excessive debt
- Structural industry problems
- Declining profitability or competitive position
- One-time issues or scandals

**Always investigate WHY the multiple is low before concluding "undervalued."**
</div>
""", unsafe_allow_html=True)

st.markdown("---")

# ============================================================================
# SECTION 5: COMPLETE EXAMPLE (TESLA)
# ============================================================================
st.markdown("## 📝 Complete Example: Tesla FY2023 case study")
st.markdown(f"**Step 1: Gather data** (reference Excel model, price of {cs.AS_OF})")

ev = cs.enterprise_value(cs.PRICE)
st.dataframe(pd.DataFrame({
    "Metric": ["Share price", "Diluted shares", "Market cap", "Total debt (set to zero in the model)", "Cash",
               "Short-term investments", "Revenue FY2023", "EBITDA FY2023"],
    "Value": [f"${cs.PRICE:,.2f}", f"{cs.SHARES:,.0f}M", f"${cs.PRICE * cs.SHARES:,.0f}M", f"${cs.DEBT:,.0f}M",
              f"${cs.CASH:,.0f}M", f"${cs.SHORT_TERM_INVESTMENTS:,.0f}M", f"${cs.REVENUE:,.0f}M", f"${cs.EBITDA:,.0f}M"],
}), width="stretch", hide_index=True)

st.markdown(f"""
**Step 2: Enterprise value and multiples**

- EV = {cs.PRICE * cs.SHARES:,.0f} + {cs.DEBT:,.0f} − {cs.CASH:,.0f} − {cs.SHORT_TERM_INVESTMENTS:,.0f} = **{ev:,.0f}** (USD millions)
- EV/Revenue = {ev:,.0f} ÷ {cs.REVENUE:,.0f} = **{ev / cs.REVENUE:.2f}x**
- EV/EBITDA = {ev:,.0f} ÷ {cs.EBITDA:,.0f} = **{ev / cs.EBITDA:.1f}x**

**Step 3: Compare with car makers** (same date, FY2023 figures)
""")
st.dataframe(pd.DataFrame([{"Peer": p["Company Name"], "EV/Revenue": f"{p['EV/Rev LTM']:.2f}x",
                            "EV/EBITDA": f"{p['EV/EBITDA LTM']:.1f}x"} for p in cs.sample_peers()]),
             width="stretch", hide_index=True)

gap = cs.PRICE / cs.DCF_PER_SHARE - 1
st.markdown(f"""
**Step 4: What the numbers say**

- **Comps:** Tesla trades at several times the multiples of car makers. On car-maker multiples alone it would be worth
  far less, so the price must include growth or businesses that these peers do not have.
- **DCF:** the case-study model gives **\\${cs.DCF_PER_SHARE:,.2f}** per share, so the price of \\${cs.PRICE:,.2f} was
  {gap:.0%} above it. A half-point change in WACC and growth moves the result by more than that gap, so the DCF
  alone does not show a clear mispricing.
- **Next question:** which growth and margin would justify the price? The reverse DCF on the Company Valuation page
  answers that.

This is a worked example of the method, not advice to buy, hold or sell.
""")

st.markdown("---")

# ============================================================================
# SECTION 6: COMMON MISTAKES TO AVOID
# ============================================================================
st.markdown("## ⚠️ Common Mistakes to Avoid")

mistakes_df = pd.DataFrame({
    "Mistake": [
        "Using Basic Shares Instead of Diluted",
        "Forgetting to Subtract Cash from EV",
        "Comparing Across Industries",
        "Using Trailing vs Forward Incorrectly",
        "Ignoring Growth Rates",
        "One Method is Not Enough",
        "Assuming Low Multiple = Undervalued"
    ],
    "Explanation": [
        "Diluted shares include stock options and awards; basic shares leave them out and understate equity value. The case study uses diluted shares. The Company Valuation page uses basic shares of all classes, because that is what the free data gives.",
        "Cash is non-operating. EV = Market Cap + Debt - Cash. Ignoring cash overstates EV.",
        "Don't compare Tesla to a software company. Different industries have different norms.",
        "LTM = historical last 12 months. FY1 = forward estimates. Don't mix them.",
        "A high multiple might be justified by high growth. Always check growth rates.",
        "Use multiple methods (EV, Comps, DCF) for a complete picture.",
        "A low multiple may reflect risk, weak growth, or structural problems - not just cheap valuation."
    ]
})
st.dataframe(mistakes_df, width="stretch", hide_index=True)

st.markdown("---")

# ============================================================================
# SECTION 7: QUICK REFERENCE CARD
# ============================================================================
st.markdown("## 📋 Quick Reference Card")

st.markdown("""
<div class="warning-card">

**📊 Valuation Multiples - Typical Ranges (Market-Dependent)**

> ⚠️ These ranges vary by market cycle. Use as general guidance only.
</div>
""", unsafe_allow_html=True)

multiples_ref_df = pd.DataFrame({
    "Multiple": ["EV/Revenue", "EV/EBITDA", "P/E Ratio"],
    "Low (Cheap)": ["< 2x", "< 8x", "< 15x"],
    "Average": ["2x - 8x", "8x - 15x", "15x - 25x"],
    "High (Expensive)": ["> 10x", "> 20x", "> 30x"]
})
st.dataframe(multiples_ref_df, width="stretch", hide_index=True)

st.caption("Illustrative rules of thumb, not sourced market data.")

st.markdown("""
**🎯 Reading Framework:**

| If your multiple is... | Compared to... | What it means |
|------------------------|----------------|--------|
| Significantly LOWER | Industry average | 🟢 Investigate why. Could be opportunity OR value trap. |
| AROUND the same | Industry average | 🟡 Priced in line with the industry |
| Significantly HIGHER | Industry average | 🔴 Investigate if justified by growth. Could be overvalued. |

**📈 Growth Adjustments:**
- Higher growth can justify a higher multiple, if the growth earns more than the cost of capital
- Low growth usually goes with a lower multiple

**⚠️ Remember:** A low multiple alone does NOT make a company undervalued. Always investigate the WHY.
""")

st.markdown("---")

# ============================================================================
# SECTION 8: LINKS TO OTHER DASHBOARDS
# ============================================================================
st.markdown("## 🔗 Ready to Value a Company?")

col1, col2, col3 = st.columns(3)

with col1:
    if st.button("📊 Go to EV Dashboard", key="go_beginner", width="stretch"):
        st.switch_page("pages/beginner_ev.py")

with col2:
    if st.button("🏢 Go to Comps Dashboard", key="go_intermediate", width="stretch"):
        st.switch_page("pages/intermediate_comps.py")

with col3:
    if st.button("📈 Go to DCF Dashboard", key="go_advanced", width="stretch"):
        st.switch_page("pages/advanced_dcf.py")

# ============================================================================
# FOOTER
# ============================================================================
st.markdown("---")
st.markdown("💡 **Remember:** Valuation is art + science. No single number is perfect. Use multiple methods and your own judgment.")
st.markdown("*Built with Streamlit • Valuation Suite User Guide*")