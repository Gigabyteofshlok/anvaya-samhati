"""AI Doctor Copilot & Clinical Second Opinion API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.models.clinical_intelligence import DoctorCopilotReview, SecondOpinionReport
from app.models.identity import User
from app.models.patient import Patient
from app.services.audit_service import log_audit
from app.services.blockchain.chain import record_integrity_block
from app.services.copilot_service import generate_copilot_and_second_opinion

router = APIRouter(prefix="/copilot", tags=["AI Doctor Copilot & Second Opinion"])


class CopilotDecisionIn(BaseModel):
    summary_text: Optional[str] = None
    accepted_items: List[str] = Field(default_factory=list)
    rejected_items: List[str] = Field(default_factory=list)
    doctor_notes: Optional[str] = None
    status: str = Field(default="APPROVED", pattern="^(REVIEWED|APPROVED)$")


class SecondOpinionReviewIn(BaseModel):
    review_status: str = Field(..., pattern="^(REVIEWED|ACKNOWLEDGED)$")
    reviewer_notes: Optional[str] = None


def _ser_copilot(r: DoctorCopilotReview) -> Dict[str, Any]:
    return {
        "id": r.id,
        "patient_id": r.patient_id,
        "doctor_id": r.doctor_id,
        "summary_text": r.summary_text,
        "abnormal_findings": r.abnormal_findings_json,
        "medication_safety": r.medication_safety_json,
        "missing_info": r.missing_info_json,
        "differential_considerations": r.differential_considerations_json,
        "suggested_questions": r.suggested_questions_json,
        "evidence_refs": r.evidence_refs_json,
        "accepted_items": r.accepted_items_json,
        "rejected_items": r.rejected_items_json,
        "doctor_notes": r.doctor_notes,
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
    }


def _ser_second_opinion(s: SecondOpinionReport) -> Dict[str, Any]:
    return {
        "id": s.id,
        "patient_id": s.patient_id,
        "case_summary": s.case_summary,
        "important_findings": s.important_findings_json,
        "differential_considerations": s.differential_considerations_json,
        "missing_information": s.missing_information_json,
        "potential_contradictions": s.potential_contradictions_json,
        "questions_for_doctor": s.questions_for_doctor_json,
        "supporting_evidence": s.supporting_evidence_json,
        "uncertainty_notes": s.uncertainty_notes,
        "limitations": s.limitations,
        "review_status": s.review_status,
        "reviewer_notes": s.reviewer_notes,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
    }


@router.post("/{patient_id}/generate")
def generate_copilot(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("copilot.view")),
) -> Dict[str, Any]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    out = generate_copilot_and_second_opinion(db, patient, current_user.id)
    log_audit(
        db,
        action="COPILOT_GENERATED",
        entity_type="PATIENT",
        entity_id=patient.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        branch_id=patient.registered_branch_id,
    )
    db.commit()
    return {
        "copilot_review": _ser_copilot(out["copilot_review"]),
        "second_opinion": _ser_second_opinion(out["second_opinion"]),
        "patient_summary": out["summary"],
        "ml_suite": out["ml_suite"],
    }


@router.get("/{patient_id}/reviews")
def list_copilot_reviews(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("copilot.view")),
) -> List[Dict[str, Any]]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    rows = (
        db.query(DoctorCopilotReview)
        .filter(DoctorCopilotReview.patient_id == patient.id)
        .order_by(desc(DoctorCopilotReview.created_at))
        .limit(20)
        .all()
    )
    return [_ser_copilot(r) for r in rows]


@router.patch("/reviews/{review_id}")
def decide_copilot_review(
    review_id: str,
    payload: CopilotDecisionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("copilot.review")),
) -> Dict[str, Any]:
    row = db.get(DoctorCopilotReview, review_id)
    if not row:
        raise HTTPException(status_code=404, detail="Copilot review not found.")
    assert_patient_scope(db, current_user, row.patient_id)
    if payload.summary_text:
        row.summary_text = payload.summary_text
    row.accepted_items_json = payload.accepted_items
    row.rejected_items_json = payload.rejected_items
    row.doctor_notes = payload.doctor_notes
    row.status = payload.status
    row.reviewed_at = datetime.now(timezone.utc)

    block = record_integrity_block(
        db,
        event_type="COPILOT_REVIEW_APPROVED",
        entity_type="DOCTOR_COPILOT_REVIEW",
        entity_id=row.id,
        content_bytes=f"{row.summary_text}|{row.doctor_notes or ''}|{row.status}".encode("utf-8"),
        safe_metadata={"status": row.status, "accepted_count": len(row.accepted_items_json)},
        actor_id=current_user.id,
    )
    log_audit(
        db,
        action="COPILOT_REVIEW_DECIDED",
        entity_type="DOCTOR_COPILOT_REVIEW",
        entity_id=row.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        new_state={"status": row.status, "blockchain_block": block["block_index"]},
    )
    db.commit()
    res = _ser_copilot(row)
    res["blockchain_block"] = block
    return res


@router.get("/{patient_id}/second-opinions")
def list_second_opinions(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("copilot.view")),
) -> List[Dict[str, Any]]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    rows = (
        db.query(SecondOpinionReport)
        .filter(SecondOpinionReport.patient_id == patient.id)
        .order_by(desc(SecondOpinionReport.created_at))
        .limit(20)
        .all()
    )
    return [_ser_second_opinion(r) for r in rows]


@router.patch("/second-opinions/{report_id}/review")
def review_second_opinion(
    report_id: str,
    payload: SecondOpinionReviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("copilot.review")),
) -> Dict[str, Any]:
    row = db.get(SecondOpinionReport, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="Second opinion report not found.")
    assert_patient_scope(db, current_user, row.patient_id)
    row.review_status = payload.review_status
    row.reviewer_notes = payload.reviewer_notes
    row.reviewed_by_id = current_user.id
    row.reviewed_at = datetime.now(timezone.utc)
    log_audit(
        db,
        action="SECOND_OPINION_REVIEWED",
        entity_type="SECOND_OPINION_REPORT",
        entity_id=row.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        new_state={"review_status": row.review_status},
    )
    db.commit()
    return _ser_second_opinion(row)
