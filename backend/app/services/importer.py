"""CSV / XLSX import: parse, map explicitly, preview, then commit atomically."""
import csv
import hashlib
import io
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException

from finlens_engine.fields import DECLARATIONS, FIELD_MAP, FIELDS
from finlens_engine.validation import parse_cell

from ..config import settings
from .datasets import check_dataset, find_period

META_COLUMNS = ["fiscal_year", "period_end", "basis", "currency", "unit", "share_unit", "data_nature",
                "source_ref", "filing_date", "filing_vintage", "change_note", *DECLARATIONS]
IGNORE = "__ignore__"
MAX_COLUMNS = 150


def targets() -> list[dict]:
    return ([{"key": k, "label": k, "group": "metadata"} for k in META_COLUMNS]
            + [{"key": f.key, "label": f.label, "group": f.statement} for f in FIELDS])


def template_csv() -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n").writerow(META_COLUMNS + [f.key for f in FIELDS])
    return out.getvalue()


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return str(value)
        # 15 significant digits removes binary float noise without discarding entered precision;
        # the shared number parser rejects anything finer than it can store.
        text = f"{Decimal(format(value, '.15g')):f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _read_xlsx(data: bytes) -> list[list[str]]:
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 20 * 1024 * 1024:
                raise HTTPException(413, "Workbook is too large when decompressed")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        sheet = book.worksheets[0]
        sheet.reset_dimensions()      # never trust the file's declared used range
        table = []
        for r, row in enumerate(sheet.iter_rows(max_col=MAX_COLUMNS + 1), start=1):
            if r > settings.max_import_rows + 50:
                raise HTTPException(422, "Too many rows")
            for cell in row:
                if getattr(cell, "data_type", None) == "f":
                    raise HTTPException(422, f"Row {r} contains a spreadsheet formula. Paste values only before importing.")
            table.append([_cell_to_text(c.value) for c in row])
        return table
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "The file is not a readable .xlsx workbook") from None


def parse_file(filename: str, data: bytes) -> tuple[list[str], list[list]]:
    """Return headers and [source_row_number, cells] pairs for non-blank rows."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(422, "CSV files must be UTF-8 encoded") from None
        if "\x00" in text:
            raise HTTPException(422, "The file is not a text CSV")
        try:
            table = list(csv.reader(io.StringIO(text), strict=True))
        except csv.Error as e:
            raise HTTPException(422, f"Could not read the CSV: {e}") from None
    elif lower.endswith(".xlsx"):
        table = _read_xlsx(data)
    else:
        raise HTTPException(415, "Upload a .csv or .xlsx file")
    if not table:
        raise HTTPException(422, "The file is empty")
    headers = [h.strip() for h in table[0]]
    while headers and not headers[-1]:
        headers.pop()
    if not headers or any(not h for h in headers):
        raise HTTPException(422, "Every column needs a header")
    if len(headers) > MAX_COLUMNS:
        raise HTTPException(422, "Too many columns")
    if len(set(h.lower() for h in headers)) != len(headers):
        raise HTTPException(422, "Column headers must be unique")
    rows = []
    for number, row in enumerate(table[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        extra = any(c.strip() for c in row[len(headers):]) or (lower.endswith(".csv") and len(row) != len(table[0]))
        cells = (row + [""] * len(headers))[:len(headers)]
        rows.append([number, cells, extra])
    if not rows:
        raise HTTPException(422, "The file has a header but no data rows")
    if len(rows) > settings.max_import_rows:
        raise HTTPException(422, f"Maximum {settings.max_import_rows} data rows per file")
    return headers, rows


def suggest_mapping(headers: list[str]) -> dict[str, str | None]:
    """Only exact (case-insensitive) key or label matches. Everything else stays unmapped."""
    lookup = {}
    for t in targets():
        lookup[t["key"].lower()] = t["key"]
        lookup[t["label"].lower()] = t["key"]
    return {h: lookup.get(h.lower()) for h in headers}


def preview(db, company, batch, mapping: dict, change_note: str = "") -> dict:
    problems = []
    valid = {t["key"] for t in targets()}
    used: dict[str, str] = {}
    for h in batch.headers:
        target = mapping.get(h)
        if not target:
            problems.append(f"Column '{h}' is not mapped. Map it to a field or choose Ignore.")
        elif target != IGNORE:
            if target not in valid:
                problems.append(f"Column '{h}' is mapped to an unknown field '{target}'")
            elif target in used:
                problems.append(f"Columns '{used[target]}' and '{h}' are both mapped to '{target}'")
            else:
                used[target] = h
    for required in ("fiscal_year", "basis", "currency", "unit", "share_unit", "data_nature", "source_ref"):
        if required not in used:
            problems.append(f"Required column is not mapped: {required}")
    if problems:
        return {"mapping_errors": problems, "rows": [], "can_commit": False, "token": None, "needs_acknowledgement": False}

    rows, seen, checked_rows = [], {}, []
    for number, cells, extra in batch.rows:
        meta, values, errors = {}, {}, []
        if extra:
            errors.append({"field": "row", "message": "Row cell count does not match the header (check for unquoted commas inside numbers)"})
        for h, cell in zip(batch.headers, cells):
            target = mapping[h]
            if target == IGNORE:
                continue
            if target in FIELD_MAP:
                try:
                    entry = parse_cell(cell)
                    if entry["status"] != "missing":
                        values[target] = entry
                except ValueError as e:
                    errors.append({"field": target, "message": f"{FIELD_MAP[target].label}: {e}"})
            else:
                meta[target] = cell.strip()
        if not meta.get("change_note"):
            year, basis = meta.get("fiscal_year", ""), meta.get("basis", "").lower()
            updating = year.isascii() and year.isdigit() and find_period(db, company.id, int(year), basis) is not None
            # New years get a default note; changing an existing year needs a stated reason.
            meta["change_note"] = change_note.strip() if updating else f"Imported from {batch.filename}"
        checked = check_dataset(db, company, meta, values)
        # Cell parse errors explain the failure better than the "no figures" follow-on.
        errors += [e for e in checked["errors"] if not (errors and e["field"] == "values")]
        checked["errors"] = errors
        m = checked["meta"]
        key = (m["fiscal_year"], m["basis"])
        if m["fiscal_year"] and key in seen:
            errors.append({"field": "fiscal_year", "message": f"Duplicates row {seen[key]} (same year and basis)"})
        seen[key] = number
        checked_rows.append(checked)
        rows.append({
            "row": number, "fiscal_year": m["fiscal_year"], "basis": m["basis"], "currency": m["currency"],
            "unit": m["unit"], "data_nature": m["data_nature"], "errors": errors, "warnings": checked["warnings"],
            "action": ("new financial year" if checked["next_version_no"] == 1
                       else f"new version {checked['next_version_no']} of existing year"),
            "lost_fields": checked["lost_fields"],
            "values": {k: {"status": v["status"], "amount": None if v["amount"] is None else str(v["amount"])}
                       for k, v in checked["values"].items()},
        })
    token = hashlib.sha256(json.dumps(
        [batch.id, mapping, change_note.strip(), [c["existing_version_id"] for c in checked_rows], company.currency],
        sort_keys=True).encode()).hexdigest()
    ok = all(not r["errors"] for r in rows)
    return {"mapping_errors": [], "rows": rows, "can_commit": ok, "token": token if ok else None,
            "needs_acknowledgement": any(r["lost_fields"] for r in rows), "_checked": checked_rows}
