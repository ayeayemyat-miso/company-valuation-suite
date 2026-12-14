import pytest

from valuation.comps import implied_bar, multiple_stats, percentile
from valuation.data import CompanyData, YearData
from valuation.defaults import derive_defaults, growth_path


def test_percentile_matches_excel_percentile_inc():
    # Excel: =PERCENTILE.INC({4,8,10,20},0.25) = 7
    assert percentile([4, 8, 10, 20], 0.25) == pytest.approx(7)
    assert percentile([4, 8, 10, 20], 0.75) == pytest.approx(12.5)


def test_multiple_stats_drops_negative_and_missing():
    s = multiple_stats("EV/EBITDA", [10, None, -5, 12, 14])
    assert (s.n, s.median) == (3, 12)
    assert multiple_stats("EV/EBITDA", [10, None]) is None


def test_implied_bar_per_share():
    s = multiple_stats("EV/EBITDA", [8, 10, 12])        # p25 = 9, p75 = 11
    bar = implied_bar(s, 100, "EBITDA", cash=50, debt=150, other_claims=0, shares=10)
    assert (bar.low, bar.high) == (pytest.approx((900 - 100) / 10), pytest.approx((1100 - 100) / 10))


def test_growth_path_fades_to_terminal():
    assert growth_path(0.20, 0.15, 0.03) == pytest.approx([0.20, 0.15, 0.11, 0.07, 0.03])


def _company(**kw):
    hist = [YearData(2022, 100, 10, 0.2, 5, 6, 1), YearData(2023, 110, 12, 0.2, 5, 6, 1),
            YearData(2024, 121, 15, 0.2, 6, 7, 1), YearData(2025, 133.1, 16, 0.2, 6, 7, 1, 2)]
    return CompanyData(ticker="TEST", beta=1.2, debt=40, history=hist, **kw)


def test_defaults_use_history_without_estimates():
    d = derive_defaults(_company(), risk_free=0.04)
    assert d.growth_y1 == pytest.approx(0.10)                       # 100 -> 133.1 over 3 years
    assert d.margin_start == pytest.approx((12 / 110 + 15 / 121 + 16 / 133.1) / 3)
    assert d.nwc_pct_change == pytest.approx(3 / (10 + 11 + 12.1))
    assert d.cost_of_debt == pytest.approx(0.05)                    # 2 / 40
    assert "CAGR" in d.why["growth"]


def test_defaults_prefer_analyst_estimates():
    d = derive_defaults(_company(revenue_estimates={"0y": 146.41, "+1y": 161.051}), risk_free=0.04)
    assert d.growth_y1 == pytest.approx(0.10) and d.growth_y2 == pytest.approx(0.10)
    assert "consensus" in d.why["growth"]
