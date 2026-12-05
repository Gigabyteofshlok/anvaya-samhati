"""Inference endpoints backed by explicit, versioned joblib artifacts and persisted prediction logs."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.ml.inference_gateway import serve_prediction
from app.models.admission import Admission
from app.models.bed import Bed
from app.models.clinical import PatientEvent, PatientVital
from app.models.identity import User
from app.models.organization import Branch, Ward
from app.models.patient import Patient, PatientCondition
from app.models.phase5 import InventoryBatch, Medicine, StockMovement
from app.models.phase6 import LabResultValue
from app.services.audit_service import log_audit

try:
    from ml.inference.service import metadata
except ImportError:  # normal package execution from backend root
    from backend.ml.inference.service import metadata

router = APIRouter(prefix="/ai", tags=["AI decision support"])
SAFETY = "AI-generated decision support. Not a diagnosis. Human review required."


class PatientPredictionIn(BaseModel):
    patient_id: str


def _bucket(value: str, count: int) -> int:
    return sum(value.encode("utf-8")) % count


def _patient_features(db: Session, user: User, requested_id: str) -> tuple[Patient, dict]:
    patient = db.query(Patient).filter((Patient.id == requested_id) | (Patient.patient_id == requested_id)).first()
    if not patient:
        raise HTTPException(404, "Patient not found.")
    assert_patient_scope(db, user, patient.id)
    latest = db.query(PatientVital).filter(PatientVital.patient_id == patient.id).order_by(PatientVital.timestamp.desc()).first()
    active = db.query(Admission).filter(Admission.patient_id == patient.id, Admission.status == "ACTIVE").first()
    values = db.query(LabResultValue).join(LabResultValue.component).filter(LabResultValue.numeric_value.is_not(None)).all()
    hemoglobin, wbc = 12.5, 7800.0
    for value in values:
        if value.result and value.result.order and value.result.order.patient_id == patient.id:
            name = value.component.name.upper()
            if "HEMOGLOBIN" in name:
                hemoglobin = value.numeric_value
            if "WBC" in name or "WHITE" in name:
                wbc = value.numeric_value
    age = date.today().year - patient.date_of_birth.year - ((date.today().month, date.today().day) < (patient.date_of_birth.month, patient.date_of_birth.day))
    return patient, {
        "age": age,
        "heart_rate": latest.heart_rate if latest and latest.heart_rate else 82,
        "systolic_bp": latest.bp_systolic if latest and latest.bp_systolic else 122,
        "temperature": (latest.temperature - 32) * 5 / 9 if latest and latest.temperature and latest.temperature > 45 else (latest.temperature if latest and latest.temperature else 37.0),
        "spo2": latest.spo2 if latest and latest.spo2 else 96,
        "respiratory_rate": latest.respiratory_rate if latest and latest.respiratory_rate else 18,
        "hemoglobin": hemoglobin,
        "wbc": wbc,
        "condition_count": db.query(PatientCondition).filter(PatientCondition.patient_id == patient.id, PatientCondition.status == "ACTIVE").count(),
        "admission_type": {"EMERGENCY": 2, "ELECTIVE": 1}.get(active.admission_type if active else "", 0),
    }


def _category(probability: float) -> str:
    return "HIGH" if probability >= 0.67 else "MODERATE" if probability >= 0.34 else "LOW"


def _record_prediction(db: Session, user: User, patient: Patient, model_name: str, value: float) -> None:
    db.add(PatientEvent(
        patient_id=patient.id,
        actor_id=user.id,
        event_type="AI_PREDICTION_GENERATED",
        title=f"AI decision support: {model_name}",
        description=f"Synthetic-trained model output: {value:.3f}",
        source_module="AI",
    ))
    log_audit(
        db,
        action="AI_PREDICTION_GENERATED",
        entity_type="AI_MODEL",
        entity_id=model_name,
        actor_id=user.id,
        actor_email=user.email,
        new_state={"value": value, "model_version": "1.0.0"},
    )
    db.commit()


@router.post("/patient-risk")
def patient_risk(data: PatientPredictionIn, db: Session = Depends(get_db), current_user: User = Depends(require_permission("ai.view"))):
    patient, features = _patient_features(db, current_user, data.patient_id)
    served = serve_prediction("patient_risk", features, db=db, patient_id=patient.id, actor_id=current_user.id)
    probability = float(served["prediction"]["risk_score"])
    _record_prediction(db, current_user, patient, "patient_risk", probability)
    return {
        "patient_id": patient.id,
        "prediction_id": served["prediction_id"],
        "risk_probability": round(probability, 3),
        "risk_category": _category(probability),
        "explanation": served["explanation"],
        "model": metadata("patient_risk"),
        "safety": SAFETY,
    }


@router.post("/length-of-stay")
def length_of_stay(data: PatientPredictionIn, db: Session = Depends(get_db), current_user: User = Depends(require_permission("ai.view"))):
    patient, features = _patient_features(db, current_user, data.patient_id)
    served = serve_prediction("length_of_stay", features, db=db, patient_id=patient.id, actor_id=current_user.id)
    days = max(1.0, float(served["prediction"]["predicted_value"]))
    _record_prediction(db, current_user, patient, "length_of_stay", days)
    return {
        "patient_id": patient.id,
        "prediction_id": served["prediction_id"],
        "estimated_days": round(days, 1),
        "explanation": served["explanation"],
        "model": metadata("length_of_stay"),
        "safety": SAFETY,
    }


@router.post("/readmission-risk")
def readmission_risk(data: PatientPredictionIn, db: Session = Depends(get_db), current_user: User = Depends(require_permission("ai.view"))):
    patient, features = _patient_features(db, current_user, data.patient_id)
    served = serve_prediction("readmission_risk", features, db=db, patient_id=patient.id, actor_id=current_user.id)
    probability = float(served["prediction"]["risk_score"])
    _record_prediction(db, current_user, patient, "readmission_risk", probability)
    return {
        "patient_id": patient.id,
        "prediction_id": served["prediction_id"],
        "readmission_probability": round(probability, 3),
        "risk_category": _category(probability),
        "explanation": served["explanation"],
        "model": metadata("readmission_risk"),
        "safety": SAFETY,
    }


@router.get("/bed-forecast")
def bed_forecast(branch_id: str, ward_id: str | None = None, day_offset: int = 1, db: Session = Depends(get_db), current_user: User = Depends(require_permission("ai.view"))):
    if not 0 <= day_offset <= 30:
        raise HTTPException(422, "day_offset must be between 0 and 30.")
    branch = db.get(Branch, branch_id)
    if not branch:
        raise HTTPException(404, "Branch not found.")
    bed_q = db.query(Bed).filter(Bed.branch_id == branch_id)
    if ward_id:
        ward = db.get(Ward, ward_id)
        if not ward:
            raise HTTPException(404, "Ward not found.")
        bed_q = bed_q.filter(Bed.ward_id == ward_id)
    beds = bed_q.all()
    total_beds = len(beds)
    occupied_beds = sum(1 for b in beds if b.status == "OCCUPIED")
    current_occ_pct = round((occupied_beds / total_beds) * 100.0, 1) if total_beds else 0.0

    served = serve_prediction(
        "bed_occupancy",
        {
            "branch_index": _bucket(branch_id, 3),
            "ward_index": _bucket(ward_id or "all", 5),
            "day_of_week": (date.today().weekday() + day_offset) % 7,
            "day_offset": day_offset,
        },
        db=db,
        actor_id=current_user.id,
    )
    predicted = min(100.0, max(0.0, float(served["prediction"]["predicted_value"])))
    return {
        "branch_id": branch_id,
        "branch_name": branch.name,
        "ward_id": ward_id,
        "day_offset": day_offset,
        "total_beds": total_beds,
        "current_occupied_beds": occupied_beds,
        "current_occupancy_percent": current_occ_pct,
        "predicted_occupancy_percent": round(predicted, 1),
        "prediction_id": served["prediction_id"],
        "explanation": served["explanation"],
        "model": metadata("bed_occupancy"),
        "safety": SAFETY,
    }


@router.get("/pharmacy-demand")
def pharmacy_demand(medicine_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_permission("ai.view"))):
    medicine = db.get(Medicine, medicine_id)
    if not medicine:
        raise HTTPException(404, "Medicine not found.")
    batches = db.query(InventoryBatch).filter(InventoryBatch.medicine_id == medicine_id).all()
    batch_ids = [b.id for b in batches]
    stock = sum(row.quantity_on_hand for row in batches)

    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_dispenses = 0
    if batch_ids:
        movements = (
            db.query(StockMovement)
            .filter(
                StockMovement.batch_id.in_(batch_ids),
                StockMovement.movement_type == "DISPENSE",
                StockMovement.occurred_at >= seven_days_ago,
            )
            .all()
        )
        recent_dispenses = sum(abs(int(m.quantity)) for m in movements)

    served = serve_prediction(
        "pharmacy_demand",
        {
            "medication_index": _bucket(medicine_id, 12),
            "day_of_week": date.today().weekday(),
            "current_stock": stock,
            "recent_dispenses": recent_dispenses,
        },
        db=db,
        actor_id=current_user.id,
    )
    expected = max(0.0, float(served["prediction"]["predicted_value"]))
    return {
        "medicine_id": medicine_id,
        "medicine_name": medicine.generic_name,
        "current_stock": stock,
        "recent_7d_dispenses": recent_dispenses,
        "expected_demand": round(expected, 1),
        "potential_low_stock": stock < expected,
        "reorder_priority": "HIGH" if stock < expected else "MONITOR",
        "prediction_id": served["prediction_id"],
        "explanation": served["explanation"],
        "model": metadata("pharmacy_demand"),
        "safety": SAFETY,
    }


from app.ml.adapters import run_model_adapter
from app.services.patient_feature_service import prepare_patient_features


@router.post("/deterioration")
def deterioration_prediction(
    data: PatientPredictionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ai.view")),
):
    patient = db.query(Patient).filter((Patient.id == data.patient_id) | (Patient.patient_id == data.patient_id)).first()
    if not patient:
        raise HTTPException(404, "Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    feats_map, sources = prepare_patient_features(db, patient)
    return run_model_adapter(
        "deterioration",
        feats_map["deterioration"],
        patient_id=patient.id,
        contributing_sources=sources,
        db=db,
        actor_id=current_user.id,
    )


@router.post("/heart-failure")
def heart_failure_prediction(
    data: PatientPredictionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ai.view")),
):
    patient = db.query(Patient).filter((Patient.id == data.patient_id) | (Patient.patient_id == data.patient_id)).first()
    if not patient:
        raise HTTPException(404, "Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    feats_map, sources = prepare_patient_features(db, patient)
    return run_model_adapter(
        "heart_failure",
        feats_map["heart_failure"],
        patient_id=patient.id,
        contributing_sources=sources,
        db=db,
        actor_id=current_user.id,
    )


@router.get("/patient-suite/{patient_id}")
def patient_ml_suite(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ai.view")),
):
    """Runs all eligible patient-level ML adapters using authorized DB features without inventing missing values."""
    patient = db.query(Patient).filter((Patient.id == patient_id) | (Patient.patient_id == patient_id)).first()
    if not patient:
        raise HTTPException(404, "Patient not found.")
    assert_patient_scope(db, current_user, patient.id)
    feats_map, sources = prepare_patient_features(db, patient)
    results = {
        m: run_model_adapter(
            m,
            feats_map[m],
            patient_id=patient.id,
            contributing_sources=sources,
            db=db,
            actor_id=current_user.id,
        )
        for m in ("patient_risk", "deterioration", "length_of_stay", "readmission_risk", "heart_failure")
    }
    return {"patient_id": patient.id, "contributing_sources": sources, "models": results, "safety": SAFETY}
