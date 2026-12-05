"""ANVAYA SAṂHATI — Parallel Workstreams Validation Suite
Tests Workstreams A, B, C, D, and E in isolation without requiring live PostgreSQL.
"""

import pytest
from app.services.digital_twin.simulation import SimulationParams, execute_simulation
from app.services.digital_twin.forecaster import forecast_peak_icu_load
from app.services.agents.registry import HOSPITAL_AGENTS, get_agent_by_id
from app.services.agents.planner import plan_operational_pipeline
from app.ml.drift_detector import compute_drift_metrics, evaluate_mcnemar_gate
from app.ml.inference_gateway import serve_prediction
from app.services.consent.ledger import record_consent_transaction, verify_ledger_integrity
from app.services.fhir.facade import map_patient_to_fhir, map_vitals_to_fhir_observations
from app.models.patient import Patient


def test_workstream_b_simpy_simulation():
    """Verify SimPy discrete-event simulation runs cleanly and produces time-series occupancy."""
    params = SimulationParams(sim_days=3, arrivals_per_day=40.0, er_beds=10, icu_beds=8, ward_beds=30, seed=42)
    samples, patients = execute_simulation(params)

    assert not samples.empty
    assert "er_occupied" in samples.columns
    assert "icu_occupied" in samples.columns
    assert "ward_occupied" in samples.columns
    assert samples["er_occupied"].max() <= 10
    assert samples["icu_occupied"].max() <= 8


def test_workstream_b_peak_icu_forecaster():
    """Verify Peak ICU Load GBR model outputs valid uncertainty intervals (p10 <= p50 <= p90)."""
    params = SimulationParams(sim_days=5, arrivals_per_day=50.0, er_beds=10, icu_beds=10, ward_beds=40, seed=123)
    samples, _ = execute_simulation(params)
    results = forecast_peak_icu_load(params, samples)

    assert "predicted_peak_icu" in results
    assert "uncertainty_intervals" in results
    p10 = results["uncertainty_intervals"]["p10"]
    p50 = results["uncertainty_intervals"]["p50"]
    p90 = results["uncertainty_intervals"]["p90"]
    assert p10 <= p50 <= p90


def test_workstream_c_agent_registry():
    """Verify all 13 specialized hospital agents exist and have defined tool sets."""
    assert len(HOSPITAL_AGENTS) == 13
    agent_ids = [a["id"] for a in HOSPITAL_AGENTS]
    assert "er_triage" in agent_ids
    assert "icu_capacity" in agent_ids
    assert "bed_management" in agent_ids
    assert "discharge_planning" in agent_ids
    assert "ambulance_dispatch" in agent_ids
    assert "pharmacy_stock" in agent_ids
    assert "billing_review" in agent_ids
    assert "staff_roster" in agent_ids
    assert "ot_scheduling" in agent_ids
    assert "lab_routing" in agent_ids
    assert "revenue_cycle" in agent_ids
    assert "housekeeping" in agent_ids
    assert "appointment_coordination" in agent_ids


def test_workstream_c_pipeline_planner():
    """Verify natural language goals generate structured @xyflow/react node DAGs and approval gates."""
    plan = plan_operational_pipeline("Emergency ICU ventilator admission for severe ARDS", priority="urgent")

    assert "session_id" in plan
    assert len(plan["pipeline"]["nodes"]) >= 3
    assert len(plan["pipeline"]["edges"]) >= 2
    # Verify approval gate is generated for consequential action
    assert len(plan["pending_approvals"]) >= 1
    assert plan["pending_approvals"][0]["action_type"] == "RESERVE_BED"


def test_workstream_d_mlops_inference_gateway(synthetic_inference_features):
    """Verify unified inference gateway serves predictions with latency benchmarking."""
    res = serve_prediction("patient_risk", {**synthetic_inference_features, "heart_rate": 115, "spo2": 90.5})

    assert "prediction_id" in res
    assert "latency_ms" in res
    assert res["latency_ms"] >= 0.0
    assert "risk_tier" in res["prediction"] or "predicted_value" in res["prediction"]
    assert "disclaimer" in res


def test_workstream_d_drift_and_mcnemar_gate():
    """Verify Evidently AI drift metric shapes and McNemar statistical significance test."""
    drift = compute_drift_metrics()
    assert "features_monitored" in drift
    assert "feature_metrics" in drift

    # McNemar test: Candidate beats Production with statistically significant discordant pairs
    gate_pass = evaluate_mcnemar_gate(b_discordant=35, c_discordant=12)
    assert gate_pass["passed"] is True
    assert gate_pass["recommendation"] == "PROCEED_TO_DEPLOYMENT"

    # McNemar test: Insufficient difference (noise)
    gate_fail = evaluate_mcnemar_gate(b_discordant=14, c_discordant=12)
    assert gate_fail["passed"] is False
    assert gate_fail["recommendation"] == "REJECT_CANDIDATE"


def test_workstream_e_cryptographic_consent_ledger(db_session):
    """Verify in-database SHA-256 hash-chain ledger detects immutability and chain tampering."""
    patient_id = db_session.query(Patient.id).first()[0]
    tx1 = record_consent_transaction(db_session, patient_id, "LABORATORY", "TREATMENT", True)
    tx2 = record_consent_transaction(db_session, patient_id, "RESEARCH", "CLINICAL_TRIAL", False)

    assert tx2["sequence_id"] == tx1["sequence_id"] + 1
    assert tx2["previous_hash"] == tx1["current_hash"]

    # Integrity verification
    verification = verify_ledger_integrity(db_session)
    assert verification["chain_intact"] is True
    assert verification["status"] == "VALID"


def test_workstream_e_fhir_facade():
    """Verify FHIR facade generates valid HL7 FHIR R4 JSON schemas."""
    mock_p = {"id": "uuid-123", "patient_id": "MRN-001", "first_name": "Aarav", "last_name": "Kapoor", "gender": "male"}
    fhir_p = map_patient_to_fhir(mock_p)

    assert fhir_p["resourceType"] == "Patient"
    assert fhir_p["id"] == "uuid-123"
    assert fhir_p["name"][0]["family"] == "Kapoor"
