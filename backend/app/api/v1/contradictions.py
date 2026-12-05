"""Clinical Contradiction Detection API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.models.clinical_intelligence import ClinicalContradiction
from app.models.identity import User
from app.models.patient import Patient
from app.services.audit_service import log_audit
from app.services.contradiction_service import scan_patient_contradictions

router = APIRouter(prefix="/contradictions", tags=["Clinical Contradiction Detection"])


class ContradictionReviewIn(BaseModel):
    review_status: str = Field(..., pattern="^(ACKNOWLEDGED|RESOLVED|DISMISSED)$")
    resolution_notes: Optional[str] = None


def _serialize(c: ClinicalContradiction) -> Dict[str, Any]:
    return {
        "id": c.id,
        "patient_id": c.patient_id,
        "category": c.category,
        "severity": c.severity,
        "title": c.title,
        "description": c.description,
        "explanation": c.explanation,
        "source_records": c.source_records_json,
        "review_status": c.review_status,
        "resolution_notes": c.resolution_notes,
        "reviewed_by_id": c.reviewed_by_id,
        "reviewed_at": c.reviewed_at.isoformat() if c.reviewed_at else None,
        "detected_at": c.detected_at.isoformat() if c.detected_at else None,
    }


@router.get("/patient/{patient_id}")
def get_patient_contradictions(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("contradiction.view")),
) -> List[Dict[str, Any]]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    rows = (
        db.query(ClinicalContradiction)
        .filter(ClinicalContradiction.patient_id == patient.id)
        .order_by(desc(ClinicalContradiction.detected_at))
        .all()
    )
    return [_serialize(r) for r in rows]


@router.post("/patient/{patient_id}/scan")
def run_contradiction_scan(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("contradiction.view")),
) -> Dict[str, Any]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    rows = scan_patient_contradictions(db, patient)
    log_audit(
        db,
        action="CONTRADICTION_SCAN",
        entity_type="PATIENT",
        entity_id=patient.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        branch_id=patient.registered_branch_id,
        notes=f"Contradiction scan completed: {len(rows)} total record(s).",
    )
    db.commit()
    return {
        "patient_id": patient.id,
        "total_contradictions": len(rows),
        "open_count": sum(1 for r in rows if r.review_status == "OPEN"),
        "contradictions": [_serialize(r) for r in rows],
    }


@router.patch("/{contradiction_id}/review")
def review_contradiction(
    contradiction_id: str,
    payload: ContradictionReviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("contradiction.review")),
) -> Dict[str, Any]:
    row = db.get(ClinicalContradiction, contradiction_id)
    if not row:
        raise HTTPException(status_code=404, detail="Contradiction record not found.")
    assert_patient_scope(db, current_user, row.patient_id)
    row.review_status = payload.review_status
    row.resolution_notes = payload.resolution_notes
    row.reviewed_by_id = current_user.id
    row.reviewed_at = datetime.now(timezone.utc)
    log_audit(
        db,
        action="CONTRADICTION_REVIEWED",
        entity_type="CLINICAL_CONTRADICTION",
        entity_id=row.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        new_state={"review_status": row.review_status, "resolution_notes": row.resolution_notes},
    )
    db.commit()
    return _serialize(row)
