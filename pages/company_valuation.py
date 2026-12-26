"""Company Valuation: pick a ticker -> data loads -> editable driver-based DCF ->
reverse DCF -> comps -> per-share football field. All maths lives in the valuation/ package."""
import dataclasses
import os
import sys
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from valuation import checks, comps, data, dcf, defaults, drivers, excel_export, market, reverse  # noqa: E402
from shared_utils import keep_inputs  # noqa: E402

st.set_page_config(page_title="Company Valuation", page_icon="🏦", layout="wide")
keep_inputs("cv", lambda key: key.startswith("cv_"))


# ------------------------------------------------------------------ data loading
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _live(ticker: str) -> dict:
    return dataclasses.asdict(data.fetch_live(ticker))


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _peer_live(ticker: str) -> dict:
    p = data.fetch_peer(ticker)
    if p.ev_ebitda is None and p.ev_revenue is None:
        raise RuntimeError("no usable multiples")  # raised, so a failed download is not cached
    return dataclasses.asdict(p)


def load_peers(tickers, saved):
    """Saved multiples when available, otherwise a live download. Returns (peers, failed tickers)."""
    have, out, failed = {p.ticker: p for p in saved}, [], []
    for t in tickers:
        if t in have:
            out.append(have[t])
            continue
        try:
            out.append(data.PeerMultiples(**_peer_live(t)))
        except Exception:
            failed.append(t)
    return out, failed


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
    shown = round(value * 100, 2)
    v = st.number_input(label, value=shown, step=step, format="%.2f", key=key, help=help,
                        min_value=min(min_value, shown), max_value=max(max_value, shown))
    return v / 100


def years_since(start, end):
    try:
        return max((date.fromisoformat(end) - date.fromisoformat(start)).days / 365.25, 0)
    except ValueError:
        return 0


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
                        index=snap_tickers.index("RYA.IR") if "RYA.IR" in snap_tickers else 0, key="cv_pick",
                        on_change=lambda: st.session_state.update(cv_typed=""))
with c2:
    typed = st.text_input("…or any listed ticker (Yahoo Finance symbol, e.g. NVDA, GL9.IR, ULVR.L)",
                          key="cv_typed").strip().upper()
