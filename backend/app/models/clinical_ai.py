import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base

def generate_uuid() -> str:
    return str(uuid.uuid4())

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class MedicationAdministrationRecord(Base):
    __tablename__ = "medication_administration_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    prescription_item_id = Column(String(36), ForeignKey("prescription_items.id"), nullable=True, index=True)
    admission_id = Column(String(36), ForeignKey("admissions.id"), nullable=True, index=True)
    encounter_id = Column(String(36), ForeignKey("encounters.id"), nullable=True, index=True)

    medicine_name = Column(String(200), nullable=False, index=True)
    dosage = Column(String(100), nullable=True)
    route = Column(String(50), nullable=True)  # ORAL, IV, IM, SC, TOPICAL, INHALATION
    scheduled_time = Column(DateTime, nullable=True)
    administered_at = Column(DateTime, nullable=True, index=True)
    status = Column(String(30), nullable=False, default="SCHEDULED", index=True)  # SCHEDULED, ADMINISTERED, MISSED, HELD, REFUSED

    administered_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    recorded_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=now_utc)

    patient = relationship("Patient")
    prescription_item = relationship("PrescriptionItem")
    admission = relationship("Admission")
    encounter = relationship("Encounter")
    administered_by = relationship("User", foreign_keys=[administered_by_id])
    recorded_by = relationship("User", foreign_keys=[recorded_by_id])


class ImagingStudy(Base):
    __tablename__ = "imaging_studies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    admission_id = Column(String(36), ForeignKey("admissions.id"), nullable=True, index=True)
    encounter_id = Column(String(36), ForeignKey("encounters.id"), nullable=True, index=True)
    ordered_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)

    study_type = Column(String(50), nullable=False, index=True)  # XRAY, CT, MRI, ULTRASOUND
    body_region = Column(String(100), nullable=True)
    clinical_indication = Column(String(500), nullable=True)

    file_path = Column(String(500), nullable=True)
    file_name = Column(String(300), nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    mime_type = Column(String(100), nullable=True)
    content_sha256 = Column(String(64), nullable=True, index=True)
    study_metadata_json = Column(JSON, nullable=True)
    inference_executed_at = Column(DateTime, nullable=True)

    ai_analysis_status = Column(String(30), nullable=False, default="PENDING", index=True)  # PENDING, PROCESSING, COMPLETED, UNAVAILABLE, FAILED
    ai_findings = Column(JSON, nullable=True)
    ai_heatmap_path = Column(String(500), nullable=True)

    radiologist_review = Column(Text, nullable=True)
    radiologist_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    report_draft = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="ORDERED", index=True)  # ORDERED, UPLOADED, ANALYZED, REPORTED

    created_at = Column(DateTime, nullable=False, default=now_utc)
    updated_at = Column(DateTime, nullable=False, default=now_utc, onupdate=now_utc)

    patient = relationship("Patient")
    ordered_by = relationship("User", foreign_keys=[ordered_by_id])
    radiologist = relationship("User", foreign_keys=[radiologist_id])


class ClinicalAlert(Base):
    __tablename__ = "clinical_alerts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    admission_id = Column(String(36), ForeignKey("admissions.id"), nullable=True, index=True)

    alert_type = Column(String(50), nullable=False, index=True)  # VITAL_ABNORMAL, MISSED_DOSE, DETERIORATION_RISK, LAB_CRITICAL, MEDICATION_INTERACTION
    severity = Column(String(20), nullable=False, index=True)  # CRITICAL, HIGH, MEDIUM, LOW
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)

    source_module = Column(String(50), nullable=False, default="CLINICAL")
    source_entity_id = Column(String(36), nullable=True)

    is_acknowledged = Column(Boolean, nullable=False, default=False, index=True)
    acknowledged_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, nullable=False, default=now_utc, index=True)

    patient = relationship("Patient")
    acknowledged_by = relationship("User", foreign_keys=[acknowledged_by_id])
