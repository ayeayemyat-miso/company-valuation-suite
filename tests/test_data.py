"""Data loading on made-up yfinance frames: signs, currencies, share classes, missing items. No network."""
import sys
import types

import pandas as pd
import pytest

from valuation import checks, data, market, quote_fallback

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


# ---------------------------------------------------------------- Yahoo refuses the quote (seen on Streamlit Cloud)

BLOCKED = {"trailingPegRatio": None, "maxAge": 1}
MONTHS = pd.date_range("2021-01-31", periods=61, freq="ME")
INDEX = [100.0]
for n in range(60):
    INDEX.append(INDEX[-1] * (1.04 if n % 3 else 0.95))


def row(value, currency="USD", day="2025-12-31"):
    return {"date": day, "value": value, "currency": currency}


@pytest.fixture
def blocked(monkeypatch, fake):
    """price 50 x 100m shares; the EV/Revenue of 2.6 on revenue 2,000 less net debt 200 gives the same 5,000."""
    def install(shares=100e6, reporting="USD", quoted="USD", price=50.0, ev_revenue=2.6, profile=None, bank=False,
                **attrs):
        def history(self, period=None, interval="1d", **kw):
            if self.ticker.endswith("=X"):
                return pd.DataFrame({"Close": [self.fx]}, index=[Y1])
            if interval == "1mo":
                stock = [100.0]
                for a, b in zip(INDEX, INDEX[1:]):
                    stock.append(stock[-1] * (1 + 1.5 * (b / a - 1)))
                return pd.DataFrame({"Close": INDEX if self.ticker == "^GSPC" else stock}, index=MONTHS)
            return pd.DataFrame({"Close": [price * 0.8, price]}, index=[Y2, Y1])
        series = {quote_fallback.SHARES: [row(90e6, reporting, "2025-06-30"), row(shares, reporting)]}
        if ev_revenue:
            series[quote_fallback.EV_REVENUE] = [row(ev_revenue, None)]
        monkeypatch.setattr(quote_fallback, "timeseries", lambda tk, t, types: series)
        found = {"sector": "Financial Services", "industry": "Insurance\u2014Life"} if profile is None else profile
        monkeypatch.setattr(quote_fallback, "company_profile", lambda t: found)
        assets = frame({"Current Assets": [900e6, 800e6]})
        fake(**{"info": BLOCKED, 
                "balance_sheet": FakeTicker.balance_sheet if bank else pd.concat([FakeTicker.balance_sheet, assets]),
                "history": history, "history_metadata": {"currency": quoted, "longName": "Test plc"},
                **attrs})
    return install


def test_second_route_fills_the_blocked_quote(blocked):
    blocked()
    cd = data.fetch_live("test")
    assert (cd.name, cd.price, cd.shares, cd.market_cap, cd.currency) == ("Test plc", 50, 100, 5000, "USD")
    assert cd.beta == pytest.approx(1.5) and "Calculated here" in cd.beta_source
    assert (cd.week52_low, cd.week52_high) == (40, 50)
    assert cd.industry == "Insurance - Life"
    assert "refused its quote" in cd.notes[0] and "2025-12-31" in cd.notes[0]


def test_second_route_runs_when_the_quote_raises(blocked):
    def fail(self):
        raise OSError("401")
    blocked(info=property(fail))
    assert data.fetch_live("test").shares == 100


def test_second_route_converts_pence_and_reporting_currency(blocked):
    """Quoted in pence, reports in USD: 5000 pence = GBP 50; statements at 0.8."""
    blocked(quoted="GBp", price=5000.0, ev_revenue=(5000 / 0.8 + 200) / 2000, fx=0.8)
    cd = data.fetch_live("test")
    assert (cd.currency, cd.financial_currency, cd.price, cd.shares) == ("GBP", "USD", 50, 100)
    assert cd.latest.revenue == pytest.approx(1600)


def test_depositary_receipt_is_refused(blocked):
    """Like Alibaba: 8 ordinary shares per receipt, so shares x price is 8 times too high."""
    blocked(shares=800e6)
    with pytest.raises(RuntimeError, match="depositary receipt"):
        data.fetch_live("test")


