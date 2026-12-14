"""Golden test: the engine must reproduce the reference Excel model
(Amplify "Tesla Advanced" DCF, valuation date 4 Jan 2024, amounts in USD millions).

Every expected number below is copied from the Excel workbook.
"""
import pytest

from valuation.dcf import (centred_steps, cost_of_equity, dcf_valuation, sensitivity_grid,
                           unlevered_fcf, wacc)

TAX = 0.11
# Excel rows 44-49, projected years 2024-2028 (cash flow statement signs for WC and CapEx)
EBIT = [10466.990859200001, 14561.25277372696, 19295.222526871203, 24595.88641707798, 32182.54375907451]
DA = [6036, 8371, 11085, 13594, 17068]
WC_CF = [626.8198400000001, 788.0463119362284, 965.8430137710602, 1156.9473223223613, 1358.8951628166396]
CAPEX_CF = [-11634.75856, -13382.0666005408, -15114.50894264681, -16787.987372776664, -18381.167374453165]
# Excel row 50
EXCEL_UFCF = [4343.6831446880005, 8736.494680012422, 14109.082120039622, 19853.2988607451, 28688.191733939784]

BRIDGE = dict(cash=16398 + 12696, debt=0, shares=3179)  # cash + short-term investments


def excel_wacc():
    ke = cost_of_equity(0.0391, 0.88, 0.055)
    return wacc(ke, 0.0445, TAX, equity_value=467471.95, debt_value=0)


def test_cost_of_equity_and_wacc():
    assert cost_of_equity(0.0391, 0.88, 0.055) == pytest.approx(0.0875)
    assert excel_wacc() == pytest.approx(0.0875)  # no debt, so WACC = Ke


def test_unlevered_fcf_matches_excel_rows():
    for ebit, da, wc, capex, expected in zip(EBIT, DA, WC_CF, CAPEX_CF, EXCEL_UFCF):
        # convert cash-flow-statement signs to "positive = cash out"
        fcf = unlevered_fcf(ebit, TAX, da, capex=-capex, nwc_investment=-wc)
        assert fcf == pytest.approx(expected, abs=1e-6)


def test_value_per_share_matches_excel():
    r = dcf_valuation(EXCEL_UFCF, excel_wacc(), 0.03, **BRIDGE)
    assert r.value_per_share == pytest.approx(132.857, abs=0.001)  # Excel E68 / K70
    assert r.enterprise_value + 29094 == pytest.approx(r.equity_value)


# Excel data table I67:M72: rows WACC 8.25%..9.25%, columns growth 2.5%..3.5%
EXCEL_GRID = {
    (0, 1): 140.29824084496906, (0, 2): 145.98832962469058, (0, 3): 152.24742728238428, (0, 4): 159.16537732509835,
    (1, 0): 129.25493060367177, (1, 4): 150.9605627913193,
    (2, 0): 123.88024180586478, (2, 2): 132.85696279161613, (2, 4): 143.54353539370103,
    (3, 0): 118.92419693438488, (3, 4): 136.80679473788567,
    (4, 0): 114.34021845412732, (4, 1): 117.94974087231769, (4, 2): 121.8480250839633,
    (4, 3): 126.07116631324604, (4, 4): 130.66153721464028,
}


def test_sensitivity_grid_matches_excel_data_table():
    grid = sensitivity_grid(EXCEL_UFCF, centred_steps(0.0875, 0.0025), centred_steps(0.03, 0.0025), **BRIDGE)
    for (i, j), expected in EXCEL_GRID.items():
        assert grid[i][j] == pytest.approx(expected, abs=1e-6)


def test_mid_year_convention_raises_value():
    end = dcf_valuation(EXCEL_UFCF, 0.0875, 0.03, **BRIDGE).enterprise_value
    mid = dcf_valuation(EXCEL_UFCF, 0.0875, 0.03, mid_year=True, **BRIDGE).enterprise_value
    # every flow (and the TV) arrives half a year earlier; cash is not discounted
    assert mid == pytest.approx(end * 1.0875 ** 0.5, rel=1e-9)


def test_growth_not_below_rate_is_rejected():
    with pytest.raises(ValueError):
        dcf_valuation(EXCEL_UFCF, 0.03, 0.03, **BRIDGE)
