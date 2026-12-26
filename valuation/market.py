"""Risk-free rates from official free sources (no API key):
- USD: US Treasury 10-year constant maturity, FRED series DGS10
- EUR: euro area AAA government bond 10-year spot rate, ECB yield curve
Falls back to a fixed default (clearly labelled) if the download fails.
"""
from __future__ import annotations

import csv
import io
import time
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
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("utf-8")


def _last_valid(rows, date_key, value_key):
    for row in reversed(rows):
        try:
            return row[date_key], float(row[value_key]) / 100
        except (ValueError, KeyError, TypeError):
            continue
    raise ValueError("no numeric observation")


def _us_10y() -> RiskFree:
    """FRED first; Yahoo Finance ^TNX (CBOE 10Y Treasury yield index) if FRED is unreachable,
    which happens from some cloud hosts."""
    try:
        start = (date.today() - timedelta(days=30)).isoformat()
        rows = list(csv.DictReader(io.StringIO(_get(f"{FRED_DGS10}&cosd={start}"))))
        d, v = _last_valid(rows, "observation_date" if "observation_date" in rows[0] else "DATE", "DGS10")
        return RiskFree(v, "FRED DGS10, US Treasury 10Y yield", d)
    except Exception:
        import yfinance as yf
        hist = yf.Ticker("^TNX").history(period="10d")["Close"].dropna()
        if hist.empty:
            raise
        return RiskFree(float(hist.iloc[-1]) / 100, "Yahoo Finance ^TNX, US Treasury 10Y yield",
                        str(hist.index[-1].date()))


def fetch_risk_free(currency: str) -> RiskFree:
    """Live 10Y government yield. Raises if every source fails."""
    if currency == "EUR":
        try:
            text = _get(ECB_AAA_10Y)
        except OSError:  # the ECB server drops a request now and then
            time.sleep(1)
            text = _get(ECB_AAA_10Y)
        rows = list(csv.DictReader(io.StringIO(text)))
        d, v = _last_valid(rows, "TIME_PERIOD", "OBS_VALUE")
        return RiskFree(v, "ECB euro area AAA 10Y government bond yield", d)
    rf = _us_10y()
    if currency != "USD":
        rf.source += f" (used as proxy for {currency})"
    return rf


def fallback_risk_free(currency: str) -> RiskFree:
    return RiskFree(FALLBACK.get(currency, FALLBACK["USD"]),
                    "Default value (live download failed) - please check", "")


def risk_free(currency: str) -> RiskFree:
    try:
        return fetch_risk_free(currency)
    except Exception:
        return fallback_risk_free(currency)
