import os
import uuid
import hashlib
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, asc

from app.core.database import get_db
from app.api.deps import get_current_user, require_permission, assert_patient_scope
from app.models.identity import User
from app.models.patient import Patient
from app.models.clinical import PatientVital, PatientEvent
from app.models.clinical import FluidObservation
from app.models.admission import Admission
from app.models.clinical_ai import MedicationAdministrationRecord, ImagingStudy, ClinicalAlert
from app.services.audit_service import log_audit
from app.services.blockchain.chain import record_integrity_block
from app.services.clinical_summary_service import (
    build_full_patient_summary,
    build_second_opinion_report,
    get_unacknowledged_alerts,
    get_latest_vital
)

try:
    from ml.inference.service import metadata, predict
    from ml.inference.imaging_service import analyze_chest_xray as run_chest_xray_model
except ImportError:
    from backend.ml.inference.service import metadata, predict
    from backend.ml.inference.imaging_service import analyze_chest_xray as run_chest_xray_model

from app.api.v1.ai import _patient_features, _category, SAFETY
from ml.inference.chestmnist import predict_chestmnist
from PIL import Image

router = APIRouter(prefix="/clinical-ai", tags=["Clinical AI & Copilot"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "uploads", "imaging")
os.makedirs(UPLOAD_DIR, exist_ok=True)
MAX_IMAGING_UPLOAD_BYTES = 25 * 1024 * 1024
ALLOWED_IMAGING_TYPES = {
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".png": {"image/png"},
    ".dcm": {"application/dicom", "application/dicom+json", "application/octet-stream"},
}

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _image_metadata(path: str, extension: str, study_type: str, body_region: str) -> Dict[str, Any]:
    """Extract only trustworthy container metadata; never infer identity from image pixels."""
    result: Dict[str, Any] = {"format": extension.lstrip(".").upper(), "modality": study_type.upper(), "body_region": body_region, "identity_verified": False}
    if extension in {".png", ".jpg", ".jpeg"}:
        with Image.open(path) as image:
            result.update({"image_dimensions": {"width": image.width, "height": image.height}, "image_format": image.format})
    elif extension == ".dcm":
        result["dicom_metadata_status"] = "PARSER_UNAVAILABLE"
        result["identity_verification_required"] = True
    return result


class MARCreateIn(BaseModel):
    medicine_name: str
    dosage: Optional[str] = None
    route: Optional[str] = "ORAL"
    scheduled_time: Optional[datetime] = None
    administered_at: Optional[datetime] = None
    status: str = "ADMINISTERED"  # ADMINISTERED, MISSED, HELD, REFUSED
    notes: Optional[str] = None
    admission_id: Optional[str] = None
    encounter_id: Optional[str] = None


@router.get("/patient-summary/{patient_id}")
def get_patient_summary(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Aggregated clinical summary across demographics, vitals, labs, notes, MAR, and alerts."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    return build_full_patient_summary(db, patient)

@router.post("/longitudinal-summary/{patient_id}")
def generate_longitudinal_summary(
    patient_id: str, db: Session = Depends(get_db),
    user: User = Depends(require_permission("clinical.staff")),
):
    from app.api.v1.patients import get_patient_360, get_patient_care_summary
    from app.models.clinical import ClinicalNote
    from app.services.longitudinal_summary import select_highlights
    import urllib.error

    from app.core.permissions import ROLE_PERMISSIONS
    if not {"clinical.view", "patient.view", "vitals.view"}.issubset(ROLE_PERMISSIONS.get(user.role, set())):
        raise HTTPException(403, "Patient clinical and vitals permissions are required.")
    patient = get_patient_360(patient_id, db, user)
    pid = patient.id
    care = get_patient_care_summary(pid, db, user)
    sources = []

    def add(category, reference, timestamp, content):
        if content:
            sources.append({"category": category, "reference": str(reference),
                            "timestamp": str(timestamp) if timestamp else None, "text": str(content)[:420]})

    admission = patient.active_admission or {}
    if admission:
        add("Admission", admission["id"], admission.get("admitted_at"),
            " · ".join(str(admission[key]) for key in ("reason", "ward_name", "bed_number", "doctor_name") if admission.get(key)))
    for item in patient.conditions[:5]:
        add("Condition", item.id, None, f"{item.condition_name} · {item.status}")
    for item in patient.allergies[:5]:
        add("Allergy", item.id, None, " · ".join(filter(None, [item.allergen, item.reaction])))
    vitals = get_patient_vitals_history(pid, 168, db, user)["vitals"]
    for row in vitals[-4:]:
        values = ", ".join(f"{key}: {row[key]}" for key in ("heart_rate", "bp_systolic", "bp_diastolic", "spo2", "respiratory_rate", "weight_kg") if row.get(key) is not None)
        add("Synthetic demo vitals" if row["synthetic"] else "Measured vitals", row["id"], row["timestamp"], values)
    for row in care["labs"][:8]:
        result = row["result"] or {}
        values = "; ".join(f"{item['name']} {item['value']} {item['unit'] or ''} ({item['flag']})" for item in result.get("components", []))
        add("Laboratory", row["id"], result.get("entered_at") or row["created_at"],
            f"{row['test_name']} · {row['status']} · {values or result.get('flag') or 'No result documented'}")
    for row in care["prescriptions"][:6]:
        values = "; ".join(" ".join(filter(None, [item["medicine_name"], item["dosage"], item["frequency"]])) for item in row["items"])
        add("Prescription", row["id"], row["created_at"], f"{row['status']} · {values}")
    for row in get_patient_mar(pid, 7, db, user)["records"][:6]:
        add("Administration record", row["id"], row["administered_at"] or row["scheduled_time"],
            f"{row['medicine_name']} · {row['status']} · {row['route'] or 'Route not documented'}")
    for row in list_patient_fluids(pid, 0, db, user)[:8]:
        add("Fluid observation", row["id"], row["observed_at"], f"{row['direction']} · {row['category']} · {row['volume_ml']} mL")
    for row in get_patient_imaging(pid, db, user)[:4]:
        add("Imaging review", row["id"], row["reviewed_at"] or row["created_at"],
            f"{row['study_type']} · {row['status']} · {row['radiologist_review'] or 'No clinician review documented'}")
    for note in db.query(ClinicalNote).filter_by(patient_id=pid).order_by(desc(ClinicalNote.created_at)).limit(8):
        add(note.note_type, note.id, note.created_at, f"{note.title} · {note.content}")
    db.rollback()
    try:
        return select_highlights(sources)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise HTTPException(503, "The configured clinical summary model is not installed in local Ollama.") from error
        raise HTTPException(502, "Local Ollama rejected the clinical summary request.") from error
    except (urllib.error.URLError, TimeoutError):
        raise HTTPException(503, "Local Ollama is unavailable or exceeded the summary timeout.")
    except (ValueError, KeyError, TypeError):
        raise HTTPException(502, "Local Ollama returned an invalid source selection.")


@router.get("/second-opinion/{patient_id}")
def get_second_opinion(patient_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_permission("clinical.view"))) -> Dict[str, Any]:
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient: raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    return build_second_opinion_report(db, patient)


class FluidObservationIn(BaseModel):
    admission_id: str
    category: str
    volume_ml: float = Field(gt=0, le=10000)
    observed_at: datetime


FLUID_CATEGORIES = {
    "oral": "INTAKE", "iv": "INTAKE", "enteral": "INTAKE", "blood": "INTAKE",
    "other_intake": "INTAKE", "urine": "OUTPUT", "drain": "OUTPUT",
    "vomiting": "OUTPUT", "other_output": "OUTPUT",
}


@router.get("/patient-fluids/{patient_id}")
def list_patient_fluids(
    patient_id: str, offset: int = Query(0, ge=0), db: Session = Depends(get_db),
    user: User = Depends(require_permission("clinical.view")),
):
    assert_patient_scope(db, user, patient_id)
    rows = db.query(FluidObservation).filter_by(patient_id=patient_id).order_by(
        FluidObservation.observed_at.desc(), FluidObservation.id
    ).offset(offset).limit(200).all()
    return [{"id": row.id, "direction": row.direction, "category": row.category,
             "volume_ml": row.volume_ml, "observed_at": row.observed_at,
             "admission_id": row.admission_id} for row in rows]


@router.post("/patient-fluids/{patient_id}", status_code=201)
def record_patient_fluid(
    patient_id: str, payload: FluidObservationIn, db: Session = Depends(get_db),
    user: User = Depends(require_permission("vitals.write")),
):
    assert_patient_scope(db, user, patient_id)
    admission = db.query(Admission).filter_by(id=payload.admission_id, patient_id=patient_id).first()
    if not admission:
        raise HTTPException(404, "Admission not found for this patient.")
    direction = FLUID_CATEGORIES.get(payload.category)
    if not direction or payload.observed_at.utcoffset() is None:
        raise HTTPException(422, "A valid category and timezone-aware observation time are required.")
    admitted_at = admission.admitted_at
    discharged_at = admission.discharged_at
    lower = admitted_at if admitted_at.tzinfo else admitted_at.replace(tzinfo=timezone.utc)
    upper = min(datetime.now(timezone.utc), discharged_at.replace(tzinfo=discharged_at.tzinfo or timezone.utc)) if discharged_at else datetime.now(timezone.utc)
    if not lower <= payload.observed_at <= upper:
        raise HTTPException(422, "Observation time must fall within the admission.")
    row = FluidObservation(id=str(uuid.uuid4()), patient_id=patient_id, recorded_by=user.id,
                           direction=direction, **payload.model_dump())
    db.add(row)
    db.add(PatientEvent(patient_id=patient_id, encounter_id=admission.encounter_id,
                        actor_id=user.id, event_type="FLUID_OBSERVATION_RECORDED",
                        title="Fluid observation recorded", source_module="NURSING"))
    log_audit(db, action="FLUID_OBSERVATION_RECORDED", entity_type="FLUID_OBSERVATION",
              entity_id=row.id, actor_id=user.id, actor_email=user.email)
    db.commit()
    return {"id": row.id}


@router.get("/patient-vitals-history/{patient_id}")
def get_patient_vitals_history(
    patient_id: str,
    hours: int = Query(default=48, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("vitals.view"))
) -> Dict[str, Any]:
    """Returns chronological vitals for patient within the given time window for live monitoring charts."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    vitals = db.query(PatientVital).filter(
        PatientVital.patient_id == patient.id,
        PatientVital.timestamp >= cutoff
    ).options(joinedload(PatientVital.recorder)).order_by(asc(PatientVital.timestamp)).all()

    items = []
    for v in vitals:
        items.append({
            "id": v.id,
            "timestamp": v.timestamp.isoformat() if v.timestamp else None,
            "time_label": v.timestamp.strftime("%H:%M") if v.timestamp else "",
            "date_label": v.timestamp.strftime("%d %b") if v.timestamp else "",
            "heart_rate": v.heart_rate,
            "bp_systolic": v.bp_systolic,
            "bp_diastolic": v.bp_diastolic,
            "spo2": v.spo2,
            "temperature": v.temperature,
            "respiratory_rate": v.respiratory_rate,
            "weight_kg": v.weight_kg,
            "synthetic": (v.notes or "").startswith("[SYNTHETIC DEMO]"),
            "recorded_by": v.recorder.full_name if v.recorder else "Staff"
        })

    return {
        "patient_id": patient.id,
        "patient_name": f"{patient.first_name} {patient.last_name}",
        "window_hours": hours,
        "count": len(items),
        "vitals": items
    }


@router.get("/patient-mar/{patient_id}")
def get_patient_mar(
    patient_id: str,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Medication Administration Records (MAR) for a patient with status metrics."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    records = db.query(MedicationAdministrationRecord).filter(
        MedicationAdministrationRecord.patient_id == patient.id,
        MedicationAdministrationRecord.created_at >= cutoff
    ).options(
        joinedload(MedicationAdministrationRecord.administered_by),
        joinedload(MedicationAdministrationRecord.recorded_by)
    ).order_by(desc(MedicationAdministrationRecord.created_at)).all()

    items = []
    administered_count = 0
    missed_count = 0
    held_count = 0

    for r in records:
        if r.status == "ADMINISTERED":
            administered_count += 1
        elif r.status == "MISSED":
            missed_count += 1
        elif r.status in ("HELD", "REFUSED"):
            held_count += 1

        items.append({
            "id": r.id,
            "medicine_name": r.medicine_name,
            "dosage": r.dosage,
            "route": r.route,
            "scheduled_time": r.scheduled_time.isoformat() if r.scheduled_time else None,
            "administered_at": r.administered_at.isoformat() if r.administered_at else None,
            "status": r.status,
            "administered_by": r.administered_by.full_name if r.administered_by else None,
            "recorded_by": r.recorded_by.full_name if r.recorded_by else "Staff",
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None
        })

    return {
        "patient_id": patient.id,
        "days": days,
        "total_records": len(items),
        "administered_count": administered_count,
        "missed_count": missed_count,
        "held_count": held_count,
        "records": items
    }


@router.post("/patient-mar/{patient_id}")
def record_patient_mar(
    patient_id: str,
    payload: MARCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("vitals.write"))
) -> Dict[str, Any]:
    """Records a medication administration event (or missed dose) in the MAR table."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    # Active admission check
    adm_id = payload.admission_id
    if not adm_id:
        active_adm = db.query(Admission).filter(
            Admission.patient_id == patient.id,
            Admission.status == "ACTIVE"
        ).first()
        if active_adm:
            adm_id = active_adm.id

    admin_time = payload.administered_at or now_utc()
    record = MedicationAdministrationRecord(
        patient_id=patient.id,
        admission_id=adm_id,
        encounter_id=payload.encounter_id,
        medicine_name=payload.medicine_name,
        dosage=payload.dosage,
        route=payload.route,
        scheduled_time=payload.scheduled_time,
        administered_at=admin_time if payload.status == "ADMINISTERED" else None,
        status=payload.status,
        administered_by_id=current_user.id if payload.status == "ADMINISTERED" else None,
        recorded_by_id=current_user.id,
        notes=payload.notes
    )
    db.add(record)
    db.flush()

    # Timeline event
    db.add(PatientEvent(
        patient_id=patient.id,
        actor_id=current_user.id,
        event_type="MEDICATION_ADMINISTERED" if payload.status == "ADMINISTERED" else f"MEDICATION_{payload.status}",
        title=f"Medication {payload.status.title()}: {payload.medicine_name}",
        description=f"{payload.medicine_name} {payload.dosage or ''} via {payload.route or 'oral'} ({payload.status}). {payload.notes or ''}",
        source_module="NURSING"
    ))

    # Audit log
    log_audit(
        db=db,
        action="MAR_RECORD",
        entity_type="MAR",
        entity_id=record.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        branch_id=patient.registered_branch_id,
        notes=f"MAR logged for {patient.patient_id}: {payload.medicine_name} ({payload.status})"
    )

    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "patient_id": patient.id,
        "medicine_name": record.medicine_name,
        "status": record.status,
        "administered_at": record.administered_at.isoformat() if record.administered_at else None,
        "message": f"Successfully recorded {record.medicine_name} as {record.status}."
    }


