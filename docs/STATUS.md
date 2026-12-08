# Status

## Completed
| Area | Included |
|---|---|
| A Companies | Add, edit, archive/restore (admin only, typed confirmation), list, search, industry and sector filters, company dashboard |
| B Statements | Balance sheet, P&L and cash flow forms; opening balances; value statuses; units; metadata; versions; any number of years |
| C Import | CSV and XLSX, template, explicit mapping, preview, row errors, confirmation, atomic save |
| Engine | F3-F5, F11-F18, F22, F23, F25, F27, F29-F37, F40-F43, F47-F51, F55, F63-F69, FCF; statement figures |
| Traceability | Formula, version, inputs, sources, steps, assumptions, warnings for every value |
| Risk | All 11 conditions in the specification, with figures, years, rationale, limitations, sources |
| History | Year comparison, period selection, % change, CAGR, trend charts, restatement change reports, as-originally-reported view |
| Reports | 15-section on-screen report, print layout, PDF with calculation appendix |
| UI | Dashboard and the requested navigation; narrow-screen layout |
| Security | Sign-in, roles, protected routes, upload handling (see ARCHITECTURE.md); audit log of sign-ins, password and role changes, deactivations and data changes (old and new values, never secrets); hash-chained audit log and content hashes for tamper evidence |
| Data quality | Tolerance-based accounting checks, EBIT cross-check, market cap vs price x shares and EPS x shares checks with unit normalisation; warnings only |
| Samples | 8 fictional companies covering every required profile |
| V1.1 | Per-measure profitability indicators (R07 split); de-duplicated "could not be evaluated" table; "none issued, confirmed by user" for preference share capital; F67 and F68 on average balances (D1); debt-like and customer-funded items as separate disclosure lines with a current-liabilities reconciliation; structured classification (sub-industry list, listing, exchange, manufacturer flag, segment mix); report privacy (no email by default, optional "prepared by"); sector caveat notes in section 15; decision cross-reference table (partly complete). Details and verification: V1_1_CHANGES.md |

| V2 (partial) | Altman Z'' and Z, Piotroski F-Score, Beneish M-Score, DuPont three- and five-factor with exact reconciliation, score panels with plain-language drivers, F8, F9 (F10 alias), F19 incremental ROIC, F76 to F79, ROIC-under-loss setting. Details and what is NOT built: V2_CHANGES.md |

## Not completed
- V2 remainder: F24, F28, F38, F39, F44 to F46, F52 to F54, F56, F57, F61, F62 (methodology document needed) and the V2.2 governance module.
- Everything listed for later versions (DCF, peers, banking, AI
  extraction and so on): deliberately not built, with no placeholders.
- Production deployment (hosting, TLS, backups) and the items in LIMITATIONS.md.

## Verification performed
- Clean install on Linux from a copy of the source (new virtual environment and `npm ci`): database setup, sample data,
  746 tests (before the remediation), type check, build, live server sign-in, oversized chunked upload rejected (413), browser walkthrough.
- Backend test suite: engine matrix, validation, risk, API, security, import, sample companies, regressions.
- Per-formula cases with literal expected values (TEST_REPORT.md): normal, zero denominator, missing input, negative,
  insufficient history, averages, units, multiple years, basis separation, trace. A category is only run where it can
  apply (for example, no zero-denominator case for a formula without a denominator, no negative case for inputs that
  validation forbids from being negative).
- 18 deliberate defects inserted one at a time into a copy of the engine: all caught by the tests.
- Browser walkthrough: 25 workflow checks, no console errors.
- A separate AI review reported 12 defects (import, currency labels, history, security); all were fixed and covered by
  regression tests. This is not a substitute for review by your analysts, who should check sample results against
  their own calculations on real filings.

## QA remediation (2026-12-04)
- Verified every finding from the independent review against the source. Fixed: permanent delete (now archive),
  audit detail, tamper evidence, market and EPS unit checks, tolerance model, EBIT cross-check, rounding and negative
  zero, Unicode digits, misleading risk-skip wording. Added 62 regression and boundary tests for the ten listed gaps and
  the new checks (the ten gaps were missing tests, not product defects). Full backend suite: 808 passed.
- Not changed: equity basis (decision #28), awaiting your approval.

## V1.1 (2026-12-05)
- Built all nine requirements, 1.1.1 to 1.1.9, in the order of the Build Plan. Engine 1.1.0, migration 0003. Full backend
  suite: 895 passed (808 before: 81 tests in two new V1.1 files, a few more F67/F68 cases in the average-balance matrix, and 13 existing F67/F68 and R07 expectations re-derived by hand).
- Owner decisions D1 to D3 are **recorded as pending**, with the plan's suggested starting point built (DECISIONS.md).
- Not done, and why: the Titan data tasks (FY2024 and FY2023 opening balances, reconciling the roughly 9,700 crore of FY2025
  current liabilities) need the filings and the Titan file, which were not supplied. The cross-reference table 1.1.9 needs
  the Methodology Document V2.0, which was not supplied: only the app side is filled in. See V1_1_CHANGES.md.
- Not performed here: the independent spreadsheet reconciliation, the analyst walk-through of a real company against its
  filing, and the Titan golden-file regeneration (definition-of-done items 2, 3 for Titan, and 5). Items 1, 3 (for the eight
  fictional samples) and 4 and 6 were.

## V2 (2026-12-08)
- Built V2.0 (2.0.1 to 2.0.7) and the well-defined part of V2.1. Engine 2.0.0, migration 0004. Full backend suite: 1,050 passed
  (895 before). Golden comparison on the eight samples: 1,686 existing results identical in every field including traces; 266 new
  result rows. 25 deliberate defects: all caught (two test gaps found and closed). Frontend type check and build clean; browser
  and PDF checked.
- Owner decisions D4 to D8 recorded as pending with the conservative option built; builder choices B1 to B9 need review (DECISIONS.md).
- Not performed here: independent spreadsheet reconciliation, analyst walk-through of a real filing, Titan golden file. Not built:
  see V2_CHANGES.md.
- Sample companies now carry a manufacturer flag, listing status and exchange so that each Altman variant can be seen.
