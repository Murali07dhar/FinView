# Known limitations

## Financial scope
- Annual periods only: no quarterly or trailing-twelve-month analysis; a changed year length is not annualised.
- Non-financial operating companies only.
- No inflation, currency translation, one-off item, lease, split or bonus adjustments. Cross-currency calculations are N/A.
- Figures are not verified against source documents. Source references are free text; filings are not attached.
- Data-quality cross-checks (balance sheet, EBIT, market cap, EPS) use working tolerances, not accounting standards, and only warn. A legitimate difference (exceptional items, share-count changes) will be flagged and a small genuine error below the tolerance will not.
- Consolidated analysis uses parent-attributable equity; see decision #28 in DECISIONS.md.
- Estimates are flagged on results that use them, but their reliability is not assessed.
- Debt-like and customer-funded items (customer advances, deposit schemes, gold on lease outside borrowings, other financial
  liabilities) are shown as separate lines, never totalled, and excluded from Total Debt and every ratio. Whether they should
  count as debt is owner decision D2; the current treatment is a suggested starting point, not a confirmed one.
- F67 and F68 use average balances (owner decision D1, pending). A year with no opening balance shows N/A, so the first year
  of any series, and any year after a gap, has no value until an opening balance is entered.
- The current-liabilities reconciliation can only explain what has been captured. If a filing groups items differently, or the
  current portion of long-term debt sits inside long-term borrowings, an unclassified remainder is shown, not forced to zero.
- Profitability indicators compare consecutive years and report any decrease, however small, with no materiality threshold.
  One-off items are not adjusted. Operating margin is reported by R11.
- "None issued, confirmed by user" is a person's statement. It is recorded with their name and time but is not checked against
  the filing, and it is not part of the version content hash (the audit chain covers it).
- The sub-industry list is a working list, not an official taxonomy. Segment mix is free text with a percentage share.
- The Titan-specific data tasks and the methodology-decision cross-reference are incomplete (see V1_1_CHANGES.md).

## Scores and V2 formulas
- Altman, Piotroski and Beneish are published models fitted on other populations. They are not re-estimated for this company,
  sector or market, and none is a finding of distress or fraud. No composite, blended number or verdict colour is produced.
- Altman variant is chosen from the manufacturer flag and listing status on the profile, never inferred. Private manufacturers
  (Z') are out of scope (D6). Original Z needs an entered market capitalisation and applies to the valuation year only.
- Piotroski needs an opening balance for last year as well as this year for three of its signals; short histories give "x of 9
  evaluable". Share splits and bonus issues are not adjusted. Piotroski is the raw count (D5).
- Beneish uses total net income as a proxy for income from continuing operations, and depreciation and amortisation for
  depreciation. It shows the raw score; any cutoff is the owner's setting (D4).
- DuPont is on parent-attributable earnings and equity with average balances. A negative-equity or loss year can be computed
  but is not comparable with a profitable year (warned).
- Incremental ROIC compares two points a window apart; a falling invested capital or a user-set small base gives a
  low-confidence flag, not a verdict. The window (D7) and pre-tax-loss treatment (D8) are pending owner decisions.
- F76 to F79 use IDs assigned by the builder (B1); the sustainable growth rate is not a forecast.
- Not built: F24, F28, F38, F39, F44 to F46, F52 to F54, F56, F57, F61, F62 (definitions not available) and the V2.2 governance module.

## Data handling
- Companies and financial years are archived, not deleted: they are hidden from analysts and viewers, remain in the
  database and can be restored by an admin. There is no purge function. Someone with direct access to the database file
  can still change or remove rows; the content hashes and audit hash chain make that detectable (run
  `python -m app.cli verify-integrity`) but do not prevent it. Removing the newest audit entries cannot be detected
  unless the latest chain hash is recorded somewhere else.
- Records created before the upgrade were hashed at upgrade time, so tampering before that moment is not detectable.
- Each save or import writes a complete new version: fields left out become Missing (you are warned and, for imports,
  must acknowledge it).
- Market data cannot be edited; delete and re-add.
- Snapshots keep results and statuses, not the full trace; traces are recalculated from stored versions.
- Uploaded import rows (including never-confirmed previews) stay in the database permanently.

## Import and reporting
- Excel: first worksheet only; formula cells are rejected; no PDF or statement extraction.
- Columns are one field each and rows one year each; transposed annual-report layouts are not read.
- PDF uses DejaVu fonts when installed, otherwise Helvetica, which cannot show many non-Latin characters.
- Browser printing with every trace expanded is very long (more than 100 pages for five years).
- Change history shows monetary amounts in absolute units.

## Security and operations
- No multi-factor authentication, password reset by email, per-company permissions or audit-log screen (the log is available to admins through the API and `verify-integrity`).
- Login throttling is per process and resets on restart.
- No built-in TLS, encryption at rest or backup.
- Only SQLite has been tested. PostgreSQL would need a driver and testing.
- No independent security audit or penetration test.

## Testing
- No frontend unit tests; the interface is covered by the type check and one browser walkthrough (Chromium).
  Firefox, Safari, Windows, macOS and screen readers were not tested.
- No load testing. Analysis is recalculated on each request.
