"""ANVAYA SAṂHATI — Unified ML Inference Gateway
Executes real joblib model artifacts, computes feature-importance explanations, and logs predictions to PostgreSQL.
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict, Optional

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ml.registry import load_model_artifact
from app.models.platform_ops import MLModelRegistryState, MLPredictionLog


def _top_feature_drivers(estimator: Any, feature_names: list[str], values: Dict[str, Any]) -> list[Dict[str, Any]]:
    importances = getattr(estimator, "feature_importances_", None)
    if importances is None:
        return []
    ranked = sorted(
        zip(feature_names, importances),
        key=lambda item: float(item[1]),
        reverse=True,
    )[:5]
    return [
        {
            "feature": name,
            "importance": round(float(imp), 4),
            "input_value": values.get(name),
        }
        for name, imp in ranked
    ]


def serve_prediction(
    model_name: str,
    features: Dict[str, Any],
    db: Optional[Session] = None,
    patient_id: Optional[str] = None,
    actor_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Serves real model inference, generates feature explanations, and persists MLPredictionLog."""
    start_time = time.perf_counter()
    prediction_id = str(uuid.uuid4())

    artifact = load_model_artifact(model_name)
    if artifact is None:
        raise HTTPException(
            status_code=404,
            detail=f"Model artifact for '{model_name}' is not available. Run training pipeline first.",
        )

    estimator = artifact["model"] if isinstance(artifact, dict) and "model" in artifact else artifact
    expected_features = (
        artifact.get("features")
        if isinstance(artifact, dict) and "features" in artifact
        else list(features.keys())
    )
    version = artifact.get("version", "1.0.0") if isinstance(artifact, dict) else "1.0.0"

    if db is not None:
        state = db.get(MLModelRegistryState, model_name)
        if state:
            version = state.active_version

    missing = [f for f in expected_features if f not in features]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required features for '{model_name}': {', '.join(missing)}",
        )

    input_df = pd.DataFrame([[features[f] for f in expected_features]], columns=expected_features)

    if hasattr(estimator, "predict_proba"):
        prob = float(estimator.predict_proba(input_df)[0][1])
        tier = "HIGH" if prob >= 0.67 else "MODERATE" if prob >= 0.34 else "LOW"
        result_payload = {"risk_score": round(prob, 4), "risk_tier": tier, "mode": "sklearn_artifact"}
    else:
        pred = float(estimator.predict(input_df)[0])
        result_payload = {"predicted_value": round(pred, 3), "mode": "sklearn_artifact"}

    drivers = _top_feature_drivers(estimator, expected_features, features)
    latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

    if db is not None:
        log_row = MLPredictionLog(
            id=prediction_id,
            model_name=model_name,
            model_version=version,
            patient_id=patient_id,
            actor_id=actor_id,
            features_json={k: features[k] for k in expected_features},
            prediction_json=result_payload,
            explanation_json={"top_drivers": drivers},
            latency_ms=latency_ms,
        )
        db.add(log_row)
        db.commit()

    return {
        "prediction_id": prediction_id,
        "model_name": model_name,
        "model_version": version,
        "latency_ms": latency_ms,
        "prediction": result_payload,
        "explanation": {"top_drivers": drivers},
        "disclaimer": "AI-generated decision support. Not a diagnosis. Human review required.",
    }