with c3:
    st.write("")
    refresh = st.checkbox("Live data", value=False, key="cv_live",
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
m1.metric(f"Share price ({ccy})", fmt(cd.price, 2))
m2.metric(f"Market cap ({ccy} m)", fmt(cd.market_cap))
m3.metric("Shares (m)", fmt(cd.shares, 1),
          help="All share classes. Basic shares (market cap / price). Unvested stock awards and options are not added.")
m4.markdown(f"<small>Sector</small>  \n**{cd.sector or 'n/a'}**  \n{cd.industry or ''}", unsafe_allow_html=True)
st.caption(f"Source: {cd.source}. Data as of {cd.as_of}; latest balance sheet {cd.balance_sheet_date}. "
           f"All amounts in millions of {ccy}"
           + (f" (statements converted from {cd.financial_currency} at {cd.fx_rate:.4f})"
              if cd.financial_currency != ccy else "") + ".")

for w in checks.model_fit_warnings(cd.sector, cd.industry):
    st.error("⚠️ " + w)
if checks.is_financial(cd.sector, cd.industry) and not st.checkbox(
        "Show the DCF anyway (the result is not meaningful for this company)", key=f"cv_{cd.ticker}_force"):
    st.stop()
if note := checks.mixed_industry_note(cd.industry):
    st.warning("⚠️ " + note)
if cd.missing:
    st.warning("Not found in the data source: " + ", ".join(cd.missing)
               + ". The assumptions below use what is available or a placeholder; please check them.")
if cd.notes:
    st.caption("ℹ️ " + "; ".join(cd.notes) + ".")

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
    st.caption("Unlevered FCF = EBIT x (1 - tax rate, no tax on a loss) + D&A - CapEx - investment in working capital. "
               "CapEx and working capital investment are shown as positive when cash goes out.")

# ------------------------------------------------------------------ 2. assumptions
rf = _rf(ccy)
dflt = defaults.derive_defaults(cd, rf.rate)
# Keys per company AND data source, so the defaults reload when either one changes.
k = f"cv_{st.session_state.get('resets_cv', 0)}_{cd.ticker}_{'live' if typed or refresh else 'saved'}_{cd.as_of}_"

st.header("① Assumptions")
st.caption("Defaults come from the company's own history and analyst consensus. Change any of them.")
st.button("↩️ Reset to the defaults", help="Your changes are kept while you visit other pages; this drops them.",
          on_click=lambda: st.session_state.update(resets_cv=st.session_state.get("resets_cv", 0) + 1))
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
    ronic_spread = pct_input(
        "Return on new investment above WACC, after year 5 (points)", 0.0, k + "ronic", step=0.5, min_value=-10.0,
        max_value=50.0, help="How profitable is each new investment once the forecast ends? 0 = it earns exactly the "
                             "WACC, so growth adds no value (the cautious textbook choice). A company with a lasting "
                             "advantage can earn more.")
    mid_year = st.toggle("Mid-year convention", value=True, key=k + "mid",
                         help="Cash arrives on average in the middle of each year, not at year end.")

with st.expander("Items between enterprise value and equity value"):
    e1, e2 = st.columns(2)
    lt_inv = e1.number_input(f"Long-term investments ({ccy} m)", value=float(round(cd.long_term_investments or 0, 1)),
                             min_value=0.0, step=100.0, key=k + "lti",
                             help="Securities, associates and joint ventures. Their income is not in EBIT, so they are "
                                  "added here, at book value. Market value can be very different.")
    extra_claims = e2.number_input(
        f"Leases or pension deficits not in total debt ({ccy} m)", value=0.0, min_value=0.0, step=100.0, key=k + "claims",
        help="Take these from the annual report: Yahoo does not provide them reliably.")
    st.caption((f"Yahoo's total debt includes {fmt(cd.leases_in_debt)}m of lease liabilities; some companies have more in "
                "other lines." if cd.leases_in_debt else "Yahoo shows no lease liabilities in this company's total debt. "
                "If the annual report has them, enter them here.")
               + " 0 for long-term investments can also mean that Yahoo does not report them.")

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
pref = cd.preferred or 0
shares = cd.shares or 0
equity_mv = cd.market_cap or (cd.price or 0) * shares
capital = equity_mv + debt
ke = dcf.cost_of_equity(rf_v, beta, erp)
try:
    w = dcf.wacc(ke, kd, tax, equity_mv, debt)
except ValueError:
    w = ke

ronic = w + ronic_spread
start, today = (date.fromisoformat(x) if x else None for x in (cd.balance_sheet_date, cd.as_of))
roll, paid = dcf.roll_forward(ke, start, today, cd.dividends or {}) if start and today else (1.0, 0.0)
if shares > 0:
    # The DCF bridge. Everything that values the company with the DCF uses `model`, so no part can differ.
    bridge = dict(cash=cash + lt_inv, debt=debt, other_claims=mi + pref + extra_claims, shares=shares,
                  mid_year=mid_year, roll_factor=roll, dividends_paid=paid)
    # Peers' EV in Yahoo's multiples still contains their long-term investments, so these are not added again.
    comps_bridge = dict(cash=cash, debt=debt, other_claims=mi + pref, shares=shares)
else:
    bridge = None

st.header("② Discounted cash flow")
st.markdown(
    f"**Cost of equity** = Rf + β × ERP = {rf_v:.2%} + {beta:.2f} × {erp:.2%} = **{ke:.2%}**  \n"
    f"**WACC** = E/(D+E) × Ke + D/(D+E) × Kd × (1 − t) = "
    + (f"{equity_mv / capital:.1%} × {ke:.2%} + {debt / capital:.1%} × {kd:.2%} × (1 − {tax:.1%}) "
       if capital > 0 else "Ke, because market cap and debt are missing, ")
    + f"= **{w:.2%}**  \n"
    f"<small>Weights use market capitalisation ({fmt(equity_mv)}m) and the book value of total debt as reported by "
    f"Yahoo Finance ({fmt(debt)}m) as a proxy for its market value. Yahoo includes leases for some companies "
    f"but not for all.</small>", unsafe_allow_html=True)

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

if ronic <= max(tg, 0):
    st.error(f"The return on new investment ({ronic:.2%}) must be above terminal growth ({tg:.2%}): otherwise growth would "
             "need more than the whole profit. Raise the points above WACC.")
    st.stop()

model = dict(bridge, terminal_fcf=dcf.ronic_terminal_fcf(fc[-1].nopat, ronic))
res = dcf.dcf_valuation(fcfs, w, tg, final_ebitda=fc[-1].ebitda, **model)
saved_peers = ", ".join(p.ticker for p in cd.peers) or ", ".join(
    p.ticker for p in getattr(data.load_snapshot(cd.ticker), "peers", []))
table.loc["Discount factor"] = res.discount_factors
table.loc["PV of FCF"] = res.pv_fcfs
st.dataframe(table.style.format("{:,.2f}", subset=pd.IndexSlice[["Discount factor"], :])
             .format("{:,.1f}", subset=pd.IndexSlice[[i for i in table.index if i != "Discount factor"], :]),
             width="stretch")
st.caption("Discount factor = 1 / (1 + WACC)^t" + (" with t = 0.5, 1.5, … (mid-year convention)." if mid_year
                                                    else " with t = 1, 2, …"))

upside = res.value_per_share / cd.price - 1 if cd.price and res.value_per_share > 0 else None
b1, b2 = st.columns([3, 2])
with b1:
    st.markdown(f"""
| Bridge | {ccy} m |
|---|---:|
| Sum of PV of FCF, {fc[0].year}-{fc[-1].year} | {res.sum_pv_fcf:,.0f} |
| FCF {fc[-1].year + 1} = NOPAT × (1 + g) × (1 − g / RONIC) = {fc[-1].nopat:,.0f} × {1 + tg:.4f} × (1 − {tg:.4f} / {ronic:.4f}) | {res.terminal_fcf:,.0f} |
| Terminal value = FCF {fc[-1].year + 1} / (WACC − g) = {res.terminal_fcf:,.0f} / ({w:.4f} − {tg:.4f}) | {res.terminal_value:,.0f} |
| PV of terminal value | {res.pv_terminal_value:,.0f} |
| **Enterprise value** | **{res.enterprise_value:,.0f}** |
| + Cash and short-term investments | {cash:,.0f} |
| + Long-term investments (book value) | {lt_inv:,.0f} |
| − Total debt | {debt:,.0f} |
| − Minority interest and preferred stock | {mi + pref:,.0f} |
| − Leases and pensions entered above | {extra_claims:,.0f} |
| **Equity value** at {cd.balance_sheet_date} | **{res.equity_value:,.0f}** |
| ÷ Shares outstanding (m) | {shares:,.1f} |
| Value per share at {cd.balance_sheet_date} ({ccy}) | {res.value_at_balance_date:,.2f} |
| × (1 + cost of equity) ^ {years_since(cd.balance_sheet_date, cd.as_of):.2f} years | × {roll:.4f} |
| − Dividends per share since then ({ccy}) | {paid:,.2f} |
| **Value per share at {cd.as_of}** ({ccy}) | **{res.value_per_share:,.2f}** |
""")
    st.caption("RONIC = after-tax return on new investment. Growing forever needs new investment, and g / RONIC is the share "
               "of profit it takes.")
with b2:
    st.metric(f"DCF value per share ({ccy})", f"{res.value_per_share:,.2f}",
              f"{upside:+.1%} vs price {cd.price:,.2f}" if upside is not None else None)
    st.caption(f"Value at {cd.as_of}, the date of the share price. The balance sheet is from {cd.balance_sheet_date}, so "
               "the value earns the cost of equity since then, less dividends paid."
               + (" Dividends could not be loaded, so none are deducted." if cd.dividends is None else ""))
    st.metric("Terminal value share of EV", f"{res.tv_share_of_ev:.0%}")
    if res.implied_exit_multiple:
        st.metric(f"Implied exit EV/EBITDA ({fc[-1].year})", f"{res.implied_exit_multiple:.1f}x",
                  help="Terminal value at the end of the final year divided by final-year EBITDA. Compare with peer multiples below.")

with st.expander("How much does the terminal assumption matter?"):
    last = fc[-1]
    options = [("Return on new investment = WACC (growth adds no value)", dcf.ronic_terminal_fcf(last.nopat, w)),
               ("Return on new investment = WACC + 5 points", dcf.ronic_terminal_fcf(last.nopat, w + 0.05)),
               (f"CapEx, D&A and working capital stay at their {last.year} shares of revenue",
                lambda g: drivers.terminal_year_fcf(last, d, g))]
    st.dataframe(pd.DataFrame([{
        "After the forecast": name, f"Net investment, % of {last.year + 1} NOPAT": (1 - f(tg) / (last.nopat * (1 + tg))) * 100,
        f"Value per share ({ccy})": dcf.dcf_valuation(fcfs, w, tg, **{**model, "terminal_fcf": f}).value_per_share}
        for name, f in options] if last.nopat > 0 else []).style.format(precision=2), width="stretch", hide_index=True)
    st.caption("The last row carries today's investment level on forever. That is too low a value for a company in an "
               "investment boom, and too high for one whose CapEx is far below what its growth needs.")

peer_text = st.text_input(
    "Peer companies (Yahoo Finance tickers, separated by commas)", value=saved_peers, key=k + "peers",
    placeholder="e.g. AMD, INTC, AVGO, QCOM", help="Used for the exit-multiple check and the comps in section ④.")
peer_tickers = list(dict.fromkeys(t.strip().upper() for t in peer_text.split(",") if t.strip()))[:8]
with st.spinner("Loading peers…"):
    peers, failed_peers = load_peers(peer_tickers, cd.peers)
if failed_peers:
    st.warning("No multiples found for: " + ", ".join(failed_peers))

for wmsg in (checks.assumption_warnings(w, tg, res.tv_share_of_ev, fcfs + [res.terminal_fcf])
             + checks.plausibility_warnings(res.value_per_share, cd.price, res.implied_exit_multiple,
                                            [p.ev_ebitda for p in peers])):
    st.warning("⚠️ " + wmsg)

# sensitivity
st.subheader("Sensitivity: value per share")
rates = dcf.centred_steps(w, 0.0025)
growths = dcf.centred_steps(tg, 0.0025)
grid = dcf.sensitivity_grid(fcfs, rates, growths, **model)
sens = pd.DataFrame(grid, index=[f"WACC {r:.2%}" for r in rates], columns=[f"g {g:.2%}" for g in growths])
st.dataframe(sens.style.format("{:,.2f}", na_rep="n/a"), width="stretch")
st.caption("Rows: WACC. Columns: perpetuity growth (more growth also needs more investment). The centre cell is the base case.")

# ------------------------------------------------------------------ 3. reverse DCF
st.header("③ Reverse DCF: what does the share price imply?")
if not cd.price:
    st.info("No share price available, so the reverse DCF cannot be run.")
else:
    inp = reverse.ValuationInputs(
        base_revenue=latest.revenue, base_year=latest.year, drivers=d, rate=w, terminal_growth=tg,
        ronic=ronic, **bridge)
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
               "the shares look expensive on your forecast; above it, cheap. The growth rate applies to the "
               "forecast years only; after that, revenue grows at your perpetuity rate.")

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
if w - 0.005 > tg + 0.005:
    dcf_lo = dcf.dcf_valuation(fcfs, w + 0.005, tg - 0.005, **model).value_per_share
    dcf_hi = dcf.dcf_valuation(fcfs, w - 0.005, tg + 0.005, **model).value_per_share
    bars.append(comps.Bar("DCF", min(dcf_lo, dcf_hi), max(dcf_lo, dcf_hi), "WACC ±0.5%, terminal growth ±0.5%"))
