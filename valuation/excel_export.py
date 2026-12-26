"""The valuation as an Excel model with working formulas.

Every calculated cell is a formula, so changing a blue input in Excel updates the value per share. Each
formula is also stored with its result from the Python engine: without it, Excel's Protected View, phones and
previews would show empty cells. The tests recalculate the file and compare it with the engine.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Sequence

import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from . import comps, dcf, defaults, drivers
from .data import CompanyData, PeerMultiples


@dataclass
class ModelInputs:
    """What the user set on the page. All rates are decimals."""
    growth_y1: float
    growth_y2: float
    terminal_growth: float
    margin_start: float
    margin_end: float
    tax_rate: float
    da_pct: float
    capex_pct: float
    nwc_pct_change: float
    risk_free: float
    beta: float
    erp: float
    cost_of_debt: float
    ronic_spread: float = 0.0
    mid_year: bool = True
    long_term_investments: float = 0.0
    extra_claims: float = 0.0
    risk_free_source: str = ""


NUM, DEC, PCT, MULT = "#,##0;(#,##0);-", "#,##0.00;(#,##0.00);-", "0.00%;(0.00%)", "0.0x"
DAY, FACTOR, PLAIN = "yyyy-mm-dd", "0.0000", "0.00"
BLUE, GREEN = "#0000FF", "#008000"


class _Book:
    """Small layer over XlsxWriter: one format cache, and formulas that keep their computed value."""

    def __init__(self):
        self.buffer = io.BytesIO()
        self.wb = xlsxwriter.Workbook(self.buffer, {"in_memory": True})
        self._formats: dict = {}

    def fmt(self, **props):
        key = tuple(sorted(props.items()))
        if key not in self._formats:
            self._formats[key] = self.wb.add_format({"font_name": "Arial", "font_size": 10, **props})
        return self._formats[key]

    def sheet(self, name: str, title: str, widths: Sequence[float]):
        ws = self.wb.add_worksheet(name)
        ws.hide_gridlines(2)
        for i, w in enumerate(widths):
            ws.set_column(i, i, w, self.fmt())
        ws.write_string(0, 0, title, self.fmt(bold=True, font_size=14, font_color="#1F4E79"))
        ws.set_landscape()
        ws.fit_to_pages(1, 1)
        return ws

    def text(self, ws, r, c, s, **props):
        ws.write_string(r, c, str(s), self.fmt(**props))   # never read as a formula

    def header(self, ws, r, labels, c=0):
        for i, s in enumerate(labels):
            self.text(ws, r, c + i, s, bold=True, font_color="#FFFFFF", bg_color="#1F4E79",
                      align="left" if c + i == 0 else "right")

    def value(self, ws, r, c, v, num, **props):
        """A typed-in number (blue). A missing one stays empty."""
        f = self.fmt(num_format=num, font_color=BLUE, **props)
        if v is None:
            ws.write_blank(r, c, None, f)
        elif isinstance(v, date):
            ws.write_datetime(r, c, v, f)
        else:
            ws.write_number(r, c, v, f)

    def formula(self, ws, r, c, f, v, num, **props):
        if re.fullmatch(r"=-?\w+!\$?[A-Z]+\$?\d+", f):
            props.setdefault("font_color", GREEN)          # a plain link to another sheet
        ws.write_formula(r, c, f, self.fmt(num_format=num, **props), "n/a" if v is None else v)


def build_workbook(cd: CompanyData, m: ModelInputs, peers: List[PeerMultiples], app_value: float) -> bytes:
    """`app_value` is the value per share the page shows; the Summary sheet checks itself against it."""
    b, ccy, last = _Book(), cd.currency, cd.latest
    n = defaults.FORECAST_YEARS

    # ---------------------------------------------------------------- the same model in Python (stored results)
    growth = defaults.growth_path(m.growth_y1, m.growth_y2, m.terminal_growth, n)
    d = drivers.Drivers(growth, drivers.linear_fade(m.margin_start, m.margin_end, n), m.tax_rate, m.da_pct,
                        m.capex_pct, m.nwc_pct_change)
    fc = drivers.build_forecast(last.revenue, last.year, d)
    fcfs = [y.fcf for y in fc]
    ke = dcf.cost_of_equity(m.risk_free, m.beta, m.erp)
    mcap = cd.market_cap or (cd.price or 0) * cd.shares
    cash, sti, debt = cd.cash or 0, cd.short_term_investments or 0, cd.debt or 0
    mi, pref = cd.minority_interest or 0, cd.preferred or 0
    w = dcf.wacc(ke, m.cost_of_debt, m.tax_rate, mcap, debt) if mcap + debt > 0 else ke
    ronic, tg = w + m.ronic_spread, m.terminal_growth
    today = date.fromisoformat(cd.as_of)
    start = date.fromisoformat(cd.balance_sheet_date) if cd.balance_sheet_date else today
    dividends = {k: v for k, v in sorted((cd.dividends or {}).items()) if start < date.fromisoformat(k) <= today}
    roll, paid = dcf.roll_forward(ke, start, today, dividends)
    model = dict(cash=cash + sti + m.long_term_investments, debt=debt, other_claims=mi + pref + m.extra_claims,
                 shares=cd.shares, mid_year=m.mid_year, roll_factor=roll, dividends_paid=paid,
                 terminal_fcf=dcf.ronic_terminal_fcf(fc[-1].nopat, ronic))
    res = dcf.dcf_valuation(fcfs, w, tg, final_ebitda=fc[-1].ebitda, **model)
    at = lambda r, g: dcf.dcf_valuation(fcfs, r, g, **model).value_per_share if r > g else None

    # Sheets in reading order; Summary is filled last because it links to the others.
    summary = b.sheet("Summary", f"{cd.name} ({cd.ticker}): valuation summary", [44, 16, 16, 16, 60])
    inputs = b.sheet("Inputs", "Inputs: change the blue numbers", [46, 16, 92])
    hist_ws = b.sheet("Historical", f"Historical financials ({ccy} m)", [40] + [14] * max(len(cd.history), 1))
    model_ws = b.sheet("DCF", f"Discounted cash flow ({ccy} m)", [52] + [14] * (n + 1))
    sens = b.sheet("Sensitivity", f"Value per share ({ccy}) for other WACC and growth rates", [24] + [13] * 6)
    comps_ws = b.sheet("Comps", "Comparable companies", [38, 38, 14, 14, 14, 14])

    # ---------------------------------------------------------------- Historical
    years = cd.history
    b.header(hist_ws, 2, ["Fiscal year"] + [str(y.year) for y in years])
    H: Dict[str, int] = {}
    for i, (attr, label, num) in enumerate([
            ("revenue", "Revenue", NUM), ("ebit", "EBIT (operating income)", NUM), ("d_and_a", "D&A", NUM),
            ("capex", "CapEx (cash out = positive)", NUM),
            ("nwc_investment", "Investment in working capital (cash out = positive)", NUM),
            ("interest_expense", "Interest expense", NUM), ("tax_rate", "Effective tax rate", PCT)]):
        H[attr] = 3 + i
        b.text(hist_ws, 3 + i, 0, label)
        for j, y in enumerate(years):
            b.value(hist_ws, 3 + i, 1 + j, getattr(y, attr), num)
    for k, (attr, label) in enumerate([("ebit", "EBIT margin"), ("d_and_a", "D&A, % of revenue"),
                                       ("capex", "CapEx, % of revenue")]):
        r = 11 + k
        b.text(hist_ws, r, 0, label)
        for j, y in enumerate(years):
            top, rev, v = xl_rowcol_to_cell(H[attr], 1 + j), xl_rowcol_to_cell(H["revenue"], 1 + j), getattr(y, attr)
            b.formula(hist_ws, r, 1 + j, f'=IF({top}="","n/a",{top}/{rev})', None if v is None else v / y.revenue, PCT)
    b.text(hist_ws, 15, 0, f"Source: {cd.source}, data as of {cd.as_of}. Empty = not reported by the source.", italic=True)
    lastcol = len(years)
    hist = lambda attr: f"Historical!${xl_rowcol_to_cell(0, lastcol)[:-1]}${H[attr] + 1}"

    # ---------------------------------------------------------------- Inputs
    I: Dict[str, str] = {}
    row = 2

    def section(title):
        nonlocal row
        row += 1
        b.header(inputs, row, [title, "Value", ""])
        b.text(inputs, row, 2, "Source or meaning", indent=1, bold=True, font_color="#FFFFFF", bg_color="#1F4E79")
        row += 1

    def put(key, label, v, num, note="", assumption=False):
        nonlocal row
        b.text(inputs, row, 0, label)
        b.value(inputs, row, 1, v, num, **({"bg_color": "#FFFF99"} if assumption else {}))
        b.text(inputs, row, 2, note, font_color="#595959", indent=1)
        I[key] = f"Inputs!$B${row + 1}"
        row += 1

    b.text(inputs, 1, 0, "Blue = typed-in number. Yellow = assumption to test. Black = formula. Green = link to another sheet.",
           italic=True)
    why = defaults.derive_defaults(cd, m.risk_free).why
    note = lambda key: f"Default: {why[key]}"
    section("Growth and margins")
    put("g1", "Revenue growth, year 1", m.growth_y1, PCT, note("growth"), True)
    put("g2", "Revenue growth, year 2", m.growth_y2, PCT, "Years 3 to 5 move in a straight line to terminal growth", True)
    put("tg", "Perpetuity (terminal) growth", tg, PCT, "Usually at or below long-run nominal GDP growth (2-3%)", True)
    put("m1", "EBIT margin, year 1", m.margin_start, PCT, note("margin"), True)
    put("m5", f"EBIT margin, year {n}", m.margin_end, PCT, "The margin moves in a straight line from year 1", True)
    put("tax", "Tax rate", m.tax_rate, PCT, note("tax"), True)
    put("da", "D&A, % of revenue", m.da_pct, PCT, note("da_capex"), True)
    put("capex", "CapEx, % of revenue", m.capex_pct, PCT, note("da_capex"), True)
    put("nwc", "Working capital investment, % of revenue increase", m.nwc_pct_change, PCT, note("nwc"), True)
    put("spread", "Return on new investment above WACC, after the forecast", m.ronic_spread, PCT,
        "0% = new investment earns exactly the WACC, so growth adds no value", True)
    section("Discount rate")
    put("rf", "Risk-free rate", m.risk_free, PCT, m.risk_free_source, True)
    put("beta", "Equity beta", m.beta, PLAIN, note("beta"), True)
    put("erp", "Equity risk premium", m.erp, PCT, "Default 5.5%, same as the reference Excel model", True)
    put("kd", "Pre-tax cost of debt", m.cost_of_debt, PCT, note("kd"), True)
    put("mid", "Mid-year convention (1 = yes, 0 = no)", int(m.mid_year), "0", "Cash arrives on average mid-year", True)
    section(f"Market data and balance sheet ({ccy} m)")
    src = cd.source if cd.as_of in cd.source else f"{cd.source}, {cd.as_of}"
    bs = f"Balance sheet {cd.balance_sheet_date}"
    put("price", f"Share price ({ccy})", cd.price, DEC, src)
    put("shares", "Shares outstanding (m)", cd.shares, "#,##0.0", "All share classes, basic (market cap / price)")
    put("mcap", "Market capitalisation", mcap, NUM, src)
    put("cash", "Cash and equivalents", cash, NUM, bs)
    put("sti", "Short-term investments", sti, NUM, bs)
    put("lti", "Long-term investments", m.long_term_investments, NUM, f"{bs}, book value")
    put("debt", "Total debt", debt, NUM, bs)
    put("mi", "Minority interest", mi, NUM, bs)
    put("pref", "Preferred stock", pref, NUM, bs)
    put("claims", "Leases or pension deficits not in total debt", m.extra_claims, NUM, "From the annual report")
    put("start", "Balance sheet date", start, DAY)
    put("today", "Valuation date (date of the share price)", today, DAY)
    section("Dividends per share since the balance sheet date")
    first_div = row
    for day, amount in (dividends or {cd.as_of: 0.0}).items():
        b.value(inputs, row, 0, date.fromisoformat(day), DAY, align="left")
        b.value(inputs, row, 1, amount, "0.000")
        b.text(inputs, row, 2, "Ex-dividend date and amount" if dividends else
               "Could not be loaded: none deducted" if cd.dividends is None else "None paid", font_color="#595959", indent=1)
        row += 1
    div_days, div_amounts = (f"Inputs!${c}${first_div + 1}:${c}${row}" for c in "AB")
    inputs.freeze_panes(2, 0)

    # ---------------------------------------------------------------- DCF
    b.header(model_ws, 2, ["Forecast", str(last.year)] + [str(y.year) for y in fc])
    R = {k: 3 + i for i, k in enumerate(["growth", "revenue", "margin", "ebit", "taxes", "nopat", "da", "capex", "nwc",
                                         "fcf", "period", "factor", "pv"])}
    for key, label in [("growth", "Revenue growth"), ("revenue", "Revenue"), ("margin", "EBIT margin"), ("ebit", "EBIT"),
                       ("taxes", "Taxes (none on a loss)"), ("nopat", "NOPAT"), ("da", "+ D&A"), ("capex", "- CapEx"),
                       ("nwc", "- Investment in working capital"), ("fcf", "Unlevered free cash flow"),
                       ("period", "Discount period (years)"), ("factor", "Discount factor"), ("pv", "Present value")]:
        b.text(model_ws, R[key], 0, label, bold=key in ("fcf", "pv"))
    b.formula(model_ws, R["revenue"], 1, "=" + hist("revenue"), last.revenue, NUM)
    WACC_ROW = 20
    wacc_ref = f"$B${WACC_ROW + 1}"
    for i, y in enumerate(fc):
        c = 2 + i
        cell = lambda key, col=c: xl_rowcol_to_cell(R[key], col)
        g = ("=" + I["g1"], "=" + I["g2"])[i] if i < 2 else f"={I['g2']}+({I['tg']}-{I['g2']})*{i - 1}/{n - 2}"
        t = i + 1 - (0.5 if m.mid_year else 0)
        for key, f, v, num in [
                ("growth", g, growth[i], PCT),
                ("revenue", f"={cell('revenue', c - 1)}*(1+{cell('growth')})", y.revenue, NUM),
                ("margin", f"={I['m1']}+({I['m5']}-{I['m1']})*{i}/{n - 1}", d.ebit_margin[i], PCT),
                ("ebit", f"={cell('revenue')}*{cell('margin')}", y.ebit, NUM),
                ("taxes", f"=-MAX(0,{cell('ebit')})*{I['tax']}", -y.taxes, NUM),
                ("nopat", f"={cell('ebit')}+{cell('taxes')}", y.nopat, NUM),
                ("da", f"={cell('revenue')}*{I['da']}", y.d_and_a, NUM),
                ("capex", f"=-{cell('revenue')}*{I['capex']}", -y.capex, NUM),
                ("nwc", f"=-({cell('revenue')}-{cell('revenue', c - 1)})*{I['nwc']}", -y.nwc_investment, NUM),
                ("fcf", f"=SUM({cell('nopat')}:{cell('nwc')})", y.fcf, NUM),
                ("period", f"={i + 1}-0.5*{I['mid']}", t, PLAIN),
                ("factor", f"=1/(1+{wacc_ref})^{cell('period')}", res.discount_factors[i], FACTOR),
                ("pv", f"={cell('fcf')}*{cell('factor')}", res.pv_fcfs[i], NUM)]:
            b.formula(model_ws, R[key], c, f, v, num, **({"bold": True} if key in ("fcf", "pv") else {}))

    X: Dict[str, str] = {}
    row = 17

    def line(key, label, f, v, num, bold=False):
        nonlocal row
        b.text(model_ws, row, 0, label, bold=bold)
        b.formula(model_ws, row, 1, f, v, num, **({"bold": True, "top": 1} if bold else {}))
        X[key] = f"$B${row + 1}"
        row += 1

    def title(s):
        nonlocal row
        row += 1
        b.header(model_ws, row, [s, ""])
        row += 1

    span = lambda key: f"{xl_rowcol_to_cell(R[key], 2)}:{xl_rowcol_to_cell(R[key], 1 + n)}"
    end = lambda key: xl_rowcol_to_cell(R[key], 1 + n)
    row = 16
    title("Discount rate")
    line("ke", "Cost of equity = risk-free + beta x equity risk premium", f"={I['rf']}+{I['beta']}*{I['erp']}", ke, PCT)
    line("we", "Equity weight = market cap / (market cap + debt)",
         f"=IF({I['mcap']}+{I['debt']}>0,{I['mcap']}/({I['mcap']}+{I['debt']}),1)", mcap / (mcap + debt) if mcap + debt > 0 else 1, PCT)
    assert row == WACC_ROW
    line("wacc", "WACC", f"={X['we']}*{X['ke']}+(1-{X['we']})*{I['kd']}*(1-{I['tax']})", w, PCT, True)
    line("ronic", "RONIC = return on new investment after the forecast", f"={X['wacc']}+{I['spread']}", ronic, PCT)
    title("Terminal value")
    line("tfcf", f"FCF {fc[-1].year + 1} = NOPAT x (1 + g) x (1 - g / RONIC)",
         f"={end('nopat')}*(1+{I['tg']})*(1-MAX({I['tg']},0)/{X['ronic']})", res.terminal_fcf, NUM)
    line("tv", "Terminal value = FCF / (WACC - g)", f"=IF({X['wacc']}>{I['tg']},{X['tfcf']}/({X['wacc']}-{I['tg']}),NA())",
         res.terminal_value, NUM)
    line("pvtv", "Present value of terminal value", f"={X['tv']}*{end('factor')}", res.pv_terminal_value, NUM)
    title("From enterprise value to value per share")
    line("sumpv", "Sum of present values of the forecast", f"=SUM({span('pv')})", res.sum_pv_fcf, NUM)
    line("ev", "Enterprise value", f"={X['sumpv']}+{X['pvtv']}", res.enterprise_value, NUM, True)
    line("plus", "+ Cash, short-term and long-term investments", f"={I['cash']}+{I['sti']}+{I['lti']}", model["cash"], NUM)
    line("ldebt", "- Total debt", f"=-{I['debt']}", -debt, NUM)
    line("lclaims", "- Minority interest, preferred stock, leases and pensions",
         f"=-({I['mi']}+{I['pref']}+{I['claims']})", -model["other_claims"], NUM)
    line("eq", "Equity value at the balance sheet date", f"=SUM({X['ev']}:{X['lclaims']})", res.equity_value, NUM, True)
    line("v0", f"Value per share at the balance sheet date ({ccy})", f"={X['eq']}/{I['shares']}", res.value_at_balance_date, DEC)
    line("roll", "x (1 + cost of equity) ^ years since then",
         f"=(1+{X['ke']})^(MAX({I['today']}-{I['start']},0)/365.25)", roll, FACTOR)
    line("paid", f"- Dividends per share since then, with interest ({ccy})",
         f"=-SUMPRODUCT({div_amounts}*(1+{X['ke']})^(({I['today']}-{div_days})/365.25))", -paid, DEC)
    line("vps", f"Value per share today ({ccy})", f"={X['v0']}*{X['roll']}+{X['paid']}", res.value_per_share, DEC, True)
    title("Checks")
    line("tvs", "Terminal value, share of enterprise value", f"={X['pvtv']}/{X['ev']}", res.tv_share_of_ev, PCT)
    ebitda_last = f"({end('ebit')}+{end('da')})"
    line("exit", f"Implied exit EV/EBITDA ({fc[-1].year})",
         f'=IF({ebitda_last}>0,{X["tv"]}*(1+{X["wacc"]})^(0.5*{I["mid"]})/{ebitda_last},"n/a")', res.implied_exit_multiple, MULT)
    model_ws.freeze_panes(3, 1)
    D = {k: "DCF!" + v for k, v in X.items()}

    # ---------------------------------------------------------------- Sensitivity: every cell is a full DCF
    on_dcf = lambda rng: "DCF!" + ":".join(f"${p[0]}${p[1:]}" for p in rng.split(":"))

    def full_dcf(r, g):
        ev = (f"SUMPRODUCT({on_dcf(span('fcf'))}/(1+{r})^{on_dcf(span('period'))})"
              f"+{on_dcf(end('nopat'))}*(1+{g})*(1-MAX({g},0)/{D['ronic']})/({r}-{g})/(1+{r})^{on_dcf(end('period'))}")
        return f"({ev}+{D['plus']}+{D['ldebt']}+{D['lclaims']})/{I['shares']}*{D['roll']}+{D['paid']}"

    b.text(sens, 1, 0, "Rows: WACC. Columns: perpetuity growth. The centre cell is the base case. More growth also needs more "
                       "investment.", italic=True)
    b.text(sens, 2, 0, "Step")
    b.value(sens, 2, 1, 0.0025, PCT)
    b.header(sens, 4, ["WACC / growth"] + [""] * 5)
    for j in range(5):
        k = j - 2
        b.formula(sens, 4, 1 + j, f"={I['tg']}+({k})*$B$3", tg + k * 0.0025, PCT, bold=True, font_color="#FFFFFF", bg_color="#1F4E79")
        b.formula(sens, 5 + j, 0, f"={D['wacc']}+({k})*$B$3", w + k * 0.0025, PCT, bold=True, align="left")
    for i in range(5):
        for j in range(5):
            r, g = f"$A{6 + i}", f"{'BCDEF'[j]}$5"
            b.formula(sens, 5 + i, 1 + j, f'=IF({r}>{g},{full_dcf(r, g)},"n/a")', at(w + (i - 2) * 0.0025, tg + (j - 2) * 0.0025),
                      DEC, **({"bold": True, "bg_color": "#DDEBF7"} if i == j == 2 else {}))
    b.header(sens, 12, ["Range for the football field", "WACC", "Growth", "Value"])
    for i, (label, s) in enumerate([("WACC +0.5%, growth -0.5%", 1), ("WACC -0.5%, growth +0.5%", -1)]):
        r = 13 + i
        b.text(sens, r, 0, label)
        b.formula(sens, r, 1, f"={D['wacc']}+({s})*0.005", w + s * 0.005, PCT)
        b.formula(sens, r, 2, f"={I['tg']}-({s})*0.005", tg - s * 0.005, PCT)
        b.formula(sens, r, 3, f'=IF($B{r + 1}>$C{r + 1},{full_dcf(f"$B{r + 1}", f"$C{r + 1}")},"n/a")',
                  at(w + s * 0.005, tg - s * 0.005), DEC)

    # ---------------------------------------------------------------- Comps
    b.header(comps_ws, 2, ["Ticker", "Name", "EV/EBITDA", "EV/Revenue", "P/E", "As of"])
    comps_ws.write_string(2, 1, "Name", b.fmt(bold=True, font_color="#FFFFFF", bg_color="#1F4E79"))
    for i, p in enumerate(peers):
        b.text(comps_ws, 3 + i, 0, p.ticker)
        b.text(comps_ws, 3 + i, 1, p.name)
        for c, v, num in ((2, p.ev_ebitda, MULT), (3, p.ev_revenue, "0.00x"), (4, p.pe, MULT)):
            b.value(comps_ws, 3 + i, c, v, num)
        b.text(comps_ws, 3 + i, 5, p.as_of or cd.as_of, align="right")
    r0 = 4 + max(len(peers), 1)
    football = []
    ebitda = (last.ebit or 0) + (last.d_and_a or 0)
    net = cash + sti - debt - mi - pref
    b.header(comps_ws, r0, ["Implied value per share", "", "EV/EBITDA", "EV/Revenue"])
    labels = ["25th percentile multiple", "Median multiple", "75th percentile multiple", f"Company figure, fiscal {last.year} ({ccy} m)",
              f"Low value per share ({ccy})", f"High value per share ({ccy})"]
    for i, s in enumerate(labels):
        b.text(comps_ws, r0 + 1 + i, 0, s)
    for col, name, attr, metric, link in (
            ("C", "EV/EBITDA", "ev_ebitda", ebitda, f"={hist('ebit')}+{hist('d_and_a')}"),
            ("D", "EV/Revenue", "ev_revenue", last.revenue, f"={hist('revenue')}")):
        stats = comps.multiple_stats(name, [getattr(p, attr) for p in peers])
        c, rng = "ABCD".index(col), f"{col}$4:{col}${3 + len(peers)}"
        b.formula(comps_ws, r0 + 4, c, link, metric, NUM)
        if not stats or metric <= 0:
            for i in (1, 2, 3, 5, 6):
                b.text(comps_ws, r0 + i, c, "n/a", align="right")
            continue
        for i, (q, v) in enumerate(((0.25, stats.p25), (0.5, stats.median), (0.75, stats.p75))):
            b.formula(comps_ws, r0 + 1 + i, c, f"=PERCENTILE({rng},{q})", v, "0.00x")
        for i, (src_row, mult) in enumerate(((r0 + 2, stats.p25), (r0 + 4, stats.p75))):
            b.formula(comps_ws, r0 + 5 + i, c,
                      f"=({col}{src_row}*{col}{r0 + 5}+{I['cash']}+{I['sti']}-{I['debt']}-{I['mi']}-{I['pref']})/{I['shares']}",
                      (mult * metric + net) / cd.shares, DEC)
        football.append((f"{name} (peers)", f"=Comps!${col}${r0 + 6}", f"=Comps!${col}${r0 + 7}",
                         (stats.p25 * metric + net) / cd.shares, (stats.p75 * metric + net) / cd.shares,
                         "25th to 75th percentile of the peers"))
    b.text(comps_ws, r0 + 8, 0, "Trailing multiples from Yahoo Finance applied to the last fiscal year. Long-term investments are not "
                                "added, because the peers' EV still contains theirs.", italic=True)

    # ---------------------------------------------------------------- Summary
    b.text(summary, 1, 0, f"{cd.sector}, {cd.industry}. Data: {src}. Amounts in {ccy}. For education only, not investment advice.",
           italic=True)
    b.header(summary, 3, ["Result", ccy])
    b.text(summary, 4, 0, "DCF value per share", bold=True)
    b.formula(summary, 4, 1, "=" + D["vps"], res.value_per_share, DEC, bold=True)
    b.text(summary, 5, 0, "Share price")
    has_price = bool(cd.price)
    if has_price:
        b.formula(summary, 5, 1, "=" + I["price"], cd.price, DEC)
        b.text(summary, 6, 0, "DCF value against the price")
        b.formula(summary, 6, 1, "=B5/B6-1", res.value_per_share / cd.price - 1, "+0.0%;-0.0%;0.0%")
    b.text(summary, 7, 0, "Enterprise value (m)")
    b.formula(summary, 7, 1, "=" + D["ev"], res.enterprise_value, NUM)
    b.text(summary, 8, 0, "WACC")
    b.formula(summary, 8, 1, "=" + D["wacc"], w, PCT)
    b.text(summary, 9, 0, "Terminal value, share of enterprise value")
    b.formula(summary, 9, 1, "=" + D["tvs"], res.tv_share_of_ev, PCT)
    b.text(summary, 10, 0, "Value shown in the app when this file was made")
    b.value(summary, 10, 1, app_value, DEC)
    b.text(summary, 11, 0, "Status")
    b.formula(summary, 11, 1, '=IF(ABS(B5-B11)<0.005,"Matches app","Inputs changed")',
              "Matches app" if abs(res.value_per_share - app_value) < 0.005 else "Inputs changed", "General", align="right")

    lo, hi = at(w + 0.005, tg - 0.005), at(w - 0.005, tg + 0.005)
    if lo is not None and hi is not None:
        football.insert(0, ("DCF", "=MIN(Sensitivity!$D$14:$D$15)", "=MAX(Sensitivity!$D$14:$D$15)", min(lo, hi), max(lo, hi),
                            "WACC +/-0.5%, terminal growth -/+0.5%"))
    for label, a, z, basis in (("52-week trading range", cd.week52_low, cd.week52_high, "Market price, last 12 months"),
                               ("Analyst price targets", cd.target_low, cd.target_high, "Lowest to highest target")):
        if a and z:
            football.append((label, None, None, a, z, basis))
    b.header(summary, 13, ["Football field", "Low", "High", "Width", "Basis"])
    b.text(summary, 13, 4, "Basis", indent=1, bold=True, font_color="#FFFFFF", bg_color="#1F4E79")
    for i, (label, fl, fh, a, z, basis) in enumerate(football):
        r = 14 + i
        b.text(summary, r, 0, label)
        for c, f, v in ((1, fl, a), (2, fh, z)):
            b.formula(summary, r, c, f, v, DEC) if f else b.value(summary, r, c, v, DEC)
        b.formula(summary, r, 3, f"=C{r + 1}-B{r + 1}", z - a, DEC)
        b.text(summary, r, 4, basis, font_color="#595959", indent=1)
    r = 15 + len(football)
    if football and min(f[3] for f in football) >= 0:       # floating bars cannot start below zero
        chart = b.wb.add_chart({"type": "bar", "subtype": "stacked"})
        cats = ["Summary", 14, 0, 13 + len(football), 0]
        chart.add_series({"categories": cats, "values": ["Summary", 14, 1, 13 + len(football), 1], "fill": {"none": True},
                          "border": {"none": True}})
        chart.add_series({"categories": cats, "values": ["Summary", 14, 3, 13 + len(football), 3],
                          "fill": {"color": "#1F4E79"}, "gap": 60})
        price = f" (share price {cd.price:,.2f} on {cd.as_of})" if has_price else ""
        chart.set_title({"name": f"Value per share, {ccy}{price}", "name_font": {"name": "Arial", "size": 11}, "overlay": False})
        chart.set_legend({"none": True})
        chart.set_y_axis({"reverse": True, "num_font": {"name": "Arial"}})
        chart.set_x_axis({"num_format": "#,##0", "num_font": {"name": "Arial"}, "label_position": "high",
                          "major_gridlines": {"visible": True, "line": {"color": "#D9D9D9"}}})
        chart.set_size({"width": 860, "height": 90 + 45 * len(football)})
        summary.insert_chart(r, 0, chart, {"description": "Football field: low to high value per share for each method"})
        r += 6 + 3 * len(football)
    b.text(summary, r, 0, "How to use this file", bold=True)
    for i, s in enumerate((
            "1. Change a blue number on the Inputs sheet. Every other sheet recalculates.",
            "2. What growth or margin does the share price imply? Data > What-If Analysis > Goal Seek: set the value per share on "
            "the DCF sheet to the share price, by changing one input.",
            "3. The CapEx, D&A and working capital ratios apply to the forecast years; after that, investment follows from growth and RONIC.")):
        b.text(summary, r + 1 + i, 0, s)
    b.wb.set_calc_mode("auto")
    b.wb.close()
    return b.buffer.getvalue()
