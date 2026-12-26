"""Company data: live from yfinance, or from a saved snapshot file.

yfinance is an unofficial Yahoo Finance wrapper: field names change and requests get
rate-limited. So (1) every field is looked up under several possible names, (2) anything
not found is listed in `missing` for the user to enter, and (3) showcase companies are
saved as JSON snapshots in data/snapshots so the demo works without a live connection.

All money amounts are in millions of the *trading* currency (financials are converted
with a spot FX rate when the company reports in another currency).
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from . import quote_fallback

SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "data" / "snapshots"
MILLION = 1e6

# Several names per item: yfinance renames rows from time to time.
INCOME = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    # Operating income first: yfinance "EBIT" adds back non-operating items such as
    # interest earned on cash, which would be double counted with the cash in the bridge.
    "ebit": ["Operating Income", "EBIT"],
    "pretax_income": ["Pretax Income"],
    "tax_provision": ["Tax Provision"],
    "tax_rate_calc": ["Tax Rate For Calcs"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "diluted_shares": ["Diluted Average Shares"],
}
CASHFLOW = {
    "d_and_a": ["Depreciation And Amortization", "Depreciation Amortization Depletion"],
    "capex": ["Capital Expenditure"],
    "change_in_wc": ["Change In Working Capital"],
}
BALANCE = {
    "cash": ["Cash And Cash Equivalents", "Cash Financial"],
    "short_term_investments": ["Other Short Term Investments", "Short Term Investments"],
    "debt": ["Total Debt"],
    "minority_interest": ["Minority Interest"],
    "preferred": ["Preferred Stock Equity", "Preferred Stock"],
    "leases": ["Capital Lease Obligations"],            # already inside Total Debt when Yahoo reports it
    "long_term_investments": ["Investments And Advances"],
    "financial_assets": ["Investmentin Financial Assets"],   # the two parts, when there is no total
    "associates": ["Long Term Equity Investment"],
}


@dataclass
class YearData:
    year: int
    revenue: Optional[float] = None
    ebit: Optional[float] = None
    tax_rate: Optional[float] = None
    d_and_a: Optional[float] = None
    capex: Optional[float] = None            # positive = cash spent
    nwc_investment: Optional[float] = None   # positive = cash absorbed by working capital
    interest_expense: Optional[float] = None


@dataclass
class PeerMultiples:
    ticker: str
    name: str = ""
    ev_ebitda: Optional[float] = None
    ev_revenue: Optional[float] = None
    pe: Optional[float] = None
    as_of: str = ""                 # set only when dated multiples replaced a refused quote


@dataclass
class CompanyData:
    ticker: str
    name: str = ""
    currency: str = ""              # trading currency; all amounts are in this currency
    financial_currency: str = ""    # reporting currency of the statements
    fx_rate: float = 1.0            # financial currency -> trading currency
    sector: str = ""
    industry: str = ""
    price: Optional[float] = None
    shares: Optional[float] = None  # millions
    market_cap: Optional[float] = None
    beta: Optional[float] = None
    beta_source: str = ""
    week52_low: Optional[float] = None
    week52_high: Optional[float] = None
    target_low: Optional[float] = None
    target_mean: Optional[float] = None
    target_high: Optional[float] = None
    revenue_estimates: Dict[str, float] = field(default_factory=dict)  # "0y"/"+1y" -> millions
    cash: Optional[float] = None
    short_term_investments: Optional[float] = None
    debt: Optional[float] = None
    minority_interest: Optional[float] = None
    preferred: Optional[float] = None
    long_term_investments: Optional[float] = None   # book value: securities, associates and joint ventures
    leases_in_debt: Optional[float] = None          # None = Yahoo shows no lease liabilities in total debt
    dividends: Optional[Dict[str, float]] = None    # ex-date -> per share, after the balance sheet date; None = unknown
    balance_sheet_date: str = ""
    history: List[YearData] = field(default_factory=list)  # oldest first
    peers: List[PeerMultiples] = field(default_factory=list)
    as_of: str = ""
    source: str = ""
    missing: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)   # items not reported and treated as zero

    @property
    def latest(self) -> Optional[YearData]:
        return self.history[-1] if self.history else None

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_dict(cls, d: dict) -> "CompanyData":
        d = dict(d)
        d["history"] = [YearData(**y) for y in d.get("history", [])]
        d["peers"] = [PeerMultiples(**p) for p in d.get("peers", [])]
        return cls(**d)


# ---------------------------------------------------------------- helpers

def _num(x) -> Optional[float]:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _row(frame, names, col) -> Optional[float]:
    if frame is None or getattr(frame, "empty", True):
        return None
    for n in names:
        if n in frame.index:
            v = _num(frame.at[n, col]) if col in frame.columns else None
            if v is not None:
                return v
    return None


def _m(x: Optional[float], fx: float = 1.0) -> Optional[float]:
    return None if x is None else x * fx / MILLION


# ---------------------------------------------------------------- live fetch

def fetch_live(ticker: str, peers: Optional[List[str]] = None) -> CompanyData:
    """Download data with yfinance. Raises RuntimeError with a readable message on failure."""
    import yfinance as yf

    ticker = ticker.strip().upper()
    try:
        tk = yf.Ticker(ticker)
        inc, cf, bs = tk.income_stmt, tk.cashflow, tk.balance_sheet
    except Exception as e:  # network, rate limit, unknown ticker
        raise RuntimeError(f"Could not download data for {ticker}: {type(e).__name__}: {e}") from e
    if inc is None or inc.empty:
        raise RuntimeError(f"No financial statements found for {ticker}. Check the ticker symbol.")
    info = _quote(tk)
    if not info:
        # Statements arrived but the quote did not: Yahoo blocks quotes for some servers. When the second route
        # fails too, raise: half a company would be shown, and cached by the page for hours.
        try:
            info = _second_route(tk, ticker, inc, bs)
        except Exception as e:
            raise RuntimeError(f"Yahoo Finance sent the statements of {ticker} but refused its price and share count, "
                               f"and the second route failed: {e}.") from e

    cd = CompanyData(ticker=ticker, source="Yahoo Finance via yfinance", as_of=date.today().isoformat())
    cd.name = info.get("longName") or info.get("shortName") or ticker
    cd.sector, cd.industry = info.get("sector", ""), info.get("industry", "")

    # Prices quoted in pence (GBp) -> pounds
    px_ccy = info.get("currency", "") or ""
    px_div = 100.0 if px_ccy in MINOR_UNITS else 1.0
    cd.currency = MINOR_UNITS.get(px_ccy, px_ccy)
    cd.financial_currency = info.get("financialCurrency") or cd.currency
    if cd.financial_currency != cd.currency:
        cd.fx_rate = _fx_rate(cd.financial_currency, cd.currency)

    def price(key):
        v = _num(info.get(key))
        return None if v is None else v / px_div

    cd.price = price("currentPrice") or price("regularMarketPrice")
    cd.week52_low, cd.week52_high = price("fiftyTwoWeekLow"), price("fiftyTwoWeekHigh")
    cd.target_low, cd.target_mean, cd.target_high = (price("targetLowPrice"), price("targetMeanPrice"),
                                                     price("targetHighPrice"))
    cd.beta = _num(info.get("beta"))
    if info.get("fallbackNote"):
        cd.notes.append(info["fallbackNote"])
        cd.beta_source = "Calculated here: 5 years of monthly returns against the S&P 500."
    cd.market_cap = _m(_num(info.get("marketCap")))
    cd.shares = total_shares(cd.market_cap, cd.price, _m(_num(info.get("impliedSharesOutstanding"))),
                             _m(_num(info.get("sharesOutstanding"))))

    fx = cd.fx_rate
    # ---- annual history (columns are newest first; keep years with revenue)
    years = []
    for col in inc.columns:
        rev = _row(inc, INCOME["revenue"], col)
        if rev is None:
            continue
        y = YearData(year=col.year, revenue=_m(rev, fx), ebit=_m(_row(inc, INCOME["ebit"], col), fx))
        tr = _row(inc, INCOME["tax_rate_calc"], col)
        if tr is None:
            pt, tp = _row(inc, INCOME["pretax_income"], col), _row(inc, INCOME["tax_provision"], col)
            tr = tp / pt if pt and tp is not None and pt > 0 else None
        y.tax_rate = tr
        ie = _row(inc, INCOME["interest_expense"], col)
        y.interest_expense = _m(abs(ie), fx) if ie is not None else None
        if cf is not None and col in cf.columns:
            y.d_and_a = _m(_row(cf, CASHFLOW["d_and_a"], col), fx)
            capex = _row(cf, CASHFLOW["capex"], col)
            y.capex = _m(-capex, fx) if capex is not None else None       # CF sign -> positive spend
            wc = _row(cf, CASHFLOW["change_in_wc"], col)
            y.nwc_investment = _m(-wc, fx) if wc is not None else None   # CF sign -> positive absorb
        years.append(y)
    cd.history = sorted(years, key=lambda y: y.year)

    # ---- just after a year-end Yahoo may list the new year with revenue only
    bs_cols = list(bs.columns) if bs is not None and not bs.empty else []
    ahead = drop_unfinished_years(cd, [c.year for c in bs_cols])

    # ---- balance sheet of the latest year used
    if bs_cols:
        col = next((c for c in bs_cols if cd.latest and c.year == cd.latest.year), bs_cols[0])
        cd.balance_sheet_date = str(col.date())
        cd.cash = _m(_row(bs, BALANCE["cash"], col), fx)
        cd.short_term_investments = _m(_row(bs, BALANCE["short_term_investments"], col), fx)
        cd.debt = _m(_row(bs, BALANCE["debt"], col), fx)
        cd.minority_interest = _m(_row(bs, BALANCE["minority_interest"], col), fx)
        cd.preferred = _m(_row(bs, BALANCE["preferred"], col), fx)
        cd.leases_in_debt = _m(_row(bs, BALANCE["leases"], col), fx)
        inv = _row(bs, BALANCE["long_term_investments"], col)
        if inv is None:
            parts = [_row(bs, BALANCE[p], col) for p in ("financial_assets", "associates")]
            inv = sum(p for p in parts if p) if any(p is not None for p in parts) else None
        cd.long_term_investments = _m(inv, fx)
        cd.dividends = _dividends_after(tk, cd.balance_sheet_date, px_div)
    for attr, label in (("short_term_investments", "Short-term investments"),
                        ("minority_interest", "Minority interest")):
        if getattr(cd, attr) is None:
            setattr(cd, attr, 0.0)
            cd.notes.append(f"{label} not reported by the source: treated as 0")

    # ---- analyst revenue estimates (optional)
    try:
        est = tk.revenue_estimate
        for period in ("0y", "+1y"):
            if est is not None and period in est.index:
                v = _num(est.at[period, "avg"])
                if v:
                    cd.revenue_estimates[period] = v * fx / MILLION
    except Exception:
        pass

    if ahead:  # the estimates start after the dropped years, whose revenue is already known
        nxt = [y.revenue for y in ahead] + [cd.revenue_estimates.get(k) for k in ("0y", "+1y")]
        cd.revenue_estimates = {k: v for k, v in zip(("0y", "+1y"), nxt) if v}

    cd.peers = [fetch_peer(p) for p in (peers or [])]
    cd.missing = find_missing(cd)
    return cd


def _quote(tk) -> dict:
    """yfinance's info, or {} when Yahoo refused it (an error, or a reply without price and currency)."""
    try:
        info = tk.info or {}
    except Exception:
        return {}
    return info if info.get("currentPrice") or info.get("regularMarketPrice") or info.get("currency") else {}


