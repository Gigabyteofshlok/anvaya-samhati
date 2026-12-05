"""ANVAYA SAṂHATI — 13 Hospital Operational Agents Registry
Adapted from Hospilot agentic framework.
Defines specialized autonomous operational agents, their capabilities, tools, and department scopes.
"""

from typing import List, Dict, Any

HOSPITAL_AGENTS: List[Dict[str, Any]] = [
    {
        "id": "er_triage",
        "name": "ER Triage Agent",
        "department": "Emergency",
        "color": "#EF4444",
        "role": "Evaluates patient vital signs, trauma scores, and arrival acuity to assign Emergency Severity Index (ESI).",
        "tools": ["query_er_vitals", "assign_esi_triage", "flag_critical_alert", "request_er_bed"],
        "status": "active"
    },
    {
        "id": "icu_capacity",
        "name": "ICU Capacity Forecaster",
        "department": "Intensive Care Unit",
        "color": "#8B5CF6",
        "role": "Tracks real-time ventilator and bed saturation; anticipates peak load using Digital Twin forecasts.",
        "tools": ["check_icu_occupancy", "predict_peak_load", "identify_step_down_candidates", "reserve_icu_bed"],
        "status": "active"
    },
    {
        "id": "bed_management",
        "name": "Bed Management Agent",
        "department": "Hospital Operations",
        "color": "#0D9488",
        "role": "Orchestrates ward allocation, handles transfers, and resolves admission bottlenecks across all floors.",
        "tools": ["query_available_beds", "assign_bed", "transfer_bed", "mark_bed_cleaning"],
        "status": "active"
    },
    {
        "id": "discharge_planning",
        "name": "Discharge Planning Agent",
        "department": "Clinical Administration",
        "color": "#3B82F6",
        "role": "Coordinates physician, nursing, and billing clearances to expedite bed release for incoming admissions.",
        "tools": ["check_discharge_criteria", "request_consultant_signoff", "initiate_discharge_clearance", "trigger_bed_turnover"],
        "status": "active"
    },
    {
        "id": "ambulance_dispatch",
        "name": "Ambulance & Transport Agent",
        "department": "Emergency Services",
        "color": "#F59E0B",
        "role": "Monitors emergency fleet GPS positions, ETA, and dispatches paramedics based on proximity and traffic.",
        "tools": ["locate_available_fleet", "dispatch_ambulance", "estimate_arrival_time", "alert_trauma_team"],
        "status": "active"
    },
    {
        "id": "pharmacy_stock",
        "name": "Pharmacy Inventory Agent",
        "department": "Pharmacy",
        "color": "#10B981",
        "role": "Continuously tracks emergency medication levels, prevents stock-outs, and identifies near-expiry batches.",
        "tools": ["check_drug_stock", "lock_dispensing_quantity", "alert_expiry_batches", "generate_purchase_requisition"],
        "status": "active"
    },
    {
        "id": "billing_review",
        "name": "Billing & TPA Review Agent",
        "department": "Finance & Insurance",
        "color": "#6366F1",
        "role": "Aggregates itemized bed, lab, and medication charges into claims and validates insurance pre-authorization.",
        "tools": ["aggregate_charges", "verify_insurance_eligibility", "submit_claim_preauth", "flag_unbilled_services"],
        "status": "active"
    },
    {
        "id": "staff_roster",
        "name": "Staffing & Nurse Allocation Agent",
        "department": "Human Resources",
        "color": "#EC4899",
        "role": "Balances nurse-to-patient ratios across ICU and wards, dispatching float nurses during sudden surges.",
        "tools": ["calculate_nurse_ratio", "identify_staffing_deficit", "call_in_standby_staff", "adjust_shift_roster"],
        "status": "active"
    },
    {
        "id": "ot_scheduling",
        "name": "Operating Theater Coordinator",
        "department": "Surgical Services",
        "color": "#F97316",
        "role": "Schedules surgical suites, synchronizes surgeon availability, and coordinates post-op ICU bed holds.",
        "tools": ["check_ot_availability", "book_surgical_slot", "verify_sterilization_status", "hold_postop_icu_bed"],
        "status": "active"
    },
    {
        "id": "lab_routing",
        "name": "Laboratory Order Router",
        "department": "Diagnostics",
        "color": "#14B8A6",
        "role": "Monitors specimen accessioning, prioritizes STAT emergency tests, and triggers critical value alerts.",
        "tools": ["route_stat_sample", "check_analyzer_queue", "broadcast_critical_lab_value", "notify_doctor"],
        "status": "active"
    },
    {
        "id": "revenue_cycle",
        "name": "Revenue Cycle Intelligence",
        "department": "Finance",
        "color": "#84CC16",
        "role": "Analyzes clinical notes to prevent code omissions, billing leakage, and delayed claims filings.",
        "tools": ["audit_documentation", "detect_missing_codes", "compute_ar_days", "reconcile_unposted_receipts"],
        "status": "active"
    },
    {
        "id": "housekeeping",
        "name": "Terminal Cleaning Agent",
        "department": "Facilities",
        "color": "#06B6D4",
        "role": "Dispatches sanitation teams immediately upon patient discharge to accelerate bed turnover.",
        "tools": ["track_cleaning_status", "dispatch_cleaning_team", "verify_sanitization_protocol", "release_bed_available"],
        "status": "active"
    },
    {
        "id": "appointment_coordination",
        "name": "Outpatient Scheduling Agent",
        "department": "Ambulatory Care",
        "color": "#A855F7",
        "role": "Fills last-minute doctor cancellation gaps, optimizes clinic schedules, and prevents patient overbooking.",
        "tools": ["detect_appointment_gap", "send_patient_slot_offer", "auto_reschedule_delay", "confirm_booking"],
        "status": "active"
    }
]


def get_agent_by_id(agent_id: str) -> Dict[str, Any]:
    for agent in HOSPITAL_AGENTS:
        if agent["id"] == agent_id:
            return agent
    return {
        "id": agent_id,
        "name": agent_id.replace("_", " ").title(),
        "department": "General",
        "color": "#64748B",
        "role": "Operational sub-agent",
        "tools": [],
        "status": "active"
    }
