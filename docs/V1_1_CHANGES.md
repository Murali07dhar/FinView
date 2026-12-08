# V1.1 change record

Engine 1.1.0. Database migration 0003 (adds company classification columns, sector notes and the confirmations table).
Existing companies keep their data; the new columns are empty, never inferred. The migration is tested in both directions.

## Requirements and where they are tested

| ID | What was built | Main tests |
|---|---|---|
| 1.1.1 | R07 replaced by independent indicators `R07.GM`, `R07.EBITDA`, `R07.NM`, `R07.ROA`, `R07.ROE`. Operating margin is evaluated too and listed in every movements table but reported by R11. Each indicator carries a table of all six measures (declined, improved, unchanged, could not be evaluated) and names the others in its text. No combined "profitability declined" line | `test_v1_1_engine.py`: Titan pattern (gross margin down, operating, EBITDA, net margin, ROA, ROE up), every measure declining, unchanged measure, not-evaluable measures, one missing input not blocking the rest |
| 1.1.2 | "Could not be evaluated" merged to one row per rule and distinct reason, years combined | `test_each_rule_and_reason_is_listed_once_with_years_merged`, parametrised no-repeat test, PDF test |
| 1.1.3 | `POST /api/periods/{id}/confirm-no-preference-capital`: stores a reported zero, who and when, audit entry, snapshot. Never inferred; refused if an amount is recorded or already confirmed. Confirmation shown in the trace and carried to later versions only while the value is unchanged | `test_v1_1_api.py` (EV and EV/EBITDA N/A until confirmed, then 2,175 crore and 10.875x; trace; audit; chain still verifies; viewer refused; Not applicable replaced only by confirmation) |
| 1.1.4 | F67 and F68 on average balances, version 1.1, definition and assumptions text match the formula (decision D1) | `test_f67_f68_*`, updated literals in `test_formulas.py` |
| 1.1.5 | Six debt-like and customer-funded lines plus current provisions and "other current liabilities" so Current Liabilities can be reconciled. Reconciliation with an explicit "unclassified remainder". Excluded from Total Debt and all ratios | `test_current_liabilities_*`, `test_debt_like_items_never_enter_total_debt_or_any_ratio`, PDF test |
| 1.1.6 | Sub-industry (controlled list), exchange, listing status, manufacturer flag, segment mix, business description. Saved, searchable and filterable, shown in the report profile | classification tests in both files |
| 1.1.7 | PDF has no email unless `include_email=true`; optional `prepared_by`. Report screen has both controls | `test_pdf_has_no_email_by_default...` and three more |
| 1.1.8 | Editable sector notes, printed in section 15 (PDF and on-screen report) | `test_sector_notes_and_classification_are_printed_in_the_report` |
| 1.1.9 | Cross-reference table in DECISIONS.md. **App side complete; methodology side not filled in** because the methodology document was not supplied | n/a |

## Golden-file comparison (the eight fictional samples, V1 against V1.1)

Every result, status and formula version for all nine company and basis sets was dumped from the original code and from
V1.1 and compared.

| Difference | Count | Explanation |
|---|---|---|
| Results that changed, other than F67 and F68 | **0** | Nothing else moved |
| F67 and F68 value changed | 28 each | Closing-balance basis replaced by average balances (D1) |
| F67 and F68 became N/A | 9 each | The first year of each series has no opening balance. Previously computed on the closing balance |
| F67 and F68 already N/A, still N/A | 1 each | Unchanged |
| R07 (20 warnings) | replaced by R07.GM 16, R07.EBITDA 15, R07.NM 16, R07.ROA 13, R07.ROE 12 | One warning per declining measure; EBITDA margin was not part of the old rule. All other rules identical in count (R01 6, R02 15, R03 4, R04 17, R05 14, R06 16, R08 7, R09 2, R10 19, R11 15) |
| "Could not be evaluated" rows | fewer in every company that had any (for example Emberline 8 to 4) | Duplicates merged |

The dump script is not part of the product; it compared `analysis` outputs only.

## Invariants tested

Scaling every money input by 1,000, or restating in crores, changes no ratio (every annual formula, two years).
F69 equals 100 divided by F66. The five-factor DuPont check belongs to V2 and was not built.

## Not done in V1.1, and why

1. **Titan data tasks** (FY2024 and FY2023 closing balances, reconciling the roughly 9,700 crore of unexplained FY2025
   current liabilities): the Titan file was not supplied. The new fields and the reconciliation table are what you will
   use to do this.
2. **Titan golden file**: same reason. The eight fictional samples were compared instead.
3. **Independent spreadsheet reconciliation** (definition of done, item 2): not built. The new tests use hand-worked
   literal arithmetic, which is a weaker check than a separate spreadsheet built from the methodology document.
4. **Analyst walk-through of a real company against its filing** (item 5): needs a person.
5. **Methodology side of the decision cross-reference** (1.1.9): needs the Methodology Document V2.0.
6. **Owner decisions D1 to D3** are pending; V1.1 builds the plan's suggested starting points.

## Things to know when upgrading

- Run `python -m app.cli init-db` to apply migration 0003. It is reversible (`alembic downgrade 0002`).
- Saved analysis snapshots show F67 and F68 changing from formula version 1.0 to 1.1 the first time each company is
  re-analysed after a data change. That is the intended change report, not a fault.
- Download links for the PDF now take `prepared_by` and `include_email`. Existing bookmarks still work and print no email.
