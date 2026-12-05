"""add ai copilot, contradictions, voice, blockchain, mlops, digital twin, agents, federated, appointments, and mimic research tables

Revision ID: c1f8a2d4b901
Revises: b91a1cd3e810
Create Date: 2026-12-03 16:15:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "c1f8a2d4b901"
down_revision = "b91a1cd3e810"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "clinical_contradictions",
    "doctor_copilot_reviews",
    "second_opinion_reports",
    "voice_transcripts",
    "follow_up_tasks",
    "appointments",
    "ml_prediction_logs",
    "ml_model_registry_states",
    "blockchain_blocks",
    "agent_sessions",
    "agent_approvals",
    "digital_twin_runs",
    "federated_rounds",
    "mimic_import_batches",
    "mimic_patients",
    "mimic_admissions",
    "mimic_icustays",
    "mimic_diagnoses",
    "mimic_lab_summary",
    "mimic_prescriptions",
]


def upgrade():
    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    import app.models  # noqa: F401
    from app.core.database import Base

    tables_to_create = [
        Base.metadata.tables[name]
        for name in NEW_TABLES
        if name in Base.metadata.tables and name not in existing
    ]
    if tables_to_create:
        Base.metadata.create_all(bind=bind, tables=tables_to_create, checkfirst=True)


def downgrade():
    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    for name in reversed(NEW_TABLES):
        if name in existing:
            op.drop_table(name)