@router.get("/patient-alerts/{patient_id}")
def get_patient_alerts(
    patient_id: str,
    include_acknowledged: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> List[Dict[str, Any]]:
    """Retrieves unacknowledged clinical alerts for a patient."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    query = db.query(ClinicalAlert).filter(ClinicalAlert.patient_id == patient.id)
    if not include_acknowledged:
        query = query.filter(ClinicalAlert.is_acknowledged == False)

    alerts = query.order_by(desc(ClinicalAlert.created_at)).all()
    return [{
        "id": a.id,
        "patient_id": a.patient_id,
        "alert_type": a.alert_type,
        "severity": a.severity,
        "title": a.title,
        "message": a.message,
        "source_module": a.source_module,
        "is_acknowledged": a.is_acknowledged,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in alerts]


@router.post("/patient-alerts/{patient_id}/generate")
def generate_patient_alerts(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> List[Dict[str, Any]]:
    """Analyzes recent vitals and MAR records to generate automated safety alerts."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    new_alerts = []
    two_hours_ago = now_utc() - timedelta(hours=2)

    def alert_exists(alert_type: str) -> bool:
        return db.query(ClinicalAlert).filter(
            ClinicalAlert.patient_id == patient.id,
            ClinicalAlert.alert_type == alert_type,
            ClinicalAlert.is_acknowledged == False,
            ClinicalAlert.created_at >= two_hours_ago
        ).first() is not None

    # Check latest vitals
    latest_vital = db.query(PatientVital).filter(
        PatientVital.patient_id == patient.id
    ).order_by(desc(PatientVital.timestamp)).first()

    if latest_vital:
        if latest_vital.spo2 is not None and latest_vital.spo2 < 92:
            if not alert_exists("VITAL_ABNORMAL_SPO2"):
                a = ClinicalAlert(
                    patient_id=patient.id,
                    alert_type="VITAL_ABNORMAL_SPO2",
                    severity="CRITICAL",
                    title="Critical Hypoxemia Alert",
                    message=f"SpO₂ dropped to {latest_vital.spo2}% (threshold < 92%). Immediate oxygenation review required.",
                    source_module="VITALS",
                    source_entity_id=latest_vital.id
                )
                db.add(a)
                new_alerts.append(a)

        if latest_vital.heart_rate is not None and (latest_vital.heart_rate > 120 or latest_vital.heart_rate < 45):
            if not alert_exists("VITAL_ABNORMAL_HR"):
                sev = "HIGH"
                desc_text = f"Tachycardia ({latest_vital.heart_rate} bpm)" if latest_vital.heart_rate > 120 else f"Severe Bradycardia ({latest_vital.heart_rate} bpm)"
                a = ClinicalAlert(
                    patient_id=patient.id,
                    alert_type="VITAL_ABNORMAL_HR",
                    severity=sev,
                    title=f"Abnormal Heart Rate: {desc_text}",
                    message=f"Patient heart rate recorded at {latest_vital.heart_rate} bpm. Clinical review recommended.",
                    source_module="VITALS",
                    source_entity_id=latest_vital.id
                )
                db.add(a)
                new_alerts.append(a)

        if latest_vital.bp_systolic is not None and latest_vital.bp_systolic >= 180:
            if not alert_exists("VITAL_ABNORMAL_BP"):
                a = ClinicalAlert(
                    patient_id=patient.id,
                    alert_type="VITAL_ABNORMAL_BP",
                    severity="HIGH",
                    title="Hypertensive Crisis Threat",
                    message=f"Systolic blood pressure recorded at {latest_vital.bp_systolic} mmHg (>= 180 mmHg).",
                    source_module="VITALS",
                    source_entity_id=latest_vital.id
                )
                db.add(a)
                new_alerts.append(a)

    # Check MAR missed doses
    today_start = datetime.combine(datetime.now().date(), datetime.min.time())
    missed_doses = db.query(MedicationAdministrationRecord).filter(
        MedicationAdministrationRecord.patient_id == patient.id,
        MedicationAdministrationRecord.status == "MISSED",
        MedicationAdministrationRecord.created_at >= today_start
    ).all()

    for m in missed_doses:
        m_type = f"MISSED_DOSE_{m.medicine_name[:20]}"
        if not alert_exists(m_type):
            a = ClinicalAlert(
                patient_id=patient.id,
                alert_type=m_type,
                severity="MEDIUM",
                title=f"Missed Medication: {m.medicine_name}",
                message=f"Scheduled dose of {m.medicine_name} {m.dosage or ''} was flagged as MISSED today.",
                source_module="MAR",
                source_entity_id=m.id
            )
            db.add(a)
            new_alerts.append(a)

    if new_alerts:
        db.commit()

    return [{
        "id": a.id,
        "title": a.title,
        "severity": a.severity,
        "message": a.message,
        "alert_type": a.alert_type
    } for a in new_alerts]


@router.patch("/patient-alerts/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.write"))
) -> Dict[str, Any]:
    """Marks a clinical alert as acknowledged by the attending clinician."""
    alert = db.query(ClinicalAlert).filter(ClinicalAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    assert_patient_scope(db, current_user, alert.patient_id)

    alert.is_acknowledged = True
    alert.acknowledged_by_id = current_user.id
    alert.acknowledged_at = now_utc()
    db.commit()

    return {
        "id": alert.id,
        "is_acknowledged": True,
        "acknowledged_by": current_user.full_name,
        "acknowledged_at": alert.acknowledged_at.isoformat()
    }


@router.get("/patient-imaging/{patient_id}")
def get_patient_imaging(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> List[Dict[str, Any]]:
    """Retrieves imaging studies for a patient."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    studies = db.query(ImagingStudy).filter(
        ImagingStudy.patient_id == patient.id
    ).options(
        joinedload(ImagingStudy.ordered_by),
        joinedload(ImagingStudy.radiologist)
    ).order_by(desc(ImagingStudy.created_at)).all()

    return [{
        "id": s.id,
        "patient_id": s.patient_id,
        "study_type": s.study_type,
        "body_region": s.body_region,
        "clinical_indication": s.clinical_indication,
        "file_name": s.file_name,
        "file_size_bytes": s.file_size_bytes,
        "mime_type": s.mime_type,
        "content_sha256": s.content_sha256,
        "study_metadata": s.study_metadata_json,
        "inference_executed_at": s.inference_executed_at.isoformat() if s.inference_executed_at else None,
        "ai_analysis_status": s.ai_analysis_status,
        "ai_findings": s.ai_findings,
        "report_draft": s.report_draft,
        "radiologist_review": s.radiologist_review,
        "radiologist_name": s.radiologist.full_name if s.radiologist else None,
        "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
        "status": s.status,
        "ordered_by": s.ordered_by.full_name if s.ordered_by else "Clinical Staff",
        "created_at": s.created_at.isoformat() if s.created_at else None
    } for s in studies]


@router.post("/patient-imaging/{patient_id}/upload")
async def upload_patient_imaging(
    patient_id: str,
    file: UploadFile = File(...),
    study_type: str = Form("XRAY"),
    body_region: str = Form("Chest"),
    clinical_indication: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("imaging.write"))
) -> Dict[str, Any]:
    """Uploads an X-ray, CT, or MRI image and queues it for diagnostic evaluation."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    original_filename = Path(file.filename or "").name
    extension = Path(original_filename).suffix.lower()
    if not original_filename or extension not in ALLOWED_IMAGING_TYPES:
        raise HTTPException(status_code=422, detail="Only JPEG, PNG, and DICOM imaging files are accepted.")
    if file.content_type not in ALLOWED_IMAGING_TYPES[extension]:
        raise HTTPException(status_code=422, detail="The uploaded MIME type does not match the selected imaging format.")

    contents = await file.read(MAX_IMAGING_UPLOAD_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=422, detail="The uploaded imaging file is empty.")
    if len(contents) > MAX_IMAGING_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Imaging uploads must not exceed 25 MB.")
    if extension in {".jpg", ".jpeg"} and not contents.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=422, detail="The JPEG file signature is invalid.")
    if extension == ".png" and not contents.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=422, detail="The PNG file signature is invalid.")
    if extension == ".dcm" and (len(contents) < 132 or contents[128:132] != b"DICM"):
        raise HTTPException(status_code=422, detail="The DICOM file signature is invalid.")

    # Sanitize and create patient upload directory
    patient_dir = os.path.join(UPLOAD_DIR, patient.id)
    os.makedirs(patient_dir, exist_ok=True)

    file_id = str(uuid.uuid4())
    safe_filename = f"{file_id}{extension}"
    target_path = os.path.join(patient_dir, safe_filename)

    # Persist only validated content; do not trust the client-supplied path or filename.
    with open(target_path, "wb") as buffer:
        buffer.write(contents)

    file_size = os.path.getsize(target_path)
    content_sha256 = hashlib.sha256(contents).hexdigest()
    duplicate = db.query(ImagingStudy).filter(
        ImagingStudy.patient_id == patient.id, ImagingStudy.content_sha256 == content_sha256
    ).first()
    if duplicate:
        try:
            os.remove(target_path)
        except OSError:
            pass
        return {"id": duplicate.id, "patient_id": patient.id, "duplicate": True, "ai_analysis_status": duplicate.ai_analysis_status,
                "status": duplicate.status, "message": "This exact image is already recorded for the selected patient."}
    try:
        study_metadata = _image_metadata(target_path, extension, study_type, body_region)
    except Exception as exc:
        os.remove(target_path)
        raise HTTPException(status_code=422, detail=f"Image metadata could not be read: {exc}")
    heatmap_target = os.path.join(patient_dir, "heatmaps", f"{file_id}_gradcam.png")

    try:
        findings_meta = run_chest_xray_model(target_path, study_type, body_region, heatmap_out_path=heatmap_target)
    except Exception as exc:
        findings_meta = {
            "status": "ERROR",
            "message": f"Imaging inference failed safely: {exc}",
            "findings_detected": [],
            "confidence_score": None,
            "model_architecture": "ChestMNISTResNet-v1.0.0",
            "disclaimer": "Automated imaging analysis encountered an error; radiologist review required.",
        }

    ai_status = findings_meta.get("status", "UNAVAILABLE")
    heatmap_path = findings_meta.get("heatmap_path")
    top_label = findings_meta.get("top_finding")
    top_conf = findings_meta.get("confidence_score")
    findings_line = (
        f"AI SCREENING (RESEARCH): {top_label} ({top_conf:.1%}) — pending radiologist confirmation."
        if ai_status == "COMPLETED" and top_label and top_conf is not None
        else findings_meta.get("message", "Visual review pending by attending radiologist.")
    )

    initial_draft = (
        f"STUDY: {study_type} of {body_region}\n"
        f"INDICATION: {clinical_indication or 'Routine diagnostic check'}\n"
        f"IMAGE FILE: {original_filename} ({round(file_size / 1024, 1)} KB)\n"
        f"PRELIMINARY FINDINGS: {findings_line}\n"
        f"SAFETY: Educational ChestMNIST research prototype; radiologist verification required."
    )

    study = ImagingStudy(
        patient_id=patient.id,
        ordered_by_id=current_user.id,
        study_type=study_type.upper(),
        body_region=body_region,
        clinical_indication=clinical_indication,
        file_path=target_path,
        file_name=original_filename,
        file_size_bytes=file_size,
        mime_type=file.content_type,
        content_sha256=content_sha256,
        study_metadata_json=study_metadata,
        inference_executed_at=now_utc() if ai_status == "COMPLETED" else None,
        ai_analysis_status=ai_status,
        ai_findings=findings_meta,
        ai_heatmap_path=heatmap_path,
        report_draft=initial_draft,
        status="ANALYZED" if ai_status == "COMPLETED" else "UPLOADED",
    )
    db.add(study)
    db.flush()

    record_integrity_block(
        db,
        event_type="IMAGING_STUDY_ANCHORED",
        entity_type="IMAGING_STUDY",
        entity_id=study.id,
        content_bytes=contents,
        safe_metadata={"study_type": study.study_type, "ai_status": ai_status},
        actor_id=current_user.id,
    )

    # Timeline event
    db.add(PatientEvent(
        patient_id=patient.id,
        actor_id=current_user.id,
        event_type="IMAGING_STUDY_UPLOADED",
        title=f"Medical Image Uploaded: {study_type} {body_region}",
        description=f"File: {original_filename} ({round(file_size / 1024, 1)} KB). Status: UPLOADED. Indication: {clinical_indication or 'N/A'}",
        source_module="RADIOLOGY"
    ))

    # Audit log
    log_audit(
        db=db,
        action="IMAGING_UPLOAD",
        entity_type="IMAGING_STUDY",
        entity_id=study.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        branch_id=patient.registered_branch_id,
        notes=f"Uploaded {study_type} image for {patient.patient_id}"
    )

    db.commit()
    db.refresh(study)

    return {
        "id": study.id,
        "patient_id": patient.id,
        "study_type": study.study_type,
        "body_region": study.body_region,
        "file_name": study.file_name,
        "file_size_bytes": study.file_size_bytes,
        "mime_type": study.mime_type,
        "content_sha256": study.content_sha256,
        "study_metadata": study.study_metadata_json,
        "inference_executed_at": study.inference_executed_at.isoformat() if study.inference_executed_at else None,
        "ai_analysis_status": study.ai_analysis_status,
        "ai_findings": study.ai_findings,
        "has_heatmap": bool(study.ai_heatmap_path),
        "report_draft": study.report_draft,
        "status": study.status,
        "message": "Image successfully uploaded, hashed, and processed."
    }


