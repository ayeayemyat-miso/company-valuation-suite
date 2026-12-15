"""Company Valuation: pick a ticker -> data loads -> editable driver-based DCF ->
reverse DCF -> comps -> per-share football field. All maths lives in the valuation/ package."""
import dataclasses
import os
import sys

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from valuation import checks, comps, data, dcf, defaults, drivers, market, reverse  # noqa: E402

st.set_page_config(page_title="Company Valuation", page_icon="🏦", layout="wide")


# ------------------------------------------------------------------ data loading
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _live(ticker: str) -> dict:
    from dataclasses import asdict
    return asdict(data.fetch_live(ticker))


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def _rf_live(currency: str):
    return market.fetch_risk_free(currency)  # raises on failure, so failures are not cached


def _rf(currency: str):
    try:
        return _rf_live(currency)
    except Exception:
        return market.fallback_risk_free(currency)


def load_company(ticker: str, live: bool):
    if not live:
        snap = data.load_snapshot(ticker)
        if snap:
            return snap
    return data.CompanyData.from_dict(_live(ticker))


def pct_input(label, value, key, step=0.5, help=None, min_value=-100.0, max_value=200.0):
    """Number input shown in % but returning a decimal."""
    v = st.number_input(label, value=round(value * 100, 2), step=step, format="%.2f",
                        key=key, help=help, min_value=min_value, max_value=max_value)
    return v / 100


def fmt(x, d=0):
    return "n/a" if x is None else f"{x:,.{d}f}"


# ------------------------------------------------------------------ 1. company
st.title("🏦 Company Valuation")
st.caption("Pick a company: financials load automatically, every assumption is editable, "
           "and each result shows how it was calculated. For education only, not investment advice.")

snap_tickers = data.list_snapshots()
c1, c2, c3 = st.columns([2, 2, 1])
with c1:
    pick = st.selectbox("Example companies (saved data, always available)", snap_tickers,
                        index=snap_tickers.index("TSLA") if "TSLA" in snap_tickers else 0)
with c2:
    typed = st.text_input("…or any listed ticker (Yahoo Finance symbol, e.g. NVDA, GL9.IR, ULVR.L)").strip().upper()
with c3:
    st.write("")
    refresh = st.checkbox("Live data", value=False,
                          help="Download fresh data for the example company instead of the saved snapshot.")

ticker = typed or pick
try:
    with st.spinner(f"Loading {ticker}…"):
        cd = load_company(ticker, live=bool(typed) or refresh)
except Exception as e:
    st.error(f"{e}\n\nYahoo Finance sometimes limits requests from shared servers. "
             "Try again in a minute, or choose one of the example companies.")
    st.stop()

hist = cd.history
latest = cd.latest
if not hist or latest is None or not latest.revenue:
    st.error("No usable income statement history for this company.")
    st.stop()

ccy = cd.currency
st.subheader(f"{cd.name} ({cd.ticker})")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Share price", f"{fmt(cd.price, 2)} {ccy}")
m2.metric("Market cap", f"{fmt(cd.market_cap)}m {ccy}")
m3.metric("Shares outstanding", f"{fmt(cd.shares, 1)}m")
m4.metric("Sector", cd.sector or "n/a", cd.industry or None, delta_color="off")
st.caption(f"Source: {cd.source}. Data as of {cd.as_of}; latest balance sheet {cd.balance_sheet_date}. "
           f"All amounts in millions of {ccy}"
           + (f" (statements converted from {cd.financial_currency} at {cd.fx_rate:.4f})"
              if cd.financial_currency != ccy else "") + ".")

for w in checks.model_fit_warnings(cd.sector, cd.industry):
    st.error("⚠️ " + w)
if cd.missing:
    st.warning("Not found in the data source: " + ", ".join(cd.missing)
               + ". Placeholder values are used below; please check them.")