def _second_route(tk, ticker: str, inc, bs) -> dict:
    revenue = next((v for v in (_row(inc, INCOME["revenue"], c) for c in inc.columns) if v), 0.0)
    has_bs = bs is not None and not bs.empty
    item = lambda key: (_row(bs, BALANCE[key], bs.columns[0]) or 0.0) if has_bs else 0.0
    return quote_fallback.build_info(
        tk, ticker, annual_revenue=revenue,
        net_claims=item("debt") + item("minority_interest") - item("cash") - item("short_term_investments"),
        has_current_assets=not has_bs or "Current Assets" in bs.index, fx_rate=_fx_rate, minor_units=MINOR_UNITS)


def _dividends_after(tk, day: str, px_div: float) -> Optional[Dict[str, float]]:
    """Dividends per share that went ex after `day`, in the main currency unit; None when unknown."""
    try:
        paid = tk.history(period="2y", auto_adjust=False)["Dividends"]
        out = {d.strftime("%Y-%m-%d"): float(v) / px_div for d, v in paid.items() if v > 0}
    except Exception:
        return None
    return {d: v for d, v in out.items() if d > day}


def drop_unfinished_years(cd: CompanyData, balance_years: List[int]) -> List[YearData]:
    """Start the valuation from the latest year that has both full statements and a balance sheet.
    Mixing a newer revenue figure with an older balance sheet would lose a year of cash flow.
    Returns the years taken off the end of the history (oldest first)."""
    full = [i for i, y in enumerate(cd.history)
            if None not in (y.ebit, y.d_and_a, y.capex) and (not balance_years or y.year in balance_years)]
    if not full or full[-1] == len(cd.history) - 1:
        return []
    cut = full[-1] + 1
    ahead, cd.history = cd.history[cut:], cd.history[:cut]
    cd.notes.append(f"{', '.join(str(y.year) for y in ahead)} is not fully published by the source yet: the valuation "
                    f"starts from {cd.history[-1].year}, and the reported {ahead[0].year} revenue is used for growth")
    return ahead


