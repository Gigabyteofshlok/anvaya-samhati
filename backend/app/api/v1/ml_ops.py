"""ANVAYA SAṂHATI — Central MLOps, Model Catalog & Governance API
Exposes centralized model catalog, unified inference endpoint, DB-persisted prediction logs, feedback capture, real KS drift tracking, and rollback controls.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.ml.drift_detector import compute_drift_metrics, evaluate_mcnemar_gate
from app.ml.inference_gateway import serve_prediction
from app.ml.registry import get_model_catalog, rollback_model_version
from app.models.identity import User
from app.models.platform_ops import MLPredictionLog

router = APIRouter(prefix="/ml", tags=["Central MLOps & Model Governance"])


class PredictRequest(BaseModel):
    features: Dict[str, Any] = Field(..., description="Feature key-value pairs for model inference")
    patient_id: Optional[str] = None


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    prediction_id: str
    model_name: str
    actual_outcome: Dict[str, Any]
    doctor_notes: Optional[str] = None


class McNemarRequest(BaseModel):
    b_discordant: int = Field(..., ge=0)
    c_discordant: int = Field(..., ge=0)


@router.get("/models")
def list_registered_models(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    """Returns the central catalog of all versioned AI models with real metadata and artifact status."""
    catalog = get_model_catalog(db)
    return {
        "total_models": len(catalog),
        "models": catalog,
    }


@router.post("/predict/{model_name}")
def predict_model(
    model_name: str,
    payload: PredictRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    """Unified inference endpoint for registered clinical or operational ML models."""
    return serve_prediction(
        model_name,
        payload.features,
        db=db,
        patient_id=payload.patient_id,
        actor_id=current_user.id,
    )


@router.get("/predictions")
def list_prediction_logs(
    model_name: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> List[Dict[str, Any]]:
    """Lists recent persisted ML inference logs from PostgreSQL."""
    q = db.query(MLPredictionLog)
    if model_name:
        q = q.filter(MLPredictionLog.model_name == model_name)
    rows = q.order_by(desc(MLPredictionLog.created_at)).limit(limit).all()
    return [
        {
            "id": r.id,
            "model_name": r.model_name,
            "model_version": r.model_version,
            "patient_id": r.patient_id,
            "prediction": r.prediction_json,
            "explanation": r.explanation_json,
            "latency_ms": r.latency_ms,
            "feedback": r.feedback_json,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/feedback")
def submit_clinical_feedback(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    """Persists verified clinical outcomes against a prediction log entry."""
    log_row = db.query(MLPredictionLog).filter(MLPredictionLog.id == payload.prediction_id).first()
    if not log_row:
        raise HTTPException(status_code=404, detail="Prediction log ID not found.")
    log_row.feedback_json = {
        "actual_outcome": payload.actual_outcome,
        "doctor_notes": payload.doctor_notes,
        "verified_by": current_user.full_name,
    }
    log_row.feedback_by_id = current_user.id
    log_row.feedback_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "status": "RECORDED",
        "prediction_id": log_row.id,
        "message": "Clinical feedback persisted to PostgreSQL evaluation log.",
    }


@router.get("/drift/status")
def get_drift_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    """Computes real Kolmogorov-Smirnov feature drift from logged predictions vs training baseline."""
    return compute_drift_metrics(db)


@router.post("/mcnemar-gate")
def run_mcnemar_gate(
    payload: McNemarRequest,
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    return evaluate_mcnemar_gate(payload.b_discordant, payload.c_discordant)


@router.post("/models/{model_name}/rollback")
def rollback_model(
    model_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mlops.view")),
) -> Dict[str, Any]:
    """Persists emergency rollback of a model to its baseline version."""
    try:
        return rollback_model_version(model_name, db=db, actor_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
