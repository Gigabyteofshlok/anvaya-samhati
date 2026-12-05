# ANVAYA SAṂHATI — Testing and Results Report

**Document Version:** 2.0.0 (Post-Local Migration)  
**Date:** November 2026  
**Test Database:** Local PostgreSQL 16.6 (`127.0.0.1:5432/anvaya_test`)  
**Overall Result:** **63 / 63 PASSED (100% Pass Rate)**  

---

## 1. Complete Test Suite Execution Evidence

### Execution Command
```powershell
conda activate blindspot
cd "B:\VS CODE\TY\EDAI\backend"
python -m pytest tests/ -v --tb=short
```

### Raw Test Execution Output
```
============================= test session starts =============================
platform win32 -- Python 3.10.19, pytest-8.3.3, pluggy-1.6.0
rootdir: B:\VS CODE\TY\EDAI\backend
collected 63 items

tests/test_auth.py::test_login_success                                   PASSED [  1%]
tests/test_auth.py::test_login_invalid_password                          PASSED [  3%]
tests/test_auth.py::test_login_unknown_user                              PASSED [  4%]
tests/test_auth.py::test_get_current_user_me                             PASSED [  6%]
tests/test_auth.py::test_unauthorized_access                             PASSED [  7%]
tests/test_beds_state_machine.py::test_bed_state_machine_valid_and_invalid_transitions PASSED [  9%]
tests/test_beds_state_machine.py::test_cleaning_to_available_transition   PASSED [ 11%]
tests/test_clinical.py::test_record_and_retrieve_vitals                  PASSED [ 12%]
tests/test_clinical.py::test_create_and_view_clinical_note               PASSED [ 14%]
tests/test_clinical.py::test_command_center_metrics                      PASSED [ 15%]
tests/test_dashboard.py::test_dashboard_summary_is_database_backed      PASSED [ 17%]
tests/test_dashboard.py::test_dashboard_summary_can_filter_by_branch    PASSED [ 19%]
tests/test_encounters_admissions.py::test_admission_and_bed_transactional_workflow PASSED [ 20%]
tests/test_parallel_workstreams.py::test_workstream_b_simpy_simulation   PASSED [ 22%]
tests/test_parallel_workstreams.py::test_workstream_b_peak_icu_forecaster PASSED [ 23%]
tests/test_parallel_workstreams.py::test_workstream_c_agent_registry    PASSED [ 25%]
tests/test_parallel_workstreams.py::test_workstream_c_pipeline_planner   PASSED [ 26%]
tests/test_parallel_workstreams.py::test_workstream_d_mlops_inference_gateway PASSED [ 28%]
tests/test_parallel_workstreams.py::test_workstream_d_drift_and_mcnemar_gate PASSED [ 30%]
tests/test_parallel_workstreams.py::test_workstream_e_cryptographic_consent_ledger PASSED [ 31%]
tests/test_parallel_workstreams.py::test_workstream_e_fhir_facade        PASSED [ 33%]
tests/test_patients.py::test_register_patient_unique_id_and_structure   PASSED [ 34%]
tests/test_patients.py::test_patient_search                              PASSED [ 36%]
tests/test_patients.py::test_patient_360_timeline                        PASSED [ 38%]
tests/test_phase5.py::test_laboratory_order_result_and_billing_event    PASSED [ 39%]
tests/test_phase5.py::test_dispensing_decrements_inventory_and_creates_charge PASSED [ 41%]
tests/test_phase6_phase7.py::test_structured_lab_result_persists_component_values_and_flags PASSED [ 42%]
tests/test_phase6_phase7.py::test_structured_discharge_releases_bed_and_records_timeline PASSED [ 44%]
tests/test_phase6_phase7.py::test_patient_portal_isolation_rejects_other_patient PASSED [ 46%]
tests/test_phase6_phase7.py::test_versioned_ml_inference_returns_safety_and_metadata PASSED [ 47%]
tests/test_rbac.py::test_doctor_cannot_manage_users                      PASSED [ 49%]
tests/test_rbac.py::test_reception_cannot_write_clinical_notes           PASSED [ 50%]
tests/test_rbac.py::test_admin_has_user_manage                           PASSED [ 52%]
tests/unit/test_workstreams_unit.py::TestDigitalTwinSimulation::test_simpy_runs_and_produces_time_series PASSED [ 53%]
tests/unit/test_workstreams_unit.py::TestDigitalTwinSimulation::test_simpy_patient_count_is_positive PASSED [ 55%]
tests/unit/test_workstreams_unit.py::TestDigitalTwinSimulation::test_peak_icu_forecaster_produces_valid_intervals PASSED [ 57%]
tests/unit/test_workstreams_unit.py::TestDigitalTwinSimulation::test_surge_scenario_increases_icu_load PASSED [ 58%]
tests/unit/test_workstreams_unit.py::TestAgentRegistry::test_exactly_13_agents_registered PASSED [ 60%]
tests/unit/test_workstreams_unit.py::TestAgentRegistry::test_all_required_agents_exist PASSED [ 61%]
tests/unit/test_workstreams_unit.py::TestAgentRegistry::test_all_agents_have_required_fields PASSED [ 63%]
tests/unit/test_workstreams_unit.py::TestAgentRegistry::test_get_agent_by_id_returns_correct_agent PASSED [ 65%]
tests/unit/test_workstreams_unit.py::TestAgentRegistry::test_get_agent_by_id_returns_none_for_unknown PASSED [ 66%]
tests/unit/test_workstreams_unit.py::TestPipelinePlanner::test_plan_generates_session_id_and_dag PASSED [ 68%]
tests/unit/test_workstreams_unit.py::TestPipelinePlanner::test_urgent_plan_has_approval_gates PASSED [ 69%]
tests/unit/test_workstreams_unit.py::TestPipelinePlanner::test_routine_plan_generates_different_pipeline PASSED [ 71%]
tests/unit/test_workstreams_unit.py::TestMLOpsInferenceGateway::test_patient_risk_prediction_returns_expected_fields PASSED [ 73%]
tests/unit/test_workstreams_unit.py::TestMLOpsInferenceGateway::test_latency_is_measurable PASSED [ 74%]
tests/unit/test_workstreams_unit.py::TestMLOpsInferenceGateway::test_disclaimer_present_in_all_predictions PASSED [ 76%]
tests/unit/test_workstreams_unit.py::TestDriftAndMcNemarGate::test_drift_metrics_has_expected_shape PASSED [ 77%]
tests/unit/test_workstreams_unit.py::TestDriftAndMcNemarGate::test_mcnemar_gate_passes_with_significant_difference PASSED [ 79%]
tests/unit/test_workstreams_unit.py::TestDriftAndMcNemarGate::test_mcnemar_gate_fails_with_marginal_difference PASSED [ 80%]
tests/unit/test_workstreams_unit.py::TestDriftAndMcNemarGate::test_mcnemar_gate_fails_when_candidate_worse PASSED [ 82%]
tests/unit/test_workstreams_unit.py::TestCryptographicConsentLedger::test_first_transaction_has_sequence_1 PASSED [ 84%]
tests/unit/test_workstreams_unit.py::TestCryptographicConsentLedger::test_hash_chain_links_transactions PASSED [ 85%]
tests/unit/test_workstreams_unit.py::TestCryptographicConsentLedger::test_ledger_integrity_valid_after_honest_transactions PASSED [ 87%]
tests/unit/test_workstreams_unit.py::TestCryptographicConsentLedger::test_each_transaction_has_sha256_hash PASSED [ 88%]
tests/unit/test_workstreams_unit.py::TestFHIRFacade::test_patient_resource_type PASSED [ 90%]
tests/unit/test_workstreams_unit.py::TestFHIRFacade::test_patient_name_mapping PASSED [ 92%]
tests/unit/test_workstreams_unit.py::TestFHIRFacade::test_vitals_map_to_observations PASSED [ 93%]
tests/unit/test_workstreams_unit.py::TestFederatedLearning::test_node_status_returns_expected_fields PASSED [ 95%]
tests/unit/test_workstreams_unit.py::TestFederatedLearning::test_node_does_not_share_patient_data PASSED [ 96%]
tests/unit/test_workstreams_unit.py::TestFederatedLearning::test_node_has_active_consortium PASSED [ 98%]
tests/unit/test_workstreams_unit.py::TestFederatedLearning::test_new_node_creation PASSED [100%]

====================== 63 passed, 28 warnings in 24.86s =======================
```

