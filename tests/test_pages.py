"""Runs every page headless (no browser, no network) and checks the bugs found in the audit stay fixed."""
import re
from dataclasses import replace
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from valuation import case_study as cs
from valuation import data, market

ROOT = Path(__file__).resolve().parent.parent
SNAPS = data.list_snapshots()


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def no_network(*a, **k):
        raise RuntimeError("offline")
    monkeypatch.setattr(market, "fetch_risk_free", lambda c: market.RiskFree(0.04, "test", ""))
    monkeypatch.setattr(data, "fetch_live", no_network)
    monkeypatch.setattr(data, "fetch_peer", no_network)
    monkeypatch.setattr(data, "fetch_closes", no_network)
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def open_page(name, state=None):
    at = AppTest.from_file(str(ROOT / name), default_timeout=60)
    if state is not None:
        at.session_state["valuation_state"] = state
    at.run()
    assert not at.exception, at.exception[0].value
    return at


def by(items, text):
    return next(i for i in items if text in i.label)


def metric(at, text):
    return by(at.metric, text).value


def number(s):
    return float(re.sub(r"[^0-9.\-]", "", s.split(" ")[0]))


def texts(at):
    return " ".join(e.value for kind in (at.markdown, at.warning, at.error, at.info, at.caption) for e in kind)


@pytest.mark.parametrize("page", ["master_launcher.py"] + [f"pages/{p.name}" for p in sorted((ROOT / "pages").glob("*.py"))])
def test_every_page_opens(page):
    assert not open_page(page).error


# ------------------------------------------------------------------ company valuation
CV = "pages/company_valuation.py"


@pytest.mark.parametrize("ticker", SNAPS)
def test_each_example_company(ticker):
    at = open_page(CV)
    at.selectbox[0].set_value(ticker).run()
    assert not at.exception and not at.error
    assert number(metric(at, "DCF value per share")) > 0


def type_ticker(monkeypatch, cd):
    monkeypatch.setattr(data, "fetch_live", lambda t: replace(cd, ticker=t))
    at = open_page(CV)
    by(at.text_input, "any listed ticker").set_value("TEST").run()
    assert not at.exception, at.exception[0].value
    return at


@pytest.fixture
def msft():
    return replace(data.load_snapshot("MSFT"), peers=[])


def test_extreme_margins_do_not_crash(monkeypatch, msft):
    hist = [replace(y, ebit=-3.9 * y.revenue) for y in msft.history]
    type_ticker(monkeypatch, replace(msft, history=hist))


def test_no_price_market_cap_or_debt_does_not_crash(monkeypatch, msft):
    at = type_ticker(monkeypatch, replace(msft, price=None, market_cap=None, debt=None))
    assert metric(at, "DCF value per share")


def test_missing_shares_gives_message(monkeypatch, msft):
    assert "Share count is missing" in texts(type_ticker(monkeypatch, replace(msft, shares=None)))


def test_growth_close_to_wacc_and_above_it():
    at = open_page(CV)
    wacc = float(re.search(r"\*\*WACC\*\*.*?= \*\*([\d.]+)%", texts(at), re.S).group(1))
    by(at.number_input, "Perpetuity").set_value(round(wacc - 0.5, 2)).run()
    assert not at.exception and "no reliable DCF range" in texts(at)
    by(at.number_input, "Perpetuity").set_value(round(wacc + 1, 2)).run()
    assert not at.exception and "must be greater than terminal growth" in texts(at)
    assert not [m for m in at.metric if "DCF value" in m.label]


def test_bank_needs_an_explicit_choice(monkeypatch, msft):
    at = type_ticker(monkeypatch, replace(msft, sector="Financial Services", industry="Banks - Diversified"))
    assert not [m for m in at.metric if "DCF value" in m.label]
    by(at.checkbox, "Show the DCF anyway").check().run()
    assert metric(at, "DCF value per share")


def test_typed_ticker_accepts_peers(monkeypatch, msft):
    monkeypatch.setattr(data, "fetch_peer", lambda t: data.PeerMultiples(t, t, *((None, None, None) if t == "BAD" else (10.0, 2.0, 15.0))))
    at = type_ticker(monkeypatch, msft)
    assert "Enter peer tickers" in texts(at)
    by(at.text_input, "Peer companies").set_value("aaa, bbb, bad").run()
    assert not at.exception and "No multiples found for: BAD" in texts(at)
    assert "Enter peer tickers" not in texts(at)


def test_live_data_reloads_the_assumptions(monkeypatch):
    saved = data.load_snapshot("RYA.IR")
    fresh = replace(saved, beta=2.5, peers=[], as_of="2030-01-01")
    monkeypatch.setattr(data, "fetch_live", lambda t: fresh)
    monkeypatch.setattr(data, "fetch_peer", lambda t: data.PeerMultiples(t, t, 8.0, 1.0, 10.0))
    at = open_page(CV)
    assert by(at.selectbox, "Example").value == "RYA.IR"
    by(at.checkbox, "Live data").check().run()
    assert not at.exception
    assert by(at.number_input, "Equity beta").value == 2.5
    assert by(at.text_input, "Peer companies").value == ", ".join(p.ticker for p in saved.peers)