with st.expander("📜 Historical financials", expanded=False):
    rows = {}
    for y in hist:
        ufcf = (dcf.unlevered_fcf(y.ebit, y.tax_rate or 0, y.d_and_a or 0, y.capex or 0, y.nwc_investment or 0)
                if y.ebit is not None else None)
        rows[str(y.year)] = {
            "Revenue": y.revenue, "EBIT": y.ebit,
            "EBIT margin %": y.ebit / y.revenue * 100 if y.ebit is not None and y.revenue else None,
            "Effective tax rate %": y.tax_rate * 100 if y.tax_rate is not None else None,
            "D&A": y.d_and_a, "CapEx": y.capex, "Investment in working capital": y.nwc_investment,
            "Unlevered FCF": ufcf,
        }
    st.dataframe(pd.DataFrame(rows).style.format("{:,.1f}", na_rep="n/a"), width="stretch")
    st.caption("Unlevered FCF = EBIT x (1 - tax rate) + D&A - CapEx - investment in working capital. "
               "CapEx and working capital investment are shown as positive when cash goes out.")

# ------------------------------------------------------------------ 2. assumptions
rf = _rf(ccy)
dflt = defaults.derive_defaults(cd, rf.rate)
k = f"{cd.ticker}_"  # widget keys per company, so defaults reload when the company changes

st.header("① Assumptions")
st.caption("Defaults come from the company's own history and analyst consensus. Change any of them.")
a1, a2, a3 = st.columns(3)
with a1:
    st.markdown("**Revenue growth**")
    g1 = pct_input("Year 1 growth %", dflt.growth_y1, k + "g1")
    g2 = pct_input("Year 2 growth %", dflt.growth_y2, k + "g2")
    tg = pct_input("Perpetuity (terminal) growth %", dflt.terminal_growth, k + "tg", step=0.25,
                   help="Long-run growth after year 5. Usually at or below long-run nominal GDP growth (2-3%).")
    st.caption(dflt.why["growth"])
with a2:
    st.markdown("**Profitability and reinvestment**")
    m_start = pct_input("EBIT margin, year 1 %", dflt.margin_start, k + "ms")
    m_end = pct_input("EBIT margin, year 5 %", dflt.margin_end, k + "me",
                      help="Margin moves in a straight line from year 1 to year 5.")
    tax = pct_input("Tax rate %", dflt.tax_rate, k + "tax", min_value=0.0, max_value=60.0)
    da = pct_input("D&A, % of revenue", dflt.da_pct, k + "da", step=0.25, min_value=0.0)
    capex = pct_input("CapEx, % of revenue", dflt.capex_pct, k + "cx", step=0.25, min_value=0.0)
    nwc = pct_input("Working capital investment, % of revenue increase", dflt.nwc_pct_change, k + "nwc",
                    help="For each extra 100 of revenue, how much cash is tied up in receivables and inventory "
                         "less payables.")
with a3:
    st.markdown("**Discount rate (WACC)**")
    rf_v = pct_input("Risk-free rate %", rf.rate, k + "rf", step=0.05,
                     help=f"{rf.source}{', ' + rf.date if rf.date else ''}")
    st.caption(f"{rf.source}{' (' + rf.date + ')' if rf.date else ''}")
    beta = st.number_input("Equity beta", value=round(dflt.beta, 2), step=0.05, key=k + "beta")
    erp = pct_input("Equity risk premium %", dflt.erp, k + "erp", step=0.25)
    kd = pct_input("Pre-tax cost of debt %", dflt.cost_of_debt, k + "kd", step=0.1)
    mid_year = st.toggle("Mid-year convention", value=True, key=k + "mid",
                         help="Cash arrives on average in the middle of each year, not at year end.")

with st.expander("Where do these defaults come from?"):
    for label, key in [("Growth", "growth"), ("EBIT margin", "margin"), ("Tax rate", "tax"),
                       ("D&A and CapEx", "da_capex"), ("Working capital", "nwc"), ("Beta", "beta"),
                       ("Cost of debt", "kd")]:
        st.markdown(f"- **{label}:** {dflt.why[key]}")
    st.markdown(f"- **Equity risk premium:** {defaults.DEFAULT_ERP:.1%}, same as the reference Excel model; "
                "Damodaran publishes a monthly estimate.")

# ------------------------------------------------------------------ 3. calculations
years = defaults.FORECAST_YEARS
d = drivers.Drivers(
    revenue_growth=defaults.growth_path(g1, g2, tg, years),
    ebit_margin=drivers.linear_fade(m_start, m_end, years),
    tax_rate=tax, da_pct_revenue=da, capex_pct_revenue=capex, nwc_pct_change=nwc,
)
fc = drivers.build_forecast(latest.revenue, latest.year, d)
fcfs = [r.fcf for r in fc]

