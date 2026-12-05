"""persist imaging checksum, extracted metadata, and inference execution time

Revision ID: d52e9b8ca1f0
Revises: c1f8a2d4b901
"""
from alembic import op
import sqlalchemy as sa

revision = "d52e9b8ca1f0"
down_revision = "c1f8a2d4b901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("imaging_studies", sa.Column("content_sha256", sa.String(length=64), nullable=True))
    op.add_column("imaging_studies", sa.Column("study_metadata_json", sa.JSON(), nullable=True))
    op.add_column("imaging_studies", sa.Column("inference_executed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_imaging_studies_content_sha256", "imaging_studies", ["content_sha256"])


def downgrade():
    op.drop_index("ix_imaging_studies_content_sha256", table_name="imaging_studies")
    op.drop_column("imaging_studies", "inference_executed_at")
    op.drop_column("imaging_studies", "study_metadata_json")
    op.drop_column("imaging_studies", "content_sha256")
