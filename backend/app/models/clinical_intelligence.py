"""ORM models for Clinical Contradictions, Doctor Copilot, Second Opinion, Voice Intelligence, and Follow-up Tasks."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class ClinicalContradiction(Base):
    __tablename__ = "clinical_contradictions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    category = Column(String(60), nullable=False, index=True)
    severity = Column(String(20), nullable=False, index=True)
    title = Column(String(250), nullable=False)
    description = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    source_records_json = Column(JSON, nullable=False)
    review_status = Column(String(30), nullable=False, default="OPEN", index=True)
    resolution_notes = Column(Text, nullable=True)
    reviewed_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    detected_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")
    reviewed_by = relationship("User")


class DoctorCopilotReview(Base):
    __tablename__ = "doctor_copilot_reviews"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    summary_text = Column(Text, nullable=False)
    abnormal_findings_json = Column(JSON, nullable=False, default=list)
    medication_safety_json = Column(JSON, nullable=False, default=list)
    missing_info_json = Column(JSON, nullable=False, default=list)
    differential_considerations_json = Column(JSON, nullable=False, default=list)
    suggested_questions_json = Column(JSON, nullable=False, default=list)
    evidence_refs_json = Column(JSON, nullable=False, default=dict)
    accepted_items_json = Column(JSON, nullable=False, default=list)
    rejected_items_json = Column(JSON, nullable=False, default=list)
    doctor_notes = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="DRAFT", index=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)
    reviewed_at = Column(DateTime, nullable=True)

    patient = relationship("Patient")
    doctor = relationship("User")


class SecondOpinionReport(Base):
    __tablename__ = "second_opinion_reports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    requested_by_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    case_summary = Column(Text, nullable=False)
    important_findings_json = Column(JSON, nullable=False, default=list)
    differential_considerations_json = Column(JSON, nullable=False, default=list)
    missing_information_json = Column(JSON, nullable=False, default=list)
    potential_contradictions_json = Column(JSON, nullable=False, default=list)
    questions_for_doctor_json = Column(JSON, nullable=False, default=list)
    supporting_evidence_json = Column(JSON, nullable=False, default=dict)
    uncertainty_notes = Column(Text, nullable=False)
    limitations = Column(Text, nullable=False)
    review_status = Column(String(30), nullable=False, default="GENERATED", index=True)
    reviewer_notes = Column(Text, nullable=True)
    reviewed_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")
    requested_by = relationship("User", foreign_keys=[requested_by_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])


class VoiceTranscript(Base):
    __tablename__ = "voice_transcripts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    encounter_id = Column(String(36), ForeignKey("encounters.id"), nullable=True, index=True)
    admission_id = Column(String(36), ForeignKey("admissions.id"), nullable=True)
    recorded_by_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    input_mode = Column(String(30), nullable=False, default="FILE_UPLOAD")
    audio_file_path = Column(String(500), nullable=True)
    audio_mime_type = Column(String(100), nullable=True)
    audio_size_bytes = Column(Integer, nullable=True)
    language = Column(String(20), nullable=False, default="en")
    model_used = Column(String(100), nullable=False, default="openai/whisper-tiny")
    raw_transcript = Column(Text, nullable=False)
    edited_transcript = Column(Text, nullable=True)
    extracted_entities_json = Column(JSON, nullable=False, default=dict)
    soap_draft_json = Column(JSON, nullable=False, default=dict)
    summary_text = Column(Text, nullable=True)
    approval_status = Column(String(30), nullable=False, default="PENDING_REVIEW", index=True)
    approved_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    saved_note_id = Column(String(36), ForeignKey("clinical_notes.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")
    recorded_by = relationship("User", foreign_keys=[recorded_by_id])
    approved_by = relationship("User", foreign_keys=[approved_by_id])
    saved_note = relationship("ClinicalNote")


class VoiceTranscriptSegment(Base):
    """Chronological finalized ASR segment; provisional UI text is never stored here."""
    __tablename__ = "voice_transcript_segments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    transcript_id = Column(String(36), ForeignKey("voice_transcripts.id"), nullable=False, index=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    sequence_number = Column(Integer, nullable=False)
    start_seconds = Column(Float, nullable=True)
    end_seconds = Column(Float, nullable=True)
    recognized_text = Column(Text, nullable=False)
    language = Column(String(20), nullable=True)
    speaker_label = Column(String(30), nullable=False, default="Unknown")
    speaker_confidence = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc)

    transcript = relationship("VoiceTranscript")
    patient = relationship("Patient")


class FollowUpTask(Base):
    __tablename__ = "follow_up_tasks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    encounter_id = Column(String(36), ForeignKey("encounters.id"), nullable=True)
    source_type = Column(String(30), nullable=False, default="VOICE")
    source_id = Column(String(36), nullable=True)
    title = Column(String(250), nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(String(20), nullable=False, default="MEDIUM")
    due_date = Column(DateTime, nullable=True)
    status = Column(String(30), nullable=False, default="PENDING_APPROVAL", index=True)
    assigned_to_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_by_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    approved_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")
    created_by = relationship("User", foreign_keys=[created_by_id])
    approved_by = relationship("User", foreign_keys=[approved_by_id])
