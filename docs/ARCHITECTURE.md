# Architecture

## Stack and why
| Layer | Choice | Reason |
|---|---|---|
| Engine | Pure Python, `Decimal` | Exact decimal arithmetic, testable with no server or database |
| API | FastAPI + Pydantic | Typed server-side validation, small surface |
| Database | SQLite via SQLAlchemy 2 + Alembic | No server to install; migrations; a path to PostgreSQL (untested) |
| Frontend | React 18, TypeScript, Vite, Recharts | Typed components, simple charting, static build served by the API |
| Auth | Argon2 hashes, server-side sessions in HttpOnly cookies | Revocable; no signing secret to leak |
| PDF | ReportLab | Server-side, no headless browser needed |

## Modules
```
backend/finlens_engine/   no web or database imports
  fields.py       input field catalogue (forms, template, validation and engine share it)
  units.py        explicit unit multipliers
  model.py        Period, Dataset (rejects mixed bases), MarketData, CompanySettings
  context.py      input resolution, missing-value policy, opening balances, derived figures, trace
  formulas.py     formula registry, generic cagr(), evaluate()
  history.py      multi-year analysis, comparisons, missing data
  risk.py         descriptive warning rules
  validation.py   parsing and validation used by manual entry AND import
backend/app/
  routers/        auth, companies, statements (+ market, import), analysis (+ report)
  services/       datasets (versioning), snapshots, importer, market, reporting, pdf
  models.py       database schema            security.py  sessions, roles, throttling
frontend/src/     pages and reusable components; formats numbers, performs no financial calculation
```
Company management: `routers/companies.py`. Statements and validation: `routers/statements.py`,
`services/datasets.py`, `validation.py`. Import: `services/importer.py`. Historical, risk and valuation analysis:
`history.py`, `risk.py`, `formulas.py`. Reporting: `services/reporting.py`, `services/pdf.py`, `pages/Report.tsx`.

The interface rescales money for display and plots values returned by the API. Ratios, derived figures, changes and
CAGR all come from the engine.

## Engine interface
```python
dataset = Dataset(basis, [Period(...)], CompanySettings(...))
evaluate("F22", dataset, 2025)                      # -> result with full trace
evaluate("F40", dataset, 2025, start_year=2021)     # CAGR
evaluate("F47", dataset, 2025, market=MarketData(...))
analyse(dataset, start, end, market, valuation_year)
compare(dataset, 2024, 2025)
```
A result holds: formula ID, name, expression, version, unit, basis, year, status (`ok`/`na`/`nm`), value, display,
reason, method, estimated flag, inputs (reported figure, unit, normalised value, source version and filing),
intermediate steps, assumptions and warnings.

**Changing a formula:** edit its function and raise its `version`. On the next analysis of a company, a new
snapshot records old and new outputs with both versions; earlier snapshots are not modified.

## Database
```
users 1-n sessions
companies 1-n financial_periods (unique: company, year, basis) 1-n dataset_versions 1-n line_values
companies 1-n market_data | analysis_snapshots | import_batches
audit_log (kept after a company is deleted)
```
- `dataset_versions` are append-only. A correction or restatement is a new version with its own source, filing date,
  filing year, nature, unit, declarations, author and timestamp.
- `line_values` store the reported figure as exact decimal text, in the reported unit, with a status
  (value, estimated, missing, not_applicable, not_meaningful). Normalisation happens in the engine.
- `analysis_snapshots` hold calculated outputs, apart from inputs, with the input version IDs, formula versions, the
  results that changed and the source values that moved. Current screens are recalculated from stored inputs.
- Market data is append-only; deleting marks an entry deleted so history stays explainable.

## Security
Argon2 password hashing; random session tokens stored as SHA-256; HttpOnly, SameSite=Strict cookie; custom-header
CSRF check on state-changing requests; role checks on every write route; login throttling; host allow-list; content
security policy and related headers; streaming request-size limit; uploads parsed without being saved as files; XLSX
decompression cap and formula rejection; escaped text in PDFs; validation errors do not echo submitted values; API
documentation endpoints disabled. The application calls no external service.
