"""Isolated MIMIC-IV Clinical Database Demo 2.2 research tables (never mixed with operational ANVAYA patients)."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, DateTime, ForeignKey, Text
from app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class MimicImportBatch(Base):
    __tablename__ = "mimic_import_batches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_version = Column(String(80), nullable=False, default="mimic-iv-demo-2.2")
    patients_imported = Column(Integer, nullable=False, default=0)
    admissions_imported = Column(Integer, nullable=False, default=0)
    icustays_imported = Column(Integer, nullable=False, default=0)
    diagnoses_imported = Column(Integer, nullable=False, default=0)
    labs_imported = Column(Integer, nullable=False, default=0)
    prescriptions_imported = Column(Integer, nullable=False, default=0)
    status = Column(String(30), nullable=False, default="COMPLETED")
    notes = Column(Text, nullable=True)
    imported_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    imported_at = Column(DateTime, nullable=False, default=now_utc)


class MimicPatient(Base):
    __tablename__ = "mimic_patients"

    subject_id = Column(Integer, primary_key=True)
    gender = Column(String(10), nullable=False)
    anchor_age = Column(Integer, nullable=False)
    anchor_year = Column(Integer, nullable=False)
    anchor_year_group = Column(String(30), nullable=True)
    dod = Column(String(30), nullable=True)
    import_batch_id = Column(String(36), ForeignKey("mimic_import_batches.id"), nullable=True)


class MimicAdmission(Base):
    __tablename__ = "mimic_admissions"

    hadm_id = Column(Integer, primary_key=True)
    subject_id = Column(Integer, ForeignKey("mimic_patients.subject_id"), nullable=False, index=True)
    admittime = Column(String(30), nullable=False)
    dischtime = Column(String(30), nullable=True)
    deathtime = Column(String(30), nullable=True)
    admission_type = Column(String(50), nullable=True)
    admission_location = Column(String(100), nullable=True)
    discharge_location = Column(String(100), nullable=True)
    insurance = Column(String(50), nullable=True)
    language = Column(String(30), nullable=True)
    marital_status = Column(String(30), nullable=True)
    race = Column(String(80), nullable=True)
    hospital_expire_flag = Column(Integer, nullable=False, default=0)
    los_days = Column(Float, nullable=True)
    readmitted_30d = Column(Integer, nullable=False, default=0)


class MimicIcuStay(Base):
    __tablename__ = "mimic_icustays"

    stay_id = Column(Integer, primary_key=True)
    subject_id = Column(Integer, ForeignKey("mimic_patients.subject_id"), nullable=False, index=True)
    hadm_id = Column(Integer, ForeignKey("mimic_admissions.hadm_id"), nullable=False, index=True)
    first_careunit = Column(String(80), nullable=True)
    last_careunit = Column(String(80), nullable=True)
    intime = Column(String(30), nullable=True)
    outtime = Column(String(30), nullable=True)
    los = Column(Float, nullable=True)


class MimicDiagnosis(Base):
    __tablename__ = "mimic_diagnoses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    subject_id = Column(Integer, ForeignKey("mimic_patients.subject_id"), nullable=False, index=True)
    hadm_id = Column(Integer, ForeignKey("mimic_admissions.hadm_id"), nullable=False, index=True)
    seq_num = Column(Integer, nullable=False)
    icd_code = Column(String(20), nullable=False, index=True)
    icd_version = Column(Integer, nullable=False)
    long_title = Column(String(350), nullable=True)


class MimicLabSummary(Base):
    __tablename__ = "mimic_lab_summary"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    labevent_id = Column(Integer, nullable=False, unique=True)
    subject_id = Column(Integer, ForeignKey("mimic_patients.subject_id"), nullable=False, index=True)
    hadm_id = Column(Integer, ForeignKey("mimic_admissions.hadm_id"), nullable=True, index=True)
    itemid = Column(Integer, nullable=False)
    label = Column(String(150), nullable=True)
    fluid = Column(String(50), nullable=True)
    category = Column(String(50), nullable=True)
    charttime = Column(String(30), nullable=True)
    valuenum = Column(Float, nullable=True)
    valueuom = Column(String(30), nullable=True)
    ref_range_lower = Column(Float, nullable=True)
    ref_range_upper = Column(Float, nullable=True)
    flag = Column(String(20), nullable=True)


class MimicPrescription(Base):
    __tablename__ = "mimic_prescriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    subject_id = Column(Integer, ForeignKey("mimic_patients.subject_id"), nullable=False, index=True)
    hadm_id = Column(Integer, ForeignKey("mimic_admissions.hadm_id"), nullable=False, index=True)
    drug = Column(String(250), nullable=False)
    drug_type = Column(String(30), nullable=True)
    dose_val_rx = Column(String(60), nullable=True)
    dose_unit_rx = Column(String(30), nullable=True)
    route = Column(String(50), nullable=True)
    starttime = Column(String(30), nullable=True)
    stoptime = Column(String(30), nullable=True)
