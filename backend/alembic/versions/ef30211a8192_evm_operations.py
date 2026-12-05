"""Local Ethereum transaction outbox."""
from alembic import op
import sqlalchemy as sa

revision = "ef30211a8192"
down_revision = "819246ecf607"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("evm_operations",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("deployment", sa.String(66), nullable=False),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False), sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("signed_tx", sa.Text()),
        sa.Column("tx_hash", sa.String(66)), sa.Column("block_number", sa.Integer()),
        sa.Column("address", sa.String(42), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table("evm_operations")

