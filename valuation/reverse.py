"""Reverse DCF: instead of "what is the share worth given my assumptions?", ask
"what assumption does the current share price imply?". One input is solved for while
every other assumption is held as the user set it."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, Optional

from .dcf import dcf_valuation, ronic_terminal_fcf
from .drivers import Drivers, build_forecast, linear_fade, terminal_year_fcf


@dataclass(frozen=True)
class ValuationInputs:
    base_revenue: float
    base_year: int
    drivers: Drivers
    rate: float               # WACC
    terminal_growth: float
    cash: float
    debt: float
    other_claims: float
    shares: float
    mid_year: bool = True
    ronic: Optional[float] = None    # return on new investment after the forecast; None = keep the final-year ratios
    roll_factor: float = 1.0         # from dcf.roll_forward
    dividends_paid: float = 0.0


def value_per_share(inp: ValuationInputs) -> float:
    rows = build_forecast(inp.base_revenue, inp.base_year, inp.drivers)
    terminal = (ronic_terminal_fcf(rows[-1].nopat, inp.ronic) if inp.ronic is not None
                else terminal_year_fcf(rows[-1], inp.drivers, inp.terminal_growth))
    return dcf_valuation([r.fcf for r in rows], inp.rate, inp.terminal_growth, cash=inp.cash, debt=inp.debt,
                         other_claims=inp.other_claims, shares=inp.shares,
                         mid_year=inp.mid_year, terminal_fcf=terminal, roll_factor=inp.roll_factor,
                         dividends_paid=inp.dividends_paid).value_per_share


def solve(f: Callable[[float], float], target: float, lo: float, hi: float,
          steps: int = 200, tol: float = 1e-10) -> Optional[float]:
    """Find x in [lo, hi] with f(x) = target. Scans for the first sign change, then bisects.
    Returns None if f never crosses the target in the range (the price is not reachable)."""
    xs = [lo + (hi - lo) * i / steps for i in range(steps + 1)]
    prev_x, prev_d = None, None
    for x in xs:
        try:
            d = f(x) - target
        except (ValueError, ZeroDivisionError):
            prev_x, prev_d = None, None
            continue
        if d == 0:
            return x
        if prev_d is not None and (prev_d < 0) != (d < 0):
            a, b, da = prev_x, x, prev_d
            for _ in range(200):
                m = (a + b) / 2
                dm = f(m) - target
                if (dm < 0) == (da < 0):
                    a, da = m, dm
                else:
                    b = m
                if b - a < tol:
                    break
            return (a + b) / 2
        prev_x, prev_d = x, d
    return None


# Search ranges: wide enough for real companies, narrow enough to stay meaningful.
GROWTH_RANGE = (-0.30, 0.80)
MARGIN_RANGE = (-0.20, 0.80)


def implied_growth(inp: ValuationInputs, price: float) -> Optional[float]:
    """Constant revenue growth for every forecast year that makes value = price.
    After the forecast, growth drops to the perpetuity rate."""
    n = inp.drivers.years

    def f(g):
        return value_per_share(replace(inp, drivers=replace(inp.drivers, revenue_growth=[g] * n)))
    return solve(f, price, *GROWTH_RANGE)


def implied_final_margin(inp: ValuationInputs, price: float) -> Optional[float]:
    """Final-year EBIT margin (reached in a straight line from the year-1 margin)."""
    start, n = inp.drivers.ebit_margin[0], inp.drivers.years

    def f(m):
        return value_per_share(replace(inp, drivers=replace(inp.drivers, ebit_margin=linear_fade(start, m, n))))
    return solve(f, price, *MARGIN_RANGE)


def implied_wacc(inp: ValuationInputs, price: float) -> Optional[float]:
    """Discount rate that makes value = price: the return the market price offers
    if the forecast comes true."""
    return solve(lambda r: value_per_share(replace(inp, rate=r)), price,
                 inp.terminal_growth + 0.0025, 0.40)
