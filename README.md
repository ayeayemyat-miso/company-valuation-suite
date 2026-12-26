[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-app-red.svg)](https://streamlit.io/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

# 📊 Valuation Suite - Complete Company Valuation Toolkit

An interactive valuation tool built with Python and Streamlit. Pick a listed company: its financials load automatically, every assumption is editable and explained, and the app produces a driver-based DCF, peer multiples and a per-share football field against the current share price.

The calculation engine is separate from the UI and covered by unit tests, including a "golden" test that reproduces a reference Excel DCF model to six decimal places.

## 🚀 Live Demo

**[Open the live app](https://valuation.htetloveayeayemyat.io/)**

> Backup copy on [Streamlit Community Cloud](https://company-valuation-suite-yqnknmx67cectkmnqmfouf.streamlit.app/): if it has been idle, click "Yes, get this app back up!" and wait about 30 seconds.

## 📋 Features

### ⭐ Company Valuation (any listed company)
- **Auto-loaded data:** 4 years of income statement, cash flow and balance sheet items, price, shares, beta and analyst revenue consensus (Yahoo Finance via yfinance). Missing items are flagged, not hidden. If Yahoo refuses its quote (it does this to some servers), price, share count, sector and beta come from its price history, balance sheet and search instead, and the page says so.
- **Saved snapshots** of six example companies (Tesla, Apple, Microsoft, CRH, Ryanair, Kerry Group) so the demo works even when Yahoo Finance rate-limits the server.
- **Driver-based forecast:** revenue growth (consensus for years 1-2, then a fade to terminal growth), EBIT margin path, tax rate, D&A, CapEx and working-capital investment. Each default shows where it came from.
- **WACC from data:** risk-free rate from FRED (US 10Y Treasury) or the ECB (euro area AAA 10Y), CAPM cost of equity, cost of debt from interest expense / debt, market-value weights.
- **DCF:** mid-year convention option, perpetuity-growth terminal value with the investment that growth needs (g / RONIC), value rolled forward from the balance sheet date to today, long-term investments and preferred stock in the bridge, implied exit EV/EBITDA, terminal value share of EV, WACC x growth sensitivity table.
- **Reverse DCF:** the revenue growth, final-year EBIT margin or discount rate that the current share price implies (each solved with the other assumptions held fixed), plus a growth x margin grid that shows which combinations justify the price.
- **Comps:** saved peers for the example companies, or type your own peer tickers for any company; peer EV/EBITDA and EV/Revenue; ranges use the 25th-75th percentile so a single outlier cannot stretch them.
- **Football field on a per-share basis:** DCF, comps, 52-week range and analyst targets against the current price.
- **Excel export:** one click gives the whole model as an .xlsx with working formulas (inputs, forecast, WACC, terminal value, bridge, sensitivity, comps, football field). Change an input in Excel and the value updates; a status cell shows whether the file still matches the app.
- **Guardrails:** warnings for growth above GDP or WACC, a terminal value above 75% of EV, non-positive final FCF, a terminal value that is far from peer multiples, a result far from the share price, and banks/insurers (the DCF is hidden unless you ask for it, because an FCFF DCF is not appropriate).
- Currency handling: values are shown in the trading currency; statements in another currency are converted at spot FX.

### 📚 Step-by-step tools (Tesla FY2023 case study)
The pages below walk through each method with the formulas and numbers shown. Their default inputs are a Tesla case-study model from Excel.

### 1️⃣ Beginner: Enterprise Value & Multiples
- Calculate Enterprise Value (EV) using: `EV = Market Cap + Debt - Cash`
- Compute valuation multiples: EV/Revenue, EV/EBITDA (LTM & FY1)
- 52-week EV range
- Fixed Tesla case study, any ticker (price and financials of the same company), or your own price CSV

### 2️⃣ Intermediate: Comparable Company Analysis (Comps)
- Value any company using peer multiples
- Add peers via CSV upload or manual entry
- Calculate EV/Revenue and EV/EBITDA for each peer
- Generate statistics: High, Mean, Median, Low
- Apply peer multiples to target company
- Two sample peers (BYD, General Motors) with FY2023 figures; multiples of loss-making peers are shown as n/a and left out of the statistics

### 3️⃣ Advanced: Discounted Cash Flow (DCF) Model
- Full DCF valuation with 5-year projections
- WACC calculation (Cost of Equity + Cost of Debt)
- Free Cash Flow projections
- Terminal Value using perpetuity growth
- Sensitivity analysis table (WACC vs Growth Rate)
- Default inputs reproduce a Tesla (FY2023) case-study DCF built in Excel; the app matches its result of $132.86 per share

### 4️⃣ Football Field
- Shows the ranges saved by the pages above, or the full Tesla case study with one click
- Warns when the saved results belong to different companies
- The 52-week range is shown for reference, not counted as a valuation method
- Results are kept per browser session, so visitors never overwrite each other's numbers

### 5️⃣ User Guide
- Step-by-step data sourcing instructions
- Industry benchmark multiples
- Interpretation framework
- Common mistakes to avoid

## 🛠️ Technology Stack

| Technology | Purpose |
|------------|---------|
| Python 3.12 | Core language |
| Streamlit | Web framework & UI |
| Pandas | Data manipulation |
| NumPy | Numerical calculations |
| Plotly | Interactive charts |
| yfinance | Live stock data |

## 🚀 Installation & Running Locally

### Prerequisites
- Python 3.12 or higher
- pip package manager

### Step 1: Clone the repository
```bash
git clone https://github.com/ayeayemyat-miso/company-valuation-suite.git
cd company-valuation-suite
```

### Step 2: Install dependencies
```bash
pip install -r requirements.txt
```

### Step 3: Run the app
```bash
streamlit run master_launcher.py
```

## 🐳 Run it on your own server

For a server that already runs Docker and Traefik. No port is opened on the server itself; Traefik provides HTTPS.

```bash
cp .env.example .env      # set DOMAIN and the Traefik names
docker compose up -d --build
```

## 🧪 Tests

```bash
pip install -r requirements-dev.txt
pytest
```

`tests/test_excel_export.py` recalculates every formula of the exported workbook and compares it with the engine, before and after changing its inputs. `tests/test_dcf_tesla_excel.py` checks the engine against the reference Excel model: unlevered FCF for each year, value per share ($132.86) and 16 cells of the WACC x growth data table.

## 🗂️ Project structure

```
valuation/            calculation engine (no Streamlit): dcf, drivers, reverse, comps, defaults, checks, data, quote_fallback, market, excel_export, case_study
pages/                Streamlit pages (company_valuation.py is the main tool)
tests/                unit tests
scripts/              build_snapshots.py refreshes the saved example data
data/snapshots/       saved company data (JSON)
```

Refresh the example data: `python -m scripts.build_snapshots`

## ⚖️ Known limits

- After the forecast, new investment is assumed to earn exactly the WACC (RONIC = WACC), so growth adds no value. This is cautious for companies with a lasting advantage; the input can be changed, and the app shows the value under other terminal assumptions.
- The roll-forward to today uses the cost of equity and dividends paid; share buybacks since the balance sheet are not modelled.
- Long-term investments are added at book value. Leases outside Yahoo's total debt and pension deficits must be entered by hand.
- A loss-making year pays no tax, and losses are not carried forward against later profits.
- Peer multiples are trailing, while the company's own figures are for its last fiscal year.
- Shares are basic (all classes); stock options and unvested awards are not added.

## 📡 Data sources

- Yahoo Finance via [yfinance](https://github.com/ranaroussi/yfinance) (unofficial; field names can change and requests may be rate-limited)
- [FRED](https://fred.stlouisfed.org/series/DGS10) series DGS10, US 10-year Treasury yield
- [ECB](https://data.ecb.europa.eu/) euro area AAA government bond 10-year yield

## ⚠️ Disclaimer

This project is for education and portfolio purposes only. It is not investment advice.