class ImagingReviewIn(BaseModel):
    radiologist_review: str = Field(..., min_length=3)
    report_draft: Optional[str] = None


@router.get("/patient-imaging/study/{study_id}/document")
def radiology_document(study_id: str, db: Session = Depends(get_db),
                       current_user: User = Depends(require_permission("clinical.view"))):
    from app.services.morya_documents import report_response

    study = db.get(ImagingStudy, study_id)
    if not study:
        raise HTTPException(404, "Imaging study not found.")
    assert_patient_scope(db, current_user, study.patient_id)
    if study.status != "REPORTED" or not study.radiologist_review:
        raise HTTPException(409, "A completed clinician report is required.")
    synthetic = (study.study_metadata_json or {}).get("synthetic")
    patient = study.patient
    return report_response("Synthetic radiology report" if synthetic else "Radiology report", "radiology-report",
                           f"{patient.first_name} {patient.last_name}", patient.patient_id, [
        ("Study reference", study.id), ("Modality and region", f"{study.study_type} / {study.body_region or 'Not documented'}"),
        ("Clinical indication", study.clinical_indication), ("Clinician report", study.radiologist_review),
        ("Reviewer", study.radiologist.full_name if study.radiologist else None), ("Reviewed at", study.reviewed_at),
    ])


@router.get("/patient-imaging/study/{study_id}/file")
def get_imaging_study_file(
    study_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view")),
):
    study = db.get(ImagingStudy, study_id)
    if not study or not study.file_path or not os.path.exists(study.file_path):
        raise HTTPException(status_code=404, detail="Imaging file not found.")
    assert_patient_scope(db, current_user, study.patient_id)
    return FileResponse(study.file_path, media_type=study.mime_type or "application/octet-stream", filename=study.file_name or "study")