def test_fast_growth_is_not_mistaken_for_a_receipt(blocked):
    """Like Nvidia: EV/Revenue uses the last 12 months, far above the last fiscal year."""
    days = pd.to_datetime(["2025-12-31", "2025-09-30", "2025-06-30", "2025-03-31"])
    quarters = pd.DataFrame([[1000e6] * 4], index=["Total Revenue"], columns=days)
    blocked(ev_revenue=1.3, quarterly_income_stmt=quarters)
    assert data.fetch_live("test").shares == 100
    blocked(ev_revenue=1.3)
    with pytest.raises(RuntimeError):
        data.fetch_live("test")
    half_years = quarters.set_axis(pd.to_datetime(["2025-12-31", "2025-06-30", "2024-12-31", "2024-06-30"]), axis=1)
    assert quote_fallback.last_12_months(half_years, 7.0) == 7.0


def test_bank_debt_does_not_look_like_a_receipt(blocked):
    """Like JPMorgan: EV means little for a bank, so only a gross mismatch (Berkshire B shares) is refused."""
    blocked(ev_revenue=1.0, bank=True)             # implies 1,800 against 5,000
    assert data.fetch_live("test").shares == 100
    blocked(shares=0.1e6, bank=True)
    with pytest.raises(RuntimeError):
        data.fetch_live("test")


def test_unchecked_share_count_is_noted(blocked):
    blocked(ev_revenue=None)
    assert "could not be cross-checked" in data.fetch_live("test").notes[0]


def test_bank_is_recognised_without_a_sector(blocked):
    blocked(profile={}, bank=True)
    assert checks.is_financial(*(lambda c: (c.sector, c.industry))(data.fetch_live("test")))
    blocked(profile={})
    assert data.fetch_live("test").sector == ""


def test_both_routes_blocked_is_an_error_not_half_a_company(blocked):
    blocked(history=lambda self, **kw: pd.DataFrame())
    with pytest.raises(RuntimeError, match="refused its price"):
        data.fetch_live("test")


def test_too_few_months_give_no_beta():
    s = pd.Series(INDEX[:20], index=MONTHS[:20])
    assert quote_fallback.monthly_beta(s, s) is None


def test_peer_uses_dated_multiples_when_blocked(blocked):
    blocked()
    p = data.fetch_peer("test")
    assert (p.ev_revenue, p.ev_ebitda, p.as_of) == (2.6, None, "2025-12-31")


def test_bridge_items_and_dividends(fake):
    """Investments: the total when Yahoo gives one, otherwise its parts. Dividends in pence, after the year-end only."""
    extra = frame({"Preferred Stock": [10e6, 0], "Capital Lease Obligations": [60e6, 50e6],
                   "Investmentin Financial Assets": [70e6, 1e6], "Long Term Equity Investment": [30e6, 1e6]})
    sheet = pd.concat([FakeTicker.balance_sheet, extra])
    days = pd.to_datetime(["2025-06-01", "2026-03-01", "2026-04-01"])
    prices = lambda self, **kw: pd.DataFrame({"Close": [1.0] * 3, "Dividends": [30.0, 40.0, 0.0]}, index=days)
    fake(info={**BASE, "currency": "GBp", "financialCurrency": "GBP", "currentPrice": 5000.0}, balance_sheet=sheet,
         history=prices)
    cd = data.fetch_live("test")
    assert (cd.preferred, cd.leases_in_debt, cd.long_term_investments) == (10, 60, 100)
    assert cd.dividends == {"2026-03-01": 0.4}
    fake(info=BASE, balance_sheet=pd.concat([sheet, frame({"Investments And Advances": [90e6, 0]})]))
    cd = data.fetch_live("test")
    assert cd.long_term_investments == 90 and cd.dividends is None


def test_ecb_is_asked_twice(monkeypatch):
    calls = []

    def flaky(url):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("reset")
        return "TIME_PERIOD,OBS_VALUE\n2026-01-02,3.1\n"
    monkeypatch.setattr(market, "_get", flaky)
    monkeypatch.setattr(market.time, "sleep", lambda s: None)
    assert market.fetch_risk_free("EUR").rate == pytest.approx(0.031) and len(calls) == 2