cash = (cd.cash or 0) + (cd.short_term_investments or 0)
debt = cd.debt or 0
mi = cd.minority_interest or 0
shares = cd.shares or 0
equity_mv = cd.market_cap or (cd.price or 0) * shares
ke = dcf.cost_of_equity(rf_v, beta, erp)
try:
    w = dcf.wacc(ke, kd, tax, equity_mv, debt)
except ValueError:
    w = ke

bridge = dict(cash=cash, debt=debt, other_claims=mi, shares=shares) if shares > 0 else None

st.header("② Discounted cash flow")
st.markdown(
    f"**Cost of equity** = Rf + β × ERP = {rf_v:.2%} + {beta:.2f} × {erp:.2%} = **{ke:.2%}**  \n"
    f"**WACC** = E/(D+E) × Ke + D/(D+E) × Kd × (1 − t) = "
    f"{equity_mv / (equity_mv + debt):.1%} × {ke:.2%} + {debt / (equity_mv + debt):.1%} × {kd:.2%} × (1 − {tax:.1%}) "
    f"= **{w:.2%}**  \n"
    f"<small>Weights use market capitalisation ({fmt(equity_mv)}m) and book value of total debt incl. leases "
    f"({fmt(debt)}m) as a proxy for its market value.</small>", unsafe_allow_html=True)

table = pd.DataFrame({str(r.year): {
    "Revenue growth %": g * 100, "Revenue": r.revenue, "EBIT margin %": m * 100, "EBIT": r.ebit,
    "Taxes": -r.taxes, "NOPAT": r.nopat, "+ D&A": r.d_and_a, "− CapEx": -r.capex,
    "− Investment in working capital": -r.nwc_investment, "Unlevered FCF": r.fcf,
} for r, g, m in zip(fc, d.revenue_growth, d.ebit_margin)})

if bridge is None:
    st.error("Share count is missing, so value per share cannot be calculated.")
    st.stop()
if w <= tg:
    st.error(f"WACC ({w:.2%}) must be greater than terminal growth ({tg:.2%}). Adjust the assumptions.")
    st.dataframe(table.style.format("{:,.1f}"), width="stretch")
    st.stop()

res = dcf.dcf_valuation(fcfs, w, tg, mid_year=mid_year, final_ebitda=fc[-1].ebitda, **bridge)
table.loc["Discount factor"] = res.discount_factors
table.loc["PV of FCF"] = res.pv_fcfs
st.dataframe(table.style.format("{:,.2f}", subset=pd.IndexSlice[["Discount factor"], :])
             .format("{:,.1f}", subset=pd.IndexSlice[[i for i in table.index if i != "Discount factor"], :]),
             width="stretch")
st.caption("Discount factor = 1 / (1 + WACC)^t" + (" with t = 0.5, 1.5, … (mid-year convention)." if mid_year
                                                    else " with t = 1, 2, …"))

upside = res.value_per_share / cd.price - 1 if cd.price else None
b1, b2 = st.columns([3, 2])
with b1:
    st.markdown(f"""
| Bridge | {ccy} m |
|---|---:|
| Sum of PV of FCF, {fc[0].year}-{fc[-1].year} | {res.sum_pv_fcf:,.0f} |
| Terminal value = FCF{fc[-1].year} × (1 + g) / (WACC − g) = {fcfs[-1]:,.0f} × {1 + tg:.4f} / ({w:.4f} − {tg:.4f}) | {res.terminal_value:,.0f} |
| PV of terminal value | {res.pv_terminal_value:,.0f} |
| **Enterprise value** | **{res.enterprise_value:,.0f}** |
| + Cash and short-term investments | {cash:,.0f} |
| − Total debt | {debt:,.0f} |
| − Minority interest | {mi:,.0f} |
| **Equity value** | **{res.equity_value:,.0f}** |
| ÷ Shares outstanding (m) | {shares:,.1f} |
""")
with b2:
    st.metric("DCF value per share", f"{res.value_per_share:,.2f} {ccy}",
              f"{upside:+.1%} vs price {cd.price:,.2f}" if upside is not None else None)
    st.metric("Terminal value share of EV", f"{res.tv_share_of_ev:.0%}")
    if res.implied_exit_multiple:
        st.metric(f"Implied exit EV/EBITDA ({fc[-1].year})", f"{res.implied_exit_multiple:.1f}x",
                  help="Terminal value divided by final-year EBITDA. Compare with peer multiples below.")

