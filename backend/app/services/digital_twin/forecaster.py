"""ANVAYA SAṂHATI — 24-Hour Ahead Peak ICU Load Forecaster
Adapted from Hospital-Digital-Twin GBR AI forecasting core.
Predicts maximum ICU occupancy 24 hours in advance to alert administrators of impending saturation.
"""

from dataclasses import replace
from typing import Dict, Any, List
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.ensemble import GradientBoostingRegressor

from app.services.digital_twin.simulation import SimulationParams, execute_simulation, MINUTES_PER_DAY

HORIZON_MIN = 24 * 60
STEPS_AHEAD = HORIZON_MIN // 30  # 48 steps ahead (30-min sampling)
TRAIN_SEEDS = (1001, 1002, 1003)
TRAIN_DAYS = 21

FEATURES = [
    "er_occupied", "icu_occupied", "ward_occupied",
    "er_queue", "icu_queue", "ward_queue",
    "icu_6h_mean", "er_6h_mean", "icu_trend",
    "icu_24h_max", "icu_24h_mean", "icu_lag12h", "icu_lag24h",
    "hour_sin", "hour_cos",
]


def _extract_features(samples: pd.DataFrame) -> pd.DataFrame:
    df = samples.copy()
    hour = (df["t"] % MINUTES_PER_DAY) / 60.0
    df["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    df["icu_6h_mean"] = df["icu_occupied"].rolling(12, min_periods=1).mean()
    df["er_6h_mean"] = df["er_occupied"].rolling(12, min_periods=1).mean()
    df["icu_trend"] = df["icu_occupied"] - df["icu_6h_mean"]
    df["icu_24h_max"] = df["icu_occupied"].rolling(STEPS_AHEAD, min_periods=1).max()
    df["icu_24h_mean"] = df["icu_occupied"].rolling(STEPS_AHEAD, min_periods=1).mean()
    df["icu_lag12h"] = df["icu_occupied"].shift(STEPS_AHEAD // 2).fillna(0)
    df["icu_lag24h"] = df["icu_occupied"].shift(STEPS_AHEAD).fillna(0)

    # Target: peak ICU occupancy over next 24 hours
    arr = df["icu_occupied"].to_numpy().astype(float)
    n = len(arr)
    target = np.full(n, np.nan)
    if n > STEPS_AHEAD:
        sw = sliding_window_view(arr, STEPS_AHEAD).max(axis=1)
        target[:n - STEPS_AHEAD] = sw[1:]
    df["target"] = target
    return df


def forecast_peak_icu_load(p: SimulationParams, display_samples: pd.DataFrame) -> Dict[str, Any]:
    """Trains a GBR forecaster on historical seeds and predicts peak ICU load with uncertainty intervals."""
    frames = []
    for s in TRAIN_SEEDS:
        smp, _ = execute_simulation(replace(p, seed=s, sim_days=TRAIN_DAYS))
        f = _extract_features(smp)
        frames.append(f[f["t"] >= MINUTES_PER_DAY].dropna(subset=["target"]))
    
    train_df = pd.concat(frames, ignore_index=True) if frames else _extract_features(display_samples).dropna(subset=["target"])
    
    model = GradientBoostingRegressor(
        n_estimators=100, max_depth=3, learning_rate=0.1,
        loss="absolute_error", random_state=42
    )
    if not train_df.empty and len(train_df) > 10:
        model.fit(train_df[FEATURES], train_df["target"])
    else:
        # Fallback if insufficient history
        return {
            "predicted_peak_icu": float(display_samples["icu_occupied"].max()),
            "uncertainty_intervals": {
                "p10": float(display_samples["icu_occupied"].quantile(0.1)),
                "p50": float(display_samples["icu_occupied"].median()),
                "p90": float(display_samples["icu_occupied"].quantile(0.9)),
            },
            "status": "FALLBACK_HISTORICAL"
        }

    test_df = _extract_features(display_samples)
    preds = model.predict(test_df[FEATURES])
    current_peak_pred = float(preds[-1])

    # Multi-run uncertainty bands
    reps = []
    for i in range(5):
        smp, _ = execute_simulation(replace(p, seed=2000 + i))
        reps.append(smp["icu_occupied"].to_numpy()[-STEPS_AHEAD:])
    stacked = np.vstack(reps)

    p10 = float(np.percentile(stacked, 10))
    p50 = float(np.percentile(stacked, 50))
    p90 = float(np.percentile(stacked, 90))

    return {
        "predicted_peak_icu": round(max(current_peak_pred, p50), 1),
        "uncertainty_intervals": {
            "p10": round(p10, 1),
            "p50": round(p50, 1),
            "p90": round(p90, 1)
        },
        "icu_capacity": p.icu_beds,
        "saturation_alert": bool(p90 >= p.icu_beds),
        "status": "SUCCESS"
    }
