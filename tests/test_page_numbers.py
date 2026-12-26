"""Compares the numbers the pages DISPLAY with a separate calculation written here, which does not use
the engine. The company has debt, short-term investments and minority interest, so no term can go missing."""
import re
from dataclasses import replace
from statistics import mean, median

import pytest

from test_pages import CV, by, metric, number, offline, open_page, texts  # noqa: F401 (offline is a fixture)
from valuation import case_study as cs
from valuation import data

RF, ERP, TG = 0.04, 0.055, 0.025        # the risk-free rate comes from the offline fixture


@pytest.fixture
def company():
    peers = [data.PeerMultiples(f"P{i}", f"P{i}", m, m / 5, 20.0) for i, m in enumerate((8.0, 10.0, 12.0, 14.0, 30.0))]
    return replace(data.load_snapshot("CRH"), ticker="TEST", short_term_investments=2000.0, minority_interest=1500.0,
                   long_term_investments=700.0, preferred=300.0, balance_sheet_date="2025-12-31", as_of="2026-12-26",
                   dividends={"2025-12-01": 9.0, "2026-06-26": 0.8}, beta=1.2, peers=peers)


@pytest.fixture
def page(company, monkeypatch):
    monkeypatch.setattr(data, "fetch_live", lambda t: company)
    at = open_page(CV)
    by(at.text_input, "any listed ticker").set_value("TEST").run()
    assert not at.exception, at.exception[0].value
    return at


def two(x):
    return round(x, 2)


def assumptions(c):
    """The defaults, recomputed and rounded to 0.01% like the input boxes."""
    h, r4 = c.history[-3:], lambda x: round(x, 4)
    ratio = lambda f: r4(mean(getattr(y, f) / y.revenue for y in h))
    e0, e1, rev = c.revenue_estimates["0y"], c.revenue_estimates["+1y"], c.latest.revenue
    nwc = sum(y.nwc_investment for y in h) / (rev - c.history[-4].revenue)
    return dict(g1=r4(e0 / rev - 1), g2=r4(e1 / e0 - 1), margin=ratio("ebit"), da=ratio("d_and_a"), capex=ratio("capex"),
                tax=r4(median(y.tax_rate for y in h)), nwc=r4(max(-0.3, min(0.3, nwc))),
                kd=r4(min(max(c.latest.interest_expense / c.debt, RF), RF + 0.06)))


def cost_of_capital(c, a):
    ke = RF + 1.2 * ERP
    e, d = c.market_cap, c.debt
    return ke, (e * ke + d * a["kd"] * (1 - a["tax"])) / (e + d)


def value(c, a, wacc, g=TG, growth=None, ronic=None, extra=0.0):
    """ronic stays at the base-case WACC when the sensitivity table moves the WACC."""
    ke, base = cost_of_capital(c, a)
    path = [growth] * 5 if growth is not None else [a["g1"], a["g2"]] + [a["g2"] + (TG - a["g2"]) * i / 3 for i in (1, 2, 3)]
    rev, ev = c.latest.revenue, 0.0
    for i, gr in enumerate(path):
        new = rev * (1 + gr)
        fcf = new * (a["margin"] * (1 - a["tax"]) + a["da"] - a["capex"]) - (new - rev) * a["nwc"]
        ev += fcf / (1 + wacc) ** (i + 0.5)
        rev = new
    nopat = rev * a["margin"] * (1 - a["tax"]) * (1 + g)
    ev += nopat * (1 - g / (ronic or base)) / (wacc - g) / (1 + wacc) ** 4.5
    at_year_end = (ev + c.cash + 2000 + 700 - c.debt - 1500 - 300 - extra) / c.shares
    # 360 days from 31 Dec 2025 to 26 Dec 2026; the 0.80 dividend was paid 183 days before the end, the 9.00 one before the start
    return at_year_end * (1 + ke) ** (360 / 365.25) - 0.8 * (1 + ke) ** (183 / 365.25)


def test_main_dcf(page, company):
    a = assumptions(company)
    ke, wacc = cost_of_capital(company, a)
    assert f"**{wacc:.2%}**" in texts(page)
    v = value(company, a, wacc)
    assert number(metric(page, "DCF value per share")) == two(v)
    m = by(page.metric, "DCF value per share")
    assert m.delta.startswith(f"{v / company.price - 1:+.1%}")
    assert f"**{v:,.2f}**" in texts(page) and "2026-12-26" in texts(page)


def test_return_on_new_investment_and_extra_claims(page, company):
    a = assumptions(company)
    _, wacc = cost_of_capital(company, a)
    by(page.number_input, "Return on new investment").set_value(5.0).run()
    assert number(metric(page, "DCF value per share")) == two(value(company, a, wacc, ronic=wacc + 0.05))
    by(page.number_input, "Leases or pension").set_value(1000.0).run()
    assert number(metric(page, "DCF value per share")) == two(value(company, a, wacc, ronic=wacc + 0.05, extra=1000))
    by(page.number_input, "Return on new investment").set_value(-9.0).run()
    assert not page.exception and "must be above terminal growth" in texts(page)


