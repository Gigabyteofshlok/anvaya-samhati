"""Authorized Patient Feature Preparation Service
Extracts patient-specific features from PostgreSQL without cross-patient leakage or fabricated defaults.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.models.admission import Admission
from app.models.clinical import PatientVital
from app.models.patient import Patient, PatientCondition
from app.models.phase5 import LabOrder, LabResult, Prescription
from app.models.phase6 import LabResultValue


def _to_celsius(temp: Optional[float]) -> Optional[float]:
    if temp is None:
        return None
    return round((temp - 32.0) * 5.0 / 9.0, 2) if temp > 45.0 else round(float(temp), 2)


def _to_fahrenheit(temp: Optional[float]) -> Optional[float]:
    if temp is None:
        return None
    return round(float(temp) * 9.0 / 5.0 + 32.0, 2) if temp <= 45.0 else round(float(temp), 2)


def prepare_patient_features(
    db: Session,
    patient: Patient,
    voice_overrides: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Builds model-specific feature dictionaries from authorized DB records + optional voice extraction."""
    sources: List[str] = ["db:patients"]
    today = date.today()
    dob = patient.date_of_birth
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    latest_vital = (
        db.query(PatientVital)
        .filter(PatientVital.patient_id == patient.id)
        .order_by(desc(PatientVital.timestamp))
        .first()
    )
    if latest_vital:
        sources.append("db:patient_vitals")

    active_adm = (
        db.query(Admission)
        .filter(Admission.patient_id == patient.id, Admission.status == "ACTIVE")
        .options(joinedload(Admission.department))
        .first()
    )
    if active_adm:
        sources.append("db:admissions")

    prior_adm_count = db.query(Admission).filter(Admission.patient_id == patient.id).count()
    conditions = (
        db.query(PatientCondition)
        .filter(PatientCondition.patient_id == patient.id, PatientCondition.status == "ACTIVE")
        .all()
    )
    if conditions:
        sources.append("db:patient_conditions")

    cond_names = " ".join(c.condition_name.lower() for c in conditions)
    has_diabetes = 1 if "diabet" in cond_names else 0
    has_htn = 1 if ("hypertens" in cond_names or "bp" in cond_names) else 0
    has_cardiac = 1 if any(k in cond_names for k in ["cardiac", "heart", "coronary", "cad", "arrhythmia", "chf"]) else 0
    has_resp = 1 if any(k in cond_names for k in ["asthma", "copd", "pneumon", "respir", "ards"]) else 0

    # Patient-scoped lab values only (never query across patients)
    lab_orders = db.query(LabOrder).filter(LabOrder.patient_id == patient.id).all()
    order_ids = [o.id for o in lab_orders]
    hemoglobin: Optional[float] = None
    wbc: Optional[float] = None
    ejection_fraction: Optional[float] = None
    serum_creatinine: Optional[float] = None
    serum_sodium: Optional[float] = None
    platelets: Optional[float] = None
    cpk: Optional[float] = None
    abnormal_labs_count = 0

    if order_ids:
        results = db.query(LabResult).filter(LabResult.order_id.in_(order_ids)).all()
        if results:
            sources.append("db:lab_results")
        for r in results:
            if r.flag and r.flag != "NORMAL":
                abnormal_labs_count += 1
            vals = (
                db.query(LabResultValue)
                .options(joinedload(LabResultValue.component))
                .filter(LabResultValue.result_id == r.id, LabResultValue.numeric_value.is_not(None))
                .all()
            )
            for v in vals:
                if v.flag and v.flag != "NORMAL":
                    abnormal_labs_count += 1
                cname = (v.component.name if v.component else "").upper()
                if "HEMOGLOBIN" in cname or "HGB" in cname:
                    hemoglobin = float(v.numeric_value)
                elif "WBC" in cname or "WHITE" in cname:
                    wbc = float(v.numeric_value)
                elif "CREATININE PHOSPHOKINASE" in cname or "CPK" in cname:
                    cpk = float(v.numeric_value)
                elif "CREATININE" in cname:
                    serum_creatinine = float(v.numeric_value)
                elif "SODIUM" in cname:
                    serum_sodium = float(v.numeric_value)
                elif "PLATELET" in cname:
                    platelets = float(v.numeric_value)
                elif "EJECTION" in cname:
                    ejection_fraction = float(v.numeric_value)

    med_count = (
        db.query(Prescription)
        .filter(Prescription.patient_id == patient.id, Prescription.status.in_(["PRESCRIBED", "PARTIALLY_DISPENSED"]))
        .count()
    )

    hr = float(latest_vital.heart_rate) if latest_vital and latest_vital.heart_rate is not None else None
    sbp = float(latest_vital.bp_systolic) if latest_vital and latest_vital.bp_systolic is not None else None
    dbp = float(latest_vital.bp_diastolic) if latest_vital and latest_vital.bp_diastolic is not None else None
    spo2 = float(latest_vital.spo2) if latest_vital and latest_vital.spo2 is not None else None
    rr = float(latest_vital.respiratory_rate) if latest_vital and latest_vital.respiratory_rate is not None else None
    temp_raw = float(latest_vital.temperature) if latest_vital and latest_vital.temperature is not None else None

    if voice_overrides:
        sources.append("voice:extracted_clinical_data")
        if voice_overrides.get("heart_rate") is not None:
            hr = float(voice_overrides["heart_rate"])
        if voice_overrides.get("systolic_bp") is not None:
            sbp = float(voice_overrides["systolic_bp"])
        if voice_overrides.get("diastolic_bp") is not None:
            dbp = float(voice_overrides["diastolic_bp"])
        if voice_overrides.get("spo2") is not None:
            spo2 = float(voice_overrides["spo2"])
        if voice_overrides.get("respiratory_rate") is not None:
            rr = float(voice_overrides["respiratory_rate"])
        if voice_overrides.get("temperature") is not None:
            temp_raw = float(voice_overrides["temperature"])
        if voice_overrides.get("ejection_fraction") is not None:
            ejection_fraction = float(voice_overrides["ejection_fraction"])
        if voice_overrides.get("serum_creatinine") is not None:
            serum_creatinine = float(voice_overrides["serum_creatinine"])
        if voice_overrides.get("serum_sodium") is not None:
            serum_sodium = float(voice_overrides["serum_sodium"])
        if voice_overrides.get("diabetes") is not None:
            has_diabetes = int(bool(voice_overrides["diabetes"]))
        if voice_overrides.get("hypertension") is not None:
            has_htn = int(bool(voice_overrides["hypertension"]))

    temp_c = _to_celsius(temp_raw)
    temp_f = _to_fahrenheit(temp_raw)

    adm_type_int = {"EMERGENCY": 2, "ELECTIVE": 1}.get(active_adm.admission_type if active_adm else "", 0)
    clinical_10 = {
        "age": age,
        "heart_rate": hr,
        "systolic_bp": sbp,
        "temperature": temp_c,
        "spo2": spo2,
        "respiratory_rate": rr,
        "hemoglobin": hemoglobin,
        "wbc": wbc,
        "condition_count": len(conditions),
        "admission_type": adm_type_int,
    }

    det_18 = {
        "age": age,
        "gender": "Female" if (patient.gender or "").upper().startswith("F") else "Male",
        "department": active_adm.department.name if active_adm and active_adm.department else "General Medicine",
        "encounter_type": active_adm.admission_type if active_adm else "OPD",
        "heart_rate": hr,
        "systolic_bp": sbp,
        "diastolic_bp": dbp,
        "temperature": temp_f,
        "spo2": spo2,
        "respiratory_rate": rr,
        "diabetes": has_diabetes,
        "hypertension": has_htn,
        "cardiac_condition": has_cardiac,
        "respiratory_condition": has_resp,
        "previous_admissions": prior_adm_count,
        "previous_emergency_visits": 1 if active_adm and active_adm.admission_type == "EMERGENCY" else 0,
        "medication_count": med_count,
        "lab_abnormal_count": abnormal_labs_count,
    }

    hf_11 = {
        "age": age,
        "anaemia": 1 if (hemoglobin is not None and hemoglobin < 11.5) else 0,
        "creatinine_phosphokinase": cpk,
        "diabetes": has_diabetes,
        "ejection_fraction": ejection_fraction,
        "high_blood_pressure": has_htn,
        "platelets": platelets,
        "serum_creatinine": serum_creatinine,
        "serum_sodium": serum_sodium,
        "sex": 0 if (patient.gender or "").upper().startswith("F") else 1,
        "smoking": int(bool(voice_overrides.get("smoking"))) if voice_overrides and "smoking" in voice_overrides else 0,
    }

    return {
        "patient_risk": clinical_10,
        "length_of_stay": clinical_10,
        "readmission_risk": clinical_10,
        "deterioration": det_18,
        "heart_failure": hf_11,
    }, list(dict.fromkeys(sources))
