from datetime import datetime, date, time, timedelta, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc

from app.models.patient import Patient, PatientCondition, PatientMedication, PatientAllergy
from app.models.clinical import PatientVital, ClinicalNote, PatientEvent
from app.models.admission import Admission
from app.models.bed import Bed
from app.models.phase5 import LabOrder, LabResult, Prescription, PrescriptionItem
from app.models.phase6 import LabResultValue
from app.models.clinical_ai import MedicationAdministrationRecord, ClinicalAlert

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

def get_active_conditions(db: Session, patient_id: str) -> List[str]:
    conditions = db.query(PatientCondition).filter(
        PatientCondition.patient_id == patient_id,
        PatientCondition.status == "ACTIVE"
    ).all()
    return [c.condition_name for c in conditions]

def get_current_medications(db: Session, patient_id: str) -> List[Dict[str, Any]]:
    # Combine PatientMedication table and active Prescription items
    meds = db.query(PatientMedication).filter(
        PatientMedication.patient_id == patient_id,
        PatientMedication.status == "ACTIVE"
    ).all()
    result = []
    for m in meds:
        result.append({
            "name": m.medication_name,
            "dose": m.dose,
            "frequency": m.frequency,
            "route": m.route,
            "source": "PATIENT_RECORD"
        })
    
    # Active prescriptions
    prescriptions = db.query(Prescription).filter(
        Prescription.patient_id == patient_id,
        Prescription.status.in_(["PRESCRIBED", "PARTIALLY_DISPENSED"])
    ).options(joinedload(Prescription.items).joinedload(PrescriptionItem.medicine)).all()

    for p in prescriptions:
        for item in p.items:
            med_name = item.medicine.generic_name if item.medicine else "Medication"
            if not any(r["name"].lower() == med_name.lower() for r in result):
                result.append({
                    "name": med_name,
                    "dose": item.dosage or "Standard",
                    "frequency": item.frequency or "Daily",
                    "route": "ORAL",
                    "source": "PRESCRIPTION"
                })
    return result

def get_latest_vital(db: Session, patient_id: str) -> Optional[Dict[str, Any]]:
    vital = db.query(PatientVital).filter(
        PatientVital.patient_id == patient_id
    ).order_by(desc(PatientVital.timestamp)).first()
    if not vital:
        return None
    return {
        "heart_rate": vital.heart_rate,
        "bp": f"{vital.bp_systolic}/{vital.bp_diastolic}" if vital.bp_systolic and vital.bp_diastolic else None,
        "bp_systolic": vital.bp_systolic,
        "bp_diastolic": vital.bp_diastolic,
        "spo2": vital.spo2,
        "temperature": vital.temperature,
        "respiratory_rate": vital.respiratory_rate,
        "weight_kg": vital.weight_kg,
        "timestamp": vital.timestamp.isoformat() if vital.timestamp else None,
        "recorded_by": vital.recorder.full_name if vital.recorder else "Clinical Staff"
    }

def get_abnormal_labs(db: Session, patient_id: str, limit: int = 10) -> List[Dict[str, Any]]:
    results = db.query(LabResult).join(LabResult.order).filter(
        LabOrder.patient_id == patient_id,
        LabResult.flag != "NORMAL"
    ).order_by(desc(LabResult.entered_at)).limit(limit).all()

    abnormals = []
    for r in results:
        order = r.order
        test_name = order.test.name if order and order.test else "Lab Test"
        abnormals.append({
            "test_name": test_name,
            "order_number": order.order_number if order else "N/A",
            "result_value": r.result_value,
            "unit": r.unit,
            "reference_range": r.reference_range,
            "flag": r.flag,
            "date": r.entered_at.isoformat() if r.entered_at else None
        })
    return abnormals

def get_pending_lab_orders_count(db: Session, patient_id: str) -> int:
    return db.query(LabOrder).filter(
        LabOrder.patient_id == patient_id,
        LabOrder.status.in_(["LAB_ORDERED", "SAMPLE_COLLECTED"])
    ).count()

def get_missed_doses_today(db: Session, patient_id: str) -> int:
    today_start = datetime.combine(date.today(), time.min)
    return db.query(MedicationAdministrationRecord).filter(
        MedicationAdministrationRecord.patient_id == patient_id,
        MedicationAdministrationRecord.status == "MISSED",
        MedicationAdministrationRecord.scheduled_time >= today_start
    ).count()

