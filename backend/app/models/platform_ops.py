"""ORM models for Appointments, MLOps Registry/Logs, Blockchain Integrity, Agents, Digital Twin, and Federated Learning."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    branch_id = Column(String(36), ForeignKey("branches.id"), nullable=True)
    department_id = Column(String(36), ForeignKey("departments.id"), nullable=True)
    encounter_id = Column(String(36), ForeignKey("encounters.id"), nullable=True)
    scheduled_time = Column(DateTime, nullable=False, index=True)
    duration_minutes = Column(Integer, nullable=False, default=30)
    reason = Column(String(500), nullable=False)
    appointment_type = Column(String(30))
    status = Column(String(30), nullable=False, default="SCHEDULED", index=True)
    notes = Column(Text, nullable=True)
    created_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc)
    updated_at = Column(DateTime, nullable=False, default=now_utc, onupdate=now_utc)

    patient = relationship("Patient")
    doctor = relationship("User", foreign_keys=[doctor_id])
    branch = relationship("Branch")


class MLPredictionLog(Base):
    __tablename__ = "ml_prediction_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    model_name = Column(String(80), nullable=False, index=True)
    model_version = Column(String(40), nullable=False)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    features_json = Column(JSON, nullable=False)
    prediction_json = Column(JSON, nullable=False)
    explanation_json = Column(JSON, nullable=True)
    latency_ms = Column(Float, nullable=False, default=0.0)
    feedback_json = Column(JSON, nullable=True)
    feedback_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    feedback_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")


class MLModelRegistryState(Base):
    __tablename__ = "ml_model_registry_states"

    model_id = Column(String(80), primary_key=True)
    active_version = Column(String(40), nullable=False)
    previous_version = Column(String(40), nullable=True)
    status = Column(String(30), nullable=False, default="HEALTHY")
    notes = Column(Text, nullable=True)
    updated_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=now_utc, onupdate=now_utc)


class BlockchainBlock(Base):
    """Persistent PHI-free cryptographic integrity chain storing SHA-256 hashes & safe metadata."""
    __tablename__ = "blockchain_blocks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    block_index = Column(Integer, nullable=False, unique=True, index=True)
    previous_hash = Column(String(64), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    block_hash = Column(String(64), nullable=False, unique=True, index=True)
    nonce = Column(Integer, nullable=False, default=0)
    event_type = Column(String(80), nullable=False, index=True)
    entity_type = Column(String(60), nullable=False, index=True)
    entity_id = Column(String(80), nullable=False, index=True)
    document_version = Column(Integer, nullable=False, default=1)
    safe_metadata_json = Column(JSON, nullable=False, default=dict)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    timestamp = Column(DateTime, nullable=False, default=now_utc, index=True)

    actor = relationship("User")


class AgentSession(Base):
    __tablename__ = "agent_sessions"

    id = Column(String(36), primary_key=True)
    goal = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="normal")
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    status = Column(String(30), nullable=False, default="in_progress", index=True)
    summary = Column(Text, nullable=False)
    pipeline_json = Column(JSON, nullable=False)
    execution_logs_json = Column(JSON, nullable=False, default=list)
    created_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)
    updated_at = Column(DateTime, nullable=False, default=now_utc, onupdate=now_utc)

    approvals = relationship("AgentApproval", back_populates="session", cascade="all, delete-orphan")


class AgentApproval(Base):
    __tablename__ = "agent_approvals"

    id = Column(String(36), primary_key=True)
    session_id = Column(String(36), ForeignKey("agent_sessions.id"), nullable=False, index=True)
    agent_id = Column(String(60), nullable=False)
    action_type = Column(String(60), nullable=False)
    proposed_action_summary = Column(Text, nullable=False)
    payload_json = Column(JSON, nullable=False, default=dict)
    status = Column(String(30), nullable=False, default="pending", index=True)
    decision_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    decision_notes = Column(Text, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc)

    session = relationship("AgentSession", back_populates="approvals")
    decision_by = relationship("User")


class DigitalTwinRun(Base):
    __tablename__ = "digital_twin_runs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    scenario_name = Column(String(120), nullable=False)
    params_json = Column(JSON, nullable=False)
    db_baseline_json = Column(JSON, nullable=False, default=dict)
    summary_json = Column(JSON, nullable=False)
    forecast_json = Column(JSON, nullable=True)
    created_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)


class FederatedRound(Base):
    __tablename__ = "federated_rounds"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    study_id = Column(String(60), nullable=False, index=True)
    round_number = Column(Integer, nullable=False)
    participating_nodes_json = Column(JSON, nullable=False)
    global_auc = Column(Float, nullable=False)
    global_loss = Column(Float, nullable=False)
    centralized_baseline_auc = Column(Float, nullable=False)
    parameter_hash = Column(String(64), nullable=False)
    dp_epsilon = Column(Float, nullable=False, default=1.25)
    triggered_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)
