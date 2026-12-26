"""Hand-calculated checks of WACC with debt, the equity bridge, mid-year timing and the exit multiple."""
import pytest

from valuation import dcf
from valuation.checks import is_financial, plausibility_warnings
from valuation.drivers import Drivers, build_forecast, terminal_year_fcf


def test_wacc_with_debt():
    # 75% * 10% + 25% * 6% * (1 - 20%) = 7.5% + 1.2%
    assert dcf.wacc(0.10, 0.06, 0.20, 300, 100) == pytest.approx(0.087)


def test_bridge_adds_cash_and_deducts_debt_and_minority():
    # one year, FCF 110, rate 10%, g 0: PV 100, TV 1100 -> PV 1000, EV 1100
    r = dcf.dcf_valuation([110], 0.10, 0.0, cash=50, debt=200, other_claims=30, shares=10)
    assert r.enterprise_value == pytest.approx(1100)
    assert r.equity_value == pytest.approx(920)
    assert r.value_per_share == pytest.approx(92)
    assert r.tv_share_of_ev == pytest.approx(1000 / 1100)


def test_mid_year_raises_ev_by_half_a_year():
    end = dcf.dcf_valuation([100, 110], 0.10, 0.02, final_ebitda=200)
    mid = dcf.dcf_valuation([100, 110], 0.10, 0.02, final_ebitda=200, mid_year=True)
    assert mid.enterprise_value == pytest.approx(end.enterprise_value * 1.1 ** 0.5)
    assert end.implied_exit_multiple == pytest.approx(110 * 1.02 / 0.08 / 200)
    assert mid.implied_exit_multiple == pytest.approx(end.implied_exit_multiple * 1.1 ** 0.5)


def test_terminal_fcf_overrides_gordon_growth_of_last_fcf():
    r = dcf.dcf_valuation([110], 0.10, 0.02, terminal_fcf=220)
    assert r.terminal_value == pytest.approx(220 / 0.08)
    with pytest.raises(ValueError):
        dcf.dcf_valuation([110], 0.02, 0.02, terminal_fcf=220)


def test_terminal_year_growth_drops_to_perpetuity_rate():
    d = Drivers([0.30], [0.20], 0.25, 0.04, 0.05, 0.50)
    last = build_forecast(1000, 2025, d)[-1]                     # revenue 1300, working capital takes 150
    # year n+1: revenue 1326; NOPAT 198.9; D&A 53.04; CapEx 66.3; working capital 13
    assert terminal_year_fcf(last, d, 0.02) == pytest.approx(198.9 + 53.04 - 66.3 - 13)
    # when the last year already grows at g, it is the same as FCF * (1 + g)
    flat = Drivers([0.02], [0.20], 0.25, 0.04, 0.05, 0.50)
    last = build_forecast(1000, 2025, flat)[-1]
    assert terminal_year_fcf(last, flat, 0.02) == pytest.approx(last.fcf * 1.02)


def test_sensitivity_grid_has_no_value_where_growth_reaches_wacc():
    assert dcf.sensitivity_grid([100], [0.05], [0.04, 0.05, 0.06])[0][1:] == [None, None]


def test_warnings():
    assert is_financial("Financial Services", "Banks - Diversified")
    assert not is_financial("Technology", "Semiconductors")
    assert plausibility_warnings(100, 110, 12, [10, 14]) == []
    assert len(plausibility_warnings(9, 400, 0.6, [6, 14])) == 2
    assert plausibility_warnings(100, None, None, []) == []
    assert "negative" in plausibility_warnings(-800, 3, None, [])[0]


def test_a_loss_brings_no_tax_refund():
    assert dcf.unlevered_fcf(-100, 0.25, 10, 20, 5) == -115
    y = build_forecast(1000, 2025, Drivers([0.0], [-0.10], 0.25, 0.0, 0.0, 0.0))[0]
    assert (y.taxes, y.nopat, y.fcf) == (0, -100, -100)


def test_fee_businesses_are_not_treated_as_banks():
    from valuation.checks import mixed_industry_note
    assert not is_financial("Financial Services", "Credit Services") and mixed_industry_note("Credit Services")
    assert not is_financial("Financial Services", "Financial Data & Stock Exchanges")
    assert is_financial("Financial Services", "Insurance - Property & Casualty")
    assert is_financial("Financial Services", None)


def test_ronic_terminal_value():
    """NOPAT 100, g 2%, RONIC 8%: a quarter of next year's 102 is reinvested, leaving 76.5."""
    f = dcf.ronic_terminal_fcf(100, 0.08)
    assert f(0.02) == pytest.approx(76.5)
    assert f(0.0) == 100 and f(-0.01) == pytest.approx(99)      # no growth needs no net investment
    # RONIC = WACC: growth adds no value, so TV = next year's NOPAT / WACC whatever g is
    for g in (0.0, 0.01, 0.03):
        r = dcf.dcf_valuation([0], 0.08, g, terminal_fcf=f)
        assert r.terminal_value == pytest.approx(100 * (1 + g) / 0.08)
    with pytest.raises(ValueError):
        dcf.ronic_terminal_fcf(100, 0)


def test_roll_forward_and_dividends():
    from datetime import date
    start, end = date(2025, 1, 1), date(2026, 1, 1)
    f, paid = dcf.roll_forward(0.10, start, end, {"2024-12-31": 5, "2025-01-01": 5, "2026-01-01": 2, "2026-01-02": 5})
    assert f == pytest.approx(1.10, abs=1e-3) and paid == 2      # only ex-dates after the start, up to today
    r = dcf.dcf_valuation([110], 0.10, 0.0, roll_factor=1.1, dividends_paid=2)
    assert r.value_at_balance_date == pytest.approx(1100) and r.value_per_share == pytest.approx(1208)
    assert dcf.roll_forward(0.10, end, start, {}) == (1.0, 0)    # never rolled backwards
