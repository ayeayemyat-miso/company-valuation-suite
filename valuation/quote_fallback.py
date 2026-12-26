"""Second route for price, share count, sector and beta when Yahoo refuses its quote endpoint.

Yahoo blocks the quote endpoint for some servers (seen on Streamlit Cloud) while its price-history,
fundamentals and search endpoints may still answer. `build_info` returns the same keys as yfinance's
`Ticker.info`, so data.fetch_live needs no second set of rules.
"""
from __future__ import annotations

import time
from typing import Callable, Dict, List, Optional

import pandas as pd

URL = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
SHARES = "quarterlyOrdinarySharesNumber"
EV_REVENUE, EV_EBITDA, PE = ("trailingEnterprisesValueRevenueRatio", "trailingEnterprisesValueEBITDARatio",
                             "trailingPeRatio")
MARKET_INDEX = "^GSPC"
MIN_BETA_MONTHS = 36


def timeseries(tk, ticker: str, types: List[str]) -> Dict[str, List[dict]]:
    """Dated values, oldest first: {type: [{"date", "value", "currency"}]}."""
    now = int(time.time())
    # yfinance reads its statements from this endpoint but drops the currency, which is needed here.
    reply = tk._data.get(URL + ticker, params={"symbol": ticker, "type": ",".join(types),
                                               "period1": now - 550 * 86400, "period2": now})
    out = {}
    for series in reply.json()["timeseries"]["result"]:
        name = series["meta"]["type"][0]
        rows = [{"date": r["asOfDate"], "value": float(r["reportedValue"]["raw"]), "currency": r.get("currencyCode")}
                for r in series.get(name) or [] if r]
        if rows:
            out[name] = sorted(rows, key=lambda r: r["date"])
    return out


def company_profile(ticker: str) -> dict:
    import yfinance as yf
    for q in yf.Search(ticker, max_results=5, news_count=0).quotes:
        if q.get("symbol") == ticker:
            return q
    return {}


def monthly_beta(stock: pd.Series, index: pd.Series) -> Optional[float]:
    """Slope of monthly returns against the index; None when there are too few months."""
    def by_month(s):
        s = s.dropna()
        s = pd.Series(s.values, index=[d.strftime("%Y-%m") for d in s.index])
        return s[~s.index.duplicated(keep="last")]
    returns = pd.concat([by_month(stock), by_month(index)], axis=1, join="inner").pct_change().dropna()
    if len(returns) < MIN_BETA_MONTHS or not returns.iloc[:, 1].var():
        return None
    return float(returns.cov().iloc[0, 1] / returns.iloc[:, 1].var())


def last_12_months(quarterly: Optional[pd.DataFrame], annual_revenue: float) -> float:
    """Sum of the last four quarters; the annual figure for companies that do not report quarterly."""
    if quarterly is None or quarterly.empty or "Total Revenue" not in quarterly.index:
        return annual_revenue
    q = quarterly.loc["Total Revenue"].dropna().sort_index().iloc[-4:]
    one_year = len(q) == 4 and (q.index[-1] - q.index[0]).days < 300
    return float(q.sum()) if one_year else annual_revenue


def shares_match_listing(shares: float, closes: pd.Series, series: Dict[str, List[dict]], revenue: float,
                         net_claims: float, fx: float, tolerance: float = 1.6) -> Optional[bool]:
    """Compare our market cap with the one inside Yahoo's EV/Revenue on the same day.

    One US depositary receipt can stand for several ordinary shares (8 for Alibaba), and then ordinary
    shares x receipt price is several times too high. None = no EV/Revenue to compare with.
    `fx` turns reporting currency into trading currency; `closes` is in the main trading unit."""
    if not series.get(EV_REVENUE):
        return None
    ratio = series[EV_REVENUE][-1]
    theirs = (ratio["value"] * revenue - net_claims) * fx
    before = closes[[d.strftime("%Y-%m-%d") <= ratio["date"] for d in closes.index]]
    if theirs <= 0 or before.empty:
        return None
    return 1 / tolerance < shares * float(before.iloc[-1]) / theirs < tolerance


def build_info(tk, ticker: str, annual_revenue: float, net_claims: float, has_current_assets: bool,
               fx_rate: Callable[[str, str], float], minor_units: Dict[str, str]) -> dict:
    """Raises RuntimeError when a price, share count or currency cannot be established."""
    import yfinance as yf

    daily = tk.history(period="1y", auto_adjust=False)
    meta = tk.history_metadata or {}
    series = timeseries(tk, ticker, [SHARES, EV_REVENUE])
    quoted = meta.get("currency")
    if daily is None or daily.empty or not quoted or not series.get(SHARES) or not series[SHARES][-1]["currency"]:
        raise RuntimeError("price, share count or currency not available")

    count, reporting = series[SHARES][-1], series[SHARES][-1]["currency"]
    main = minor_units.get(quoted, quoted)
    div = 100.0 if quoted in minor_units else 1.0
    closes = daily["Close"].dropna()
    price = float(meta.get("regularMarketPrice") or closes.iloc[-1])
    fx = 1.0 if reporting == main else fx_rate(reporting, main)
    try:
        quarterly = tk.quarterly_income_stmt
    except Exception:
        quarterly = None
    match = shares_match_listing(count["value"], closes / div, series, last_12_months(quarterly, annual_revenue),
                                 net_claims, fx, tolerance=1.6 if has_current_assets else 10)  # rough for bank debt
    if match is False:
        raise RuntimeError("its share count does not match this listing. It may be a depositary receipt (ADR) that "
                           "stands for a different number of ordinary shares; try the home listing")

    try:
        profile = company_profile(ticker)
    except Exception:
        profile = {}
    sector, industry = profile.get("sector") or "", (profile.get("industry") or "").replace("\u2014", " - ")
    if not sector and not has_current_assets:  # banks and insurers do not report current assets
        sector, industry = "Financial Services", "Probably a bank or insurer (no current assets reported)"

    try:
        beta = monthly_beta(tk.history(period="5y", interval="1mo")["Close"],
                            yf.Ticker(MARKET_INDEX).history(period="5y", interval="1mo")["Close"])
    except Exception:
        beta = None

    note = (f"Yahoo refused its quote for {ticker}, so the price comes from its price history and the share count from "
            f"the {count['date']} balance sheet (later buybacks or share issues are not included)")
    if match is None:
        note += ". The share count could not be cross-checked; if this is a depositary receipt (ADR), it may be wrong"
    return {
        "longName": profile.get("longname") or meta.get("longName") or ticker, "sector": sector, "industry": industry,
        "currency": quoted, "financialCurrency": reporting, "currentPrice": price,
        "marketCap": count["value"] * price / div, "beta": beta,
        "fiftyTwoWeekLow": meta.get("fiftyTwoWeekLow") or float(closes.min()),
        "fiftyTwoWeekHigh": meta.get("fiftyTwoWeekHigh") or float(closes.max()),
        "fallbackNote": note,
    }


def peer_values(tk, ticker: str) -> dict:
    """Yahoo's dated trailing multiples (already in one currency)."""
    s = timeseries(tk, ticker, [EV_REVENUE, EV_EBITDA, PE])
    last = lambda name: s[name][-1]["value"] if name in s else None
    dates = [rows[-1]["date"] for rows in s.values()]
    return {"ev_revenue": last(EV_REVENUE), "ev_ebitda": last(EV_EBITDA), "pe": last(PE),
            "as_of": max(dates) if dates else ""}
