"""Clinical Contradiction & Medication Safety Consistency Engine."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.models.admission import Admission
from app.models.clinical import ClinicalNote, PatientVital
from app.models.clinical_ai import MedicationAdministrationRecord
from app.models.clinical_intelligence import ClinicalContradiction
from app.models.patient import Patient, PatientAllergy, PatientCondition, PatientMedication
from app.models.phase5 import LabOrder, LabResult, Prescription, PrescriptionItem
from app.models.phase6 import InsurancePolicy, LabResultValue

ALLERGY_DRUG_CLASSES = {
    "penicillin": ["amoxicillin", "ampicillin", "augmentin", "piperacillin", "tazobactam"],
    "sulfa": ["sulfamethoxazole", "bactrim", "cotrimoxazole", "furosemide"],
    "nsaid": ["ibuprofen", "diclofenac", "ketorolac", "naproxen", "aspirin"],
    "aspirin": ["aspirin", "ecosprin", "clopidogrel"],
    "cephalosporin": ["ceftriaxone", "cefixime", "cefuroxime", "cephalexin"],
    "fluoroquinolone": ["ciprofloxacin", "levofloxacin", "ofloxacin"],
}


def scan_patient_contradictions(db: Session, patient: Patient) -> List[ClinicalContradiction]:
    """Scans patient records across allergies, meds, MAR, labs, vitals, notes, and dates."""
    findings_payload: List[Dict[str, Any]] = []

    allergies = db.query(PatientAllergy).filter(PatientAllergy.patient_id == patient.id, PatientAllergy.status == "ACTIVE").all()
    meds = db.query(PatientMedication).filter(PatientMedication.patient_id == patient.id, PatientMedication.status == "ACTIVE").all()
    prescriptions = (
        db.query(Prescription)
        .options(joinedload(Prescription.items).joinedload(PrescriptionItem.medicine))
        .filter(Prescription.patient_id == patient.id, Prescription.status.in_(["PRESCRIBED", "PARTIALLY_DISPENSED", "DISPENSED"]))
        .all()
    )
    mar_rows = db.query(MedicationAdministrationRecord).filter(MedicationAdministrationRecord.patient_id == patient.id).all()

    active_med_names: List[tuple[str, str]] = [(m.medication_name, f"patient_medications:{m.id}") for m in meds]
    for p in prescriptions:
        for item in p.items:
            if item.medicine:
                active_med_names.append((item.medicine.generic_name, f"prescription:{p.prescription_number}"))

    # 1. Allergy vs Medication / Prescription conflicts
    for alg in allergies:
        alg_l = alg.allergen.lower()
        related_drugs = [alg_l]
        for cls_key, members in ALLERGY_DRUG_CLASSES.items():
            if cls_key in alg_l or any(m in alg_l for m in members):
                related_drugs.extend(members)
        for med_name, src in active_med_names:
            med_l = med_name.lower()
            if any(tok in med_l for tok in related_drugs):
                findings_payload.append({
                    "category": "ALLERGY_MEDICATION",
                    "severity": "CRITICAL",
                    "title": f"Allergy-Medication Conflict: {med_name} vs {alg.allergen}",
                    "description": f"Active allergy '{alg.allergen}' ({alg.severity}) conflicts with medication '{med_name}'.",
                    "explanation": "Prescribed or recorded medication shares an allergen or cross-reactive drug class with an active allergy.",
                    "source_records_json": [f"patient_allergies:{alg.id}", src],
                })

    # 2. Medication vs Lab / Vital safety checks
    lab_orders = db.query(LabOrder).filter(LabOrder.patient_id == patient.id).order_by(desc(LabOrder.created_at)).all()
    recent_notes = db.query(ClinicalNote).filter(ClinicalNote.patient_id == patient.id).order_by(desc(ClinicalNote.created_at)).limit(10).all()
    notes_blob = " ".join((n.title + " " + n.content).lower() for n in recent_notes)

    creatinine_val = None
    potassium_val = None
    platelets_val = None

    for o in lab_orders:
        res = db.query(LabResult).filter(LabResult.order_id == o.id).first()
        if not res:
            continue
        if res.flag and res.flag != "NORMAL":
            test_name = o.test.name if o.test else o.order_number
            if test_name.lower() not in notes_blob and o.order_number.lower() not in notes_blob:
                findings_payload.append({
                    "category": "UNACKNOWLEDGED_ABNORMAL_LAB",
                    "severity": "HIGH" if res.flag == "CRITICAL" else "MEDIUM",
                    "title": f"Abnormal Lab Not Documented in Notes: {test_name} ({res.flag})",
                    "description": f"Lab order {o.order_number} resulted as {res.flag} ({res.result_value or 'structured'}), not referenced in recent clinical notes.",
                    "explanation": "Abnormal laboratory findings should be explicitly acknowledged in physician progress documentation.",
                    "source_records_json": [f"lab_orders:{o.id}", f"lab_results:{res.id}"],
                })
        vals = db.query(LabResultValue).options(joinedload(LabResultValue.component)).filter(LabResultValue.result_id == res.id).all()
        for v in vals:
            cname = (v.component.name if v.component else "").lower()
            if v.numeric_value is not None:
                if "creatinine" in cname and "phosphokinase" not in cname:
                    creatinine_val = v.numeric_value
                elif "potassium" in cname:
                    potassium_val = v.numeric_value
                elif "platelet" in cname:
                    platelets_val = v.numeric_value

    latest_vital = db.query(PatientVital).filter(PatientVital.patient_id == patient.id).order_by(desc(PatientVital.timestamp)).first()

    for med_name, src in active_med_names:
        ml = med_name.lower()
        if creatinine_val is not None and creatinine_val > 1.8 and any(k in ml for k in ["metformin", "ibuprofen", "diclofenac", "ketorolac", "naproxen"]):
            findings_payload.append({
                "category": "MEDICATION_LAB",
                "severity": "HIGH",
                "title": f"Renal Safety Alert: {med_name} with Creatinine {creatinine_val}",
                "description": f"Elevated serum creatinine ({creatinine_val}) alongside {med_name} increases renal/lactic toxicity risk.",
                "explanation": "Lab-medication cross-check flagged elevated creatinine against renally cleared/nephrotoxic therapy.",
                "source_records_json": [src, "lab_result_values:creatinine"],
            })
        if potassium_val is not None and potassium_val > 5.2 and any(k in ml for k in ["spironolactone", "lisinopril", "enalapril", "ramipril", "losartan", "potassium"]):
            findings_payload.append({
                "category": "MEDICATION_LAB",
                "severity": "HIGH",
                "title": f"Hyperkalemia Risk: {med_name} with K+ {potassium_val}",
                "description": f"Elevated potassium ({potassium_val}) with potassium-sparing/RAAS medication '{med_name}'.",
                "explanation": "Concurrent hyperkalemia and RAAS/potassium-retaining therapy requires urgent review.",
                "source_records_json": [src, "lab_result_values:potassium"],
            })
        if platelets_val is not None and platelets_val < 50000 and any(k in ml for k in ["warfarin", "heparin", "enoxaparin", "aspirin", "clopidogrel"]):
            findings_payload.append({
                "category": "MEDICATION_LAB",
                "severity": "CRITICAL",
                "title": f"Bleeding Risk: {med_name} with Platelets {platelets_val}",
                "description": f"Severe thrombocytopenia ({platelets_val}) alongside antithrombotic '{med_name}'.",
                "explanation": "Anticoagulant or antiplatelet therapy with platelets < 50,000 poses acute bleeding hazard.",
                "source_records_json": [src, "lab_result_values:platelets"],
            })
        if latest_vital and latest_vital.heart_rate is not None and latest_vital.heart_rate < 50 and any(k in ml for k in ["metoprolol", "atenolol", "propranolol", "bisoprolol", "digoxin"]):
            findings_payload.append({
                "category": "MEDICATION_VITAL",
                "severity": "HIGH",
                "title": f"Bradycardia Conflict: {med_name} at HR {latest_vital.heart_rate} bpm",
                "description": f"Heart rate is {latest_vital.heart_rate} bpm (<50) while patient has active rate-lowering medication '{med_name}'.",
                "explanation": "Beta-blocker or nodal-blocking agent may worsen bradycardia.",
                "source_records_json": [src, f"patient_vitals:{latest_vital.id}"],
            })

    # 3. Missed MAR vs Active Prescription discrepancy
    missed_meds = [m for m in mar_rows if m.status == "MISSED"]
    if len(missed_meds) >= 2:
        findings_payload.append({
            "category": "MEDICATION_DISCREPANCY",
            "severity": "MEDIUM",
            "title": f"Repeated Missed Medication Administrations ({len(missed_meds)} doses)",
            "description": f"Patient has {len(missed_meds)} MISSED MAR entries (latest: {missed_meds[-1].medicine_name}).",
            "explanation": "Prescribed therapy is not being administered as scheduled; reconcile orders or nursing administration.",
            "source_records_json": [f"mar:{m.id}" for m in missed_meds[:5]],
        })

    # 4. Date & Insurance consistency
    for adm in db.query(Admission).filter(Admission.patient_id == patient.id).all():
        if adm.discharged_at and adm.admitted_at and adm.discharged_at < adm.admitted_at:
            findings_payload.append({
                "category": "DATE_CONFLICT",
                "severity": "MEDIUM",
                "title": f"Chronology Error in Admission {adm.admission_number}",
                "description": "Discharged timestamp precedes admitted timestamp.",
                "explanation": "Chronological inconsistency in admission lifecycle dates.",
                "source_records_json": [f"admissions:{adm.id}"],
            })
    today = datetime.now(timezone.utc).date()
    for pol in db.query(InsurancePolicy).filter(InsurancePolicy.patient_id == patient.id, InsurancePolicy.status == "ACTIVE").all():
        if pol.valid_to and pol.valid_to < today:
            findings_payload.append({
                "category": "RECORD_INCONSISTENCY",
                "severity": "LOW",
                "title": f"Expired Active Insurance Policy ({pol.policy_number})",
                "description": f"Policy marked ACTIVE but valid_to ({pol.valid_to.isoformat()}) is in the past.",
                "explanation": "Administrative status contradicts coverage end date.",
                "source_records_json": [f"insurance_policies:{pol.id}"],
            })

    # Persist deduplicated open contradictions
    existing_open = {
        c.title
        for c in db.query(ClinicalContradiction)
        .filter(ClinicalContradiction.patient_id == patient.id, ClinicalContradiction.review_status == "OPEN")
        .all()
    }
    saved: List[ClinicalContradiction] = []
    for item in findings_payload:
        if item["title"] in existing_open:
            continue
        row = ClinicalContradiction(patient_id=patient.id, **item)
        db.add(row)
        db.flush()
        saved.append(row)
    db.commit()

    return (
        db.query(ClinicalContradiction)
        .filter(ClinicalContradiction.patient_id == patient.id)
        .order_by(desc(ClinicalContradiction.detected_at))
        .all()
    )
