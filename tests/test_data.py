"""Data loading on made-up yfinance frames: signs, currencies, share classes, missing items. No network."""
import sys
import types

import pandas as pd
import pytest

from valuation import data, market

Y1, Y2 = pd.Timestamp("2025-12-31"), pd.Timestamp("2024-12-31")


def frame(rows):
    return pd.DataFrame(rows, index=[Y1, Y2]).T


class FakeTicker:
    info = {}
    income_stmt = frame({"Total Revenue": [2000e6, 1600e6], "Operating Income": [400e6, 300e6], "EBIT": [999e6, 999e6],
                         "Tax Rate For Calcs": [0.2, 0.25], "Interest Expense": [-20e6, 18e6]})
    cashflow = frame({"Depreciation And Amortization": [100e6, 90e6], "Capital Expenditure": [-150e6, -120e6],
                      "Change In Working Capital": [-40e6, 25e6]})
    balance_sheet = frame({"Cash And Cash Equivalents": [300e6, 200e6], "Total Debt": [500e6, 450e6]})
    revenue_estimate = pd.DataFrame({"avg": [2200e6, 2400e6]}, index=["0y", "+1y"])
    history_metadata = {"currency": "USD"}
    fx = 1.0

    def __init__(self, ticker):
        self.ticker = ticker

    def history(self, **kw):
        if self.ticker.endswith("=X"):
            return pd.DataFrame({"Close": [self.fx]}, index=[Y1])
        return pd.DataFrame({"Close": [1000.0, 1100.0]}, index=[Y2, Y1])


@pytest.fixture
def fake(monkeypatch):
    def install(**attrs):
        cls = type("T", (FakeTicker,), attrs)
        monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=cls))
    return install


BASE = {"longName": "Test plc", "currency": "USD", "financialCurrency": "USD", "currentPrice": 50.0,
        "marketCap": 5000e6, "sharesOutstanding": 100e6, "beta": 1.1, "fiftyTwoWeekLow": 40.0, "fiftyTwoWeekHigh": 60.0}


def test_signs_units_and_row_choice(fake):
    fake(info=BASE)
    cd = data.fetch_live("test")
    assert [y.year for y in cd.history] == [2024, 2025]
    y = cd.latest
    assert (y.revenue, y.ebit, y.d_and_a) == (2000, 400, 100)      # Operating Income, not EBIT
    assert y.capex == 150 and y.nwc_investment == 40               # cash out is positive
    assert cd.history[0].nwc_investment == -25
    assert y.interest_expense == 20
    assert (cd.cash, cd.debt, cd.shares) == (300, 500, 100)
    assert cd.revenue_estimates == {"0y": 2200, "+1y": 2400}
    assert cd.missing == []


def test_unreported_items_are_noted_not_silent(fake):
    fake(info=BASE)
    cd = data.fetch_live("test")
    assert cd.minority_interest == 0 and cd.short_term_investments == 0
    assert len(cd.notes) == 2


def test_all_share_classes_are_counted(fake):
    """Like Alphabet: Yahoo's share count covers one class, its market cap covers all."""
    fake(info={**BASE, "marketCap": 10400e6})
    assert data.fetch_live("test").shares == pytest.approx(208)
    assert data.total_shares(None, 50, 208, 100) == 208
    assert data.total_shares(None, 50, None, 100) == 100


def test_pence_quote_and_foreign_statements(fake):
    # London quote in pence, statements in USD at 0.8 GBP per USD; market cap already in pounds
    fake(info={**BASE, "currency": "GBp", "currentPrice": 5000.0}, fx=0.8)
    cd = data.fetch_live("test.l")
    assert (cd.currency, cd.price, cd.shares, cd.week52_low) == ("GBP", 50, 100, 0.4)
    assert cd.latest.revenue == pytest.approx(1600) and cd.debt == pytest.approx(400)
    assert cd.revenue_estimates["0y"] == pytest.approx(1760)


def test_closes_in_pence_become_pounds(fake):
    fake(history_metadata={"currency": "GBp"})
    assert [c for _, c in data.fetch_closes("X.L")] == [10, 11]
    fake()
    assert [c for _, c in data.fetch_closes("X")] == [1000, 1100]


def test_missing_interest_expense_is_reported(fake):
    fake(info=BASE, income_stmt=FakeTicker.income_stmt.drop("Interest Expense"))
    assert "interest expense 2025" in data.fetch_live("test").missing


def test_unknown_ticker_gives_readable_error(fake):
    fake(info={}, income_stmt=pd.DataFrame())
    with pytest.raises(RuntimeError, match="Check the ticker"):
        data.fetch_live("zzzz")


def test_peer_multiples():
    same = {"currency": "USD", "financialCurrency": "USD", "enterpriseToEbitda": 9.0, "enterpriseToRevenue": -1.0}
    p = data.peer_from_info("A", same, None)
    assert p.ev_ebitda == 9 and p.ev_revenue is None
    # USD-listed, JPY reporter (like Toyota): EV = 100 * 150 + 5000 - 2000 = 18000
    mixed = {"currency": "USD", "financialCurrency": "JPY", "marketCap": 100, "totalDebt": 5000, "totalCash": 2000,
             "ebitda": 1500, "totalRevenue": 9000, "enterpriseToEbitda": 2.0}
    p = data.peer_from_info("B", mixed, lambda a, b: {("USD", "JPY"): 150}[(a, b)])
    assert (p.ev_ebitda, p.ev_revenue) == (12, 2)


def test_risk_free_sources(monkeypatch, fake):
    monkeypatch.setattr(market, "_get", lambda url: "observation_date,DGS10\n2026-01-01,4.20\n2026-01-02,.\n")
    assert market.fetch_risk_free("USD").rate == pytest.approx(0.042)      # skips the empty last day
    assert "proxy" in market.fetch_risk_free("GBP").source
    monkeypatch.setattr(market, "_get", lambda url: "TIME_PERIOD,OBS_VALUE\n2026-01-02,3.1\n")
    assert market.fetch_risk_free("EUR").rate == pytest.approx(0.031)

    def down(url):
        raise OSError("down")
    monkeypatch.setattr(market, "_get", down)
    fake(history=lambda self, **kw: pd.DataFrame({"Close": [4.5]}, index=[Y1]))
    assert market.fetch_risk_free("USD").rate == pytest.approx(0.045)
    assert "please check" in market.risk_free("EUR").source


def test_year_with_revenue_only_is_not_the_base_year(fake):
    """Just after a year-end Yahoo lists the new revenue first, with an older balance sheet."""
    y3 = pd.Timestamp("2026-12-31")
    inc = FakeTicker.income_stmt.copy()
    inc.insert(0, y3, [2300e6, None, None, None, None])
    fake(info=BASE, income_stmt=inc)
    cd = data.fetch_live("test")
    assert cd.latest.year == 2025 and cd.balance_sheet_date == "2025-12-31"
    assert cd.revenue_estimates == {"0y": 2300, "+1y": 2200}      # reported 2026 first, then the estimate
    assert any("2026 is not fully published" in n for n in cd.notes)
    assert cd.missing == []


def test_history_is_kept_when_no_year_is_complete(fake):
    fake(info=BASE, cashflow=FakeTicker.cashflow.drop("Capital Expenditure"))
    assert data.fetch_live("test").latest.year == 2025


def test_blocked_quote_is_an_error_not_half_a_company(fake):
    """Seen on Streamlit Cloud: statements load, but price, currency and shares do not."""
    fake(info={"trailingPegRatio": None, "maxAge": 1})
    with pytest.raises(RuntimeError, match="refused its price"):
        data.fetch_live("test")
