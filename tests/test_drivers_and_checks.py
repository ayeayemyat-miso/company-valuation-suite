import pytest

from valuation.checks import assumption_warnings, model_fit_warnings
from valuation.drivers import Drivers, build_forecast, linear_fade


def test_build_forecast_hand_calculated():
    d = Drivers(revenue_growth=[0.10, 0.05], ebit_margin=[0.20, 0.20], tax_rate=0.25,
                da_pct_revenue=0.05, capex_pct_revenue=0.06, nwc_pct_change=0.10)
    y1, y2 = build_forecast(1000, 2025, d)
    # Year 1: revenue 1100, EBIT 220, NOPAT 165, D&A 55, CapEx 66, NWC 0.10 * 100 = 10
    assert (y1.year, y1.revenue, y1.ebit, y1.nopat) == (2026, pytest.approx(1100), pytest.approx(220), pytest.approx(165))
    assert y1.fcf == pytest.approx(165 + 55 - 66 - 10)
    assert y1.ebitda == pytest.approx(275)
    # Year 2: revenue 1155, NWC 0.10 * 55 = 5.5
    assert y2.revenue == pytest.approx(1155)
    assert y2.nwc_investment == pytest.approx(5.5)


def test_linear_fade():
    assert linear_fade(0.20, 0.04, 5) == pytest.approx([0.20, 0.16, 0.12, 0.08, 0.04])


def test_bank_gets_model_fit_warning():
    assert model_fit_warnings("Financial Services", "Banks - Diversified")
    assert not model_fit_warnings("Technology", "Consumer Electronics")


def test_assumption_warnings():
    assert any("terminal value is 86%" in w for w in assumption_warnings(0.0875, 0.03, tv_share=0.86))
    assert any("above long-run" in w for w in assumption_warnings(0.09, 0.04))
    assert assumption_warnings(0.09, 0.025, tv_share=0.6, fcfs=[1, 2]) == []
