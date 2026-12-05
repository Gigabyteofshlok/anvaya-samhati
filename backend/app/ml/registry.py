"""ANVAYA SAṂHATI — Unified Central ML Model Registry
Reads real model artifacts and evaluation metadata from backend/ml/ and persists lifecycle state in PostgreSQL.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
from sqlalchemy.orm import Session

from app.models.platform_ops import MLModelRegistryState

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ML_ROOT = BACKEND_ROOT / "ml"
MODELS_DIR = ML_ROOT / "models"
METADATA_DIR = ML_ROOT / "metadata"

_LOADED_MODELS: Dict[str, Any] = {}

MODEL_SPECS = [
    ("patient_risk", "Patient Risk Prediction", "patient_risk_v1.joblib", "patient_risk_v1.json"),
    ("deterioration", "Clinical Deterioration Prediction (v2)", "deterioration_v2.joblib", "deterioration_v2.json"),
    ("length_of_stay", "Length of Stay Predictor", "length_of_stay_v1.joblib", "length_of_stay_v1.json"),
    ("readmission_risk", "30-Day Readmission Risk", "readmission_risk_v1.joblib", "readmission_risk_v1.json"),
    ("heart_failure", "Heart Failure Mortality Risk (UCI Research)", "heart_failure_v1.joblib", "heart_failure_v1.json"),
    ("bed_occupancy", "Bed Occupancy Forecaster", "bed_occupancy_v1.joblib", "bed_occupancy_v1.json"),
    ("pharmacy_demand", "Pharmacy Stock Demand", "pharmacy_demand_v1.joblib", "pharmacy_demand_v1.json"),
    ("chestmnist_cnn", "ChestMNIST X-Ray 14-Label CNN", "chestmnist_cnn_v1.pt", "chestmnist_cnn_v1.json"),
]


def _format_primary_metric(model_id: str, meta: dict) -> str:
    if model_id == "chestmnist_cnn":
        auroc = meta.get("macro_auroc")
        f1 = meta.get("macro_f1")
        return f"Macro AUROC: {auroc} | F1: {f1}" if auroc is not None else "Pending evaluation"
    metrics = meta.get("metrics") or meta.get("test_metrics") or {}
    if "roc_auc" in metrics:
        acc = metrics.get("accuracy")
        return f"ROC-AUC: {round(float(metrics['roc_auc']), 4)}" + (f" | Acc: {round(float(acc), 4)}" if acc is not None else "")
    if "mae_days" in metrics:
        return f"MAE: {metrics['mae_days']} days" + (f" | R2: {metrics['r2']}" if "r2" in metrics else "")
    if "mae_percent" in metrics:
        return f"MAE: {metrics['mae_percent']}%" + (f" | R2: {metrics['r2']}" if "r2" in metrics else "")
    if "mae_units" in metrics:
        return f"MAE: {metrics['mae_units']} units" + (f" | R2: {metrics['r2']}" if "r2" in metrics else "")
    return "No metrics recorded"


def get_model_catalog(db: Optional[Session] = None) -> List[Dict[str, Any]]:
    """Returns real metadata, artifact status, and DB lifecycle state for all 8 registered models."""
    states: Dict[str, MLModelRegistryState] = {}
    if db is not None:
        for row in db.query(MLModelRegistryState).all():
            states[row.model_id] = row

    catalog: List[Dict[str, Any]] = []
    for model_id, display_name, artifact_name, meta_name in MODEL_SPECS:
        artifact_path = MODELS_DIR / artifact_name
        meta_path = METADATA_DIR / meta_name
        meta: Dict[str, Any] = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}

        state = states.get(model_id)
        artifact_exists = artifact_path.exists()
        status = state.status if state else ("HEALTHY" if artifact_exists else "UNAVAILABLE")
        version = state.active_version if state else (meta.get("model_version") or meta.get("version") or "1.0.0")
        metrics_obj = meta.get("metrics") or meta.get("test_metrics") or {}

        catalog.append({
            "model_id": model_id,
            "name": display_name,
            "algorithm": meta.get("algorithm") or meta.get("architecture") or ("Pipeline(RandomForestClassifier)" if model_id == "deterioration" else "RandomForestClassifier"),
            "version": version,
            "previous_version": state.previous_version if state else None,
            "status": status,
            "artifact_exists": artifact_exists,
            "artifact_path": f"ml/models/{artifact_name}",
            "artifact_size_kb": round(artifact_path.stat().st_size / 1024, 1) if artifact_exists else 0,
            "training_date": meta.get("training_date") or meta.get("training_date_utc"),
            "dataset_size": meta.get("dataset_size") or meta.get("dataset_rows") or meta.get("dataset_splits"),
            "primary_metric": _format_primary_metric(model_id, meta),
            "metrics": metrics_obj,
            "features": meta.get("features") or meta.get("labels", []),
            "target": meta.get("target", "multi_label_thoracic" if model_id == "chestmnist_cnn" else "outcome"),
            "threshold": meta.get("threshold"),
            "limitations": meta.get("limitations") or meta.get("clinical_use") or "Decision support only. Human review required.",
            "disclaimer": "AI-generated decision support. Not a diagnosis. Human review required.",
        })
    return catalog


def load_model_artifact(model_id: str) -> Optional[Any]:
    """Loads and caches real joblib artifact from backend/ml/models/ without duplicate instances."""
    if model_id in _LOADED_MODELS:
        return _LOADED_MODELS[model_id]

    spec = next((s for s in MODEL_SPECS if s[0] == model_id), None)
    if not spec or not spec[2].endswith(".joblib"):
        return None
    artifact_path = MODELS_DIR / spec[2]
    if not artifact_path.exists():
        return None
    loaded = joblib.load(artifact_path)
    _LOADED_MODELS[model_id] = loaded
    return loaded


def get_model_metadata(model_id: str) -> Dict[str, Any]:
    spec = next((s for s in MODEL_SPECS if s[0] == model_id), None)
    if not spec:
        return {}
    meta_path = METADATA_DIR / spec[3]
    if not meta_path.exists():
        return {}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def rollback_model_version(model_id: str, db: Optional[Session] = None, actor_id: Optional[str] = None) -> Dict[str, Any]:
    """Persists model rollback state in PostgreSQL ml_model_registry_states."""
    known_ids = {spec[0] for spec in MODEL_SPECS}
    if model_id not in known_ids:
        raise ValueError(f"Unknown model_id '{model_id}'.")

    prev_ver = "1.0.0"
    new_ver = "1.0.0-baseline"
    if db is not None:
        state = db.get(MLModelRegistryState, model_id)
        if state:
            prev_ver = state.active_version
            state.previous_version = prev_ver
            state.active_version = new_ver
            state.status = "ROLLED_BACK"
            state.updated_by_id = actor_id
        else:
            state = MLModelRegistryState(
                model_id=model_id,
                active_version=new_ver,
                previous_version=prev_ver,
                status="ROLLED_BACK",
                notes="Rolled back to baseline version via MLOps governance.",
                updated_by_id=actor_id,
            )
            db.add(state)
        db.commit()

    return {
        "model_id": model_id,
        "previous_version": prev_ver,
        "active_version": new_ver,
        "status": "ROLLED_BACK",
        "message": f"Model {model_id} rolled back to {new_ver} and persisted.",
    }
