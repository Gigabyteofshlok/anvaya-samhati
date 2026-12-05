"""ANVAYA SAṂHATI — Standards Interoperability & Cryptographic Consent API
Exposes HL7 FHIR R4 standard resources and tamper-evident patient consent directives.
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.patient import Patient
from app.models.clinical import PatientVital
from app.api.deps import require_permission, assert_patient_scope
from app.models.identity import User
from app.services.fhir.facade import map_patient_to_fhir, map_vitals_to_fhir_observations
from app.services.consent.ledger import record_consent_transaction, get_patient_consent_status, verify_ledger_integrity

router = APIRouter(tags=["FHIR R4 & Patient Consent"])


class ConsentDirectiveInput(BaseModel):
    patient_id: str
    department: str = Field(..., pattern="^(LABORATORY|PHARMACY|RADIOLOGY|RESEARCH|TELEMEDICINE)$")
    purpose: str = Field(default="TREATMENT")
    is_granted: bool


# ── FHIR R4 Standards Endpoints ──────────────────────────────────────────────

@router.get("/fhir/Patient/{patient_id}")
def get_fhir_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("patient.view"))
) -> Dict[str, Any]:
    """Returns a standard HL7 FHIR R4 Patient representation."""
    db_patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not db_patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    assert_patient_scope(db, current_user, db_patient.id)
    return map_patient_to_fhir(db_patient)


@router.get("/fhir/Observation")
def get_fhir_observations(
    patient: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Returns a standard HL7 FHIR R4 Observation Bundle for vital signs."""
    db_patient = db.query(Patient).filter((Patient.id == patient) | (Patient.patient_id == patient)).first()
    if not db_patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    assert_patient_scope(db, current_user, db_patient.id)
    latest_vital = db.query(PatientVital).filter(PatientVital.patient_id == db_patient.id).order_by(PatientVital.timestamp.desc()).first()
    obs = map_vitals_to_fhir_observations(db_patient.id, latest_vital) if latest_vital else []
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "total": len(obs),
        "entry": [{"resource": item} for item in obs]
    }


# ── Cryptographic Consent Ledger Endpoints ───────────────────────────────────

@router.get("/consent/{patient_id}")
def get_consent_directives(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Returns active departmental consent directives for the patient."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient: raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    return get_patient_consent_status(db, patient.id)


@router.post("/consent/directive")
def update_consent_directive(
    payload: ConsentDirectiveInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Grants or revokes departmental consent with a cryptographic SHA-256 hash-chain commit."""
    patient = db.query(Patient).filter((Patient.id == payload.patient_id) | (Patient.patient_id == payload.patient_id)).first()
    if not patient: raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    entry = record_consent_transaction(db, patient.id,
        department=payload.department,
        purpose=payload.purpose,
        is_granted=payload.is_granted, created_by_id=current_user.id
    )
    db.commit()
    return {
        "status": "COMMITTED_TO_LEDGER",
        "sequence_id": entry["sequence_id"],
        "action": entry["action"],
        "department": entry["department"],
        "current_hash": entry["current_hash"],
        "previous_hash": entry["previous_hash"],
        "timestamp": entry["timestamp"]
    }


@router.get("/consent/verify-ledger")
def verify_consent_audit_chain(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Cryptographically verifies mathematical immutability across the entire consent audit ledger."""
    return verify_ledger_integrity(db)
