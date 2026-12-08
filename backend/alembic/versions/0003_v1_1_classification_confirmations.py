"""V1.1: structured classification, sector notes, field confirmations

Adds nullable-safe columns with empty defaults, so existing companies are unchanged and no value is
inferred for them. Adds the table that records explicit confirmations (preference capital: none issued).

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as b:
        b.add_column(sa.Column('sub_industry', sa.String(length=120), server_default='', nullable=False))
        b.add_column(sa.Column('exchange', sa.String(length=60), server_default='', nullable=False))
        b.add_column(sa.Column('listing_status', sa.String(length=10), server_default='', nullable=False))
        b.add_column(sa.Column('manufacturer_flag', sa.String(length=20), server_default='', nullable=False))
        b.add_column(sa.Column('segment_mix', sa.JSON(), server_default='[]', nullable=False))
        b.add_column(sa.Column('sector_notes', sa.Text(), server_default='', nullable=False))
    op.create_table(
        'field_confirmations',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('version_id', sa.Integer(), sa.ForeignKey('dataset_versions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('field_key', sa.String(length=60), nullable=False),
        sa.Column('kind', sa.String(length=40), nullable=False),
        sa.Column('confirmed_by', sa.String(length=254), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index('ix_field_confirmations_version_id', 'field_confirmations', ['version_id'])


def downgrade() -> None:
    op.drop_index('ix_field_confirmations_version_id', table_name='field_confirmations')
    op.drop_table('field_confirmations')
    with op.batch_alter_table('companies', schema=None) as b:
        for c in ('sector_notes', 'segment_mix', 'manufacturer_flag', 'listing_status', 'exchange', 'sub_industry'):
            b.drop_column(c)
