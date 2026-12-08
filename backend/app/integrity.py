"""Content hashes that make later changes to stored records detectable.

Pure functions with no database access, so the migration, the application and the verifier all
compute exactly the same digest. A hash proves nothing about who changed a record; it shows that
a record no longer matches what was stored when it was written.
"""
import hashlib
import json
from datetime import date, datetime

HASH_VERSION = 1


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")


def sha256_hex(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def _iso(x):
    return x.isoformat() if isinstance(x, (date, datetime)) else x


def version_payload(fiscal_year: int, basis: str, v, values) -> dict:
    """`v` is a DatasetVersion (or a row with the same attributes); `values` its line values."""
    return {
        "hash_version": HASH_VERSION, "fiscal_year": fiscal_year, "basis": basis, "version_no": v.version_no,
        "currency": v.currency, "unit": v.unit, "share_unit": v.share_unit, "period_end": _iso(v.period_end),
        "data_nature": v.data_nature, "source_ref": v.source_ref, "filing_date": _iso(v.filing_date),
        "filing_vintage": v.filing_vintage, "change_note": v.change_note or "", "declarations": v.declarations or {},
        "entry_method": v.entry_method, "entered_by": v.entered_by,
        "values": sorted([x.field_key, x.status, x.amount, x.note or ""] for x in values),
    }


def version_hash(fiscal_year: int, basis: str, v, values) -> str:
    return sha256_hex(version_payload(fiscal_year, basis, v, values))


def snapshot_hash(s) -> str:
    return sha256_hex({
        "hash_version": HASH_VERSION, "company_id": s.company_id, "basis": s.basis, "created_by": s.created_by,
        "trigger": s.trigger, "engine_version": s.engine_version, "input_versions": s.input_versions,
        "outputs": s.outputs, "output_changes": s.output_changes, "input_changes": s.input_changes})


def audit_payload(a) -> dict:
    return {"hash_version": HASH_VERSION, "at": _iso(a.at), "user_email": a.user_email,
            "actor_role": a.actor_role or "", "action": a.action, "company_id": a.company_id,
            "company_name": a.company_name or "", "detail": a.detail or "", "changes": a.changes or []}


def audit_hash(prev_hash: str, a) -> str:
    """Each entry's hash covers the previous entry's hash, so removing or editing any earlier
    entry breaks every hash after it."""
    return sha256_hex({"prev": prev_hash or "", "entry": audit_payload(a)})
