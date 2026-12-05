"""ANVAYA SAṂHATI — Real Kolmogorov-Smirnov Drift Detection & McNemar Validation Gate
Compares logged live prediction features in PostgreSQL against the reference training baseline.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from scipy import stats
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.platform_ops import MLPredictionLog

REFERENCE_CSV = Path(__file__).resolve().parents[2] / "ml" / "datasets" / "synthetic_clinical.csv"
MONITORED_CLINICAL_FEATURES = [
    "age",
    "heart_rate",
    "systolic_bp",
    "temperature",
    "spo2",
    "respiratory_rate",
    "hemoglobin",
    "wbc",
]


def compute_drift_metrics(db: Optional[Session] = None, limit: int = 500) -> Dict[str, Any]:
    """Evaluates KS-test feature distribution drift from logged predictions vs reference training CSV."""
    if not REFERENCE_CSV.exists():
        return {
            "status": "REFERENCE_UNAVAILABLE",
            "features_monitored": 0,
            "features_drifted": 0,
            "drift_share": 0.0,
            "drift_detected": False,
            "last_evaluated_samples": 0,
            "feature_metrics": [],
        }

    ref_df = pd.read_csv(REFERENCE_CSV)
    live_rows: List[Dict[str, Any]] = []
    if db is not None:
        logs = (
            db.query(MLPredictionLog)
            .filter(MLPredictionLog.model_name.in_(["patient_risk", "length_of_stay", "readmission_risk"]))
            .order_by(desc(MLPredictionLog.created_at))
            .limit(limit)
            .all()
        )
        live_rows = [row.features_json for row in logs if isinstance(row.features_json, dict)]

    sample_count = len(live_rows)
    if sample_count < 5:
        return {
            "status": "INSUFFICIENT_LIVE_SAMPLES",
            "features_monitored": len(MONITORED_CLINICAL_FEATURES),
            "features_drifted": 0,
            "drift_share": 0.0,
            "drift_detected": False,
            "last_evaluated_samples": sample_count,
            "message": f"Only {sample_count} live clinical predictions logged; at least 5 needed for KS drift test.",
            "feature_metrics": [
                {
                    "feature": feat,
                    "metric": "KS-Test",
                    "score": None,
                    "p_value": None,
                    "drift": False,
                    "ref_mean": round(float(ref_df[feat].mean()), 2) if feat in ref_df else None,
                }
                for feat in MONITORED_CLINICAL_FEATURES
            ],
        }

    live_df = pd.DataFrame(live_rows)
    feature_metrics = []
    drifted_count = 0
    monitored = 0

    for feat in MONITORED_CLINICAL_FEATURES:
        if feat not in ref_df.columns or feat not in live_df.columns:
            continue
        live_series = pd.to_numeric(live_df[feat], errors="coerce").dropna()
        ref_series = pd.to_numeric(ref_df[feat], errors="coerce").dropna()
        if len(live_series) < 5:
            continue
        monitored += 1
        ks_stat, p_val = stats.ks_2samp(ref_series.values, live_series.values)
        is_drifted = bool(p_val < 0.05)
        if is_drifted:
            drifted_count += 1
        feature_metrics.append({
            "feature": feat,
            "metric": "KS-Test",
            "score": round(float(ks_stat), 4),
            "p_value": round(float(p_val), 4),
            "drift": is_drifted,
            "ref_mean": round(float(ref_series.mean()), 2),
            "live_mean": round(float(live_series.mean()), 2),
        })

    drift_share = round(drifted_count / max(monitored, 1), 4)
    drift_detected = drift_share >= 0.30

    return {
        "status": "DRIFT_ALERT" if drift_detected else "HEALTHY",
        "features_monitored": monitored,
        "features_drifted": drifted_count,
        "drift_share": drift_share,
        "drift_detected": drift_detected,
        "last_evaluated_samples": sample_count,
        "feature_metrics": feature_metrics,
    }


def evaluate_mcnemar_gate(b_discordant: int, c_discordant: int) -> Dict[str, Any]:
    """Evaluates McNemar's statistical significance test between Candidate and Production models."""
    total = b_discordant + c_discordant
    if total == 0:
        return {"passed": False, "chi2": 0.0, "p_value": 1.0, "reason": "No discordant classifications."}

    chi2 = ((abs(b_discordant - c_discordant) - 1.0) ** 2) / total
    passed = bool(chi2 > 3.841 and b_discordant > c_discordant)

    return {
        "passed": passed,
        "chi2": round(float(chi2), 3),
        "b_candidate_better": b_discordant,
        "c_production_better": c_discordant,
        "recommendation": "PROCEED_TO_DEPLOYMENT" if passed else "REJECT_CANDIDATE",
    }
