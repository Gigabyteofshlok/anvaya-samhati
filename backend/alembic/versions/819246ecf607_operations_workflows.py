"""Add appointment classification and pharmacy movement metadata."""
from alembic import op
import sqlalchemy as sa

revision = "819246ecf607"
down_revision = "b7012afe9941"
branch_labels = None
depends_on = None


def upgrade():
    # The historical appointments migration creates its table from current ORM metadata.
    op.execute("ALTER TABLE appointments ADD COLUMN IF NOT EXISTS appointment_type VARCHAR(30)")
    op.add_column("insurance_policies", sa.Column("coverage_rules", sa.JSON()))
    for name, length in (("unit", 60), ("manufacturer", 160), ("storage", 160), ("restriction", 60)):
        op.add_column("medicines", sa.Column(name, sa.String(length)))
    op.add_column("medicines", sa.Column("requires_prescription", sa.Boolean()))
    op.add_column("inventory_batches", sa.Column("purchase_price", sa.Numeric(12, 2)))
    op.add_column("stock_movements", sa.Column("request_key", sa.String(36)))
    op.add_column("stock_movements", sa.Column("reversal_of_id", sa.String(36)))
    op.create_foreign_key("fk_stock_movement_reversal", "stock_movements", "stock_movements", ["reversal_of_id"], ["id"])
    op.create_unique_constraint("uq_stock_movement_request", "stock_movements", ["request_key"])
    op.create_table(
        "bed_allocations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("admission_id", sa.String(36), sa.ForeignKey("admissions.id"), nullable=False),
        sa.Column("bed_id", sa.String(36), sa.ForeignKey("beds.id"), nullable=False),
        sa.Column("tariff_code", sa.String(60)),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime()),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_bed_allocation_interval"),
    )
    op.create_index("ix_bed_allocations_admission", "bed_allocations", ["admission_id"])
    op.create_index("uq_bed_allocation_open", "bed_allocations", ["admission_id"], unique=True,
                    postgresql_where=sa.text("ended_at IS NULL"))


def downgrade():
    op.drop_table("bed_allocations")
    op.drop_constraint("uq_stock_movement_request", "stock_movements", type_="unique")
    op.drop_constraint("fk_stock_movement_reversal", "stock_movements", type_="foreignkey")
    op.drop_column("stock_movements", "reversal_of_id")
    op.drop_column("stock_movements", "request_key")
    op.drop_column("inventory_batches", "purchase_price")
    for name in ("requires_prescription", "restriction", "storage", "manufacturer", "unit"):
        op.drop_column("medicines", name)
    op.drop_column("appointments", "appointment_type")
    op.drop_column("insurance_policies", "coverage_rules")