def total_shares(market_cap: Optional[float], price: Optional[float], implied: Optional[float],
                 outstanding: Optional[float]) -> Optional[float]:
    """Shares across ALL classes. Yahoo's sharesOutstanding covers only the quoted class
    (about half of Alphabet), while its market cap covers every class."""
    if market_cap and price:
        return market_cap / price
    return implied or outstanding


def fetch_peer(ticker: str) -> PeerMultiples:
    import yfinance as yf
    tk = yf.Ticker(ticker)
    info = _quote(tk)
    if info:
        return peer_from_info(ticker, info, _fx_rate)
    try:
        v = quote_fallback.peer_values(tk, ticker)
    except Exception:
        return PeerMultiples(ticker=ticker)
    pos = lambda x: x if x is not None and x > 0 else None
    return PeerMultiples(ticker=ticker, ev_ebitda=pos(v["ev_ebitda"]), ev_revenue=pos(v["ev_revenue"]),
                         pe=pos(v["pe"]), as_of=v["as_of"])


MINOR_UNITS = {"GBp": "GBP", "GBX": "GBP", "ILA": "ILS", "ZAc": "ZAR"}  # quoted in 1/100 of the currency


def fetch_closes(ticker: str) -> list:
    """One year of (date, close) in the main currency unit (pence are converted to pounds)."""
    import yfinance as yf
    tk = yf.Ticker(ticker)
    hist = tk.history(period="1y", auto_adjust=False)
    if hist is None or hist.empty:
        raise RuntimeError(f"No price history found for {ticker}.")
    div = 100.0 if (tk.history_metadata or {}).get("currency") in MINOR_UNITS else 1.0
    return [(d.date(), float(c) / div) for d, c in hist["Close"].dropna().items()]


