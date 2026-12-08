"""archive instead of delete; content hashes; richer audit log

Existing rows are kept. Hashes are computed for every existing financial-year version, analysis
snapshot and audit entry, so records that exist today are covered from the moment of upgrade.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

from app import integrity

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as b:
        b.add_column(sa.Column('archived_at', sa.DateTime(), nullable=True))
        b.add_column(sa.Column('archived_by', sa.String(length=254), nullable=True))
        b.create_index(b.f('ix_companies_archived_at'), ['archived_at'], unique=False)
    with op.batch_alter_table('financial_periods', schema=None) as b:
        b.add_column(sa.Column('archived_at', sa.DateTime(), nullable=True))
        b.add_column(sa.Column('archived_by', sa.String(length=254), nullable=True))
    with op.batch_alter_table('dataset_versions', schema=None) as b:
        b.add_column(sa.Column('content_hash', sa.String(length=64), server_default='', nullable=False))
    with op.batch_alter_table('analysis_snapshots', schema=None) as b:
        b.add_column(sa.Column('content_hash', sa.String(length=64), server_default='', nullable=False))
    with op.batch_alter_table('audit_log', schema=None) as b:
        b.add_column(sa.Column('actor_role', sa.String(length=10), server_default='', nullable=False))
        b.add_column(sa.Column('changes', sa.JSON(), nullable=True))
        b.add_column(sa.Column('prev_hash', sa.String(length=64), server_default='', nullable=False))
        b.add_column(sa.Column('entry_hash', sa.String(length=64), server_default='', nullable=False))
    _backfill(op.get_bind())


def _backfill(conn) -> None:
    import json
    from datetime import date, datetime

    def d(x):          # SQLite hands dates back as text through raw SQL
        return date.fromisoformat(x[:10]) if isinstance(x, str) and x else x

    def dt(x):
        return datetime.fromisoformat(x) if isinstance(x, str) and x else x

    def j(x):
        return json.loads(x) if isinstance(x, (str, bytes)) else x

    class Row:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    versions = conn.execute(sa.text(
        "SELECT v.*, p.fiscal_year AS fy, p.basis AS basis FROM dataset_versions v "
        "JOIN financial_periods p ON p.id = v.period_id")).mappings().all()
    for v in versions:
        values = [Row(**r) for r in conn.execute(sa.text(
            "SELECT field_key, status, amount, note FROM line_values WHERE version_id = :i"), {"i": v["id"]}).mappings()]
        row = Row(**{**dict(v), "period_end": d(v["period_end"]), "filing_date": d(v["filing_date"]),
                     "declarations": j(v["declarations"])})
        conn.execute(sa.text("UPDATE dataset_versions SET content_hash = :h WHERE id = :i"),
                     {"h": integrity.version_hash(v["fy"], v["basis"], row, values), "i": v["id"]})

    for s in conn.execute(sa.text("SELECT * FROM analysis_snapshots")).mappings().all():
        row = Row(**{**dict(s), **{k: j(s[k]) for k in ("input_versions", "outputs", "output_changes", "input_changes")}})
        conn.execute(sa.text("UPDATE analysis_snapshots SET content_hash = :h WHERE id = :i"),
                     {"h": integrity.snapshot_hash(row), "i": s["id"]})

    prev = ""
    for a in conn.execute(sa.text("SELECT * FROM audit_log ORDER BY id")).mappings().all():
        row = Row(**{**dict(a), "at": dt(a["at"]), "changes": None})
        h = integrity.audit_hash(prev, row)
        conn.execute(sa.text("UPDATE audit_log SET prev_hash = :p, entry_hash = :h WHERE id = :i"),
                     {"p": prev, "h": h, "i": a["id"]})
        prev = h


def downgrade() -> None:
    with op.batch_alter_table('audit_log', schema=None) as b:
        for c in ('entry_hash', 'prev_hash', 'changes', 'actor_role'):
            b.drop_column(c)
    with op.batch_alter_table('analysis_snapshots', schema=None) as b:
        b.drop_column('content_hash')
    with op.batch_alter_table('dataset_versions', schema=None) as b:
        b.drop_column('content_hash')
    with op.batch_alter_table('financial_periods', schema=None) as b:
        b.drop_column('archived_by')
        b.drop_column('archived_at')
    with op.batch_alter_table('companies', schema=None) as b:
        b.drop_index(b.f('ix_companies_archived_at'))
        b.drop_column('archived_by')
        b.drop_column('archived_at')
