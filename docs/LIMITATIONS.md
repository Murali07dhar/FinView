# Known limitations

## Financial scope
- Annual periods only: no quarterly or trailing-twelve-month analysis; a changed year length is not annualised.
- Non-financial operating companies only.
- No inflation, currency translation, one-off item, lease, split or bonus adjustments. Cross-currency calculations are N/A.
- Figures are not verified against source documents. Source references are free text; filings are not attached.
- Estimates are flagged on results that use them, but their reliability is not assessed.

## Data handling
- Deleting a company or a financial year permanently removes its versions and (for a company) its analysis history,
  after typed confirmation. Only the audit-log line remains. If originals must never be removable, deletion should be
  replaced by archiving.
- Each save or import writes a complete new version: fields left out become Missing (you are warned and, for imports,
  must acknowledge it).
- Market data cannot be edited; delete and re-add.
- Snapshots keep results and statuses, not the full trace; traces are recalculated from stored versions.
- Uploaded import rows (including never-confirmed previews) stay in the database until the company is deleted.

## Import and reporting
- Excel: first worksheet only; formula cells are rejected; no PDF or statement extraction.
- Columns are one field each and rows one year each; transposed annual-report layouts are not read.
- PDF uses DejaVu fonts when installed, otherwise Helvetica, which cannot show many non-Latin characters.
- Browser printing with every trace expanded is very long (more than 100 pages for five years).
- Change history shows monetary amounts in absolute units.

## Security and operations
- No multi-factor authentication, password reset by email, per-company permissions or full audit-log screen.
- Login throttling is per process and resets on restart.
- No built-in TLS, encryption at rest or backup.
- Only SQLite has been tested. PostgreSQL would need a driver and testing.
- No independent security audit or penetration test.

## Testing
- No frontend unit tests; the interface is covered by the type check and one browser walkthrough (Chromium).
  Firefox, Safari, Windows, macOS and screen readers were not tested.
- No load testing. Analysis is recalculated on each request.
