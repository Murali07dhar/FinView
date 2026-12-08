# Implemented formulas

Generated from `backend/finlens_engine/formulas.py` (`make formulas`).

`D01`-`D10` and `FCF` are IDs added for statement and derived figures so that they are traceable too.
Every function receives a `Context` that resolves inputs, applies the missing-value policy, normalises
units and records the trace. Results are N/A or N/M with a reason, never zero or infinity.

Output formats: percent 2 dp, multiple 2 dp with `x`, days 1 dp, currency in absolute units
(the interface rescales to the chosen unit). Stored values keep 10 decimal places.

## Statement figures

### D01: Revenue (version 1.0)

- Definition: `Revenue (as entered)`
- Unit: currency
- Required inputs: Revenue
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

### D02: Gross Profit (version 1.0)

- Definition: `Revenue - COGS`
- Unit: currency
- Required inputs: Revenue; COGS
- Validation and edge cases: Derived. A separately reported gross profit is compared and any difference flagged.
- Function: `gross_profit`

### D03: EBIT (version 1.0)

- Definition: `Entered EBIT, or (if selected) PBT + Interest Expense [- Other Income]`
- Unit: currency
- Required inputs: EBIT; or PBT, Interest Expense, Other Income
- Validation and edge cases: Derivation only when explicitly selected for the dataset. May be negative.
- Function: `ebit_metric`

### D04: EBITDA (version 1.0)

- Definition: `EBIT + Depreciation and Amortization`
- Unit: currency
- Required inputs: EBIT; D&A (P&L, else cash flow add-back)
- Validation and edge cases: Missing D&A in both statements: N/A. May be negative.
- Function: `ebitda_metric`

### D05: Net Income (version 1.0)

- Definition: `Net Income / Profit After Tax (total) (as entered)`
- Unit: currency
- Required inputs: Net Income / Profit After Tax (total)
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

### D06: Total Assets (version 1.0)

- Definition: `Total Assets (as entered)`
- Unit: currency
- Required inputs: Total Assets
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

### D07: Total Debt (version 1.0)

- Definition: `Short-Term Borrowings + Long-Term Borrowings + Current Portion of Long-Term Debt`
- Unit: currency
- Required inputs: Short-Term Borrowings; Long-Term Borrowings; Current Portion of Long-Term Debt
- Validation and edge cases: Missing component: N/A. Not Applicable component counts as nil. Embedded current portion is not added twice.
- Function: `total_debt_metric`

### D08: Shareholders' Equity (version 1.0)

- Definition: `Shareholders' Equity (attributable to parent) (as entered)`
- Unit: currency
- Required inputs: Shareholders' Equity (attributable to parent)
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

### D09: Operating Cash Flow (version 1.0)

- Definition: `Cash Flow from Operating Activities (as entered)`
- Unit: currency
- Required inputs: Cash Flow from Operating Activities
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

### D10: Capital Expenditure (version 1.0)

- Definition: `Capital Expenditure (as entered)`
- Unit: currency
- Required inputs: Capital Expenditure
- Validation and edge cases: Missing: N/A. Normalised to absolute currency units.
- Function: `fn`

## Liquidity

### F3: Current Ratio (version 1.0)

- Definition: `Current Assets / Current Liabilities`
- Unit: multiple
- Required inputs: Current Assets; Current Liabilities
- Validation and edge cases: Zero current liabilities: N/A.
- Function: `f3`

### F4: Quick Ratio (version 1.0)

- Definition: `(Current Assets - Inventory) / Current Liabilities`
- Unit: multiple
- Required inputs: Current Assets; Inventory; Current Liabilities
- Validation and edge cases: Zero current liabilities: N/A. Inventory Not Applicable counts as nil.
- Assumptions: Subtraction variant of the quick ratio
- Function: `f4`

### F5: Cash Ratio (version 1.0)

- Definition: `Cash and Cash Equivalents / Current Liabilities`
- Unit: multiple
- Required inputs: Cash and Cash Equivalents; Current Liabilities
- Validation and edge cases: Zero current liabilities: N/A.
- Assumptions: Marketable securities are not added to the numerator
- Function: `f5`

## Profitability

### F11: Gross Profit Margin (version 1.0)

- Definition: `(Revenue - COGS) / Revenue x 100`
- Unit: percent
- Required inputs: Revenue; COGS
- Validation and edge cases: Zero revenue: N/A.
- Function: `f11`

