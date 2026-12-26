"""Recalculates the Excel model with a small formula evaluator written here (no Excel needed) and compares it
with the engine: once as exported, and again after changing inputs in the file."""
import io
import math
import re
from dataclasses import replace
from datetime import date, datetime

import numpy as np
import openpyxl
import pytest

from test_page_numbers import company, page  # noqa: F401 (fixtures)
from test_pages import CV, by, metric, number, offline, open_page  # noqa: F401
from valuation import data, dcf, defaults, excel_export, reverse
from valuation.drivers import Drivers, linear_fade


class Sheetbook:
    """Evaluates +-*/^, comparisons and the few functions the export uses, straight from the file's formulas."""

    def __init__(self, blob):
        self.wb = openpyxl.load_workbook(io.BytesIO(blob))
        self.stored = openpyxl.load_workbook(io.BytesIO(blob), data_only=True)
        self.cache = {}

    def set(self, label, value):
        row = next(r for r in self.wb["Inputs"].iter_rows(max_col=2) if r[0].value == label)
        assert not str(row[1].value).startswith("=")
        row[1].value = value
        self.cache = {}

    def row(self, sheet, label):
        return next(r[1].coordinate for r in self.wb[sheet].iter_rows(max_col=2) if str(r[0].value).startswith(label))

    def get(self, sheet, ref):
        key = (sheet, ref.replace("$", ""))
        if key not in self.cache:
            c = self.wb[sheet][key[1]]
            v = c.value
            if isinstance(v, datetime):
                v = (v.date() - date(1899, 12, 30)).days
            self.cache[key] = self.run(sheet, v[1:]) if c.data_type == "f" else v
        return self.cache[key]

    def area(self, sheet, a, b):
        cells = [c for r in self.wb[sheet][f"{a}:{b}".replace("$", "")] for c in r]
        return np.array([self.get(sheet, c.coordinate) for c in cells], dtype=object)

    def run(self, home, f):
        texts = []
        f = re.sub(r'"[^"]*"', lambda m: texts.append(m[0][1:-1]) or f"T[{len(texts) - 1}]", f)

        def ref(m):
            sheet, a, b = m[1] or home, m[2], m[3]
            return f"A({sheet!r},{a!r},{b!r})" if b else f"C({sheet!r},{a!r})"
        f = re.sub(r"(?:(\w+)!)?(\$?[A-Z]\$?\d+)(?::(\$?[A-Z]\$?\d+))?", ref, f)
        # Excel: a leading minus binds tighter than ^, which matters only for "-x^y" (never written by the export).
        f = re.sub(r"(?<![<>=!])=(?!=)", "==", f.replace("^", "**"))
        f = re.sub(r"\bIF\(", "IF(lambda:", f)
        if "IF(lambda:" in f:            # branches are evaluated only when chosen
            f = self.lazy(f)
        flat = lambda *a: [float(x) for v in a for x in np.ravel(v) if x is not None and not isinstance(x, str)]
        num = lambda v: v if isinstance(v, str) else (v if v is not None else 0)

        def cell(s, r):
            v = self.get(s, r)
            return "" if v is None and "==T[" in f else num(v)
        return eval(f, {"T": texts, "C": cell, "A": lambda s, a, b: self.area(s, a, b),
                        "SUM": lambda *a: sum(flat(*a)), "SUMPRODUCT": lambda a: float(np.sum(a)),
                        "MAX": lambda *a: max(flat(*a)), "MIN": lambda *a: min(flat(*a)), "ABS": abs,
                        "NA": lambda: math.nan, "PERCENTILE": lambda a, q: float(np.percentile(flat(a), q * 100)),
                        "IF": lambda c, a, b: a() if c() else b()})

    @staticmethod
    def lazy(f):
        start = f.index("IF(lambda:") + 3
        depth, out = 0, ""
        for i, ch in enumerate(f):
            if i >= start:
                depth += (ch == "(") - (ch == ")")
                if ch == "," and depth == 0:
                    ch = ",lambda:"
            out += ch
        return out

    def formulas(self):
        for ws in self.wb:
            for r in ws.iter_rows():
                for c in r:
                    if c.data_type == "f":
                        yield ws.title, c.coordinate


def inputs(cd, **changes):
    a = defaults.derive_defaults(cd, 0.04)
    return replace(excel_export.ModelInputs(
        a.growth_y1, a.growth_y2, a.terminal_growth, a.margin_start, a.margin_end, a.tax_rate, a.da_pct, a.capex_pct,
        a.nwc_pct_change, 0.04, a.beta, a.erp, a.cost_of_debt, long_term_investments=cd.long_term_investments or 0.0), **changes)


def engine_value(cd, m):
    """Value per share from the engine, without going through the export."""
    ke = dcf.cost_of_equity(m.risk_free, m.beta, m.erp)
    w = dcf.wacc(ke, m.cost_of_debt, m.tax_rate, cd.market_cap, cd.debt)
    f, paid = dcf.roll_forward(ke, date.fromisoformat(cd.balance_sheet_date), date.fromisoformat(cd.as_of), cd.dividends or {})
    d = Drivers(defaults.growth_path(m.growth_y1, m.growth_y2, m.terminal_growth), linear_fade(m.margin_start, m.margin_end, 5),
                m.tax_rate, m.da_pct, m.capex_pct, m.nwc_pct_change)
    return reverse.value_per_share(reverse.ValuationInputs(
        cd.latest.revenue, cd.latest.year, d, w, m.terminal_growth,
        cd.cash + cd.short_term_investments + m.long_term_investments, cd.debt,
        cd.minority_interest + (cd.preferred or 0) + m.extra_claims, cd.shares, m.mid_year, w + m.ronic_spread, f, paid))


