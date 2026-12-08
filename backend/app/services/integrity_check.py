"""Verify stored records against their content hashes (see app/integrity.py)."""
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..integrity import audit_hash, snapshot_hash, version_hash
from ..models import AnalysisSnapshot, AuditLog, DatasetVersion, FinancialPeriod


def version_changes(versions) -> list[dict]:
    """Audit-log evidence of what each saved version's hash was when it was written."""
    return [{"field": f"version {v.id}", "old": None, "new": v.content_hash} for v in versions]


def verify(db: Session) -> dict:
    problems: list[dict] = []

    def bad(kind, ident, message):
        problems.append({"kind": kind, "id": ident, "message": message})

    # ---- audit chain: edits, removals and reordering all break it
    previous, expected_id, entries, evidence = "", None, 0, {}
    for a in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        entries += 1
        if expected_id is not None and a.id != expected_id:
            bad("audit_log", a.id, f"Audit entries are missing before entry {a.id}")
        expected_id = a.id + 1
        if a.prev_hash != previous:
            bad("audit_log", a.id, "Chain broken: this entry does not follow the previous one")
        if audit_hash(a.prev_hash, a) != a.entry_hash:
            bad("audit_log", a.id, "Entry content no longer matches its hash")
        previous = a.entry_hash
        for c in a.changes or []:
            if str(c.get("field", "")).startswith("version ") and c.get("new"):
                evidence[int(c["field"].split()[1])] = c["new"]
    head = previous

    # ---- financial-year versions (including those of archived years)
    versions = 0
    for p in db.scalars(select(FinancialPeriod).options(selectinload(FinancialPeriod.versions)
                                                         .selectinload(DatasetVersion.values))):
        for v in p.versions:
            versions += 1
            actual = version_hash(p.fiscal_year, p.basis, v, v.values)
            if not v.content_hash:
                bad("version", v.id, f"FY{p.fiscal_year} {p.basis} v{v.version_no} has no stored hash")
            elif actual != v.content_hash:
                bad("version", v.id, f"FY{p.fiscal_year} {p.basis} v{v.version_no} no longer matches its stored hash")
            elif v.id in evidence and evidence[v.id] != actual:
                bad("version", v.id, f"FY{p.fiscal_year} {p.basis} v{v.version_no} differs from the hash recorded "
                                     "in the audit log when it was saved")

    # ---- analysis snapshots
    snapshots = 0
    for s in db.scalars(select(AnalysisSnapshot)):
        snapshots += 1
        if not s.content_hash or snapshot_hash(s) != s.content_hash:
            bad("snapshot", s.id, f"Snapshot {s.id} no longer matches its stored hash")

    return {"ok": not problems, "problems": problems, "audit_entries": entries, "versions": versions,
            "snapshots": snapshots, "audit_head_hash": head}