def get_unacknowledged_alerts(db: Session, patient_id: str) -> List[Dict[str, Any]]:
    alerts = db.query(ClinicalAlert).filter(
        ClinicalAlert.patient_id == patient_id,
        ClinicalAlert.is_acknowledged == False
    ).order_by(desc(ClinicalAlert.created_at)).all()
    return [{
        "id": a.id,
        "alert_type": a.alert_type,
        "severity": a.severity,
        "title": a.title,
        "message": a.message,
        "source_module": a.source_module,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in alerts]

def build_full_patient_summary(db: Session, patient: Patient) -> Dict[str, Any]:
    pid = patient.id
    allergies = [a.allergen for a in patient.allergies if a.status == "ACTIVE"] if patient.allergies else []
    conditions = get_active_conditions(db, pid)
    meds = get_current_medications(db, pid)
    latest_vital = get_latest_vital(db, pid)

    # Vitals count in last 24h
    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    vitals_24h_count = db.query(PatientVital).filter(
        PatientVital.patient_id == pid,
        PatientVital.timestamp >= cutoff_24h
    ).count()

    # Determine abnormal vitals flags
    abnormal_vitals = []
    if latest_vital:
        if latest_vital.get("spo2") is not None and latest_vital["spo2"] < 94:
            abnormal_vitals.append(f"Low SpO₂: {latest_vital['spo2']}% (threshold < 94%)")
        if latest_vital.get("heart_rate") is not None:
            if latest_vital["heart_rate"] > 100:
                abnormal_vitals.append(f"Tachycardia: HR {latest_vital['heart_rate']} bpm (> 100)")
            elif latest_vital["heart_rate"] < 50:
                abnormal_vitals.append(f"Bradycardia: HR {latest_vital['heart_rate']} bpm (< 50)")
        if latest_vital.get("bp_systolic") is not None and latest_vital["bp_systolic"] >= 160:
            abnormal_vitals.append(f"Stage 2 Hypertension: SBP {latest_vital['bp_systolic']} mmHg")

    # Lab flags
    abnormal_labs = get_abnormal_labs(db, pid, limit=5)
    pending_labs = get_pending_lab_orders_count(db, pid)

    # Latest clinical note
    latest_note = db.query(ClinicalNote).filter(
        ClinicalNote.patient_id == pid
    ).order_by(desc(ClinicalNote.created_at)).first()

    latest_note_summary = None
    if latest_note:
        content_preview = latest_note.content[:200] + ("..." if len(latest_note.content) > 200 else "")
        latest_note_summary = f"[{latest_note.note_type}] {latest_note.title}: {content_preview}"

    # Active admission
    active_adm = db.query(Admission).filter(
        Admission.patient_id == pid,
        Admission.status == "ACTIVE"
    ).options(joinedload(Admission.bed).joinedload(Bed.ward), joinedload(Admission.attending_doctor)).first()

    admission_info = None
    if active_adm:
        bed_num = active_adm.bed.bed_number if active_adm.bed else "Unassigned"
        ward_name = active_adm.bed.ward.name if active_adm.bed and active_adm.bed.ward else "General"
        days_admitted = max(0, (datetime.now() - active_adm.admitted_at).days)
        admission_info = {
            "admission_number": active_adm.admission_number,
            "bed_number": bed_num,
            "ward_name": ward_name,
            "admission_type": active_adm.admission_type,
            "reason": active_adm.reason,
            "admitted_at": active_adm.admitted_at.isoformat(),
            "days_admitted": days_admitted,
            "attending_doctor": active_adm.attending_doctor.full_name if active_adm.attending_doctor else "Not Assigned"
        }

    # Calculate age
    today = date.today()
    dob = patient.date_of_birth
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    alerts = get_unacknowledged_alerts(db, pid)
    missed_doses = get_missed_doses_today(db, pid)

    return {
        "patient_id": patient.id,
        "patient_code": patient.patient_id,
        "patient_name": f"{patient.first_name} {patient.last_name}",
        "date_of_birth": dob.isoformat(),
        "age": age,
        "gender": patient.gender,
        "blood_group": patient.blood_group or "Unknown",
        "mobile": patient.mobile,
        "allergies": allergies,
        "active_conditions": conditions,
        "current_medications": meds,
        "latest_vitals": latest_vital,
        "vitals_last_24h_count": vitals_24h_count,
        "abnormal_vitals": abnormal_vitals,
        "recent_lab_flags": abnormal_labs,
        "pending_lab_orders_count": pending_labs,
        "latest_note_summary": latest_note_summary,
        "active_admission": admission_info,
        "missed_doses_today": missed_doses,
        "clinical_alerts": alerts,
        "summary_generated_at": now_utc().isoformat(),
        "disclaimer": "AI-generated clinical decision support summary. Verify against primary hospital database records. Not an autonomous clinical diagnosis."
    }

def build_second_opinion_report(db: Session, patient: Patient) -> Dict[str, Any]:
    """Evidence-linked, deterministic review aid; it does not diagnose or prescribe."""
    summary = build_full_patient_summary(db, patient)
    findings, missing, questions = [], [], []
    for item in summary["abnormal_vitals"]:
        findings.append({"type": "VITAL", "finding": item, "evidence": "latest_vitals", "severity": "HIGH"})
    for item in summary["recent_lab_flags"]:
        findings.append({"type": "LAB", "finding": f"{item['test_name']}: {item['flag']}", "evidence": item["order_number"], "severity": "MODERATE"})
    if not summary["latest_vitals"]: missing.append("No vital-sign record is available for review.")
    if not summary["latest_note_summary"]: missing.append("No clinical note is available for review.")
    if summary["pending_lab_orders_count"]: missing.append(f"{summary['pending_lab_orders_count']} laboratory order(s) remain pending.")
    if summary["abnormal_vitals"] or summary["recent_lab_flags"]:
        questions.append("Does the current clinical assessment document review of the flagged observations?")
    if summary["allergies"] and summary["current_medications"]:
        questions.append("Has the prescriber reviewed active allergies against the current medication list?")
    return {"patient_id": patient.id, "case_summary": summary["latest_note_summary"], "important_findings": findings,
            "differential_considerations": [], "missing_information": missing, "questions_for_physician": questions,
            "supporting_evidence": {"vitals": summary["latest_vitals"], "abnormal_labs": summary["recent_lab_flags"], "medications": summary["current_medications"], "allergies": summary["allergies"]},
            "uncertainty": "Rule-based evidence review only; no generative diagnosis or validated diagnostic inference is asserted.",
            "review_required": True, "generated_at": now_utc().isoformat()}
