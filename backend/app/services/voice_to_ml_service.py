"""Voice-to-ML Integration Engine
Routes validated voice extractions + authorized DB patient context to compatible ML adapters.
Supports incremental updates and never forces inference when required inputs are missing.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.ml.adapters import MODEL_SCHEMAS, run_model_adapter
from app.models.patient import Patient
from app.services.patient_feature_service import prepare_patient_features

PATIENT_ROUTABLE_MODELS = [
    "patient_risk",
    "deterioration",
    "length_of_stay",
    "readmission_risk",
    "heart_failure",
]


def _build_voice_overrides(extracted: Dict[str, Any]) -> tuple[Dict[str, Any], List[str]]:
    overrides: Dict[str, Any] = {}
    changed_features: List[str] = []

    obs = extracted.get("clinician_observed") or {}
    vitals = obs.get("vital_signs") or {}
    for k in ("heart_rate", "systolic_bp", "diastolic_bp", "temperature", "spo2", "respiratory_rate"):
        val = vitals.get(k)
        if val is not None:
            overrides[k] = val
            changed_features.append(k)

    reported = extracted.get("patient_reported") or {}
    hist = " ".join(str(x).lower() for x in (reported.get("medical_history") or []))
    if "diabet" in hist:
        overrides["diabetes"] = 1
        changed_features.append("diabetes")
    if "hypertens" in hist or "high blood pressure" in hist:
        overrides["hypertension"] = 1
        changed_features.append("hypertension")
    if "smok" in hist:
        overrides["smoking"] = 1
        changed_features.append("smoking")

    return overrides, list(dict.fromkeys(changed_features))


def run_voice_to_ml_pipeline(
    db: Session,
    patient: Patient,
    extracted: Dict[str, Any],
    *,
    actor_id: Optional[str] = None,
    previous_features_snapshot: Optional[Dict[str, Any]] = None,
    incremental_only: bool = False,
) -> Dict[str, Any]:
    """Combines voice-extracted facts + authorized DB context and runs only eligible ML models."""
    voice_overrides, changed_from_voice = _build_voice_overrides(extracted)
    model_features_map, contributing_sources = prepare_patient_features(db, patient, voice_overrides=voice_overrides)

    results: Dict[str, Any] = {}
    skipped: Dict[str, str] = {}

    for model_id in PATIENT_ROUTABLE_MODELS:
        feats = model_features_map[model_id]
        schema = MODEL_SCHEMAS[model_id]
        if incremental_only and previous_features_snapshot:
            prev_feats = previous_features_snapshot.get(model_id, {})
            if prev_feats == feats:
                skipped[model_id] = "No relevant clinical features changed since previous run."
                continue
        results[model_id] = run_model_adapter(
            model_id,
            feats,
            patient_id=patient.id,
            contributing_sources=contributing_sources,
            db=db,
            actor_id=actor_id,
        )

    # Explicitly document non-routable modalities (never force voice into imaging or ops models)
    results["chestmnist_cnn"] = {
        "model_id": "chestmnist_cnn",
        "status": "NOT_APPLICABLE_MODALITY",
        "prediction": None,
        "reason": "ChestMNIST requires an uploaded Chest X-Ray image; spoken conversation cannot substitute for medical imaging.",
        "review_required": True,
    }
    skipped["bed_occupancy"] = "Operational hospital-level model; not triggered by individual patient voice consultation."
    skipped["pharmacy_demand"] = "Inventory-level model; not triggered by individual patient voice consultation."

    return {
        "patient_id": patient.id,
        "voice_extracted_features": changed_from_voice,
        "contributing_sources": contributing_sources,
        "models": results,
        "skipped_models": skipped,
        "features_snapshot": model_features_map,
    }
