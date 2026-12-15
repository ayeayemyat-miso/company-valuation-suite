from dataclasses import replace

import pytest

from valuation.drivers import Drivers
from valuation.reverse import (ValuationInputs, implied_final_margin, implied_growth, implied_wacc,
                               solve, value_per_share)

BASE = ValuationInputs(
    base_revenue=1000, base_year=2025,
    drivers=Drivers(revenue_growth=[0.08] * 5, ebit_margin=[0.15, 0.16, 0.17, 0.18, 0.19], tax_rate=0.25,
                    da_pct_revenue=0.04, capex_pct_revenue=0.05, nwc_pct_change=0.10),
    rate=0.09, terminal_growth=0.025, cash=100, debt=300, other_claims=0, shares=50,
)


def test_solve_simple_function():
    assert solve(lambda x: x ** 2, 2.0, 0, 3) == pytest.approx(2 ** 0.5)
    assert solve(lambda x: x ** 2, -1.0, 0, 3) is None


def test_round_trip_growth():
    price = value_per_share(replace(BASE, drivers=replace(BASE.drivers, revenue_growth=[0.12] * 5)))
    assert implied_growth(BASE, price) == pytest.approx(0.12, abs=1e-7)


def test_round_trip_margin():
    from valuation.drivers import linear_fade
    price = value_per_share(replace(BASE, drivers=replace(BASE.drivers, ebit_margin=linear_fade(0.15, 0.30, 5))))
    assert implied_final_margin(BASE, price) == pytest.approx(0.30, abs=1e-7)


def test_round_trip_wacc():
    price = value_per_share(replace(BASE, rate=0.075))
    assert implied_wacc(BASE, price) == pytest.approx(0.075, abs=1e-7)


def test_higher_price_needs_more_growth_and_lower_wacc():
    v = value_per_share(BASE)
    assert implied_growth(BASE, v * 1.5) > 0.08
    assert implied_wacc(BASE, v * 1.5) < 0.09


def test_unreachable_price_returns_none():
    assert implied_final_margin(BASE, 1e9) is None