### F12: Operating Profit Margin (version 1.0)

- Definition: `EBIT / Revenue x 100`
- Unit: percent
- Required inputs: EBIT; Revenue
- Validation and edge cases: Zero revenue: N/A. Negative EBIT gives a negative margin.
- Function: `f12`

### F13: EBITDA Margin (version 1.0)

- Definition: `(EBIT + D&A) / Revenue x 100`
- Unit: percent
- Required inputs: EBIT; D&A; Revenue
- Validation and edge cases: Zero revenue: N/A. Missing D&A in both statements: N/A.
- Function: `f13`

### F14: Net Profit Margin (version 1.0)

- Definition: `Net Income / Revenue x 100`
- Unit: percent
- Required inputs: Net Income; Revenue
- Validation and edge cases: Zero revenue: N/A.
- Assumptions: Total net income (including non-controlling interest on a consolidated basis)
- Function: `f14`

### F15: Return on Assets (version 1.0)

- Definition: `Net Income / Average Total Assets x 100`
- Unit: percent
- Required inputs: Net Income; Opening and closing Total Assets
- Validation and edge cases: Missing opening balance: N/A. Zero average: N/A.
- Assumptions: Total net income, consistent with total assets
- Function: `f15`

### F16: Return on Equity (version 1.0)

- Definition: `Net Income / Average Shareholders' Equity x 100`
- Unit: percent
- Required inputs: Net Income (parent-attributable); Opening and closing parent equity
- Validation and edge cases: Opening, closing or average equity <= 0: N/M. Missing opening balance: N/A.
- Function: `f16`

### F17: Return on Capital Employed (version 1.0)

- Definition: `EBIT / Average Capital Employed x 100; Capital Employed = Total Assets - Current Liabilities`
- Unit: percent
- Required inputs: EBIT; Opening and closing Total Assets and Current Liabilities
- Validation and edge cases: Negative average capital employed: N/M. Zero: N/A. Missing opening balance: N/A.
- Function: `f17`

### F18: Return on Invested Capital (version 1.0)

- Definition: `NOPAT / Average Invested Capital x 100; NOPAT = EBIT x (1 - Tax Expense / Pre-Tax Income); Invested Capital = Total Debt + Total Equity - Cash`
- Unit: percent
- Required inputs: EBIT; Tax Expense; Pre-Tax Income; Opening and closing debt, total equity and cash
- Validation and edge cases: Pre-tax income <= 0: N/A (no substitute tax rate). Negative average invested capital: N/M.
- Assumptions: Financing approach to invested capital
- Function: `f18`

## Debt and solvency

### F22: Debt-to-Equity (version 1.0)

- Definition: `Total Debt / Shareholders' Equity`
- Unit: multiple
- Required inputs: Total Debt; Shareholders' Equity (parent)
- Validation and edge cases: Zero equity: N/A. Negative equity: N/M.
- Function: `f22`

### F23: Debt-to-Assets (version 1.0)

- Definition: `Total Debt / Total Assets`
- Unit: multiple
- Required inputs: Total Debt; Total Assets
- Validation and edge cases: Zero total assets: N/A.
- Function: `f23`

### F25: Interest Coverage (version 1.0)

- Definition: `EBIT / Gross Interest Expense`
- Unit: multiple
- Required inputs: EBIT; Interest Expense (gross)
- Validation and edge cases: Zero interest expense: N/A. Negative EBIT shown with warning.
- Function: `f25`

### F27: Equity Ratio (version 1.0)

- Definition: `Shareholders' Equity / Total Assets`
- Unit: multiple
- Required inputs: Shareholders' Equity (parent); Total Assets
- Validation and edge cases: Zero total assets: N/A. Negative equity shown with warning.
- Assumptions: Equity Ratio and Debt-to-Assets need not sum to 100%: debt is not total liabilities
- Function: `f27`

### F29: Cash Flow to Total Debt (version 1.0)

- Definition: `Operating Cash Flow / Total Debt`
- Unit: multiple
- Required inputs: Operating Cash Flow; Total Debt
- Validation and edge cases: Zero debt: N/A. Negative OCF shown with warning.
- Function: `f29`

## Operational efficiency

### F30: Total Asset Turnover (version 1.0)

- Definition: `Revenue / Average Total Assets`
- Unit: multiple
- Required inputs: Revenue; Opening and closing Total Assets
- Validation and edge cases: Missing opening balance: N/A. Zero average: N/A.
- Function: `f30`

