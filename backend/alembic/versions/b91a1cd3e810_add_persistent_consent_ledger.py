"""add persistent consent ledger

Revision ID: b91a1cd3e810
Revises: a06d96e0e07c
"""
from alembic import op
import sqlalchemy as sa

revision = "b91a1cd3e810"
down_revision = "a06d96e0e07c"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("consent_ledger_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("sequence_id", sa.Integer(), nullable=False, unique=True),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("department", sa.String(50), nullable=False),
        sa.Column("purpose", sa.String(80), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("is_granted", sa.Boolean(), nullable=False),
        sa.Column("previous_hash", sa.String(64), nullable=False),
        sa.Column("current_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_consent_ledger_entries_patient_id", "consent_ledger_entries", ["patient_id"])
    op.create_index("ix_consent_ledger_entries_timestamp", "consent_ledger_entries", ["timestamp"])

def downgrade():
    op.drop_index("ix_consent_ledger_entries_timestamp", table_name="consent_ledger_entries")
    op.drop_index("ix_consent_ledger_entries_patient_id", table_name="consent_ledger_entries")
    op.drop_table("consent_ledger_entries")