else:
    st.warning("⚠️ WACC and terminal growth are within 1 percentage point, so no reliable DCF range can be shown.")

if peers:
    peer_df = pd.DataFrame([{"Ticker": p.ticker, "Name": p.name, "EV/EBITDA": p.ev_ebitda,
                             "EV/Revenue": p.ev_revenue, "P/E": p.pe} for p in peers])
    st.dataframe(peer_df.style.format({"EV/EBITDA": "{:.1f}x", "EV/Revenue": "{:.2f}x", "P/E": "{:.1f}x"},
                                      na_rep="n/a"), width="stretch", hide_index=True)
    st.caption(f"Trailing multiples from Yahoo Finance, applied to {cd.ticker}'s fiscal {latest.year} figures. "
               "For a growing company this gives a somewhat low range. Negative or missing multiples are excluded. "
               "Peers that report in another currency are recalculated at spot FX. Ranges use the 25th-75th percentile of peers, so one outlier cannot stretch the bar.")
    if dated := [f"{p.ticker} ({p.as_of})" for p in peers if p.as_of]:
        st.caption("ℹ️ Yahoo refused the current quote, so its latest dated multiples are used, which can differ from "
                   "today's: " + ", ".join(dated) + ".")
    for name, attr, metric, mname in [("EV/EBITDA", "ev_ebitda", ebitda_ltm, f"EBITDA {latest.year}"),
                                      ("EV/Revenue", "ev_revenue", latest.revenue, f"revenue {latest.year}")]:
        s = comps.multiple_stats(name, [getattr(p, attr) for p in peers])
        bar = comps.implied_bar(s, metric, mname, **comps_bridge) if s else None
        if bar:
            bars.append(bar)