def check_all(book):
    n = 0
    for sheet, ref in book.formulas():
        stored, live = book.stored[sheet][ref].value, book.get(sheet, ref)
        assert live == (pytest.approx(stored, rel=1e-9, abs=1e-9) if not isinstance(stored, str) else stored), (sheet, ref)
        n += 1
    return n


@pytest.mark.parametrize("ticker", data.list_snapshots())
def test_every_formula_gives_the_engine_result(ticker):
    cd = data.load_snapshot(ticker)
    m = inputs(cd)
    v = engine_value(cd, m)
    book = Sheetbook(excel_export.build_workbook(cd, m, cd.peers, v))
    assert check_all(book) > 150
    assert book.get("Summary", "B5") == pytest.approx(v) and book.get("Summary", "B12") == "Matches app"


def test_changing_inputs_in_excel_changes_the_value():
    cd = replace(data.load_snapshot("CRH"), preferred=250.0)
    m = inputs(cd)
    book = Sheetbook(excel_export.build_workbook(cd, m, cd.peers, engine_value(cd, m)))
    for label, field, value in [("Revenue growth, year 1", "growth_y1", 0.12), ("Revenue growth, year 2", "growth_y2", 0.01),
                                ("Perpetuity (terminal) growth", "terminal_growth", 0.015), ("EBIT margin, year 5", "margin_end", 0.2),
                                ("EBIT margin, year 1", "margin_start", 0.11), ("Tax rate", "tax_rate", 0.3),
                                ("D&A, % of revenue", "da_pct", 0.02), ("CapEx, % of revenue", "capex_pct", 0.09),
                                ("Working capital investment, % of revenue increase", "nwc_pct_change", 0.25),
                                ("Return on new investment above WACC, after the forecast", "ronic_spread", 0.04),
                                ("Risk-free rate", "risk_free", 0.02), ("Equity beta", "beta", 1.6),
                                ("Equity risk premium", "erp", 0.045), ("Pre-tax cost of debt", "cost_of_debt", 0.07),
                                ("Mid-year convention (1 = yes, 0 = no)", "mid_year", False),
                                ("Leases or pension deficits not in total debt", "extra_claims", 900.0),
                                ("Long-term investments", "long_term_investments", 3000.0)]:
        before = book.get("Summary", "B5")
        book.set(label, int(value) if value is False else value)
        m = replace(m, **{field: value})
        assert book.get("Summary", "B5") == pytest.approx(engine_value(cd, m)), label
        assert book.get("Summary", "B5") != before, label
        assert book.get("Sensitivity", "D8") == pytest.approx(book.get("Summary", "B5")), label
    assert book.get("Summary", "B12") == "Inputs changed"


def test_loss_making_company_without_peers_price_or_dividend_data():
    cd = data.load_snapshot("TSLA")
    cd = replace(cd, price=None, week52_low=None, target_low=None, dividends=None, peers=[], name="=1+1",
                 history=[replace(y, interest_expense=None) for y in cd.history])
    m = inputs(cd, margin_start=-0.3, margin_end=-0.1)
    v = engine_value(cd, m)
    assert v < 0
    book = Sheetbook(excel_export.build_workbook(cd, m, [], v))
    check_all(book)
    assert book.get("DCF", book.row("DCF", "Implied exit")) == "n/a"
    title = book.wb["Summary"]["A1"]
    assert title.value.startswith("=1+1 (") and title.data_type == "s"      # a name is text, never a formula


def test_the_page_exports_what_it_shows(page, monkeypatch):
    made = []
    real = excel_export.build_workbook
    monkeypatch.setattr(excel_export, "build_workbook", lambda *a: made.append(real(*a)) or made[-1])
    by(page.number_input, "Return on new investment").set_value(3.0)
    by(page.number_input, "Leases or pension").set_value(400.0)
    by(page.number_input, "Equity beta").set_value(1.35)
    by(page.toggle, "Mid-year").set_value(False).run()
    assert not page.exception and not any("could not be made" in w.value for w in page.warning)
    book = Sheetbook(made[-1])
    check_all(book)
    assert round(book.get("Summary", "B5"), 2) == number(metric(page, "DCF value per share"))
    assert book.get("Summary", "B12") == "Matches app"
    shown = next(d.value for d in page.dataframe if "Basis" in d.value.columns).set_index("Method")
    rows = {r[0].value: r for r in book.wb["Summary"].iter_rows(min_row=15, max_row=20, max_col=3) if r[0].value}
    assert set(rows) >= set(shown.index)
    for method, (low, high, _) in shown.iterrows():
        r = rows[method]
        assert (book.get("Summary", r[1].coordinate), book.get("Summary", r[2].coordinate)) == pytest.approx((low, high))