---

## 2. Test Category Breakdown

| Category | File | Tests | Passed | Result |
| :--- | :--- | :---: | :---: | :---: |
| **Authentication & Sessions** | `test_auth.py` | 5 | 5 | ✅ 100% |
| **Role-Based Access Control** | `test_rbac.py` | 3 | 3 | ✅ 100% |
| **Bed Management & FSM** | `test_beds_state_machine.py` | 2 | 2 | ✅ 100% |
| **Clinical Notes & Vitals** | `test_clinical.py` | 3 | 3 | ✅ 100% |
| **Command Center Dashboard** | `test_dashboard.py` | 2 | 2 | ✅ 100% |
| **Admissions & Encounters** | `test_encounters_admissions.py`| 1 | 1 | ✅ 100% |
| **Patient Registry & 360** | `test_patients.py` | 3 | 3 | ✅ 100% |
| **Laboratory & Pharmacy** | `test_phase5.py` | 2 | 2 | ✅ 100% |
| **Insurance, Portal, ML** | `test_phase6_phase7.py` | 4 | 4 | ✅ 100% |
| **Parallel Workstreams (DB)** | `test_parallel_workstreams.py`| 8 | 8 | ✅ 100% |
| **Workstreams Unit (Pure)** | `tests/unit/test_workstreams_unit.py`| 30 | 30 | ✅ 100% |
| **TOTAL** | **All 11 test modules** | **63** | **63** | **✅ 100% PASSED** |
