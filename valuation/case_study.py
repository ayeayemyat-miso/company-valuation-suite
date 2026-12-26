"""Tesla FY2023 case study used by the step-by-step pages (USD millions, except per share).

Tesla inputs come from the reference Excel course model, which sets debt to zero.
Peers: FY2023 statements and closing prices of 19 April 2024 from Yahoo Finance, the same
day as the Tesla price. BYD's market cap adds its two share classes at their own prices:
5,434m A shares x CNY 70.04 + 3,300m H shares x HKD 67.07 (adjusted for the 2025 split),
converted at that day's rates (CNYUSD 0.1382, HKDUSD 0.1277).
The course model's risk-free rate is of 4 January 2024; its share price is of 19 April 2024.
EBITDA = operating income + D&A, the same definition as for Tesla. GM's debt includes its
financing arm, GM Financial, which raises its multiples.
"""
from __future__ import annotations

from typing import List, Optional

NAME = "Tesla FY2023 case study"
AS_OF = "19 April 2024"
SHARES = 3179.0
DEBT = 0.0
CASH = 16398.0
SHORT_TERM_INVESTMENTS = 12696.0
REVENUE, REVENUE_FY1 = 96773.0, 113026.0
EBITDA, EBITDA_FY1 = 13558.0, 16490.0
PRICE = 147.05                              # also the 52-week low in the course model
EV_52W_LOW, EV_52W_HIGH = 438377.95, 903433.86   # course model, "52 Week EV"
DCF_EV_LOW, DCF_EV_HIGH = 334393.6, 476892.7     # WACC +/-0.5%, growth +/-0.5%
DCF_PER_SHARE = 132.86


def enterprise_value(price: float, shares: float = SHARES, debt: float = DEBT,
                     cash: float = CASH + SHORT_TERM_INVESTMENTS) -> float:
    return price * shares + debt - cash


def make_peer(name: str, market_cap: float, debt: float, cash: float, revenue: float, ebitda: float) -> dict:
    """One row of the comps table. A multiple of a zero or negative metric is None (not meaningful)."""
    market_cap, debt, cash, revenue, ebitda = (float(x) for x in (market_cap, debt, cash, revenue, ebitda))
    ev = market_cap + debt - cash
    return {"Company Name": name, "Market Cap (M)": market_cap, "Total Debt (M)": debt, "Cash (M)": cash,
            "LTM Revenue (M)": revenue, "LTM EBITDA (M)": ebitda, "Enterprise Value (M)": ev,
            "EV/Rev LTM": ev / revenue if revenue > 0 and ev > 0 else None,
            "EV/EBITDA LTM": ev / ebitda if ebitda > 0 and ev > 0 else None}


def sample_peers() -> List[dict]:
    return [make_peer("BYD", 80850, 6479, 16394, 83231, 11289),
            make_peer("General Motors", 50844, 122648, 26466, 171842, 21186)]


def stats(values) -> Optional[dict]:
    """High, mean, median and low of the usable multiples; None with fewer than two."""
    from statistics import mean, median
    v = [x for x in values if x is not None and x == x and x > 0]
    return {"High": max(v), "Mean": mean(v), "Median": median(v), "Low": min(v)} if len(v) >= 2 else None