def test_reverse_dcf_uses_the_same_model_as_the_main_dcf():
    """Setting the market-implied WACC's price equal to the DCF value must give back the page's WACC."""
    from valuation import dcf, defaults, drivers, reverse
    cd = data.load_snapshot("CRH")
    a = defaults.derive_defaults(cd, 0.04)
    d = drivers.Drivers(defaults.growth_path(a.growth_y1, a.growth_y2, a.terminal_growth),
                        drivers.linear_fade(a.margin_start, a.margin_end, 5), a.tax_rate, a.da_pct, a.capex_pct,
                        a.nwc_pct_change)
    b = dict(cash=cd.cash, debt=cd.debt, other_claims=cd.minority_interest, shares=cd.shares, mid_year=True)
    fcfs = [r.fcf for r in drivers.build_forecast(cd.latest.revenue, cd.latest.year, d)]
    page = dcf.dcf_valuation(fcfs, 0.09, a.terminal_growth, **b).value_per_share
    inp = reverse.ValuationInputs(cd.latest.revenue, cd.latest.year, d, 0.09, a.terminal_growth, **b)
    assert reverse.value_per_share(inp) == pytest.approx(page)


# ------------------------------------------------------------------ step-by-step pages
def test_dcf_page_matches_excel_and_blocks_growth_above_wacc():
    at = open_page("pages/advanced_dcf.py")
    assert "$132.86" in texts(at)
    st_ = at.session_state["valuation_state"]
    # the page's inputs are rounded to whole millions, the Excel model's are not
    assert (st_["dcf_low"], st_["dcf_high"]) == pytest.approx((cs.DCF_EV_LOW, cs.DCF_EV_HIGH), rel=1e-4)
    next(n for n in at.number_input if "erpetu" in n.label).set_value(0.09).run()
    assert not at.exception and "No valuation" in texts(at)
    assert "IMPLIED VALUE PER SHARE" not in texts(at)
    assert "dcf_low" not in at.session_state["valuation_state"]


def test_sample_peers_do_not_reuse_tesla_figures():
    for p in cs.sample_peers():
        assert p["LTM Revenue (M)"] != cs.REVENUE and p["LTM EBITDA (M)"] != cs.EBITDA


def test_peer_with_negative_ebitda_is_left_out_of_the_statistics():
    peers = [cs.make_peer("A", 100, 0, 0, 100, 10), cs.make_peer("B", 200, 0, 0, 100, 10), cs.make_peer("C", 100, 0, 0, 100, -5)]
    assert peers[2]["EV/EBITDA LTM"] is None
    s = cs.stats(p["EV/EBITDA LTM"] for p in peers)
    assert (s["Low"], s["High"]) == (10, 20)
    assert cs.stats([5, None]) is None


def test_deleting_a_peer_keeps_the_other_ones_values():
    at = open_page("pages/intermediate_comps.py")
    by(at.button, "🗑️ Delete All").click().run()
    assert not at.exception and not at.session_state["manual_peers"]
    by(at.button, "Reset to Sample").click().run()
    [b for b in at.button if b.label == "🗑️ Delete"][0].click().run()
    assert not at.exception
    assert [p["Company Name"] for p in at.session_state["manual_peers"]] == ["General Motors"]
    assert [n.value for n in at.number_input if n.label == "LTM Revenue (M)" and n.value][0] == 171842
    assert "comps_low" not in at.session_state["valuation_state"]


CSV = ("Company Name,Market Cap (M),Total Debt (M),Cash (M),LTM Revenue (M),LTM EBITDA (M)\n"
       "One,100,10,5,50,10\nTwo,200,10,5,80,-3\n").encode()


def test_csv_upload_replaces_peers_once():
    at = open_page("pages/intermediate_comps.py")
    by(at.radio, "input method").set_value("📁 Upload CSV File").run()
    at.file_uploader[0].upload("p.csv", CSV, "text/csv").run()
    assert len(at.session_state["manual_peers"]) == 2 and at.session_state["manual_peers"][0]["Company Name"] == "BYD"
    by(at.button, "Replace peers").click().run()
    assert not at.exception
    assert [p["Company Name"] for p in at.session_state["manual_peers"]] == ["One", "Two"]


def test_ev_page_uses_the_figures_of_the_typed_company(monkeypatch, msft):
    from datetime import date
    at = open_page("pages/beginner_ev.py")
    assert number(metric(at, "Enterprise value")) == pytest.approx(cs.enterprise_value(cs.PRICE), abs=1)
    monkeypatch.setattr(data, "fetch_live", lambda t: msft)
    monkeypatch.setattr(data, "fetch_closes", lambda t: [(date(2026, 1, 2), 400.0), (date(2026, 6, 1), 450.0)])
    by(at.radio, "Data source").set_value("Any ticker (Yahoo Finance)").run()
    assert not at.exception
    ev = 450 * msft.shares + msft.debt + msft.minority_interest - msft.cash - msft.short_term_investments
    assert number(metric(at, "Enterprise value")) == pytest.approx(ev, rel=1e-4)
    assert "Microsoft" in at.session_state["valuation_state"]["ev_52wk_company"]


def test_ev_page_without_network_shows_a_message():
    at = open_page("pages/beginner_ev.py")
    by(at.radio, "Data source").set_value("Any ticker (Yahoo Finance)").run()
    assert not at.exception and "offline" in at.error[0].value


def test_football_field_starts_empty_loads_case_study_and_flags_mixed_companies():
    at = open_page("pages/football_field.py")
    assert "Not available yet" in texts(at) and not at.dataframe
    by(at.button, "Load the Tesla").click().run()
    assert not at.exception and len(at.dataframe[0].value) == 3
    mixed = open_page("pages/football_field.py", {"dcf_low": 1.0, "dcf_high": 2.0, "dcf_company": "A",
                                                  "comps_low": 1.0, "comps_high": 2.0, "comps_company": "B"})
    assert "different companies" in texts(mixed) and not mixed.dataframe


@pytest.mark.parametrize("page", ["football_field", "user_guide", "company_valuation", "beginner_ev"])
def test_no_trading_advice(page):
    t = texts(open_page(f"pages/{page}.py")).lower()
    for phrase in ("wait for pullback", "hold -", "taking profits", "consider buying", "consider selling"):
        assert phrase not in t
