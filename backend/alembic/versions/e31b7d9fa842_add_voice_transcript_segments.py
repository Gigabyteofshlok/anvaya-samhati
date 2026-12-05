"""persist finalized live voice transcript segments

Revision ID: e31b7d9fa842
Revises: d52e9b8ca1f0
"""
from alembic import op
import sqlalchemy as sa

revision = "e31b7d9fa842"
down_revision = "d52e9b8ca1f0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "voice_transcript_segments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("transcript_id", sa.String(36), sa.ForeignKey("voice_transcripts.id"), nullable=False),
        sa.Column("patient_id", sa.String(36), sa.ForeignKey("patients.id"), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=True),
        sa.Column("end_seconds", sa.Float(), nullable=True),
        sa.Column("recognized_text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(20), nullable=True),
        sa.Column("speaker_label", sa.String(30), nullable=False),
        sa.Column("speaker_confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_voice_transcript_segments_transcript_id", "voice_transcript_segments", ["transcript_id"])
    op.create_index("ix_voice_transcript_segments_patient_id", "voice_transcript_segments", ["patient_id"])
    op.create_unique_constraint("uq_voice_segment_sequence", "voice_transcript_segments", ["transcript_id", "sequence_number"])


def downgrade():
    op.drop_table("voice_transcript_segments")
