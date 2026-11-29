# Status

## Completed
| Area | Included |
|---|---|
| A Companies | Add, edit, delete with typed confirmation, list, search, industry and sector filters, company dashboard |
| B Statements | Balance sheet, P&L and cash flow forms; opening balances; value statuses; units; metadata; versions; any number of years |
| C Import | CSV and XLSX, template, explicit mapping, preview, row errors, confirmation, atomic save |
| Engine | F3-F5, F11-F18, F22, F23, F25, F27, F29-F37, F40-F43, F47-F51, F55, F63-F69, FCF; statement figures |
| Traceability | Formula, version, inputs, sources, steps, assumptions, warnings for every value |
| Risk | All 11 conditions in the specification, with figures, years, rationale, limitations, sources |
| History | Year comparison, period selection, % change, CAGR, trend charts, restatement change reports, as-originally-reported view |
| Reports | 15-section on-screen report, print layout, PDF with calculation appendix |
| UI | Dashboard and the requested navigation; narrow-screen layout |
| Security | Sign-in, roles, protected routes, upload handling (see ARCHITECTURE.md) |
| Samples | 8 fictional companies covering every required profile |

## Not completed
- Everything listed for future versions (distress and earnings-quality scores, DuPont, DCF, peers, banking, AI
  extraction and so on): deliberately not built, with no placeholders.
- Production deployment (hosting, TLS, backups) and the items in LIMITATIONS.md.

## Verification performed
- Clean install on Linux from a copy of the source (new virtual environment and `npm ci`): database setup, sample data,
  720 tests, type check, build, live server sign-in, oversized chunked upload rejected (413), browser walkthrough.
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
