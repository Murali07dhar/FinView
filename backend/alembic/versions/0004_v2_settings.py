"""V2: company settings for incremental ROIC (D7) and ROIC under pre-tax loss (D8)

Adds columns with defaults, so existing companies are unchanged: window 3 years, no threshold, ROIC N/A when pre-tax
income is zero or negative (the V1 behaviour).

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as b:
        b.add_column(sa.Column('incremental_roic_years', sa.Integer(), server_default='3', nullable=False))
        b.add_column(sa.Column('incremental_roic_min_base_pct', sa.String(length=20), nullable=True))
        b.add_column(sa.Column('roic_loss_treatment', sa.String(length=10), server_default='na', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('companies', schema=None) as b:
        for c in ('roic_loss_treatment', 'incremental_roic_min_base_pct', 'incremental_roic_years'):
            b.drop_column(c)