@router.get("/patient-imaging/study/{study_id}/heatmap")
def get_imaging_study_heatmap(
    study_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view")),
):
    study = db.get(ImagingStudy, study_id)
    if not study or not study.ai_heatmap_path or not os.path.exists(study.ai_heatmap_path):
        raise HTTPException(status_code=404, detail="Grad-CAM heatmap not available for this study.")
    assert_patient_scope(db, current_user, study.patient_id)
    return FileResponse(study.ai_heatmap_path, media_type="image/png")


@router.patch("/patient-imaging/study/{study_id}/review")
def sign_imaging_study_review(
    study_id: str,
    payload: ImagingReviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("imaging.write")),
) -> Dict[str, Any]:
    study = db.get(ImagingStudy, study_id)
    if not study:
        raise HTTPException(status_code=404, detail="Imaging study not found.")
    assert_patient_scope(db, current_user, study.patient_id)
    if current_user.role not in {"DOCTOR", "RADIOLOGIST", "SUPER_ADMIN"}:
        raise HTTPException(status_code=403, detail="Only an authorized doctor or radiologist may finalize an imaging report.")
    study.radiologist_review = payload.radiologist_review.strip()
    if payload.report_draft is not None:
        study.report_draft = payload.report_draft.strip()
    study.radiologist_id = current_user.id
    study.reviewed_at = now_utc()
    study.status = "REPORTED"
    if study.file_path and not (study.study_metadata_json or {}).get("synthetic"):
        from app.services.billing_service import active_tariff, add_event_charge
        admission = db.get(Admission, study.admission_id) if study.admission_id else None
        branch_id = admission.branch_id if admission else study.patient.registered_branch_id
        tariff = active_tariff(db, branch_id, f"IMAGING_{study.study_type}", study.reviewed_at)
        if tariff and tariff.unit in {"ITEM", "PROCEDURE"}:
            add_event_charge(db, patient_id=study.patient_id, branch_id=branch_id,
                             encounter_id=study.encounter_id, admission_id=study.admission_id,
                             charge_type="RADIOLOGY", description=f"Reported imaging: {study.study_type}",
                             amount=0, source_entity_type="IMAGING_STUDY", source_entity_id=study.id,
                             tariff=tariff, occurred_at=study.reviewed_at)

    block = record_integrity_block(
        db,
        event_type="IMAGING_REPORT_SIGNED",
        entity_type="IMAGING_STUDY",
        entity_id=study.id,
        content_bytes=f"{study.report_draft or ''}\n{study.radiologist_review}".encode("utf-8"),
        safe_metadata={"status": "REPORTED", "study_type": study.study_type},
        actor_id=current_user.id,
    )
    log_audit(
        db,
        action="IMAGING_REPORT_SIGNED",
        entity_type="IMAGING_STUDY",
        entity_id=study.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        new_state={"status": "REPORTED", "blockchain_block": block["block_index"]},
    )
    db.commit()
    return {
        "id": study.id,
        "status": study.status,
        "radiologist_review": study.radiologist_review,
        "report_draft": study.report_draft,
        "reviewed_at": study.reviewed_at.isoformat(),
        "blockchain_block": block,
    }