def test_terminal_table_first_row_is_the_base_case(page, company):
    a = assumptions(company)
    _, wacc = cost_of_capital(company, a)
    t = table_with(page, "After the forecast")
    assert t.iloc[0, 2] == pytest.approx(value(company, a, wacc))
    assert t.iloc[0, 1] == pytest.approx(TG / wacc * 100)
    assert t.iloc[1, 2] == pytest.approx(value(company, a, wacc, ronic=wacc + 0.05))


def table_with(at, text):
    return next(d.value for d in at.dataframe if text in str(list(d.value.columns)) + str(list(d.value.index)))


def test_sensitivity_and_football_field(page, company):
    a = assumptions(company)
    _, wacc = cost_of_capital(company, a)
    grid = table_with(page, "WACC ")
    for i, j in ((0, 0), (0, 4), (2, 2), (4, 1)):
        assert grid.iloc[i, j] == pytest.approx(value(company, a, wacc + (i - 2) * 0.0025, TG + (j - 2) * 0.0025))
    bars = table_with(page, "Basis").set_index("Method")
    assert list(bars.loc["DCF"])[:2] == pytest.approx([value(company, a, wacc + 0.005, TG - 0.005),
                                                       value(company, a, wacc - 0.005, TG + 0.005)])
    ebitda = company.latest.ebit + company.latest.d_and_a
    per_share = lambda ev: (ev + company.cash + 2000 - company.debt - 1800) / company.shares
    assert list(bars.loc["EV/EBITDA (peers)"])[:2] == pytest.approx([per_share(10 * ebitda), per_share(14 * ebitda)])


def test_reverse_dcf_answers_give_back_the_price(page, company):
    a = assumptions(company)
    _, wacc = cost_of_capital(company, a)
    ret = float(metric(page, "Discount rate").rstrip("%")) / 100
    assert value(company, a, ret + 0.0006) < company.price < value(company, a, ret - 0.0006)  # shown to 0.1%


def test_growth_margin_grid_marks_values_at_or_above_the_price(page, company):
    styles = next(d for d in page.dataframe if "margin 5%" in list(d.value.columns))
    cells = styles.value
    css = styles.proto.arrow_data.styler.styles if hasattr(styles.proto, "arrow_data") else styles.proto.styler.styles
    green = {tuple(map(int, m)) for m in re.findall(r"row(\d+)_col(\d+)", "".join(
        block for block in css.split("}") if "background-color" in block))}
    expected = {(i, j) for i in range(cells.shape[0]) for j in range(cells.shape[1]) if cells.iloc[i, j] >= company.price}
    assert expected and green == expected


# ------------------------------------------------------------------ Advanced DCF with debt
def test_advanced_dcf_with_debt():
    at = open_page("pages/advanced_dcf.py")
    def put(key, v):
        next(n for n in at.number_input if n.key == key).set_value(v)
    put("debt_amt", 100000); put("debt_adj", 50000)
    at.run()
    assert not at.exception and "but the equity bridge deducts 50,000M" in texts(at)
    ke, e, d = 0.0391 + 0.88 * 0.055, 467472, 100000
    wacc = (e * ke + d * 0.0445 * 0.89) / (e + d)
    ebit, dep = [10467, 14561, 19295, 24596, 32183], [6036, 8371, 11085, 13594, 17068]
    wc, capex = [627, 788, 966, 1157, 1359], [11635, 13382, 15115, 16788, 18381]
    fcf = [x * 0.89 + y + z - c for x, y, z, c in zip(ebit, dep, wc, capex)]

    def ev(w, g):
        return sum(f / (1 + w) ** t for t, f in enumerate(fcf, 1)) + fcf[-1] * (1 + g) / (w - g) / (1 + w) ** 5
    per_share = lambda x: (x - 50000 + 16398 + 12696) / 3179
    assert f"${per_share(ev(wacc, 0.03)):.2f}</div>" in texts(at)
    grid = next(t.value for t in at.dataframe if t.value.shape == (9, 9))
    assert grid.iloc[4, 4] == pytest.approx(per_share(ev(wacc, 0.03)))
    assert grid.iloc[0, 8] == pytest.approx(per_share(ev(wacc - 0.01, 0.04)))
    s = at.session_state["valuation_state"]
    assert (s["dcf_low"], s["dcf_high"]) == pytest.approx((ev(wacc + 0.005, 0.025), ev(wacc - 0.005, 0.035)))


def test_advanced_dcf_range_is_ordered_and_grid_survives_a_high_beta():
    at = open_page("pages/advanced_dcf.py")
    by(at.number_input, "Equity Beta").set_value(3.0).run()
    assert any(t.value.shape == (9, 9) for t in at.dataframe)
    next(n for n in at.number_input if n.key == "ebit_6").set_value(-60000).run()
    s = at.session_state["valuation_state"]
    assert s["dcf_low"] < s["dcf_high"] < 0


