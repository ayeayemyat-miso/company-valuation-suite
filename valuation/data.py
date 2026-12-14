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
    balance_sheet_date: str = ""
    history: List[YearData] = field(default_factory=list)  # oldest first
    peers: List[PeerMultiples] = field(default_factory=list)
    as_of: str = ""
    source: str = ""
    missing: List[str] = field(default_factory=list)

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
        info = tk.info or {}
        inc, cf, bs = tk.income_stmt, tk.cashflow, tk.balance_sheet
    except Exception as e:  # network, rate limit, unknown ticker
        raise RuntimeError(f"Could not download data for {ticker}: {type(e).__name__}: {e}") from e
    if not info or inc is None or inc.empty:
        raise RuntimeError(f"No financial statements found for {ticker}. Check the ticker symbol.")

    cd = CompanyData(ticker=ticker, source="Yahoo Finance via yfinance", as_of=date.today().isoformat())
    cd.name = info.get("longName") or info.get("shortName") or ticker
    cd.sector, cd.industry = info.get("sector", ""), info.get("industry", "")

    # Prices quoted in pence (GBp) -> pounds
    px_ccy = info.get("currency", "") or ""
    px_div = 100.0 if px_ccy in ("GBp", "GBX", "ILA", "ZAc") else 1.0
    cd.currency = {"GBp": "GBP", "GBX": "GBP", "ILA": "ILS", "ZAc": "ZAR"}.get(px_ccy, px_ccy)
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
    cd.shares = _m(_num(info.get("sharesOutstanding")))
    cd.market_cap = _m(_num(info.get("marketCap")))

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

    # ---- latest balance sheet
    if bs is not None and not bs.empty:
        col = bs.columns[0]
        cd.balance_sheet_date = str(col.date())
        cd.cash = _m(_row(bs, BALANCE["cash"], col), fx)
        cd.short_term_investments = _m(_row(bs, BALANCE["short_term_investments"], col), fx) or 0.0
        cd.debt = _m(_row(bs, BALANCE["debt"], col), fx)
        cd.minority_interest = _m(_row(bs, BALANCE["minority_interest"], col), fx) or 0.0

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

    cd.peers = [fetch_peer(p) for p in (peers or [])]
    cd.missing = find_missing(cd)
    return cd


def fetch_peer(ticker: str) -> PeerMultiples:
    import yfinance as yf
    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        return PeerMultiples(ticker=ticker)
    pos = lambda v: v if v is not None and v > 0 else None  # negative multiples are not meaningful
    return PeerMultiples(
        ticker=ticker, name=info.get("shortName", ""),
        ev_ebitda=pos(_num(info.get("enterpriseToEbitda"))),
        ev_revenue=pos(_num(info.get("enterpriseToRevenue"))),
        pe=pos(_num(info.get("trailingPE"))),
    )


def _fx_rate(src: str, dst: str) -> float:
    import yfinance as yf
    hist = yf.Ticker(f"{src}{dst}=X").history(period="5d")
    if hist is None or hist.empty:
        raise RuntimeError(f"Could not get the {src}/{dst} exchange rate.")
    return float(hist["Close"].iloc[-1])


def find_missing(cd: CompanyData) -> List[str]:
    miss = [k for k in ("price", "shares", "beta", "cash", "debt") if getattr(cd, k) is None]
    if len(cd.history) < 2:
        miss.append("at least 2 years of history")
    for y in cd.history[-3:]:
        for k in ("revenue", "ebit", "tax_rate", "d_and_a", "capex", "nwc_investment"):
            if getattr(y, k) is None:
                miss.append(f"{k} {y.year}")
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