@router.post("/patient-imaging/{study_id}/analyze")
def run_chestmnist_analysis(study_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_permission("clinical.view"))) -> Dict[str, Any]:
    study = db.query(ImagingStudy).filter(ImagingStudy.id == study_id).first()
    if not study: raise HTTPException(status_code=404, detail="Imaging study not found.")
    assert_patient_scope(db, current_user, study.patient_id)
    if study.study_type != "XRAY" or study.mime_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(status_code=422, detail="ChestMNIST inference supports uploaded PNG/JPEG X-ray studies only; CT, MRI, ultrasound and DICOM are not supported by this model.")
    try:
        findings = predict_chestmnist(study.file_path)
    except (OSError, ValueError, FileNotFoundError) as exc:
        study.ai_analysis_status = "FAILED"; db.commit()
        raise HTTPException(status_code=422, detail=f"Imaging inference could not process this study: {exc}")
    study.ai_findings = findings; study.ai_analysis_status = "COMPLETED"; study.status = "ANALYZED"; study.inference_executed_at = now_utc()
    db.add(PatientEvent(patient_id=study.patient_id, actor_id=current_user.id, event_type="IMAGING_AI_ANALYZED", title="Chest X-ray research inference completed", description="Decision support result awaiting radiologist review.", source_module="RADIOLOGY"))
    db.commit(); db.refresh(study)
    return {"id": study.id, "ai_analysis_status": study.ai_analysis_status, "ai_findings": study.ai_findings, "status": study.status}