### F31: Inventory Turnover (version 1.0)

- Definition: `COGS / Average Inventory`
- Unit: multiple
- Required inputs: COGS; Opening and closing Inventory
- Validation and edge cases: Zero average inventory or Not Applicable inventory: N/A.
- Function: `f31`

### F32: Receivables Turnover (version 1.0)

- Definition: `Revenue (proxy for Credit Sales) / Average Trade Receivables`
- Unit: multiple
- Required inputs: Revenue; Opening and closing Trade Receivables
- Validation and edge cases: Zero average receivables: N/A.
- Assumptions: Revenue is used as a proxy for Credit Sales; turnover may be overstated when cash sales are material
- Function: `f32`

### F33: Payables Turnover (version 1.0)

- Definition: `Credit Purchases / Average Trade Payables`
- Unit: multiple
- Required inputs: Purchases of Stock-in-Trade, or COGS and inventory; Opening and closing Trade Payables
- Validation and edge cases: Method hierarchy: reported purchases (if suitable), estimate, COGS proxy. Zero average payables: N/A.
- Function: `f33`

### F35: Days Inventory Outstanding (version 1.0)

- Definition: `(Average Inventory / COGS) x 365`
- Unit: days
- Required inputs: Opening and closing Inventory; COGS
- Validation and edge cases: Zero COGS: N/A.
- Function: `f35`

### F36: Days Sales Outstanding (version 1.0)

- Definition: `(Average Trade Receivables / Revenue) x 365`
- Unit: days
- Required inputs: Opening and closing Trade Receivables; Revenue
- Validation and edge cases: Zero revenue: N/A.
- Assumptions: Revenue is used as a proxy for Credit Sales; turnover may be overstated when cash sales are material
- Function: `f36`

### F37: Days Payables Outstanding (version 1.0)

- Definition: `(Average Trade Payables / Credit Purchases) x 365`
- Unit: days
- Required inputs: Opening and closing Trade Payables; Credit purchases (same method as F33)
- Validation and edge cases: Zero or negative purchases: N/A.
- Function: `f37`

### F34: Cash Conversion Cycle (version 1.0)

- Definition: `DIO + DSO - DPO`
- Unit: days
- Required inputs: Inputs of F35, F36 and F37
- Validation and edge cases: Any component unavailable: N/A.
- Assumptions: Revenue is used as a proxy for Credit Sales; turnover may be overstated when cash sales are material; A lower or negative cycle is not automatically better or worse
- Function: `f34`

## Growth

### F40: Revenue CAGR (version 1.0)

- Definition: `(Ending Revenue / Beginning Revenue)^(1/n) - 1`
- Unit: percent
- Required inputs: Revenue at both endpoints
- Validation and edge cases: Span under 2 years or missing value: N/A. Beginning or ending value <= 0: N/M.
- Function: `f40`

### F41: Net Income CAGR (version 1.0)

- Definition: `(Ending Net Income / Beginning Net Income)^(1/n) - 1`
- Unit: percent
- Required inputs: Net Income at both endpoints
- Validation and edge cases: Span under 2 years or missing value: N/A. Beginning or ending value <= 0: N/M.
- Assumptions: Total net income
- Function: `f41`

### F42: EPS CAGR (version 1.0)

- Definition: `(Ending EPS / Beginning EPS)^(1/n) - 1`
- Unit: percent
- Required inputs: EPS at both endpoints (company setting: diluted or basic)
- Validation and edge cases: Span under 2 years or missing value: N/A. Beginning or ending value <= 0: N/M.
- Assumptions: EPS is not adjusted for splits or bonus issues; enter restated EPS where applicable
- Function: `f42`

### F43: EBITDA CAGR (version 1.0)

- Definition: `(Ending EBITDA / Beginning EBITDA)^(1/n) - 1`
- Unit: percent
- Required inputs: EBIT and D&A at both endpoints
- Validation and edge cases: Span under 2 years or missing value: N/A. Beginning or ending value <= 0: N/M.
- Function: `f43`

## Cash flow

### FCF: Free Cash Flow (version 1.0)

- Definition: `Operating Cash Flow - Capital Expenditure`
- Unit: currency
- Required inputs: Operating Cash Flow; Capital Expenditure
- Validation and edge cases: Negative values are valid.
- Function: `fcf_metric`