else:
    st.info("Enter peer tickers above (at least two) to add comparable-company ranges.")

if cd.week52_low and cd.week52_high:
    bars.append(comps.Bar("52-week trading range", cd.week52_low, cd.week52_high, "Market price, last 12 months"))
if cd.target_low and cd.target_high:
    bars.append(comps.Bar("Analyst price targets", cd.target_low, cd.target_high,
                          f"Low-high, mean {cd.target_mean:,.2f}" if cd.target_mean else "Low-high"))

fig = go.Figure()
for b in reversed(bars):
    fig.add_trace(go.Bar(y=[b.label], x=[b.high - b.low], base=[b.low], orientation="h",
                         marker_color="#1f4e79" if b.label == "DCF" else "#8eaccd",
                         text=f"{b.low:,.0f} – {b.high:,.0f}", textposition="auto",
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

# ------------------------------------------------------------------ 5. Excel
st.header("⑤ Take the model to Excel")
st.markdown("The workbook holds your assumptions, the forecast, WACC, terminal value, bridge, sensitivity table and comps as "
            "**working formulas**. Change a blue number on the Inputs sheet and the value per share updates.")
try:
    workbook = excel_export.build_workbook(cd, excel_export.ModelInputs(
        growth_y1=g1, growth_y2=g2, terminal_growth=tg, margin_start=m_start, margin_end=m_end, tax_rate=tax, da_pct=da,
        capex_pct=capex, nwc_pct_change=nwc, risk_free=rf_v, beta=beta, erp=erp, cost_of_debt=kd, ronic_spread=ronic_spread,
        mid_year=mid_year, long_term_investments=lt_inv, extra_claims=extra_claims,
        risk_free_source=f"{rf.source} {rf.date}".strip() if rf_v == round(rf.rate, 4) else "Entered by the user"),
        peers, res.value_per_share)
    st.download_button("⬇️ Download the Excel model", workbook, type="primary",
                       file_name=f"{cd.ticker}_valuation_{cd.as_of}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
except Exception as e:  # the page itself must keep working
    st.warning(f"The Excel file could not be made for this company ({type(e).__name__}).")
st.download_button("⬇️ Download forecast (CSV)", table.to_csv().encode("utf-8"),
                   file_name=f"{cd.ticker}_dcf_forecast.csv", mime="text/csv")
st.caption("Educational tool. Data from public sources may contain errors; not investment advice.")