for wmsg in checks.assumption_warnings(w, tg, res.tv_share_of_ev, fcfs):
    st.warning("⚠️ " + wmsg)

# sensitivity
st.subheader("Sensitivity: value per share")
rates = dcf.centred_steps(w, 0.0025)
growths = dcf.centred_steps(tg, 0.0025)
grid = dcf.sensitivity_grid(fcfs, rates, growths, mid_year=mid_year, **bridge)
sens = pd.DataFrame(grid, index=[f"WACC {r:.2%}" for r in rates], columns=[f"g {g:.2%}" for g in growths])
st.dataframe(sens.style.format("{:,.2f}", na_rep="n/a"), width="stretch")
st.caption("Rows: WACC. Columns: perpetuity growth. The centre cell is the base case.")

# ------------------------------------------------------------------ 3. reverse DCF
st.header("③ Reverse DCF: what does the share price imply?")
if not cd.price:
    st.info("No share price available, so the reverse DCF cannot be run.")
else:
    inp = reverse.ValuationInputs(
        base_revenue=latest.revenue, base_year=latest.year, drivers=d, rate=w, terminal_growth=tg,
        cash=cash, debt=debt, other_claims=mi, shares=shares, mid_year=mid_year)
    st.markdown(f"Instead of asking what the share is worth, ask what the market must believe to pay "
                f"**{cd.price:,.2f} {ccy}**. Each answer solves for one input and keeps every other "
                f"assumption above unchanged.")
    avg_g = sum(d.revenue_growth) / len(d.revenue_growth)
    lo_g, hi_g = reverse.GROWTH_RANGE
    lo_m, hi_m = reverse.MARGIN_RANGE
    results = [
        ("Revenue growth, every year to " + str(fc[-1].year), reverse.implied_growth(inp, cd.price), avg_g,
         "average of your growth path", f"{lo_g:.0%} to {hi_g:.0%}"),
        (f"EBIT margin in {fc[-1].year}", reverse.implied_final_margin(inp, cd.price), m_end,
         "your assumption", f"{lo_m:.0%} to {hi_m:.0%}"),
        ("Discount rate (market-implied return)", reverse.implied_wacc(inp, cd.price), w,
         "your WACC", f"{tg + 0.0025:.2%} to 40%"),
    ]
    cols = st.columns(3)
    for col, (label, implied, yours, yours_label, rng) in zip(cols, results):
        with col:
            if implied is None:
                st.metric(label, "n/a")
                st.caption(f"Not reachable: no value from {rng} gives the current price with the other assumptions fixed. "
                           f"The price needs a change in more than one assumption at once (see the table below).")
            else:
                st.metric(label, f"{implied:.1%}", f"{(implied - yours) * 100:+.1f} pts vs {yours_label} {yours:.1%}",
                          delta_color="off")
    st.caption("How to read it: if the implied growth or margin is far above the company's history and peers, "
               "the price assumes a lot of future success. If the market-implied return is below your WACC, "
               "the shares look expensive on your forecast; above it, cheap. Faster growth does not always "
               "raise the value: when CapEx and working capital absorb more cash than the growth adds, "
               "value can fall as growth rises.")

    # growth x margin grid: which combinations justify the price?
    st.subheader("Which growth and margin combinations justify the price?")
    g_opts = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
    m_opts = [0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50]
    gm = {}
    for mm in m_opts:
        gm[f"margin {mm:.0%}"] = {
            f"growth {gg:.0%}": reverse.value_per_share(dataclasses.replace(inp, drivers=dataclasses.replace(
                d, revenue_growth=[gg] * len(d.revenue_growth),
                ebit_margin=drivers.linear_fade(m_start, mm, len(d.ebit_margin)))))
            for gg in g_opts}
    gm_df = pd.DataFrame(gm)
    price_now = cd.price
    st.dataframe(gm_df.style.format("{:,.2f}").map(
        lambda v: "background-color: rgba(46, 125, 50, 0.35)" if v >= price_now else ""), width="stretch")
    st.caption(f"Value per share for a constant revenue growth rate (rows) and a {fc[-1].year} EBIT margin "
               f"(columns), all other assumptions unchanged. Green cells are at or above the current price "
               f"of {price_now:,.2f} {ccy}.")

