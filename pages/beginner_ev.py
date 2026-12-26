"""Enterprise value and multiples, step by step."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import asdict

import pandas as pd
import streamlit as st

from shared_utils import keep_inputs  # noqa: E402
from valuation import case_study as cs, checks  # noqa: E402
from valuation import data  # noqa: E402

st.set_page_config(page_title="Enterprise Value Dashboard", layout="wide")

st.markdown("""
<style>
/* Main background - LIGHT GREEN */
.stApp {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
}

/* ========== SIDEBAR STYLING (ORIGINAL - WHITE TEXT) ========== */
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
.css-1d391kg .stRadio div[role="radiogroup"] label span,
[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label span {
    color: white !important;
}
.css-1d391kg .stSuccess,
[data-testid="stSidebar"] .stSuccess {
    color: #c8e6c9 !important;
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
.modern-card span {
    color: #1e293b;
}

/* Metric Card - Dark background for contrast */
.metric-card {
    background: linear-gradient(135deg, #1e3a5f 0%, #0d47a1 100%);
    border-radius: 16px;
    padding: 20px;
    text-align: center;
    color: white;
    box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
}
.metric-card .metric-label {
    font-size: 14px;
    opacity: 0.9;
    letter-spacing: 0.5px;
    color: white;
}
.metric-card .metric-value {
    font-size: 28px;
    font-weight: 800;
    margin: 10px 0;
    color: white;
}
.metric-card .metric-sub {
    font-size: 12px;
    opacity: 0.8;
    color: white;
}

/* Value Card - Dark background */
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

/* Section Header - Dark blue text */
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

/* Warning Box */
.warning-box {
    background: linear-gradient(135deg, #fff3e0 0%, #ffe0b2 100%);
    padding: 12px 16px;
    border-radius: 12px;
    border-left: 4px solid #ff9800;
    margin: 10px 0;
    color: #e65100;
}
.warning-box b {
    color: #e65100;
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

/* Tab styling */
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background-color: transparent;
}
.stTabs [data-baseweb="tab"] {
    background-color: rgba(255, 255, 255, 0.7);
    border-radius: 12px 12px 0 0;
    padding: 10px 24px;
    font-weight: 600;
    color: #1e293b;
}
.stTabs [aria-selected="true"] {
    background-color: #0d47a1;
    color: white;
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

/* Headers in main content */
h1, h2, h3, h4 {
    color: #0d47a1;
}

/* Dataframe */
.stDataFrame {
    background-color: white;
    border-radius: 12px;
}

/* Number input in main content (not sidebar) */
div:not(.css-1d391kg) .stNumberInput label,
div:not([data-testid="stSidebar"]) .stNumberInput label {
    color: #1e293b !important;
}
[data-testid="stSidebar"] :is(h1, h2, h3) :is(span, div) {
    color: white !important;
}
.stButton button p {
    color: white !important;
}
</style>
""", unsafe_allow_html=True)

st.title("📊 Enterprise Value & Multiples")
st.markdown("*EV = equity value + debt + minority interest − cash and short-term investments*")

keep_inputs("ev", lambda key: key.startswith("ev_"))
CASE, AUTO, CSV = "Tesla FY2023 case study", "Any ticker (Yahoo Finance)", "Upload price CSV"


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def load_ticker(ticker):
    """Financials and one year of closes for the SAME company."""
    return asdict(data.fetch_live(ticker)), data.fetch_closes(ticker)


with st.sidebar:
    st.markdown("## ⚙️ Inputs")
    source = st.radio("Data source", [CASE, AUTO, CSV], key="ev_source")

ccy, prices, name = "USD", None, None
inp = dict(shares=0.0, debt=0.0, minority=0.0, cash=0.0, sti=0.0, rev=0.0, rev1=0.0, ebitda=0.0, ebitda1=0.0)

if source == CASE:
    name = cs.NAME
    inp.update(shares=cs.SHARES, debt=cs.DEBT, cash=cs.CASH, sti=cs.SHORT_TERM_INVESTMENTS, rev=cs.REVENUE,
               rev1=cs.REVENUE_FY1, ebitda=cs.EBITDA, ebitda1=cs.EBITDA_FY1)
    st.info(f"Fixed case study: Tesla on {cs.AS_OF}, from the reference Excel model (which sets debt to zero).")
elif source == AUTO:
    ticker = st.sidebar.text_input("Ticker", "MSFT", key="ev_ticker").strip().upper()
    if not ticker:
        st.stop()
    try:
        with st.spinner(f"Loading {ticker}…"):
            raw, prices = load_ticker(ticker)
    except Exception as e:
        st.error(f"{e}\n\nYahoo Finance sometimes limits requests. Try again in a minute, or use the case study.")
        st.stop()
    cd = data.CompanyData.from_dict(raw)
    ccy, name, last = cd.currency, f"{cd.name} ({cd.ticker})", cd.latest
    inp.update(shares=cd.shares or 0.0, debt=cd.debt or 0.0, minority=cd.minority_interest or 0.0,
               cash=cd.cash or 0.0, sti=cd.short_term_investments or 0.0,
               rev=(last.revenue if last else 0) or 0.0, rev1=cd.revenue_estimates.get("0y") or 0.0,
               ebitda=(last.ebit or 0) + (last.d_and_a or 0) if last and last.ebit is not None else 0.0)
    st.info(f"{name}: latest fiscal-year statements ({cd.balance_sheet_date}) and today's price, from Yahoo Finance.")
    for text in cd.notes:
        st.caption("ℹ️ " + text + ".")
    if checks.is_financial(cd.sector, cd.industry):
        st.warning(f"⚠️ {cd.industry}: a bank's or insurer's debt and cash are part of its business, so enterprise value "
                   "and EV multiples are not meaningful here. Use P/B or P/E instead.")
else:
    st.sidebar.caption("Columns: Date (YYYY-MM-DD), Close")
    name = st.sidebar.text_input("Company name", "My company", key="ev_name")
    up = st.sidebar.file_uploader("Price CSV", type="csv")
    if up is None:
        st.info("Upload a CSV with Date and Close columns, then fill in the company's figures in the sidebar.")
        st.stop()
    try:
        df = pd.read_csv(up)
        df = df.dropna(subset=["Date", "Close"])
        # one fixed format: 05/12/2026 could be May or December
        df["Date"] = pd.to_datetime(df["Date"], format="%Y-%m-%d").dt.date
        df["Close"] = pd.to_numeric(df["Close"])
        if not df["Close"].between(0, 1e9, inclusive="neither").all():
            raise ValueError("prices must be above zero")
        df = df.sort_values("Date")
        prices = list(zip(df["Date"], df["Close"]))
    except Exception as e:
        st.error(f"Could not read the CSV: {e}")
        st.stop()
    if not prices:
        st.error("The CSV has no usable rows.")
        st.stop()

key = f"ev_{source}_{name if source == AUTO else ''}_"   # new company -> new widgets -> its own defaults
with st.sidebar:
    def num(label, field, step=100.0):
        return st.number_input(label, value=float(inp[field]), step=step, format="%.0f", key=key + field)
    st.markdown("### Capital structure (millions)")
    shares = num("Shares", "shares", 10.0)
    debt = num("Total debt", "debt")
    minority = num("Minority interest", "minority")
    cash = num("Cash", "cash")
    sti = num("Short-term investments", "sti")
    st.markdown("### Results (millions)")
    rev = num("Revenue, latest year", "rev")
    rev1 = num("Revenue, next year (estimate)", "rev1")
    ebitda = num("EBITDA, latest year", "ebitda")
    ebitda1 = num("EBITDA, next year (estimate, 0 = none)", "ebitda1")

if shares <= 0:
    st.warning("Enter the number of shares in the sidebar.")
    st.stop()


def ev_at(price):
    return cs.enterprise_value(price, shares, debt + minority, cash + sti)


if source == CASE:
    # The course model gives the EV range; the prices follow from it.
    to_price = lambda ev: (ev + cs.CASH + cs.SHORT_TERM_INVESTMENTS - cs.DEBT) / cs.SHARES
    stats = {"Current": cs.PRICE, "High": to_price(cs.EV_52W_HIGH), "Low": to_price(cs.EV_52W_LOW)}
    as_of = cs.AS_OF
else:
    cutoff = max(d for d, _ in prices) - pd.Timedelta(days=365)
    closes = [c for d, c in prices if d >= cutoff]
    stats = {"Current": max(prices)[1], "High": max(closes), "Low": min(closes), "Average": sum(closes) / len(closes)}
    as_of = max(prices)[0]

price = stats["Current"]
ev = ev_at(price)
c1, c2, c3 = st.columns(3)
c1.metric(f"Share price ({ccy}), {as_of}", f"{price:,.2f}")
c2.metric(f"Equity value ({ccy} m)", f"{price * shares:,.0f}")
c3.metric(f"Enterprise value ({ccy} m)", f"{ev:,.0f}")
st.markdown(f"**EV** = {price:,.2f} × {shares:,.0f} + {debt:,.0f} + {minority:,.0f} − {cash:,.0f} − {sti:,.0f} "
            f"= **{ev:,.0f}m {ccy}**")

left, right = st.columns(2)
with left:
    st.subheader("Multiples")
    rows = [("EV / Revenue, latest year", rev), ("EV / Revenue, next year", rev1),
            ("EV / EBITDA, latest year", ebitda), ("EV / EBITDA, next year", ebitda1)]
    st.dataframe(pd.DataFrame([{"Multiple": n, "Metric (m)": f"{m:,.0f}" if m > 0 else "n/a",
                                "Result": f"{ev / m:.2f}x" if m > 0 else "n/a"} for n, m in rows]),
                 width="stretch", hide_index=True)
    st.caption("n/a: the metric is missing, zero or negative, so the multiple has no meaning.")
with right:
    st.subheader("Last 52 weeks (closing prices)")
    st.dataframe(pd.DataFrame([{"": n, f"Price ({ccy})": f"{p:,.2f}", "EV (m)": f"{ev_at(p):,.0f}"}
                               for n, p in stats.items()]), width="stretch", hide_index=True)
    st.caption("Past prices with today's share count and net debt.")

state = st.session_state.setdefault("valuation_state", {})
state.update(ev_52wk_low=ev_at(stats["Low"]), ev_52wk_high=ev_at(stats["High"]), current_ev=ev, ev_52wk_company=name)
st.caption("For education only, not investment advice.")

st.markdown("---")
if st.button("📖 Need help interpreting these results? Open the User Guide", width="stretch"):
    st.switch_page("pages/user_guide.py")
