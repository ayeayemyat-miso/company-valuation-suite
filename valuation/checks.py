"""Sanity checks shown next to a valuation. Each returns plain-English warnings."""
from __future__ import annotations

from typing import List

# Sectors where an unlevered FCF (FCFF) DCF is not the right tool.
FINANCIAL_SECTORS = {"Financial Services"}
FINANCIAL_INDUSTRY_WORDS = ("bank", "insurance", "capital markets", "mortgage", "reit")
# Yahoo puts fee businesses (Visa, BlackRock) and lenders (Synchrony) in the same groups.
MIXED_INDUSTRIES = ("credit services", "asset management", "insurance brokers")
FEE_INDUSTRIES = ("financial data & stock exchanges",)


def model_fit_warnings(sector: str | None, industry: str | None) -> List[str]:
    s, i = (sector or ""), (industry or "").lower()
    if i in FEE_INDUSTRIES or i in MIXED_INDUSTRIES:
        return []
    if s in FINANCIAL_SECTORS or any(w in i for w in FINANCIAL_INDUSTRY_WORDS):
        return [f"{industry or sector}: for banks, insurers and similar firms, debt is part of "
                "operations, so an unlevered FCF DCF is not appropriate. Use a dividend discount "
                "or residual income model, or P/B and P/E multiples, instead."]
    return []


def is_financial(sector: str | None, industry: str | None) -> bool:
    return bool(model_fit_warnings(sector, industry))


def mixed_industry_note(industry: str | None) -> str | None:
    if (industry or "").lower() in MIXED_INDUSTRIES:
        return (f"{industry}: this group mixes fee businesses, where a DCF works, with lenders and investment firms, "
                "where it does not. If this company lends or invests its own money, do not rely on the result.")
    return None


def plausibility_warnings(value: float, price: float | None, exit_multiple: float | None,
                          peer_multiples: List[float | None]) -> List[str]:
    """Compare the result with the market: peers' EV/EBITDA and the share price."""
    w = []
    peers = [p for p in peer_multiples if p]
    if exit_multiple and len(peers) >= 2:
        lo, hi = min(peers), max(peers)
        if not lo * 0.5 <= exit_multiple <= hi * 1.5:
            w.append(f"The terminal value implies {exit_multiple:.1f}x EBITDA, while peers trade at "
                     f"{lo:.1f}x-{hi:.1f}x. Check the final-year margin and CapEx before using this value.")
    if value <= 0:
        w.append("The value per share is zero or negative: with these assumptions the company does not earn enough "
                 "cash to cover its debt. For a loss-making company, enter your own margin path before using this DCF.")
    elif price and abs(value / price - 1) > 0.5:
        w.append(f"The result is {value / price - 1:+.0%} against the share price. The defaults extend the last "
                 "3 years forward, which does not suit a company whose business is expected to change a lot. "
                 "Treat this as a starting point and use the reverse DCF below to see what the price assumes.")
    return w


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
        w.append("Free cash flow after the forecast is not positive, so the terminal value is not meaningful.")
    return w
