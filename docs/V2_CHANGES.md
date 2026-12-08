# V2 change record

Engine 2.0.0. Database migration 0004 (three company settings, defaults reproduce V1.1 behaviour). Existing companies keep
their data and results; the migration is tested in both directions.

**Scope delivered:** V2.0 in full (2.0.1 to 2.0.7), and from V2.1 the formulas that the Build Plan defines well enough to
build faithfully (F8, F9, F10 alias, F19, F76 to F79). **Not delivered:** the V2.1 formulas the plan names only by number, and
the optional V2.2 governance module. See "Not built" below. Please read that section before relying on this as "V2 done".

## Requirements and where they are tested

| ID | What was built | Main tests |
|---|---|---|
| 2.0.1 | `ALTMAN_Z2` (Z'', non-manufacturers) and `ALTMAN_Z` (original, listed manufacturers, needs entered market cap, valuation year only). Gating reads the manufacturer flag and listing status from the profile; blank is never inferred. Variant name shown on every result. Zone names are Altman's published ones only; a value exactly on a boundary is grey (the published inequalities are strict). Z' for private manufacturers is not built (D6) | `test_v2_scores.py`: hand-worked values, all nine flag/listing combinations, nine boundary values, missing input, zero denominators, market-year rule |
| 2.0.2 | `PIOTROSKI_F`: nine signals, each pass, fail or not evaluable with the inputs behind it. If any cannot be evaluated the result reads "n pass, x of 9 evaluable"; missing signals are never counted as fails. Share signal driven by shares outstanding. Raw 0 to 9 with extremes noted (D5) | FY2025 signal by signal, FY2024, FY2023 (three signals not evaluable), 9 of 9, 0 of 9, explicit opening balance, one missing input, no signal evaluable |
| 2.0.3 | `BENEISH_M`: eight indices and the score. TATA uses total net income as a documented proxy for income from continuing operations (assumption and warning on every result). Raw score only; an optional owner-set cutoff (`BENEISH_CUTOFF`) is displayed as the owner's setting, not a finding (D4) | all eight indices and M by hand, cutoff on and off, each index unavailable, zero denominators, no prior year |
| 2.0.4 | F8 Sloan accruals (cash-flow approach), F9 OCF to net income. F10 is an alias of F8 (`ALIASES`), not a second metric and not in the registry | `test_v2_formulas.py` |
| 2.0.5 | `DUPONT_3` and `DUPONT_5` from ONE stored average of total assets and parent equity per company-year (`stored_average`). Factors are exact fractions: their product equals net income over average equity with residual exactly zero, and equals F16 to ten places. Asset turnover equals F30 | zero-residual test for both forms and three years, rebuilt from raw figures, stored-average identity, explicit opening balance, N/M parity with F16 |
| 2.0.6 | Banks, NBFCs and insurers: every score and every new ratio is withheld (reason `UNSUPPORTED_INDUSTRY`), as the existing ratios are | engine and API tests, three industry classes |
| 2.0.7 | Score panels (Analysis, "Scores and DuPont" tab; report sections 6 and 12; PDF) show components, weights, contributions, signal inputs, reconciliation and a plain-language "What moved" account against the prior year. No colour verdicts, no blended number, no band labels | driver tests, vocabulary test (no composite, strong, weak, fraud and similar words), browser check |
| V2.1 | F19 Incremental ROIC: window per company (D7), low-confidence flag when invested capital falls, or falls below an optional user threshold; N/A when the change is zero. F76 to F79: share-count change, payout, retention, Higgins sustainable growth. F77 to F79 are N/A when net income is zero or negative; F79 is N/M if closing equity or `1 - b x ROE` is not positive | `test_v2_formulas.py` (50 tests) |
| D8 | `roic_loss_treatment`: `na` (default, V1 behaviour) or `no_tax` (NOPAT = EBIT, no tax applied, stated in the assumptions and warnings; no statutory rate is ever assumed). Applies to F18 and F19 | default unchanged, setting applied, F19 follows the setting |

## Golden-file comparison (the eight fictional samples, V1.1 against V2)

Every result for all nine company and basis sets was dumped from the V1.1 code and from V2 and compared field by field,
including the full calculation trace (volatile entry timestamps excluded).

| Difference | Count | Explanation |
|---|---|---|
| Existing results compared | 1,686 | |
| Existing results that differ in any field | **0** | Nothing that existed before moved |
| Risk warnings, "could not be evaluated" rows | identical | |
| New result rows | 266 | F8 (28 ok), F9 (37), F19 (9), F76 (29), F77 to F79 (30 each); the rest N/A with a reason |

The Titan report was not regenerated (the Titan file was not supplied).

## Verification performed

- Backend suite: **1,050 passed** (895 before; +50 formula tests, +82 score tests, +23 API tests). Frontend type check and build clean.
- 25 deliberate defects inserted one at a time (coefficients, zone boundaries, signal directions and strictness, gating, NI <= 0 guards, Higgins denominator, sign of accruals, DuPont chain, opening-equity guard and others). 22 were caught at once; 2 exposed real gaps (P4 at equality, DuPont with only the opening equity non-positive), now covered and caught; 1 was an equivalent mutant (unreachable code).
- Invariant tests: scaling money by 1,000 changes no ratio or score (all new formulas and all six scores); DuPont residual exactly zero; DuPont equals F16 and F30.
- Browser check of the Scores tab, the PDF section and layout on listed-manufacturer and non-manufacturer samples; no console errors.
- Migration 0004 tested from 0003 and back.

## Not built, and why

| Item | Reason |
|---|---|
| F24, F28, F38, F39, F44 to F46, F52 to F54, F56, F57, F61, F62 | The Build Plan names these only by number. The Methodology Document V2.0 was not supplied, so their definitions are unknown. Guessing a formula under a methodology ID would put a wrong definition in front of an analyst. Send the methodology's formula table and they can be added to the same test matrix |
| V2.2 governance module (F70 to F75: promoter holding, pledging, institutional holding, related-party and KMP totals, auditor opinion) | Optional module in the plan; it needs its own quarterly data model, migration, entry screen and audit trail, and is better built as its own step than rushed beside the scores |
| Altman Z' (private manufacturers) | Owner decision D6 pending; the plan says only if the owner puts that segment in scope. A private manufacturer gets neither Z nor Z'', with the reason shown |
| Independent spreadsheet reconciliation (definition of done 2); analyst walk-through of a real filing (5); Titan golden file | Need your analysts and the Titan data. The hand-worked literal tests are a substitute for unit checks, not for these |

## Owner decisions

See DECISIONS.md, section "V2". D4 to D8 are recorded as pending with the conservative option built. New builder choices
B1 to B9 in the same section need your review.