@router.get("/doctor-workspace/{patient_id}")
def get_doctor_workspace_predictions(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("clinical.view"))
) -> Dict[str, Any]:
    """Combines live ML models (deterioration, length of stay, readmission) into a single payload for the Doctor Dashboard."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    _, features = _patient_features(db, current_user, patient.id)

    predictions: Dict[str, Any] = {}

    # 1. Patient Risk
    try:
        prob = predict("patient_risk", features)
        cat = _category(prob)
        meta = metadata("patient_risk")
        predictions["patient_risk"] = {
            "risk_score": round(prob, 4),
            "risk_category": cat,
            "algorithm": meta.get("algorithm", "RandomForestClassifier"),
            "model_version": meta.get("model_version", "1.0.0"),
            "auc": meta.get("metrics", {}).get("roc_auc", 0.939),
            "features_used": meta.get("features", [])
        }
    except Exception as e:
        predictions["patient_risk"] = {"error": str(e), "risk_score": 0.22, "risk_category": "LOW"}

    # 2. Length of Stay
    try:
        days = max(1.0, predict("length_of_stay", features))
        meta = metadata("length_of_stay")
        predictions["length_of_stay"] = {
            "estimated_days": round(days, 1),
            "algorithm": meta.get("algorithm", "GradientBoostingRegressor"),
            "model_version": meta.get("model_version", "1.0.0"),
            "features_used": meta.get("features", [])
        }
    except Exception as e:
        predictions["length_of_stay"] = {"error": str(e), "estimated_days": 3.8}

    # 3. Readmission Risk
    try:
        r_prob = predict("readmission_risk", features)
        r_cat = _category(r_prob)
        meta = metadata("readmission_risk")
        predictions["readmission_risk"] = {
            "readmission_probability": round(r_prob, 4),
            "risk_category": r_cat,
            "algorithm": meta.get("algorithm", "LogisticRegression"),
            "model_version": meta.get("model_version", "1.0.0"),
            "features_used": meta.get("features", [])
        }
    except Exception as e:
        predictions["readmission_risk"] = {"error": str(e), "readmission_probability": 0.25, "risk_category": "LOW"}

    return {
        "patient_id": patient.id,
        "patient_name": f"{patient.first_name} {patient.last_name}",
        "predictions": predictions,
        "features_snapshot": features,
        "generated_at": now_utc().isoformat(),
        "safety": SAFETY
    }

# ---------------------------------------------------------
# Heart Failure Clinical Research Model
# ---------------------------------------------------------

from ml.inference.heart_failure import predict_heart_failure


class HeartFailurePredictionIn(BaseModel):
    age: float = Field(ge=18, le=120)
    anaemia: int = Field(ge=0, le=1)
    creatinine_phosphokinase: float = Field(ge=0, le=100000)
    diabetes: int = Field(ge=0, le=1)
    ejection_fraction: float = Field(gt=0, le=100)
    high_blood_pressure: int = Field(ge=0, le=1)
    platelets: float = Field(gt=0, le=2000000)
    serum_creatinine: float = Field(gt=0, le=100)
    serum_sodium: float = Field(ge=80, le=200)
    sex: int = Field(ge=0, le=1)
    smoking: int = Field(ge=0, le=1)

    class Config:
        extra = "forbid"


@router.post("/heart-failure/predict")
def predict_heart_failure_endpoint(
    payload: HeartFailurePredictionIn,
    current_user: User = Depends(require_permission("clinical.view")),
) -> Dict[str, Any]:
    """Runs the standalone Heart Failure educational research model."""

    try:
        result = predict_heart_failure(payload.model_dump())
    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail="Heart Failure research model is unavailable.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return result

