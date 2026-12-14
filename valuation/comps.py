"""Trading comparables and the per-share football field."""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import List, Optional, Sequence


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile (same as Excel PERCENTILE.INC), q in [0, 1]."""
    v = sorted(values)
    if not v:
        raise ValueError("No values.")
    pos = (len(v) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


@dataclass
class MultipleStats:
    name: str
    n: int
    p25: float
    median: float
    p75: float


def multiple_stats(name: str, values: Sequence[Optional[float]]) -> Optional[MultipleStats]:
    """Interquartile range and median of the usable (positive) peer multiples."""
    v = [x for x in values if x is not None and x > 0]
    if len(v) < 2:
        return None
    return MultipleStats(name, len(v), percentile(v, 0.25), median(v), percentile(v, 0.75))


def ev_to_per_share(ev: float, cash: float, debt: float, other_claims: float, shares: float) -> float:
    return (ev + cash - debt - other_claims) / shares


@dataclass
class Bar:
    label: str
    low: float
    high: float
    note: str = ""


def implied_bar(stats: MultipleStats, metric: float, metric_name: str, *, cash: float, debt: float,
                other_claims: float, shares: float) -> Optional[Bar]:
    """Per-share value range from applying the peer 25th-75th percentile multiple to the target metric."""
    if metric is None or metric <= 0:
        return None
    lo, hi = (ev_to_per_share(m * metric, cash, debt, other_claims, shares) for m in (stats.p25, stats.p75))
    return Bar(f"{stats.name} (peers)", lo, hi,
               f"{stats.p25:.1f}x-{stats.p75:.1f}x (median {stats.median:.1f}x, n={stats.n}) x {metric_name}")