# ------------------------------------------------------------------ other pages
def test_comps_target_keeps_every_edit_and_range_uses_low_and_high():
    at = open_page("pages/intermediate_comps.py")
    for v in (10000.0, 20000.0, 30000.0):
        by(at.number_input, "LTM Revenue ($M)").set_value(v).run()
        assert by(at.number_input, "LTM Revenue ($M)").value == v
    for name in ("Alpha", "Beta"):
        next(t for t in at.text_input if t.key == "target_name").set_value(name).run()
        assert at.session_state["valuation_state"]["comps_company"] == name
    peers = cs.sample_peers()
    ends = [p["EV/Rev LTM"] * 30000 for p in peers] + [p["EV/EBITDA LTM"] * cs.EBITDA for p in peers]
    s = at.session_state["valuation_state"]
    assert (s["comps_low"], s["comps_high"]) == pytest.approx((min(ends), max(ends)))


@pytest.mark.parametrize("row,message", [("One,inf,1,1,1,1", "infinite"), ("One,-5,1,1,1,1", "above zero"),
                                         ("One,abc,1,1,1,1", "Could not load"), ('One,"1,000",1,1,1,1', None)])
def test_comps_csv_values_are_checked(row, message):
    at = open_page("pages/intermediate_comps.py")
    by(at.radio, "input method").set_value("📁 Upload CSV File").run()
    head = "Company Name,Market Cap (M),Total Debt (M),Cash (M),LTM Revenue (M),LTM EBITDA (M)\n"
    at.file_uploader[0].upload("p.csv", (head + row + "\n").encode(), "text/csv").run()
    by(at.button, "Replace peers").click().run()
    assert not at.exception
    if message:
        assert message in at.error[0].value and len(at.session_state["manual_peers"]) == 2
    else:
        assert at.session_state["manual_peers"][0]["Market Cap (M)"] == 1000


def test_ev_page_uses_minority_interest_and_the_lowest_price(monkeypatch, company):
    from datetime import date
    monkeypatch.setattr(data, "fetch_live", lambda t: company)
    monkeypatch.setattr(data, "fetch_closes", lambda t: [(date(2026, 1, 2), 80.0), (date(2026, 3, 2), 120.0), (date(2026, 6, 1), 100.0)])
    at = open_page("pages/beginner_ev.py")
    by(at.radio, "Data source").set_value("Any ticker (Yahoo Finance)").run()
    net = company.debt + 1500 - company.cash - 2000
    s = at.session_state["valuation_state"]
    assert (s["ev_52wk_low"], s["current_ev"], s["ev_52wk_high"]) == pytest.approx(
        tuple(p * company.shares + net for p in (80, 100, 120)))


def test_ev_page_warns_for_a_bank(monkeypatch, company):
    from datetime import date
    monkeypatch.setattr(data, "fetch_live", lambda t: replace(company, sector="Financial Services", industry="Banks - Diversified"))
    monkeypatch.setattr(data, "fetch_closes", lambda t: [(date(2026, 1, 2), 80.0)])
    at = open_page("pages/beginner_ev.py")
    by(at.radio, "Data source").set_value("Any ticker (Yahoo Finance)").run()
    assert "not meaningful" in texts(at)


@pytest.mark.parametrize("csv,ok", [("Date,Close\n2026-01-02,10\n2026-01-05,12\n", True),
                                    ("Date,Close\n05/12/2026,10\n", False), ("Date,Close\n2026-01-02,-3\n", False)])
def test_price_csv(csv, ok):
    at = open_page("pages/beginner_ev.py")
    by(at.radio, "Data source").set_value("Upload price CSV").run()
    at.file_uploader[0].upload("p.csv", csv.encode(), "text/csv").run()
    assert not at.exception and bool(at.error) != ok


def test_football_field_says_where_the_market_value_sits():
    at = open_page("pages/football_field.py", {"dcf_low": 10.0, "dcf_high": 20.0, "dcf_company": "A", "current_ev": 5.0})
    assert "**below the range**" in texts(at)
    at.number_input[0].set_value(30.0).run()
    assert "**above the range**" in texts(at)


# ------------------------------------------------------------------ moving around
def test_inputs_survive_a_visit_to_another_page():
    at = open_page("master_launcher.py")
    at.switch_page("pages/advanced_dcf.py").run()
    next(n for n in at.number_input if n.key == "ebit_6").set_value(60000).run()
    next(t for t in at.text_input if t.key == "dcf_company_name").set_value("MyCo").run()
    before = at.session_state["valuation_state"]["dcf_low"]
    at.switch_page("pages/football_field.py").run()
    at.switch_page("pages/advanced_dcf.py").run()
    assert not at.exception
    assert next(n for n in at.number_input if n.key == "ebit_6").value == 60000
    s = at.session_state["valuation_state"]
    assert (s["dcf_low"], s["dcf_company"]) == (before, "MyCo")


def test_choosing_an_example_clears_the_typed_ticker(page):
    by(page.selectbox, "Example").set_value("KRZ.IR").run()
    assert by(page.text_input, "any listed ticker").value == ""
    assert "Kerry" in page.subheader[0].value


def test_reset_button_brings_the_defaults_back(page):
    box = lambda: by(page.number_input, "Equity beta")
    box().set_value(2.0).run()
    assert box().value == 2.0
    by(page.button, "Reset").click().run()
    assert box().value == 1.2
