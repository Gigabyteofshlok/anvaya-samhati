"""Doctor Copilot & Clinical Second Opinion Persistence Service."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.ml.adapters import run_model_adapter
from app.models.clinical_ai import ImagingStudy
from app.models.clinical_intelligence import DoctorCopilotReview, SecondOpinionReport, VoiceTranscript
from app.models.patient import Patient
from app.services.clinical_summary_service import build_full_patient_summary
from app.services.contradiction_service import scan_patient_contradictions
from app.services.patient_feature_service import prepare_patient_features


def generate_copilot_and_second_opinion(db: Session, patient: Patient, doctor_id: str) -> Dict[str, Any]:
    summary = build_full_patient_summary(db, patient)
    contradictions = scan_patient_contradictions(db, patient)
    open_contradictions = [
        {"id": c.id, "severity": c.severity, "title": c.title, "explanation": c.explanation, "sources": c.source_records_json}
        for c in contradictions
        if c.review_status == "OPEN"
    ]

    imaging = (
        db.query(ImagingStudy)
        .filter(ImagingStudy.patient_id == patient.id)
        .order_by(desc(ImagingStudy.created_at))
        .limit(5)
        .all()
    )
    voice_notes = (
        db.query(VoiceTranscript)
        .filter(VoiceTranscript.patient_id == patient.id)
        .order_by(desc(VoiceTranscript.created_at))
        .limit(5)
        .all()
    )

    feats_map, sources = prepare_patient_features(db, patient)
    ml_suite = {
        m: run_model_adapter(m, feats_map[m], patient_id=patient.id, contributing_sources=sources, db=db, actor_id=doctor_id)
        for m in ("patient_risk", "deterioration", "length_of_stay", "readmission_risk", "heart_failure")
    }

    abnormal_findings: List[Dict[str, Any]] = []
    for v in summary.get("abnormal_vitals", []):
        abnormal_findings.append({"id": f"vital-{len(abnormal_findings)+1}", "source": "patient_vitals", "finding": v, "severity": "HIGH"})
    for lab in summary.get("recent_lab_flags", []):
        abnormal_findings.append({
            "id": f"lab-{len(abnormal_findings)+1}",
            "source": f"lab_order:{lab['order_number']}",
            "finding": f"{lab['test_name']}: {lab['result_value']} ({lab['flag']})",
            "severity": "HIGH" if lab["flag"] == "CRITICAL" else "MODERATE",
        })
    for img in imaging:
        if img.ai_analysis_status == "COMPLETED" and img.ai_findings:
            top = img.ai_findings.get("top_finding")
            conf = img.ai_findings.get("confidence_score")
            if top:
                abnormal_findings.append({
                    "id": f"img-{img.id[:6]}",
                    "source": f"imaging_studies:{img.id}",
                    "finding": f"Chest X-Ray ChestMNIST signal: {top} ({conf})",
                    "severity": "MODERATE",
                })

    med_safety = [c for c in open_contradictions if "ALLERGY" in c["title"].upper() or "RISK" in c["title"].upper() or "CONFLICT" in c["title"].upper()]

    missing_info: List[str] = []
    if not summary.get("latest_vitals"):
        missing_info.append("No recent vital signs recorded.")
    if not summary.get("latest_note_summary"):
        missing_info.append("No clinical progress note on file.")
    if summary.get("pending_lab_orders_count"):
        missing_info.append(f"{summary['pending_lab_orders_count']} laboratory order(s) pending results.")
    if not summary.get("allergies"):
        missing_info.append("No allergies documented (confirm NKDA if none).")

    questions: List[str] = []
    if abnormal_findings:
        questions.append("Have the flagged vital sign and laboratory abnormalities been correlated with current symptoms?")
    if open_contradictions:
        questions.append("Have the detected medication/allergy/lab contradictions been reconciled with the patient?")
    if not summary.get("latest_vitals"):
        questions.append("Can a complete set of baseline vital signs be recorded now?")

    differentials: List[Dict[str, Any]] = []
    vitals = summary.get("latest_vitals") or {}
    if vitals.get("spo2") is not None and vitals["spo2"] < 94:
        differentials.append({
            "consideration": "Acute hypoxemic respiratory process (e.g., pneumonia, pulmonary edema, COPD/asthma exacerbation)",
            "supporting_signal": f"SpO2 {vitals['spo2']}%",
            "requires_verification": True,
        })
    if vitals.get("heart_rate") is not None and vitals["heart_rate"] > 100:
        differentials.append({
            "consideration": "Tachycardia workup (e.g., sepsis/infection, dehydration, pain, arrhythmia)",
            "supporting_signal": f"HR {vitals['heart_rate']} bpm",
            "requires_verification": True,
        })

    case_summary = (
        f"{summary['patient_name']} ({summary['age']}y {summary['gender']}), "
        f"Active conditions: {', '.join(summary['active_conditions']) or 'None documented'}. "
        f"Current meds: {len(summary['current_medications'])}. "
        f"Abnormal findings: {len(abnormal_findings)}. Open contradictions: {len(open_contradictions)}."
    )

    evidence_refs = {
        "sources": sources,
        "vitals": summary.get("latest_vitals"),
        "abnormal_labs": summary.get("recent_lab_flags"),
        "imaging_count": len(imaging),
        "voice_transcripts_count": len(voice_notes),
        "ml_suite": ml_suite,
    }

    copilot = DoctorCopilotReview(
        patient_id=patient.id,
        doctor_id=doctor_id,
        summary_text=case_summary,
        abnormal_findings_json=abnormal_findings,
        medication_safety_json=med_safety,
        missing_info_json=missing_info,
        differential_considerations_json=differentials,
        suggested_questions_json=questions,
        evidence_refs_json=evidence_refs,
        status="DRAFT",
    )
    second_opinion = SecondOpinionReport(
        patient_id=patient.id,
        requested_by_id=doctor_id,
        case_summary=case_summary,
        important_findings_json=abnormal_findings,
        differential_considerations_json=differentials,
        missing_information_json=missing_info,
        potential_contradictions_json=open_contradictions,
        questions_for_doctor_json=questions,
        supporting_evidence_json=evidence_refs,
        uncertainty_notes="Advisory decision-support synthesis based on recorded DB facts and synthetic/research ML models.",
        limitations="Does not replace physical examination or clinical judgment. No autonomous diagnosis or prescribing.",
        review_status="GENERATED",
    )
    db.add(copilot)
    db.add(second_opinion)
    db.commit()
    db.refresh(copilot)
    db.refresh(second_opinion)

    return {"copilot_review": copilot, "second_opinion": second_opinion, "summary": summary, "ml_suite": ml_suite}
