"""ANVAYA SAṂHATI — Hospital Digital Twin Simulation & Capacity API
Combines live PostgreSQL bed baseline with SimPy discrete-event simulation and persists runs.
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.admission import Admission
from app.models.bed import Bed
from app.models.identity import User
from app.models.platform_ops import DigitalTwinRun
from app.services.digital_twin.forecaster import forecast_peak_icu_load
from app.services.digital_twin.simulation import MINUTES_PER_DAY, SimulationParams, execute_simulation

router = APIRouter(prefix="/simulation", tags=["Hospital Digital Twin"])


class SimulationRunInput(BaseModel):
    scenario_name: str = Field(default="Custom What-If Scenario")
    sim_days: int = Field(default=14, ge=1, le=60)
    arrivals_per_day: float = Field(default=80.0, ge=10.0, le=500.0)
    er_beds: int = Field(default=15, ge=5, le=100)
    icu_beds: int = Field(default=16, ge=2, le=100)
    ward_beds: int = Field(default=70, ge=10, le=500)
    doctors: int = Field(default=4, ge=1, le=50)
    pct_critical: float = Field(default=0.05, ge=0.01, le=0.5)
    pct_moderate: float = Field(default=0.25, ge=0.05, le=0.8)
    seed: int = Field(default=42)


def _live_db_baseline(db: Session) -> Dict[str, Any]:
    total_beds = db.query(Bed).count()
    occupied_beds = db.query(Bed).filter(Bed.status == "OCCUPIED").count()
    available_beds = db.query(Bed).filter(Bed.status == "AVAILABLE").count()
    icu_total = db.query(Bed).filter(Bed.bed_type == "ICU").count()
    icu_occupied = db.query(Bed).filter(Bed.bed_type == "ICU", Bed.status == "OCCUPIED").count()
    active_admissions = db.query(Admission).filter(Admission.status == "ACTIVE").count()
    return {
        "source": "live_postgresql",
        "total_beds": total_beds,
        "occupied_beds": occupied_beds,
        "available_beds": available_beds,
        "occupancy_rate_percent": round((occupied_beds / total_beds) * 100.0, 1) if total_beds else 0.0,
        "icu_total_beds": icu_total,
        "icu_occupied_beds": icu_occupied,
        "active_admissions": active_admissions,
    }


@router.get("/baseline")
def get_live_baseline(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    return _live_db_baseline(db)


@router.post("/run")
def run_hospital_twin(
    payload: SimulationRunInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    baseline = _live_db_baseline(db)
    params = SimulationParams(
        sim_days=payload.sim_days,
        arrivals_per_day=payload.arrivals_per_day,
        er_beds=payload.er_beds,
        icu_beds=payload.icu_beds,
        ward_beds=payload.ward_beds,
        doctors=payload.doctors,
        pct_critical=payload.pct_critical,
        pct_moderate=payload.pct_moderate,
        seed=payload.seed,
    )
    samples, patients = execute_simulation(params)
    downsampled = samples.iloc[::4].copy()
    time_days = (downsampled["t"] / MINUTES_PER_DAY).round(2).tolist()
    median_wait = float(patients["er_wait"].median()) if not patients.empty and "er_wait" in patients.columns else 0.0
    total_treated = int(len(patients[patients["outcome"] == "discharged"])) if not patients.empty and "outcome" in patients.columns else 0

    summary = {
        "total_arrivals": len(patients),
        "patients_treated": total_treated,
        "median_er_wait_minutes": round(median_wait, 1),
        "icu_mortality_rate": round(float((patients["outcome"] == "deceased").mean() * 100), 1) if not patients.empty else 0.0,
        "peak_icu_occupied": int(samples["icu_occupied"].max()) if not samples.empty else 0,
        "peak_er_queue": int(samples["er_queue"].max()) if not samples.empty else 0,
    }

    run_row = DigitalTwinRun(
        scenario_name=payload.scenario_name,
        params_json=payload.model_dump(),
        db_baseline_json=baseline,
        summary_json=summary,
        created_by_id=current_user.id,
    )
    db.add(run_row)
    db.commit()

    return {
        "run_id": run_row.id,
        "scenario_name": payload.scenario_name,
        "is_simulation": True,
        "live_db_baseline": baseline,
        "params": payload.model_dump(),
        "summary": summary,
        "timeline": {
            "days": time_days,
            "er_occupied": downsampled["er_occupied"].tolist(),
            "icu_occupied": downsampled["icu_occupied"].tolist(),
            "ward_occupied": downsampled["ward_occupied"].tolist(),
            "er_queue": downsampled["er_queue"].tolist(),
            "icu_queue": downsampled["icu_queue"].tolist(),
        },
    }


@router.get("/forecast")
def get_peak_icu_forecast(
    arrivals: float = Query(default=80.0),
    er_beds: int = Query(default=15),
    icu_beds: int = Query(default=16),
    ward_beds: int = Query(default=70),
    pct_critical: float = Query(default=0.05),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    params = SimulationParams(
        sim_days=14,
        arrivals_per_day=arrivals,
        er_beds=er_beds,
        icu_beds=icu_beds,
        ward_beds=ward_beds,
        pct_critical=pct_critical,
        seed=42,
    )
    samples, _ = execute_simulation(params)
    return forecast_peak_icu_load(params, samples)


@router.get("/history")
def list_twin_runs(
    limit: int = 15,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> List[Dict[str, Any]]:
    rows = db.query(DigitalTwinRun).order_by(desc(DigitalTwinRun.created_at)).limit(limit).all()
    return [
        {
            "id": r.id,
            "scenario_name": r.scenario_name,
            "params": r.params_json,
            "db_baseline": r.db_baseline_json,
            "summary": r.summary_json,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/scenarios")
def get_preset_scenarios(
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    return {
        "scenarios": [
            {
                "id": "normal_operations",
                "name": "Normal Operations Baseline",
                "description": "Standard arrival rates and balanced capacity allocation.",
                "params": {"arrivals_per_day": 80, "er_beds": 15, "icu_beds": 16, "ward_beds": 70, "pct_critical": 0.05},
            },
            {
                "id": "plus_15_admissions_24h",
                "name": "+15 Admissions in Next 24h",
                "description": "What-if surge adding 15 acute admissions over baseline daily inflow.",
                "params": {"arrivals_per_day": 95, "er_beds": 15, "icu_beds": 16, "ward_beds": 70, "pct_critical": 0.07},
            },
            {
                "id": "flu_surge",
                "name": "Seasonal Respiratory / Flu Surge",
                "description": "35% surge in arrivals with elevated moderate admissions.",
                "params": {"arrivals_per_day": 110, "er_beds": 15, "icu_beds": 16, "ward_beds": 70, "pct_critical": 0.08},
            },
            {
                "id": "epidemic_wave",
                "name": "Epidemic / Mass Casualty Wave",
                "description": "Severe surge with 15% critical patient acuity testing emergency boarding capacity.",
                "params": {"arrivals_per_day": 140, "er_beds": 18, "icu_beds": 20, "ward_beds": 85, "pct_critical": 0.15},
            },
        ]
    }
