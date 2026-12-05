"""Centralized ML Model Adapters with strict schema validation, preprocessing preservation, and standardized responses."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.ml.registry import get_model_metadata, load_model_artifact
from app.models.platform_ops import MLModelRegistryState, MLPredictionLog

REVIEW_NOTICE = "AI-generated decision support. Physician review required. Not an autonomous clinical diagnosis."


MODEL_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "patient_risk": {
        "modality": "tabular_patient",
        "required_features": ["age", "heart_rate", "systolic_bp", "temperature", "spo2", "respiratory_rate"],
        "optional_features": ["hemoglobin", "wbc", "condition_count", "admission_type"],
        "feature_order": [
            "age", "heart_rate", "systolic_bp", "temperature", "spo2",
            "respiratory_rate", "hemoglobin", "wbc", "condition_count", "admission_type",
        ],
        "defaults_for_optional": {"hemoglobin": 12.5, "wbc": 7800.0, "condition_count": 0, "admission_type": 0},
        "units": {"temperature": "C", "heart_rate": "bpm", "systolic_bp": "mmHg", "spo2": "%", "respiratory_rate": "/min"},
        "supports_confidence": True,
        "risk_thresholds": {"high": 0.67, "moderate": 0.34},
    },
    "deterioration": {
        "modality": "tabular_patient",
        "required_features": ["age", "heart_rate", "systolic_bp", "temperature", "spo2", "respiratory_rate"],
        "optional_features": [
            "gender", "department", "encounter_type", "diastolic_bp",
            "diabetes", "hypertension", "cardiac_condition", "respiratory_condition",
            "previous_admissions", "previous_emergency_visits", "medication_count", "lab_abnormal_count",
        ],
        "feature_order": [
            "age", "gender", "department", "encounter_type", "heart_rate", "systolic_bp",
            "diastolic_bp", "temperature", "spo2", "respiratory_rate", "diabetes",
            "hypertension", "cardiac_condition", "respiratory_condition",
            "previous_admissions", "previous_emergency_visits", "medication_count", "lab_abnormal_count",
        ],
        "defaults_for_optional": {
            "gender": "Male", "department": "General Medicine", "encounter_type": "IPD",
            "diastolic_bp": 80.0, "diabetes": 0, "hypertension": 0, "cardiac_condition": 0,
            "respiratory_condition": 0, "previous_admissions": 0, "previous_emergency_visits": 0,
            "medication_count": 0, "lab_abnormal_count": 0,
        },
        "units": {"temperature": "F", "heart_rate": "bpm", "systolic_bp": "mmHg", "spo2": "%"},
        "supports_confidence": True,
        "decision_threshold": 0.25,
    },
    "length_of_stay": {
        "modality": "tabular_patient",
        "required_features": ["age", "heart_rate", "systolic_bp", "temperature", "spo2", "respiratory_rate"],
        "optional_features": ["hemoglobin", "wbc", "condition_count", "admission_type"],
        "feature_order": [
            "age", "heart_rate", "systolic_bp", "temperature", "spo2",
            "respiratory_rate", "hemoglobin", "wbc", "condition_count", "admission_type",
        ],
        "defaults_for_optional": {"hemoglobin": 12.5, "wbc": 7800.0, "condition_count": 0, "admission_type": 0},
        "units": {"temperature": "C", "output": "days"},
        "supports_confidence": False,
    },
    "readmission_risk": {
        "modality": "tabular_patient",
        "required_features": ["age", "heart_rate", "systolic_bp", "temperature", "spo2", "respiratory_rate"],
        "optional_features": ["hemoglobin", "wbc", "condition_count", "admission_type"],
        "feature_order": [
            "age", "heart_rate", "systolic_bp", "temperature", "spo2",
            "respiratory_rate", "hemoglobin", "wbc", "condition_count", "admission_type",
        ],
        "defaults_for_optional": {"hemoglobin": 12.5, "wbc": 7800.0, "condition_count": 0, "admission_type": 0},
        "units": {"temperature": "C"},
        "supports_confidence": True,
        "risk_thresholds": {"high": 0.67, "moderate": 0.34},
    },
    "heart_failure": {
        "modality": "tabular_patient",
        "required_features": ["age", "ejection_fraction", "serum_creatinine", "serum_sodium"],
        "optional_features": [
            "anaemia", "creatinine_phosphokinase", "diabetes",
            "high_blood_pressure", "platelets", "sex", "smoking",
        ],
        "feature_order": [
            "age", "anaemia", "creatinine_phosphokinase", "diabetes", "ejection_fraction",
            "high_blood_pressure", "platelets", "serum_creatinine", "serum_sodium", "sex", "smoking",
        ],
        "defaults_for_optional": {
            "anaemia": 0, "creatinine_phosphokinase": 250.0, "diabetes": 0,
            "high_blood_pressure": 0, "platelets": 250000.0, "sex": 1, "smoking": 0,
        },
        "units": {"ejection_fraction": "%", "serum_creatinine": "mg/dL", "serum_sodium": "mEq/L"},
        "supports_confidence": True,
        "risk_thresholds": {"high": 0.67, "moderate": 0.34},
    },
    "bed_occupancy": {
        "modality": "operational",
        "required_features": ["branch_index", "ward_index", "day_of_week", "day_offset"],
        "optional_features": [],
        "feature_order": ["branch_index", "ward_index", "day_of_week", "day_offset"],
        "defaults_for_optional": {},
        "units": {"output": "%"},
        "supports_confidence": False,
    },
    "pharmacy_demand": {
        "modality": "pharmacy",
        "required_features": ["medication_index", "day_of_week", "current_stock", "recent_dispenses"],
        "optional_features": [],
        "feature_order": ["medication_index", "day_of_week", "current_stock", "recent_dispenses"],
        "defaults_for_optional": {},
        "units": {"output": "units"},
        "supports_confidence": False,
    },
    "chestmnist_cnn": {
        "modality": "chest_xray_image",
        "required_features": ["image_path"],
        "optional_features": ["study_type", "body_region"],
        "feature_order": ["image_path"],
        "defaults_for_optional": {},
        "supports_confidence": True,
    },
}


def _risk_category(prob: float, schema: dict) -> Optional[str]:
    if "decision_threshold" in schema:
        t = float(schema["decision_threshold"])
        return "HIGH" if prob >= t else "LOW"
    thresholds = schema.get("risk_thresholds")
    if not thresholds:
        return None
    if prob >= thresholds["high"]:
        return "HIGH"
    if prob >= thresholds["moderate"]:
        return "MODERATE"
    return "LOW"


def _extract_drivers(artifact: Any, feature_order: List[str], values: Dict[str, Any]) -> List[Dict[str, Any]]:
    estimator = artifact["model"] if isinstance(artifact, dict) and "model" in artifact else artifact
    importances = getattr(estimator, "feature_importances_", None)
    if importances is None and hasattr(estimator, "named_steps"):
        clf = estimator.named_steps.get("classifier")
        importances = getattr(clf, "feature_importances_", None)
    if importances is None or len(importances) != len(feature_order):
        meta = {}
        return [{"feature": k, "input_value": values.get(k)} for k in feature_order[:5]]
    ranked = sorted(zip(feature_order, importances), key=lambda kv: float(kv[1]), reverse=True)[:5]
    return [
        {"feature": f, "importance": round(float(imp), 4), "input_value": values.get(f)}
        for f, imp in ranked
    ]


def run_model_adapter(
    model_id: str,
    raw_inputs: Dict[str, Any],
    *,
    patient_id: Optional[str] = None,
    contributing_sources: Optional[List[str]] = None,
    db: Optional[Session] = None,
    actor_id: Optional[str] = None,
    allow_optional_defaults: bool = True,
) -> Dict[str, Any]:
    """Validates inputs against the model schema, executes real inference, and returns the unified response contract."""
    ts = datetime.now(timezone.utc).isoformat()
    schema = MODEL_SCHEMAS.get(model_id)
    if not schema:
        return {
            "model_id": model_id,
            "model_version": None,
            "patient_id": patient_id,
            "status": "UNAVAILABLE",
            "prediction": None,
            "confidence": None,
            "risk_category": None,
            "input_completeness": 0.0,
            "missing_required_features": [],
            "timestamp": ts,
            "explanation": {"reason": f"Unknown model '{model_id}'."},
            "contributing_sources": contributing_sources or [],
            "review_required": True,
            "disclaimer": REVIEW_NOTICE,
        }

    if model_id == "chestmnist_cnn":
        return {
            "model_id": model_id,
            "model_version": "1.0.0",
            "patient_id": patient_id,
            "status": "INSUFFICIENT_DATA",
            "prediction": None,
            "confidence": None,
            "risk_category": None,
            "input_completeness": 0.0,
            "missing_required_features": ["image_path (supported Chest X-Ray PNG/JPEG)"],
            "timestamp": ts,
            "explanation": {"reason": "ChestMNIST requires an uploaded Chest X-Ray image; tabular/voice data cannot substitute."},
            "contributing_sources": contributing_sources or [],
            "review_required": True,
            "disclaimer": REVIEW_NOTICE,
        }

    req = schema["required_features"]
    opt = schema["optional_features"]
    missing_req = [f for f in req if raw_inputs.get(f) is None]
    missing_opt = [f for f in opt if raw_inputs.get(f) is None]
    all_count = len(req) + len(opt)
    present_count = all_count - len(missing_req) - len(missing_opt)
    completeness = round(present_count / max(all_count, 1), 2)

    meta = get_model_metadata(model_id)
    version = str(meta.get("model_version") or meta.get("version") or "1.0.0")
    if db is not None:
        state = db.get(MLModelRegistryState, model_id)
        if state:
            version = state.active_version

    if missing_req:
        return {
            "model_id": model_id,
            "model_version": version,
            "patient_id": patient_id,
            "status": "INSUFFICIENT_DATA",
            "prediction": None,
            "confidence": None,
            "risk_category": None,
            "input_completeness": completeness,
            "missing_required_features": missing_req,
            "missing_optional_features": missing_opt,
            "timestamp": ts,
            "explanation": {"reason": f"Required inputs unavailable: {', '.join(missing_req)}"},
            "contributing_sources": contributing_sources or [],
            "review_required": True,
            "disclaimer": REVIEW_NOTICE,
        }

    artifact = load_model_artifact(model_id)
    if artifact is None:
        return {
            "model_id": model_id,
            "model_version": version,
            "patient_id": patient_id,
            "status": "UNAVAILABLE",
            "prediction": None,
            "confidence": None,
            "risk_category": None,
            "input_completeness": completeness,
            "missing_required_features": [],
            "timestamp": ts,
            "explanation": {"reason": f"Model artifact for '{model_id}' not found on disk."},
            "contributing_sources": contributing_sources or [],
            "review_required": True,
            "disclaimer": REVIEW_NOTICE,
        }

    # Build ordered feature row without altering training schema
    row: Dict[str, Any] = {}
    defaults = schema.get("defaults_for_optional", {})
    for feat in schema["feature_order"]:
        val = raw_inputs.get(feat)
        if val is None:
            if feat in defaults and allow_optional_defaults:
                val = defaults[feat]
            else:
                return {
                    "model_id": model_id,
                    "model_version": version,
                    "patient_id": patient_id,
                    "status": "INSUFFICIENT_DATA",
                    "prediction": None,
                    "confidence": None,
                    "risk_category": None,
                    "input_completeness": completeness,
                    "missing_required_features": [feat],
                    "timestamp": ts,
                    "explanation": {"reason": f"Feature '{feat}' is missing."},
                    "contributing_sources": contributing_sources or [],
                    "review_required": True,
                    "disclaimer": REVIEW_NOTICE,
                }
        row[feat] = val

    start = time.perf_counter()
    estimator = artifact["model"] if isinstance(artifact, dict) and "model" in artifact else artifact
    frame = pd.DataFrame([[row[k] for k in schema["feature_order"]]], columns=schema["feature_order"])

    if hasattr(estimator, "predict_proba"):
        prob = round(float(estimator.predict_proba(frame)[0][1]), 4)
        risk_cat = _risk_category(prob, schema)
        pred_payload: Dict[str, Any] = {"probability": prob, "risk_category": risk_cat}
        confidence: Optional[float] = prob
    else:
        val_pred = round(float(estimator.predict(frame)[0]), 3)
        if model_id == "length_of_stay":
            val_pred = max(1.0, val_pred)
        elif model_id == "bed_occupancy":
            val_pred = min(100.0, max(0.0, val_pred))
        elif model_id == "pharmacy_demand":
            val_pred = max(0.0, val_pred)
        risk_cat = None
        pred_payload = {"predicted_value": val_pred, "unit": schema.get("units", {}).get("output")}
        confidence = None

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    drivers = _extract_drivers(artifact, schema["feature_order"], row)
    prediction_id = str(uuid.uuid4())

    if db is not None:
        db.add(
            MLPredictionLog(
                id=prediction_id,
                model_name=model_id,
                model_version=version,
                patient_id=patient_id,
                actor_id=actor_id,
                features_json=row,
                prediction_json=pred_payload,
                explanation_json={"top_drivers": drivers, "sources": contributing_sources or []},
                latency_ms=latency_ms,
            )
        )
        db.commit()

    return {
        "model_id": model_id,
        "model_version": version,
        "patient_id": patient_id,
        "prediction_id": prediction_id,
        "status": "COMPLETED",
        "prediction": pred_payload,
        "confidence": confidence,
        "risk_category": risk_cat,
        "input_completeness": completeness,
        "missing_required_features": [],
        "missing_optional_features": missing_opt,
        "contributing_sources": contributing_sources or [],
        "latency_ms": latency_ms,
        "timestamp": ts,
        "explanation": {
            "top_drivers": drivers,
            "feature_importances": meta.get("feature_importances", {}),
        },
        "review_required": True,
        "disclaimer": REVIEW_NOTICE,
    }
