"""Sanity checks shown next to a valuation. Each returns plain-English warnings."""
from __future__ import annotations

from typing import List

# Sectors where an unlevered FCF (FCFF) DCF is not the right tool.
FINANCIAL_SECTORS = {"Financial Services"}
FINANCIAL_INDUSTRY_WORDS = ("bank", "insurance", "capital markets", "credit services", "reit")


def model_fit_warnings(sector: str | None, industry: str | None) -> List[str]:
    s, i = (sector or ""), (industry or "").lower()
    if s in FINANCIAL_SECTORS or any(w in i for w in FINANCIAL_INDUSTRY_WORDS):
        return [f"{industry or sector}: for banks, insurers and similar firms, debt is part of "
                "operations, so an unlevered FCF DCF is not appropriate. Use a dividend discount "
                "or residual income model, or P/B and P/E multiples, instead."]
    return []


def assumption_warnings(rate: float, growth: float, tv_share: float | None = None,
                        fcfs: List[float] | None = None) -> List[str]:
    w = []
    if growth >= rate:
        w.append("Perpetuity growth must be below WACC; otherwise the terminal value is infinite.")
    if growth > 0.03:
        w.append(f"Perpetuity growth of {growth:.1%} is above long-run nominal GDP growth "
                 "(about 2-3% for developed markets). Few firms can outgrow the economy forever.")
    if growth < 0:
        w.append("Negative perpetuity growth assumes the business shrinks forever.")
    if tv_share is not None and tv_share > 0.75:
        w.append(f"The terminal value is {tv_share:.0%} of enterprise value, so the result depends "
                 "mostly on long-run assumptions. Check the WACC x growth sensitivity table.")
    if fcfs and fcfs[-1] <= 0:
        w.append("Final-year free cash flow is not positive, so the terminal value is not meaningful.")
    return w
