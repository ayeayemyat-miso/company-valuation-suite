"""Core DCF maths. Pure functions, no Streamlit, so every formula can be tested.

Units: any consistent currency unit (the app uses millions). Rates are decimals (0.0875 = 8.75%).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Dict, List, Sequence, Tuple


def cost_of_equity(risk_free: float, beta: float, equity_risk_premium: float) -> float:
    """CAPM: Ke = Rf + beta * ERP."""
    return risk_free + beta * equity_risk_premium


def wacc(cost_equity: float, pre_tax_cost_debt: float, tax_rate: float,
         equity_value: float, debt_value: float) -> float:
    """WACC = E/(D+E) * Ke + D/(D+E) * Kd * (1 - t), with market-value weights."""
    total = equity_value + debt_value
    if total <= 0:
        raise ValueError("Equity + debt must be positive to weight WACC.")
    we, wd = equity_value / total, debt_value / total
    return we * cost_equity + wd * pre_tax_cost_debt * (1 - tax_rate)


def unlevered_fcf(ebit: float, tax_rate: float, d_and_a: float,
                  capex: float, nwc_investment: float) -> float:
    """UFCF = EBIT - tax + D&A - CapEx - increase in net working capital.

    tax = EBIT * t, and zero in a loss-making year: a loss does not bring a cash refund.
    (Carrying losses forward against later profits is not modelled.)

    capex and nwc_investment are positive numbers when cash goes OUT.
    (A cash flow statement shows the opposite sign: there, a positive
    "change in working capital" is a cash inflow, i.e. nwc_investment < 0.)
    """
    return ebit - max(0.0, ebit) * tax_rate + d_and_a - capex - nwc_investment


def discount_factors(rate: float, n_years: int, mid_year: bool = False) -> List[float]:
    """1 / (1 + r)^t for t = 1..n (or t = 0.5, 1.5, ... with the mid-year convention)."""
    offset = 0.5 if mid_year else 0.0
    return [1 / (1 + rate) ** (t - offset) for t in range(1, n_years + 1)]


def gordon_terminal_value(final_fcf: float, rate: float, growth: float) -> float:
    """Perpetuity growth TV at the end of the final year: FCF_n * (1 + g) / (r - g)."""
    if rate <= growth:
        raise ValueError("Discount rate must be greater than the perpetuity growth rate.")
    return final_fcf * (1 + growth) / (rate - growth)


def ronic_terminal_fcf(final_nopat: float, ronic: float) -> Callable[[float], float]:
    """Free cash flow of year n+1 as a function of perpetuity growth g (McKinsey value driver formula):

        FCF_n+1 = NOPAT_n * (1 + g) * (1 - g / RONIC)

    Growing at g forever needs new investment of g / RONIC of the profit, where RONIC is the after-tax
    return on that new investment. This replaces the CapEx, D&A and working capital ratios of the forecast
    years, which may describe an investment boom that cannot last forever. No growth, no net investment."""
    if ronic <= 0:
        raise ValueError("Return on new investment must be positive.")
    return lambda g: final_nopat * (1 + g) * (1 - max(g, 0.0) / ronic)


def roll_forward(cost_equity: float, start: date, end: date, dividends: Dict[str, float]) -> Tuple[float, float]:
    """Move a value per share from the balance sheet date to today: value * factor - paid.

    Shareholders earn the cost of equity in between, and dividends that went ex in between have left
    the company (each one carried to `end` at the same rate). `dividends`: ISO date -> amount per share."""
    def factor(d0: date) -> float:
        return (1 + cost_equity) ** (max((end - d0).days, 0) / 365.25)
    paid = sum(v * factor(d) for d, v in ((date.fromisoformat(k), v) for k, v in dividends.items()) if start < d <= end)
    return factor(start), paid


@dataclass
class DCFResult:
    fcfs: List[float]
    discount_factors: List[float]
    pv_fcfs: List[float]
    sum_pv_fcf: float
    terminal_value: float
    pv_terminal_value: float
    enterprise_value: float
    equity_value: float
    value_per_share: float               # at the valuation date (after the roll-forward, if any)
    value_at_balance_date: float
    terminal_fcf: float                  # cash flow of year n+1
    tv_share_of_ev: float
    implied_exit_multiple: float | None = None  # TV / final-year EBITDA, if EBITDA given
    notes: List[str] = field(default_factory=list)


def dcf_valuation(fcfs: Sequence[float], rate: float, growth: float, *,
                  cash: float = 0.0, debt: float = 0.0, other_claims: float = 0.0,
                  shares: float = 1.0, mid_year: bool = False,
                  final_ebitda: float | None = None,
                  terminal_fcf: float | Callable[[float], float] | None = None,
                  roll_factor: float = 1.0, dividends_paid: float = 0.0) -> DCFResult:
    """Enterprise value from explicit FCFs plus a perpetuity-growth terminal value,
    then bridge to equity value and value per share.

    equity = EV + cash - debt - other_claims (minority interest, preferred, ...).
    The perpetuity-growth terminal value is discounted with the final year's discount
    factor. terminal_fcf is the cash flow of year n+1; when it is not given it is taken as
    FCF_n * (1 + g). It can be a function of g, so that a sensitivity to g also changes the
    reinvestment that growth needs. Pass it when growth in year n differs from g, because working capital
    tied up by fast growth in year n would otherwise be assumed to continue forever.
    With the mid-year convention cash flows arrive mid-year, so the Gordon value
    of the flows from year n+1 sits at n - 0.5 and uses that same factor.
    roll_factor and dividends_paid (from roll_forward) move the value per share to today.
    """
    fcfs = list(fcfs)
    n = len(fcfs)
    if n == 0:
        raise ValueError("Need at least one forecast year.")
    if shares <= 0:
        raise ValueError("Share count must be positive.")
    dfs = discount_factors(rate, n, mid_year)
    pv = [f * d for f, d in zip(fcfs, dfs)]
    if terminal_fcf is None:
        tv = gordon_terminal_value(fcfs[-1], rate, growth)
        terminal_fcf = fcfs[-1] * (1 + growth)
    else:
        if callable(terminal_fcf):
            terminal_fcf = terminal_fcf(growth)
        if rate <= growth:
            raise ValueError("Discount rate must be greater than the perpetuity growth rate.")
        tv = terminal_fcf / (rate - growth)
    pv_tv = tv * dfs[-1]
    ev = sum(pv) + pv_tv
    equity = ev + cash - debt - other_claims
    # A mid-year Gordon value sits at n - 0.5; an exit multiple is paid at year-end n, so roll it half a year.
    tv_year_end = tv * (1 + rate) ** 0.5 if mid_year else tv
    exit_multiple = tv_year_end / final_ebitda if final_ebitda and final_ebitda > 0 else None
    return DCFResult(
        fcfs=fcfs, discount_factors=dfs, pv_fcfs=pv, sum_pv_fcf=sum(pv),
        terminal_value=tv, pv_terminal_value=pv_tv, enterprise_value=ev,
        equity_value=equity, value_per_share=equity / shares * roll_factor - dividends_paid,
        value_at_balance_date=equity / shares, terminal_fcf=terminal_fcf,
        tv_share_of_ev=pv_tv / ev if ev else float("nan"),
        implied_exit_multiple=exit_multiple,
    )


def sensitivity_grid(fcfs: Sequence[float], rates: Sequence[float], growths: Sequence[float],
                     **bridge) -> List[List[float | None]]:
    """Value per share for each (rate, growth) pair. Rows = rates, columns = growths.
    A cell is None where rate <= growth (no finite terminal value)."""
    grid = []
    for r in rates:
        row = []
        for g in growths:
            row.append(dcf_valuation(fcfs, r, g, **bridge).value_per_share if r > g else None)
        grid.append(row)
    return grid


def centred_steps(centre: float, step: float, n_each_side: int = 2) -> List[float]:
    """e.g. centred_steps(0.03, 0.0025) -> [0.025, 0.0275, 0.03, 0.0325, 0.035]."""
    return [round(centre + step * k, 10) for k in range(-n_each_side, n_each_side + 1)]
