"""Starting assumptions derived from a company's history. Every default carries a short
explanation so the user can see where it came from, and can then change it."""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, median
from typing import Dict, List, Optional

from .data import CompanyData

FORECAST_YEARS = 5
DEFAULT_ERP = 0.055          # equity risk premium; same as the reference Excel model
DEFAULT_TERMINAL_G = 0.025


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


@dataclass
class Defaults:
    growth_y1: float
    growth_y2: float
    margin_start: float
    margin_end: float
    tax_rate: float
    da_pct: float
    capex_pct: float
    nwc_pct_change: float
    terminal_growth: float
    beta: float
    erp: float
    cost_of_debt: float
    why: Dict[str, str] = field(default_factory=dict)


def _vals(cd: CompanyData, attr: str, n: int = 3) -> List[float]:
    return [getattr(y, attr) for y in cd.history[-n:] if getattr(y, attr) is not None]


def _pct_of_revenue(cd: CompanyData, attr: str) -> Optional[float]:
    pairs = [(getattr(y, attr), y.revenue) for y in cd.history[-3:]
             if getattr(y, attr) is not None and y.revenue]
    return mean(a / r for a, r in pairs) if pairs else None


def derive_defaults(cd: CompanyData, risk_free: float) -> Defaults:
    why: Dict[str, str] = {}
    hist = cd.history
    base = hist[-1].revenue

    # --- revenue growth: analyst consensus for the next two years if available,
    #     otherwise the historical CAGR. Later years fade towards terminal growth.
    est1, est2 = cd.revenue_estimates.get("0y"), cd.revenue_estimates.get("+1y")
    g1 = g2 = None
    rejected = ""
    if est1 and base:
        g1 = est1 / base - 1
        g2 = est2 / est1 - 1 if est2 else g1
        if not (-0.3 < g1 < 0.6 and -0.3 < g2 < 0.6):
            rejected = (f"Expected revenue growth ({g1:.0%}, then {g2:.0%}) was NOT used because it is outside "
                        "-30% to +60%, which one-off effects can cause. ")
            g1 = g2 = None
        else:
            why["growth"] = "Years 1-2: analyst consensus revenue; years 3-5 fade to terminal growth."
    if g1 is None:
        revs = [y.revenue for y in hist if y.revenue]
        if len(revs) >= 2 and revs[0] > 0:
            cagr = (revs[-1] / revs[0]) ** (1 / (len(revs) - 1)) - 1
        else:
            cagr = 0.03
        g1 = g2 = _clamp(cagr, -0.10, 0.25)
        why["growth"] = (rejected + f"Historical revenue CAGR {cagr:.1%}"
                         + (f", limited to {g1:.0%}" if g1 != cagr else "") + "; "
                         "years 3-5 fade to terminal growth.")

    # --- profitability and reinvestment: averages of the last 3 years
    margins = [y.ebit / y.revenue for y in hist[-3:] if y.ebit is not None and y.revenue]
    margin = mean(margins) if margins else 0.10
    why["margin"] = f"Average EBIT margin of the last {len(margins)} years." if margins else "No data: 10% placeholder."

    taxes = [t for t in _vals(cd, "tax_rate") if 0 <= t <= 0.5]
    tax = _clamp(median(taxes), 0.05, 0.35) if taxes else 0.25
    why["tax"] = "Median effective tax rate of the last 3 years (kept within 5-35%)." if taxes else "No data: 25% placeholder."

    da = _pct_of_revenue(cd, "d_and_a") or 0.04
    capex = _pct_of_revenue(cd, "capex") or 0.05
    why["da_capex"] = "Average of the last 3 years, as % of revenue."

    nwc_vals = _vals(cd, "nwc_investment")
    d_rev = sum(b.revenue - a.revenue for a, b in zip(hist[-4:-1], hist[-3:]) if a.revenue and b.revenue)
    if nwc_vals and d_rev > 0:
        raw = sum(nwc_vals) / d_rev
        nwc = _clamp(raw, -0.3, 0.3)
        why["nwc"] = ("Working capital investment over the last 3 years divided by the revenue increase"
                      + (f": {raw:.0%}, limited to {nwc:.0%}." if nwc != raw else "."))
    else:
        nwc = 0.05
        why["nwc"] = "Revenue did not grow in the last 3 years, so history gives no ratio: 5% placeholder."

    beta = cd.beta if cd.beta and 0.2 < cd.beta < 3 else 1.0
    why["beta"] = (cd.beta_source or "Yahoo Finance beta (5-year monthly vs index).") if beta == cd.beta else "No usable beta: 1.0 placeholder."

    ie = hist[-1].interest_expense
    if ie and cd.debt and cd.debt > 0:
        raw = ie / cd.debt
        kd = _clamp(raw, risk_free, risk_free + 0.06)
        why["kd"] = ("Latest interest expense / total debt"
                     + (f": {raw:.1%}, moved to {kd:.1%} to stay between Rf and Rf + 6%." if kd != raw else "."))
    else:
        kd = risk_free + 0.015
        why["kd"] = "No interest data: Rf + 1.5% placeholder."

    return Defaults(growth_y1=g1, growth_y2=g2, margin_start=margin, margin_end=margin,
                    tax_rate=tax, da_pct=da, capex_pct=capex, nwc_pct_change=nwc,
                    terminal_growth=DEFAULT_TERMINAL_G, beta=beta, erp=DEFAULT_ERP,
                    cost_of_debt=kd, why=why)


def growth_path(g1: float, g2: float, terminal: float, years: int = FORECAST_YEARS) -> List[float]:
    """Years 1-2 as given, then a straight line from year 2 to terminal growth in the final year."""
    if years <= 2:
        return [g1, g2][:years]
    tail = [g2 + (terminal - g2) * i / (years - 2) for i in range(1, years - 1)]
    return [g1, g2] + tail
