# CSV / XLSX import

Template: `sample_data/finlens_template.csv`, or download it on the import screen.
Filled example (fictional, 5 years): `sample_data/fictional_import_example.csv`.

One row per financial year and basis. Headers may be field keys or exact field labels; any other column must be mapped
or ignored by you.

Required columns: `fiscal_year`, `basis` (consolidated/standalone), `currency`, `unit`, `share_unit`
(absolute/thousands/lakhs/millions/crores/billions), `data_nature` (reported/restated/estimated/manual), `source_ref`.

Optional: `period_end`, `filing_date` (YYYY-MM-DD), `filing_vintage`, `change_note`, `ebit_method`,
`ebit_other_income`, `debt_presentation`, `purchases_suitable`. If a year already exists with a non-default declaration
or period end, the new row must state it, and a reason for the change is required.

| Cell | Meaning |
|---|---|
| (blank) | Missing |
| `0` | Zero |
| `1234.5`, `"1,234.5"`, `"12,34,567"` | Number (quote values containing commas in CSV) |
| `(45)` or `-45` | Negative, where the field allows it |
| `NA` or `N/A` | Not applicable |
| `NM` or `N/M` | Not meaningful |
| `E:125.5` | Estimated |

Up to 6 decimal places; 2 MB and 200 rows per file (configurable). Dates: use text or Excel date cells.
Workflow: upload, map, preview, confirm. One invalid row blocks the whole import.
