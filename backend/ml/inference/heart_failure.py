from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd


MODEL_PATH = (
    Path(__file__).resolve().parents[1]
    / "models"
    / "heart_failure_v1.joblib"
)

FEATURES = [
    "age",
    "anaemia",
    "creatinine_phosphokinase",
    "diabetes",
    "ejection_fraction",
    "high_blood_pressure",
    "platelets",
    "serum_creatinine",
    "serum_sodium",
    "sex",
    "smoking",
]


@lru_cache(maxsize=1)
def load_heart_failure_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Heart Failure model not found: {MODEL_PATH}"
        )

    return joblib.load(MODEL_PATH)


def predict_heart_failure(values: dict) -> dict:
    missing = [feature for feature in FEATURES if feature not in values]
    if missing:
        raise ValueError(f"Missing required features: {missing}")

    model = load_heart_failure_model()

    frame = pd.DataFrame(
        [[values[feature] for feature in FEATURES]],
        columns=FEATURES,
    )

    prediction = int(model.predict(frame)[0])
    probabilities = model.predict_proba(frame)[0]

    classes = list(model.classes_)
    positive_index = classes.index(1)
    score = float(probabilities[positive_index])

    return {
        "prediction": prediction,
        "prediction_label": (
            "DEATH_EVENT" if prediction == 1 else "NO_DEATH_EVENT"
        ),
        "model_score": round(score, 4),
        "threshold": 0.5,
        "model": "RandomForestClassifier",
        "model_version": "heart_failure_v1",
        "features_used": FEATURES,
        "research_only": True,
        "disclaimer": (
            "Educational research prototype. Not clinically validated. "
            "Do not use for diagnosis, prognosis, or treatment decisions."
        ),
    }