# ------------------------------------------------------------------ 4. comps + football field
st.header("④ Comparable companies and football field")
ebitda_ltm = (latest.ebit or 0) + (latest.d_and_a or 0)
bars = []
dcf_lo = dcf.dcf_valuation(fcfs, w + 0.005, tg - 0.005, mid_year=mid_year, **bridge).value_per_share
dcf_hi = dcf.dcf_valuation(fcfs, w - 0.005, tg + 0.005, mid_year=mid_year, **bridge).value_per_share
bars.append(comps.Bar("DCF", dcf_lo, dcf_hi, "WACC ±0.5%, terminal growth ±0.5%"))

if cd.peers:
    peer_df = pd.DataFrame([{"Ticker": p.ticker, "Name": p.name, "EV/EBITDA": p.ev_ebitda,
                             "EV/Revenue": p.ev_revenue, "P/E": p.pe} for p in cd.peers])
    st.dataframe(peer_df.style.format({"EV/EBITDA": "{:.1f}x", "EV/Revenue": "{:.2f}x", "P/E": "{:.1f}x"},
                                      na_rep="n/a"), width="stretch", hide_index=True)
    st.caption("Trailing multiples from Yahoo Finance. Negative or missing multiples are excluded. "
               "Ranges use the 25th-75th percentile of peers, so one outlier cannot stretch the bar.")
    for name, attr, metric, mname in [("EV/EBITDA", "ev_ebitda", ebitda_ltm, f"EBITDA {latest.year}"),
                                      ("EV/Revenue", "ev_revenue", latest.revenue, f"revenue {latest.year}")]:
        s = comps.multiple_stats(name, [getattr(p, attr) for p in cd.peers])
        bar = comps.implied_bar(s, metric, mname, **bridge) if s else None
        if bar:
            bars.append(bar)
else:
    st.info("No peer data for this company. Comps bars are left out.")

if cd.week52_low and cd.week52_high:
    bars.append(comps.Bar("52-week trading range", cd.week52_low, cd.week52_high, "Market price, last 12 months"))
if cd.target_low and cd.target_high:
    bars.append(comps.Bar("Analyst price targets", cd.target_low, cd.target_high,
                          f"Low-high, mean {cd.target_mean:,.2f}" if cd.target_mean else "Low-high"))

fig = go.Figure()
for b in reversed(bars):
    fig.add_trace(go.Bar(y=[b.label], x=[b.high - b.low], base=[b.low], orientation="h",
                         marker_color="#1f4e79" if b.label == "DCF" else "#8eaccd",
                         text=f"{b.low:,.0f} – {b.high:,.0f}", textposition="inside",
                         hovertemplate=f"{b.label}<br>{b.low:,.2f} – {b.high:,.2f} {ccy}<br>{b.note}<extra></extra>",
                         showlegend=False))
if cd.price:
    fig.add_vline(x=cd.price, line_dash="dash", line_color="#c00000",
                  annotation_text=f"Price {cd.price:,.2f}", annotation_position="top")
fig.update_layout(height=80 + 60 * len(bars), margin=dict(l=10, r=10, t=40, b=10),
                  xaxis_title=f"Value per share ({ccy})")
st.plotly_chart(fig, width="stretch")
st.dataframe(pd.DataFrame([{"Method": b.label, f"Low ({ccy})": b.low, f"High ({ccy})": b.high, "Basis": b.note}
                           for b in bars]).style.format({f"Low ({ccy})": "{:,.2f}", f"High ({ccy})": "{:,.2f}"}),
             width="stretch", hide_index=True)

st.download_button("⬇️ Download forecast (CSV)", table.to_csv().encode("utf-8"),
                   file_name=f"{cd.ticker}_dcf_forecast.csv", mime="text/csv")
st.caption("Educational tool. Data from public sources may contain errors; not investment advice.")
