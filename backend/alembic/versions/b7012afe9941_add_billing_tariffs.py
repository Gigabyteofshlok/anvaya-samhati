"""Additive versioned tariff catalog and invoice finalization."""
from alembic import op
import sqlalchemy as sa

revision = "b7012afe9941"
down_revision = "f117ce924db0"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "billing_tariffs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("service_code", sa.String(60), nullable=False),
        sa.Column("department", sa.String(80), nullable=False),
        sa.Column("unit", sa.String(24), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("approved_by_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("approved_at", sa.DateTime()),
        sa.Column("retired_at", sa.DateTime()),
    )
    op.create_index("ix_billing_tariffs_branch_id", "billing_tariffs", ["branch_id"])
    op.add_column("invoice_items", sa.Column("tariff_snapshot", sa.JSON()))
    op.add_column("invoices", sa.Column("finalized_at", sa.DateTime()))
    op.add_column("invoices", sa.Column("finalized_by_id", sa.String(36)))
    op.create_foreign_key("fk_invoice_finalizer", "invoices", "users", ["finalized_by_id"], ["id"])


def downgrade():
    op.drop_constraint("fk_invoice_finalizer", "invoices", type_="foreignkey")
    op.drop_column("invoices", "finalized_by_id")
    op.drop_column("invoices", "finalized_at")
    op.drop_column("invoice_items", "tariff_snapshot")
    op.drop_table("billing_tariffs")
