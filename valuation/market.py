"""Risk-free rates from official free sources (no API key):
- USD: US Treasury 10-year constant maturity, FRED series DGS10
- EUR: euro area AAA government bond 10-year spot rate, ECB yield curve
Falls back to a fixed default (clearly labelled) if the download fails.
"""
from __future__ import annotations

import csv
import io
import urllib.request
from datetime import date, timedelta
from dataclasses import dataclass

FRED_DGS10 = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
ECB_AAA_10Y = ("https://data-api.ecb.europa.eu/service/data/YC/"
               "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?lastNObservations=5&format=csvdata")
FALLBACK = {"USD": 0.045, "EUR": 0.030}


@dataclass
class RiskFree:
    rate: float
    source: str
    date: str


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "valuation-suite/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read().decode("utf-8")


def _last_valid(rows, date_key, value_key):
    for row in reversed(rows):
        try:
            return row[date_key], float(row[value_key]) / 100
        except (ValueError, KeyError, TypeError):
            continue
    raise ValueError("no numeric observation")


def risk_free(currency: str) -> RiskFree:
    try:
        if currency == "EUR":
            rows = list(csv.DictReader(io.StringIO(_get(ECB_AAA_10Y))))
            d, v = _last_valid(rows, "TIME_PERIOD", "OBS_VALUE")
            return RiskFree(v, "ECB euro area AAA 10Y government bond yield", d)
        start = (date.today() - timedelta(days=30)).isoformat()
        rows = list(csv.DictReader(io.StringIO(_get(f"{FRED_DGS10}&cosd={start}"))))
        d, v = _last_valid(rows, "observation_date" if "observation_date" in rows[0] else "DATE", "DGS10")
        note = "" if currency == "USD" else f" (used as proxy for {currency})"
        return RiskFree(v, "FRED DGS10, US Treasury 10Y yield" + note, d)
    except Exception:
        rate = FALLBACK.get(currency, FALLBACK["USD"])
        return RiskFree(rate, "Default value (live download failed) - please check", "")
