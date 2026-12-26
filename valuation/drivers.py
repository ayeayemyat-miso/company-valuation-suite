"""Driver-based forecast: a handful of assumptions -> a full unlevered FCF build."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import List, Sequence

from .dcf import unlevered_fcf


@dataclass
class Drivers:
    """All rates are decimals. Lists have one value per forecast year."""
    revenue_growth: List[float]
    ebit_margin: List[float]
    tax_rate: float
    da_pct_revenue: float       # D&A as % of revenue
    capex_pct_revenue: float    # CapEx as % of revenue (positive = spending)
    nwc_pct_change: float       # NWC investment as % of the change in revenue

    @property
    def years(self) -> int:
        return len(self.revenue_growth)


@dataclass
class ForecastYear:
    year: int
    revenue: float
    ebit: float
    taxes: float
    nopat: float
    d_and_a: float
    ebitda: float
    capex: float
    nwc_investment: float
    fcf: float


def linear_fade(start: float, end: float, n: int) -> List[float]:
    """n values moving in equal steps from start (year 1) to end (year n)."""
    if n == 1:
        return [start]
    return [start + (end - start) * i / (n - 1) for i in range(n)]


def build_forecast(base_revenue: float, base_year: int, d: Drivers) -> List[ForecastYear]:
    if len(d.ebit_margin) != d.years:
        raise ValueError("Need one EBIT margin per forecast year.")
    rows, prev_rev = [], base_revenue
    for i in range(d.years):
        rev = prev_rev * (1 + d.revenue_growth[i])
        ebit = rev * d.ebit_margin[i]
        da = rev * d.da_pct_revenue
        capex = rev * d.capex_pct_revenue
        nwc = (rev - prev_rev) * d.nwc_pct_change
        taxes = max(0.0, ebit) * d.tax_rate  # no refund for a loss
        rows.append(ForecastYear(
            year=base_year + i + 1, revenue=rev, ebit=ebit, taxes=taxes,
            nopat=ebit - taxes, d_and_a=da, ebitda=ebit + da, capex=capex,
            nwc_investment=nwc,
            fcf=unlevered_fcf(ebit, d.tax_rate, da, capex, nwc),
        ))
        prev_rev = rev
    return rows


def terminal_year_fcf(last: ForecastYear, d: Drivers, growth: float) -> float:
    """Free cash flow of the first year after the forecast, when revenue grows at the
    perpetuity rate and margins and reinvestment ratios stay at their final-year level."""
    step = Drivers([growth], [d.ebit_margin[-1]], d.tax_rate, d.da_pct_revenue,
                   d.capex_pct_revenue, d.nwc_pct_change)
    return build_forecast(last.revenue, last.year, step)[0].fcf


def forecast_table(rows: Sequence[ForecastYear]) -> dict:
    """Column-oriented dict (year -> values) for display."""
    return {r.year: {k: v for k, v in asdict(r).items() if k != "year"} for r in rows}