### F63: Operating Cash Flow Margin (version 1.0)

- Definition: `Operating Cash Flow / Revenue x 100`
- Unit: percent
- Required inputs: Operating Cash Flow; Revenue
- Validation and edge cases: Zero revenue: N/A. Negative OCF preserved.
- Function: `f63`

### F64: Free Cash Flow Margin (version 1.0)

- Definition: `(OCF - CapEx) / Revenue x 100`
- Unit: percent
- Required inputs: Operating Cash Flow; CapEx; Revenue
- Validation and edge cases: Zero revenue: N/A. Negative FCF preserved.
- Function: `f64`

### F65: Free Cash Flow Conversion (version 1.0)

- Definition: `Free Cash Flow / Net Income`
- Unit: multiple
- Required inputs: Operating Cash Flow; CapEx; Net Income
- Validation and edge cases: Zero net income: N/A. Negative components flagged.
- Assumptions: Total net income, consistent with total operating cash flow
- Function: `f65`

### F66: CapEx to Operating Cash Flow (version 1.0)

- Definition: `Capital Expenditure / Operating Cash Flow x 100`
- Unit: percent
- Required inputs: CapEx; Operating Cash Flow
- Validation and edge cases: Zero OCF: N/A. Negative OCF shown with warning.
- Function: `f66`

### F67: OCF to Current Liabilities (version 1.1)

- Definition: `Operating Cash Flow / Average Current Liabilities`
- Unit: multiple
- Required inputs: Operating Cash Flow; Opening and closing Current Liabilities
- Validation and edge cases: Missing opening balance: N/A. Zero average: N/A.
- Assumptions: Average of opening and closing Current Liabilities (basis changed from closing in V1.1; decision D1)
- Function: `f67`

### F68: OCF to Total Assets (version 1.1)

- Definition: `Operating Cash Flow / Average Total Assets`
- Unit: multiple
- Required inputs: Operating Cash Flow; Opening and closing Total Assets
- Validation and edge cases: Missing opening balance: N/A. Zero average: N/A.
- Assumptions: Average of opening and closing Total Assets (basis changed from closing in V1.1; decision D1)
- Function: `f68`

### F69: OCF to Capital Expenditure (version 1.0)

- Definition: `Operating Cash Flow / Capital Expenditure`
- Unit: multiple
- Required inputs: Operating Cash Flow; CapEx
- Validation and edge cases: Zero CapEx: N/A. Negative OCF preserved.
- Function: `f69`

## Valuation

### F47: Price-to-Earnings (version 1.0)

- Definition: `Market Capitalization / Net Income`
- Unit: multiple
- Required inputs: Market Capitalization; Net Income (parent-attributable)
- Validation and edge cases: Net income <= 0: N/A.
- Function: `f47`

### F48: Forward P/E (version 1.0)

- Definition: `Current Share Price / Expected EPS`
- Unit: multiple
- Required inputs: Share Price; Expected EPS (estimate)
- Validation and edge cases: Expected EPS <= 0: N/A.
- Assumptions: Expected EPS is an external estimate or user projection, NOT reported historical data
- Function: `f48`

### F49: Price-to-Book (version 1.0)

- Definition: `Market Capitalization / Shareholders' Equity`
- Unit: multiple
- Required inputs: Market Capitalization; Shareholders' Equity (parent)
- Validation and edge cases: Equity <= 0: N/A.
- Function: `f49`

### F50: Enterprise Value (version 1.0)

- Definition: `Market Cap + Total Debt + Preferred Equity + Minority Interest - Cash and Cash Equivalents`
- Unit: currency
- Required inputs: Market Capitalization; Total Debt; Preference capital; Minority interest; Cash
- Validation and edge cases: Missing component: N/A. Negative EV shown with warning.
- Function: `f50`

### F51: EV/EBITDA (version 1.0)

- Definition: `Enterprise Value / EBITDA`
- Unit: multiple
- Required inputs: Enterprise Value components; EBITDA
- Validation and edge cases: EBITDA <= 0: N/A.
- Function: `f51`

### F55: Earnings Yield (version 1.0)

- Definition: `Net Income / Market Capitalization x 100`
- Unit: percent
- Required inputs: Net Income (parent-attributable); Market Capitalization
- Validation and edge cases: Zero market cap: N/A. Negative earnings give a negative yield with a warning.
- Function: `f55`
