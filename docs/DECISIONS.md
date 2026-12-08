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
| 20 | Accounting cross-checks (**changed in the QA remediation**) | Balance sheet, gross profit and PBT - tax = net income warn when the difference exceeds the SMALLER of 1 reporting unit and 0.5% of the reference figure, so rounding is tolerated on large figures but a gap that is large relative to a small company or a large unit is not hidden. Never blocks | `crosschecks.py`, `config.py` |
| 21 | Percentage change from zero or a negative base | N/M | `history.compare` |
| 22 | Access model | One organisation: all users see all companies | `security.py` |
| 23 | Archive instead of delete | Companies and financial years are archived (hidden, restorable), never removed. Only admins can archive, restore or retire market data. Versions, snapshots and uploads are kept. Archived records are visible to admins only | `routers/companies.py`, `statements.py` |
| 24 | EBIT cross-check | Entered EBIT is compared with PBT + finance costs (less Other Income according to the declared treatment). Flagged only above 2% (at least 1 unit). The entered figure is always used as entered | `crosschecks.ebit_check` |
| 25 | Market data cross-checks | Market cap against price x shares outstanding at the period end: flagged above 10% (deliberately loose, since share counts change between dates; the aim is to catch unit mistakes, which are factors of 10 or more). EPS x weighted shares against net income: flagged above 5% plus the rounding implied by the digits typed. Units (absolute, lakhs, crores, millions, billions, thousands) and share-count units are normalised first. Different currencies: not checked (information note). Warnings only; nothing is overwritten | `crosschecks.py` |
| 26 | Tamper evidence | Every financial-year version and analysis snapshot has a SHA-256 content hash; audit entries form a hash chain. `verify-integrity` and `/api/integrity` report altered or missing records. This detects edits made outside the application; it does NOT prevent them, and removal of the newest audit entries is undetectable unless the latest hash is recorded elsewhere | `integrity.py`, `services/integrity_check.py` |
| 27 | Tolerance values | All defaults in rows 20, 24 and 25 are working choices, not accounting standards. Change them in `backend/.env` (see `.env.example`). Please confirm or replace them | `config.py` |

## Equity basis: parent-only versus including minority interest (decision #28, NOT changed)

Current method (unchanged): consolidated analysis uses equity attributable to the parent, and net income attributable
to the parent where a ratio needs earnings on the same basis. Return on invested capital is the exception: it uses
total equity (parent + minority interest).

| Ratio | Current numerator / denominator | If minority interest were included |
|---|---|---|
| Return on equity (F16) | parent net income / parent equity | Would need total net income / total equity (consistent pair) |
| Debt-to-equity (F22, risk R05) | total debt / parent equity | Lower (denominator larger) |
| Equity ratio (F27) | parent equity / total assets | Higher |
| Price-to-book (F49) | market cap / parent equity | Market cap is the parent's shares only, so parent equity is the matching figure; including minority interest would overstate equity per share |
| Negative-equity rule (R03, F16, F22) | parent equity | Could differ in sign if minority interest is large |
| ROIC (F18) | already uses total equity | no change |

Measured impact on the 8 fictional samples (analysis only, nothing changed): 32 consolidated company-years, 10 with any
minority interest, the largest share being 6.3% of total equity. For those years D/E would fall by at most about 0.13
(for example 2.789 to 2.658), the equity ratio would rise by about 0.01 to 0.03, and ROE would move by about 1.5 or less
percentage points. For a real group with a large minority interest (20% or more of equity) the differences would be
material, so this matters more for real filings than for the samples.

Alternative, for your decision: report both (parent-based and total-based) side by side for F22, F27 and F16 and let the
analyst choose per company. V1 keeps the current method until you approve a change.


## V1.1 decisions (owner decisions D1 to D3 from the Build Plan)

The Build Plan asks for owner decisions to be recorded before the related code is written. None of D1 to D3 has been
answered, so the **suggested starting point** from the plan is built and recorded here as *pending owner confirmation*.
Each one is a one-place change, listed under "Where to change".