def peer_from_info(ticker: str, info: dict, fx_rate) -> PeerMultiples:
    pos = lambda v: v if v is not None and v > 0 else None  # negative multiples are not meaningful
    ev_ebitda, ev_revenue = _num(info.get("enterpriseToEbitda")), _num(info.get("enterpriseToRevenue"))
    quote, fin = info.get("currency") or "", info.get("financialCurrency") or ""
    quote = MINOR_UNITS.get(quote, quote)  # market cap is in pounds
    if fin and quote and fin != quote:
        # Yahoo adds a market cap in one currency to net debt in another, so rebuild EV here.
        ev_ebitda = ev_revenue = None
        mcap, debt, cash = (_num(info.get(k)) for k in ("marketCap", "totalDebt", "totalCash"))
        if None not in (mcap, debt, cash):
            try:
                ev = mcap * fx_rate(quote, fin) + debt - cash
            except Exception:
                ev = None
            ebitda, rev = _num(info.get("ebitda")), _num(info.get("totalRevenue"))
            if ev and ebitda and ebitda > 0:
                ev_ebitda = ev / ebitda
            if ev and rev and rev > 0:
                ev_revenue = ev / rev
    return PeerMultiples(
        ticker=ticker, name=info.get("shortName", ""),
        ev_ebitda=pos(ev_ebitda), ev_revenue=pos(ev_revenue),
        pe=pos(_num(info.get("trailingPE"))),
    )


def _fx_rate(src: str, dst: str) -> float:
    import yfinance as yf
    hist = yf.Ticker(f"{src}{dst}=X").history(period="5d")
    if hist is None or hist.empty:
        raise RuntimeError(f"Could not get the {src}/{dst} exchange rate.")
    return float(hist["Close"].iloc[-1])


LABELS = {"ebit": "EBIT", "tax_rate": "tax rate", "d_and_a": "D&A", "capex": "CapEx",
          "nwc_investment": "working capital change", "interest_expense": "interest expense"}


def find_missing(cd: CompanyData) -> List[str]:
    miss = [k for k in ("price", "shares", "beta", "cash", "debt") if getattr(cd, k) is None]
    if len(cd.history) < 2:
        miss.append("at least 2 years of history")
    for y in cd.history[-3:]:
        for k in ("revenue", "ebit", "tax_rate", "d_and_a", "capex", "nwc_investment", "interest_expense"):
            if getattr(y, k) is None:
                miss.append(f"{LABELS.get(k, k)} {y.year}")
    if not cd.revenue_estimates:
        miss.append("analyst revenue estimates")
    return miss


# ---------------------------------------------------------------- snapshots

def snapshot_path(ticker: str) -> Path:
    return SNAPSHOT_DIR / f"{ticker.upper().replace('.', '_')}.json"


def list_snapshots() -> List[str]:
    out = []
    for p in sorted(SNAPSHOT_DIR.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8"))["ticker"])
        except Exception:
            pass
    return out


def load_snapshot(ticker: str) -> Optional[CompanyData]:
    p = snapshot_path(ticker)
    if not p.exists():
        return None
    cd = CompanyData.from_dict(json.loads(p.read_text(encoding="utf-8")))
    cd.source = f"Saved snapshot ({cd.as_of}) of {cd.source}"
    return cd


def save_snapshot(cd: CompanyData) -> Path:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    p = snapshot_path(cd.ticker)
    p.write_text(cd.to_json(), encoding="utf-8")
    return p
