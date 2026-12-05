"""Persist measured intake and output observations."""
from alembic import op
import sqlalchemy as sa

revision = "f117ce924db0"
down_revision = "e31b7d9fa842"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "fluid_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("admission_id", sa.String(36), sa.ForeignKey("admissions.id"), nullable=False),
        sa.Column("recorded_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("volume_ml", sa.Float(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fluid_observations_patient_id", "fluid_observations", ["patient_id"])


def downgrade():
    op.drop_table("fluid_observations")