| ID | Question | Built in V1.1 (pending your confirmation) | Where to change |
|---|---|---|---|
| D1 | F67 and F68 basis | **(a) Average balances**, as the methodology specifies, consistent with F15 to F18. The basis is stated in each result's definition and assumptions. A year with no opening balance (no prior year and no explicit opening balance) is **N/A**; the closing balance is never substituted. Formula version 1.0 to 1.1 | `formulas._ocf_over_average`, F67, F68 |
| D2 | Customer deposit schemes and similar items | **Separate disclosure, excluded from Total Debt** (same logic as leases). Six lines are captured (customer advances, deposit schemes current and non-current, gold on lease presented outside borrowings, other financial liabilities current and non-current). They are shown as separate lines **with no total**, because a total would imply they are debt. They enter no ratio | `disclosures.py`, `fields.py`, Total Debt assumption in `context.py` |
| D3 | Consolidated equity basis (app decision #28) | **Unchanged: parent-only.** D3 is listed in the plan as blocking 1.1.4, but F67 and F68 use Current Liabilities and Total Assets and do not depend on the equity basis, so 1.1.4 was built without it. The minority-interest alternative is still described under decision #28 above | decision #28 |

### Choices the builder made inside V1.1 (please review)

| # | Choice | Reason |
|---|---|---|
| V1 | **Operating margin stays under R11.** R07 is split into gross margin, EBITDA margin, net margin, ROA and ROE (`R07.GM`, `R07.EBITDA`, `R07.NM`, `R07.ROA`, `R07.ROE`). Operating margin is evaluated with the rest and shown in each R07 movements table, labelled "reported under R11", but not reported a second time | R11 already exists, carries the optional company threshold and the revenue context, and reporting the same decline twice would be noise |
| V2 | A profitability decline is reported **however small**, with no threshold | Consistent with decision #13 (no invented thresholds) |
| V3 | Every R07 indicator carries a table of **all six** measures for the same period: declined, improved, unchanged, or could not be evaluated (with the reason). The detected text names them too | Requirement 1.1.1: a decline must be listed with the measures that improved |
| V4 | "Could not be evaluated" rows are merged by **rule and distinct reason**. A reason that names only the row's own year (for example "(FY2025)") is shown as "(that year)" when years are merged | Requirement 1.1.2 |
| V5 | **"None issued, confirmed by user"** writes a reported zero as a new version (or attaches the confirmation to an existing reported zero), stores who and when in a separate `field_confirmations` table, writes an audit entry and a snapshot. It is refused if a non-zero amount is recorded, and never inferred. A later version keeps the confirmation only while the confirmed value is unchanged. The confirmation is not part of the version content hash; it is covered by the audit chain | Requirement 1.1.3; keeps the stored figure a plain reported value |
| V6 | A field marked **Not applicable** still counts as nil in EV (existing decision #7). Only a blank (Missing) keeps EV at N/A until confirmed | Unchanged existing behaviour; the confirmation action is the way to turn Missing into a confirmed zero |
| V7 | Optional **disclosure fields are not listed as "missing data"**; they have their own section, where "Not recorded" is shown | Otherwise every company without these items would carry eight permanent missing-data entries |
| V8 | Current-liabilities reconciliation counts a line only if recorded (or marked Not applicable = nil). The remainder tolerance is the existing accounting-identity tolerance (decision #20). If the current portion of long-term debt is declared as inside Long-Term Borrowings it cannot be separated, and the report says so | Missing is never zero |
| V9 | The **sub-industry list** is a working, editable list in `classification.py`, not an official taxonomy. Segment shares are percentages of revenue between 0 and 100, may total less than 100 and never more, and are never padded | Requirement 1.1.6 asks for a controlled list; the owner should replace it with the list they want to use |
| V10 | **Business description** reuses the existing company description field | Avoids two fields with the same meaning |
| V11 | The PDF prints **no email by default**. `prepared_by` (a name, up to 120 characters) and `include_email` are query options; the Report screen offers both. The audit entry for an export records whether the email was printed | Requirement 1.1.7 |

## Cross-reference: app decisions and the methodology's 14 decisions (requirement 1.1.9)

**This table is incomplete, and the gap is deliberate.** The Methodology Document V2.0 was not supplied with this build,
so the methodology's decision numbers could not be read. Only three are identified, and only because the Build Plan names
them. Please complete the second column from the methodology document; nothing was guessed.

| App # | App decision | Methodology # | Status |
|---|---|---|---|
| 1 | Total Equity in ROIC | to complete | |
| 2 | Preference capital | to complete | |
| 3 | Which net income | to complete | |
| 4 | Current maturities inside borrowings | to complete | |
| 5 | EBIT and Other Income | to complete | |
| 6 | Explicit opening balance versus prior-year closing | to complete | |
| 7 | "Not applicable" inputs | to complete | |
| 8 | Negative denominators not covered by the spec | to complete | |
| 9 | Effective tax rate outside 0 to 100% | to complete | |
| 10 | Negative earnings yield | to complete | |
| 11 | EPS for CAGR | to complete | |
| 12 | Net income consistently exceeds OCF | to complete | |
| 13 | "Significant" operating-margin deterioration | to complete | |
| 14 | Improving / deteriorating readings | to complete | |
| 15 | As originally reported | to complete | |
| 16 | Banks, NBFCs, insurers | to complete | |
| 17 | Credit purchases | to complete | |
| 18 | Valuation period | to complete | |
| 19 | Year labelling | to complete | |
| 20 | Accounting cross-checks | to complete | |
| 21 | Percentage change from zero or negative base | to complete | |
| 22 | Access model | not a methodology decision | |
| 23 | Archive instead of delete | not a methodology decision | |
| 24 | EBIT cross-check | to complete | |
| 25 | Market data cross-checks | to complete | |
| 26 | Tamper evidence | not a methodology decision | |
| 27 | Tolerance values | to complete | |
| 28 | Equity basis | to complete | Owner decision D3 |

Methodology decisions named in the Build Plan with no matching app number yet:

| Methodology # | Subject (from the Build Plan) | App position |
|---|---|---|
| 10 | PEG growth basis | PEG is not built (V5). Owner decision at V5 |
| 12 | DSCR (F26) | Not built; stays excluded unless the owner reverses it |
| 14 | ROIC when pre-tax income is zero or negative | F18 returns N/A today (tested). Owner decision D8 in V2 |

The app-side topics in the first two columns were copied from the decisions table at the top of this document.


## V2 decisions and builder choices

Owner decisions named in the Build Plan for V2. None has been decided; each is built as the plan's conservative option.

| # | Decision | Built as | Where to change |
|---|---|---|---|
| D4 | Beneish cutoff | No default. Raw score only. If the owner sets `BENEISH_CUTOFF`, the panel states whether the score is above that cutoff and labels it the owner's setting | `config.py`, `scores.beneish` |
| D5 | Piotroski presentation | Raw 0 to 9 with the extremes noted; no three-band labels. Fewer than nine evaluable signals reads "n pass, x of 9 evaluable" | `scores.piotroski` |
| D6 | Altman Z' for private manufacturers | Out of scope. A private manufacturer shows N/A for both Z and Z'', with the reason | `scores.gate` |
| D7 | Incremental ROIC window | Per-company setting; 3 years is a starting value, not a decision. Optional low-confidence threshold: none unless the user enters one | company settings |
| D8 | ROIC when pre-tax income is zero or negative | Setting `na` (default, V1 behaviour) or `no_tax` (NOPAT = EBIT, no tax applied) | company settings |

Builder choices that were not in the plan and need your review (each is a one-place change):

| # | Choice | Why it matters |
|---|---|---|
| B1 | Formula IDs F76 to F79 were assigned to share-count change, payout, retention and Higgins sustainable growth, from the plan's description. The methodology document was not available to confirm them | If the methodology numbers them differently, rename in `formulas.py` |
| B2 | Altman book equity (X4 of Z'') is parent-attributable equity, consistent with decision #28; minority interest is not added | Matters only for companies with large minority interest. D3 (equity basis) would change it |
| B3 | A private manufacturer is NOT given Z'' (the plan lists Z'' for "non-manufacturers and non-public firms" but Z' for private manufacturers, which are out of scope). Z'' is therefore limited to non-manufacturers | Reading of an ambiguity in requirement 2.0.1 |
| B4 | Piotroski ROA, asset turnover and leverage follow the published definitions (opening or average total assets), so P3, P5 and P9 need an opening balance for last year as well as this year. The plan's "two years required" is therefore three balance sheets for a full nine signals | Fewer evaluable signals in a short history; never scored as fails |
| B5 | Piotroski leverage uses Long-Term Borrowings; share signal passes when the share count did not increase (splits and bonus issues are not adjusted, warned) | |
| B6 | Beneish DEPI uses depreciation and amortisation; AQI treats current assets plus net PP&E as the hard assets | Documented in each result's assumptions |
| B7 | DuPont uses parent-attributable net income and parent equity so it equals F16 exactly; on a consolidated basis the net margin therefore differs from F14, and the tax burden absorbs minority interest | Stated in the result's assumptions |
| B8 | F19 uses closing invested capital in years t and t-n: (NOPAT[t] - NOPAT[t-n]) / (IC[t] - IC[t-n]) | The methodology may specify a lagged denominator |
| B9 | F79 uses the Higgins form with ROE on closing equity; F8 uses the cash-flow approach to accruals | Both stated in the assumptions |

Score coefficients and zone boundaries are as published (Altman Z'' 6.56, 3.26, 6.72, 1.05 and 1.10 / 2.60; Altman Z 1.2, 1.4, 3.3, 0.6,
1.0 and 1.81 / 2.99; Beneish eight-variable model). They were entered from the published models and verified by hand-worked
tests that use the same coefficients, so the tests do not independently prove the coefficients: please check them
against the papers.

Cross-reference (methodology decisions named for V2 in the Build Plan): 8 (Altman variants), 14 (ROIC under pre-tax loss, D8)
are covered above. Other methodology numbers could not be mapped without the document.
