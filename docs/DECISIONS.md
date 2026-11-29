# Methodology decisions awaiting your approval

The specification left these open. Each has a working default, shown in the interface or trace. Please confirm or
change them before relying on the results.

| # | Question | V1 behaviour | Where to change |
|---|---|---|---|
| 1 | "Total Equity" in ROIC | Reported total equity if entered; otherwise parent equity + minority interest | `context.total_equity` |
| 2 | Preference capital | Parent equity includes preference capital the filing classifies as equity. The separate field is added in EV, so it must exclude preference shares already counted in borrowings. ROE and P/B are flagged, not adjusted | field help, F16, F49, F50 |
| 3 | Which net income | Total: F14, F15, F41, F65. Parent-attributable: ROE, P/E, earnings yield. Consolidated data never falls back from parent to total unless both parent income and minority interest are marked Not applicable | `formulas.py` |
| 4 | Current maturities already inside borrowings (common in Indian Schedule III filings) | Declared per dataset; the current portion is then not added again | "Debt presentation" |
| 5 | EBIT and Other Income | Entered EBIT with a declared treatment (warning if included or not stated), or an explicitly selected derivation: PBT + interest, optionally less Other Income | "EBIT method" |
| 6 | Explicit opening balance and prior-year closing both exist | Explicit entry wins, with a warning if they differ | `context.balance_source` |
| 7 | "Not applicable" inputs | Counted as nil only for debt components, minority interest, preference capital, and inventory in the quick ratio. Elsewhere N/A. So inventory turnover, DIO and cash conversion cycle are N/A for businesses without inventory | `fields.py`, `formulas.py` |
| 8 | Negative denominators not covered by the spec | Debt-to-equity with negative equity: N/M. Negative average capital in ROCE/ROIC: N/M. ROE with opening or closing equity at or below zero: N/M | `formulas.py` |
| 9 | Effective tax rate below 0% or above 100% | Calculated and flagged (not capped). Net tax credits may be entered as negative tax expense | F18 |
| 10 | Negative earnings yield | Shown with a warning (it is a yield, not a multiple). P/E, forward P/E (expected EPS <= 0), P/B and EV/EBITDA are N/A | F55 |
| 11 | EPS for CAGR | Diluted by default; per-company setting. No split or bonus adjustment | company settings |
| 12 | "Net income consistently exceeds OCF" | At least 2 consecutive years; per-company setting | company settings |
| 13 | "Significant" operating-margin deterioration | No threshold: every decline is described. An optional company threshold is labelled as a user setting | company settings |
| 14 | "Improving / deteriorating" versus "increases are not always good" (these pull against each other) | A reading only for current ratio, profitability ratios, debt-to-equity and interest coverage, following the spec's own risk wording. All else is "context-dependent" | `history.py` |
| 15 | "As originally reported" | Latest version saved before the first one marked restated; a year with only restated data is excluded with a notice. A typo fix must therefore not be marked "restated" | `datasets.select_version` |
| 16 | Banks, NBFCs, insurers | Ratios and most risk rules are withheld (not merely warned); statement figures remain | `formulas.INDUSTRY_BLOCKED` |
| 17 | Credit purchases | Reported stock-in-trade purchases only if you mark them suitable (default No: for manufacturers they omit raw materials). Otherwise estimate, then COGS proxy | dataset declaration |
| 18 | Valuation period | Latest selected year ended by the market date (else latest selected), selectable. Annual, not trailing twelve months. Market cap is entered, never derived | analysis screen |
| 19 | Year labelling | A financial year is named for the calendar year in which it ends (FY2025 = year to 31 Mar 2025 for a March year-end) | validation |
| 20 | Accounting cross-checks | Differences over one reporting unit (balance sheet, gross profit, PBT - tax) warn but do not block | `validation.py` |
| 21 | Percentage change from zero or a negative base | N/M | `history.compare` |
| 22 | Access model | One organisation: all users see all companies | `security.py` |
