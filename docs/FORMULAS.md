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
- Validation and edge cases: Pre-tax income <= 0: N/A by default (no substitute tax rate); optional company setting applies no tax. Negative average invested capital: N/M.
- Assumptions: Financing approach to invested capital
- Function: `f18`

### F19: Incremental ROIC (version 1.0)

- Definition: `(NOPAT[t] - NOPAT[t-n]) / (Invested Capital[t] - Invested Capital[t-n]) x 100, n = window set per company (decision D7, pending; default 3 years)`
- Unit: percent
- Required inputs: EBIT, Tax Expense, Pre-Tax Income, debt, total equity and cash in years t and t-n
- Validation and edge cases: Year t-n missing: N/A. Change in invested capital zero: N/A. Change in invested capital negative or below the optional company threshold: calculated and flagged low confidence. Pre-tax income <= 0 in either year follows the F18 setting.
- Assumptions: Invested capital is the closing balance of each year (financing approach, as F18); NOPAT is built as in F18, using each year's own effective tax rate
- Function: `f19`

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

## Earnings quality (V2)

### F8: Sloan Accruals Ratio (version 1.0)

- Definition: `(Net Income - Operating Cash Flow) / Average Total Assets x 100`
- Unit: percent
- Required inputs: Net Income; Operating Cash Flow; Opening and closing Total Assets
- Validation and edge cases: Missing opening balance: N/A. Zero average total assets: N/A. Positive means earnings exceed operating cash flow.
- Assumptions: Cash flow approach to accruals (net income less operating cash flow); the balance-sheet approach is not used; Total net income, consistent with total assets and total operating cash flow
- Function: `f8`

### F9: Operating Cash Flow to Net Income (version 1.0)

- Definition: `Operating Cash Flow / Net Income`
- Unit: multiple
- Required inputs: Operating Cash Flow; Net Income
- Validation and edge cases: Zero net income: N/A. Negative components flagged.
- Assumptions: Total net income, consistent with total operating cash flow
- Function: `f9`

## Shares and payout (V2)

### F76: Change in Shares Outstanding (version 1.0)

- Definition: `(Shares Outstanding[t] - Shares Outstanding[t-1]) / Shares Outstanding[t-1] x 100`
- Unit: percent
- Required inputs: Total Shares Outstanding, closing, this year and the prior year
- Validation and edge cases: Prior year missing or zero: N/A. Not adjusted for splits or bonus issues.
- Assumptions: Splits and bonus issues change the share count without raising capital and are not adjusted
- Function: `f76`

### F77: Dividend Payout Ratio (version 1.0)

- Definition: `Dividends Paid / Net Income (parent) x 100`
- Unit: percent
- Required inputs: Dividends Paid; Net Income (parent-attributable)
- Validation and edge cases: Net income <= 0: N/A.
- Function: `f77`

### F78: Retention Ratio (version 1.0)

- Definition: `(Net Income - Dividends Paid) / Net Income x 100`
- Unit: percent
- Required inputs: Dividends Paid; Net Income (parent-attributable)
- Validation and edge cases: Net income <= 0: N/A. Negative when dividends exceed net income (warned).
- Function: `f78`

### F79: Sustainable Growth Rate (Higgins) (version 1.0)

- Definition: `b x ROE / (1 - b x ROE); b = retention ratio; ROE = Net Income (parent) / CLOSING Shareholders' Equity`
- Unit: percent
- Required inputs: Net Income (parent-attributable); Dividends Paid; Closing parent equity
- Validation and edge cases: Net income <= 0: N/A. Closing equity <= 0 or 1 - b x ROE <= 0: N/M.
- Assumptions: Higgins form: ROE is measured on closing equity, so b x ROE / (1 - b x ROE) equals retained earnings divided by OPENING equity when retained earnings are the only change in equity; This ROE uses closing equity and therefore differs from F16, which uses average equity; Growth is the rate at which equity grows from retention alone; it is not a forecast
- Function: `f79`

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

## Aliases

- `F10` is an alias of `F8`: asking for F10 returns the F8 result. It is not a second metric.

## Scores and decompositions (V2.0)

Each result carries the same trace as a formula (inputs, steps, assumptions, warnings, version), plus its components, signals, zone (Altman only) and a plain-language account of what moved since the previous year. There is no composite or blended score and no verdict colour.

### ALTMAN_Z2: Altman Z''-Score (version 1.0)

- Variant: Non-manufacturers and non-public firms (Altman Z'')
- Definition: `Z'' = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4; X1 = (Current Assets - Current Liabilities) / Total Assets; X2 = Retained Earnings / Total Assets; X3 = EBIT / Total Assets; X4 = Shareholders' Equity / Total Liabilities`
- Required inputs: Current Assets; Current Liabilities; Total Assets; Retained Earnings; EBIT; Total Liabilities; Shareholders' Equity (parent)
- Validation and edge cases: Any input missing or a zero denominator: N/A. Zones: above 2.60 safe, 1.10 to 2.60 grey, below 1.10 distress (a value exactly on a boundary is grey). Withheld for banks, NBFCs and insurers.
- Source: Altman's published Z''-score; coefficients and zone boundaries as published. Confirm against the source before relying on them.
- Assumptions: Year-end balances are used, as in the published model; Book equity is shareholders' equity attributable to the parent (app decision #28); minority interest is not added; Altman's own zone names are used; no other label is applied
- Function: `altman_z2`

### ALTMAN_Z: Altman Z-Score (version 1.0)

- Variant: Public manufacturers (original Altman Z)
- Definition: `Z = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 1.0 X5; X1..X3 as Z''; X4 = Market Capitalization / Total Liabilities; X5 = Revenue / Total Assets`
- Required inputs: Current Assets; Current Liabilities; Total Assets; Retained Earnings; EBIT; Total Liabilities; Revenue; Market Capitalization
- Validation and edge cases: Needs market capitalisation (entered, never derived); applies to the valuation year only. Any input missing or a zero denominator: N/A. Zones: above 2.99 safe, 1.81 to 2.99 grey, below 1.81 distress (a value exactly on a boundary is grey).
- Source: Altman's original published Z-score (1968); coefficients and zone boundaries as published. Confirm against the source before relying on them.
- Assumptions: Year-end balances are used, as in the published model; Market capitalisation is the single dated figure entered by the user, combined with annual figures; Altman's own zone names are used; no other label is applied
- Function: `altman_z`

### PIOTROSKI_F: Piotroski F-Score (version 1.0)

- Variant: Nine signals, raw count 0 to 9
- Definition: `Number of the nine published signals that pass: P1 ROA > 0 (sign of net income); P2 CFO > 0; P3 ROA[t] > ROA[t-1], ROA = Net Income / opening Total Assets; P4 CFO > Net Income (same scaling as ROA); P5 Long-Term Borrowings / average Total Assets lower than last year; P6 Current Ratio[t] > Current Ratio[t-1]; P7 Shares Outstanding[t] <= Shares Outstanding[t-1]; P8 Gross Margin[t] > Gross Margin[t-1]; P9 Revenue / opening Total Assets higher than last year`
- Required inputs: Net Income; Operating Cash Flow; Total Assets (opening and closing, this year and last); Long-Term Borrowings; Current Assets and Liabilities (two years); Total Shares Outstanding (two years); Revenue and COGS (two years)
- Validation and edge cases: Each signal is pass, fail or not evaluable. A signal that cannot be evaluated is never scored as a fail: the result then reads 'x of 9 evaluable'. All nine not evaluable: N/A. Two financial years are needed; signals P3, P5 and P9 also need an opening balance for last year.
- Source: Piotroski (2000), Journal of Accounting Research. Raw 0 to 9 only; the popular three-band labels are not used (decision D5, pending).
- Assumptions: No band labels are applied: the count is shown with the inputs behind each signal
- Function: `piotroski`

### BENEISH_M: Beneish M-Score (version 1.0)

- Variant: Eight-variable model
- Definition: `M = -4.84 + 0.920 DSRI + 0.528 GMI + 0.404 AQI + 0.892 SGI + 0.115 DEPI - 0.172 SGAI + 4.679 TATA - 0.327 LVGI`
- Required inputs: Trade Receivables, Revenue, COGS, Current Assets, Net PP&E, Total Assets, D&A, SG&A, Current Liabilities, Long-Term Borrowings (this year and last); Net Income and Operating Cash Flow (this year)
- Validation and edge cases: Any of the eight indices unavailable (missing input, zero denominator, no prior year): N/A, with each reason. The raw score is shown without a verdict until the owner sets a cutoff (decision D4).
- Source: Beneish (1999), Financial Analysts Journal. Coefficients as published; not re-estimated for this market or sector.
- Assumptions: TATA uses total net income as a documented proxy for income from continuing operations: the application has no continuing-operations field, so one-off and discontinued items are not removed; DEPI uses depreciation and amortisation (P&L, else the cash flow add-back) where the model uses depreciation; AQI treats current assets and net PP&E as the 'hard' assets; other long-term investments are not separated
- Function: `beneish`

### DUPONT_3: DuPont analysis, three-factor (version 1.0)

- Variant: Net margin x asset turnover x equity multiplier
- Definition: `ROE = (Net Income / Revenue) x (Revenue / Average Total Assets) x (Average Total Assets / Average Shareholders' Equity); Net Income and equity are parent-attributable, as in F16`
- Required inputs: Net Income (parent-attributable); Revenue; Opening and closing Total Assets; Opening and closing parent equity
- Validation and edge cases: Missing input or opening balance: N/A. Zero revenue or non-positive average assets: N/A. Opening or closing equity <= 0: N/M (as F16). The factors multiply exactly to Net Income / Average Equity (the residual is shown as zero).
- Source: DuPont identity. Reconciles to F16 by construction; asset turnover equals F30.
- Assumptions: Net margin here is parent-attributable net income over revenue; on a consolidated basis with minority interest it differs from F14, which uses total net income; The averages of total assets and equity are computed once per company-year and shared by every factor
- Function: `dupont3`

### DUPONT_5: DuPont analysis, five-factor (version 1.0)

- Variant: Tax burden x interest burden x EBIT margin x asset turnover x equity multiplier
- Definition: `ROE = (Net Income / PBT) x (PBT / EBIT) x (EBIT / Revenue) x (Revenue / Average Total Assets) x (Average Total Assets / Average Shareholders' Equity)`
- Required inputs: Net Income (parent-attributable); Pre-Tax Income; EBIT; Revenue; Opening and closing Total Assets; Opening and closing parent equity
- Validation and edge cases: Missing input or opening balance: N/A. Zero pre-tax income, EBIT, revenue or non-positive average assets: N/A. Opening or closing equity <= 0: N/M. The five factors multiply exactly to Net Income / Average Equity.
- Source: DuPont identity (five-factor extension). The factors multiply to the same ROE as the three-factor form and F16.
- Assumptions: On a consolidated basis the tax burden is parent-attributable net income over total pre-tax income, so it also absorbs minority interest; EBIT follows the dataset's declared EBIT method (see D03); The averages of total assets and equity are computed once per company-year and shared by every factor
- Function: `dupont5`
