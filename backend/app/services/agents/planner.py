"""ANVAYA SAṂHATI — Multi-Agent Goal-to-Pipeline Planner
Adapted from Hospilot agentic framework.
Transforms operational goals into Directed Acyclic Graphs (DAG) of collaborative hospital agents.
"""

import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List
from app.services.agents.registry import get_agent_by_id


def plan_operational_pipeline(goal: str, priority: str = "normal") -> Dict[str, Any]:
    """Decomposes a clinical or operational goal into a multi-agent execution pipeline DAG."""
    goal_lower = goal.lower()
    session_id = f"sess-{uuid.uuid4().hex[:8]}"

    # Determine required agents based on goal intent
    selected_agents: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []

    if any(k in goal_lower for k in ["icu", "ventilator", "respiratory", "critical", "ards", "sepsis"]):
        # Critical Care Pipeline
        selected_agents = [
            get_agent_by_id("er_triage"),
            get_agent_by_id("icu_capacity"),
            get_agent_by_id("bed_management"),
            get_agent_by_id("staff_roster")
        ]
        edges = [
            {"source": "er_triage", "target": "icu_capacity", "condition": "Acuity >= ESI-2"},
            {"source": "icu_capacity", "target": "bed_management", "condition": "ICU Bed Available"},
            {"source": "bed_management", "target": "staff_roster", "condition": "Bed Assigned -> Verify Nurse Ratio"}
        ]
        summary = "Coordinated emergency triage, ICU ventilator bed check, reservation gate, and nurse-to-patient staffing check."

    elif any(k in goal_lower for k in ["discharge", "turnover", "bed release", "departure"]):
        # Discharge & Bed Turnover Pipeline
        selected_agents = [
            get_agent_by_id("discharge_planning"),
            get_agent_by_id("pharmacy_stock"),
            get_agent_by_id("billing_review"),
            get_agent_by_id("housekeeping"),
            get_agent_by_id("bed_management")
        ]
        edges = [
            {"source": "discharge_planning", "target": "pharmacy_stock", "condition": "Discharge Medication Reconciliation"},
            {"source": "pharmacy_stock", "target": "billing_review", "condition": "Final Bill Generation"},
            {"source": "billing_review", "target": "housekeeping", "condition": "Patient Departure -> Initiate Terminal Clean"},
            {"source": "housekeeping", "target": "bed_management", "condition": "Bed Sanitized -> Mark Available"}
        ]
        summary = "Expedited multi-department discharge clearance, final medication dispensing, billing review, and terminal bed cleaning."

    elif any(k in goal_lower for k in ["surgery", "ot", "operation", "surgical"]):
        # Surgical Pipeline
        selected_agents = [
            get_agent_by_id("ot_scheduling"),
            get_agent_by_id("icu_capacity"),
            get_agent_by_id("pharmacy_stock"),
            get_agent_by_id("staff_roster")
        ]
        edges = [
            {"source": "ot_scheduling", "target": "icu_capacity", "condition": "Hold Post-Op Recovery / ICU Bed"},
            {"source": "ot_scheduling", "target": "pharmacy_stock", "condition": "Prepare Surgical Kit & Anesthesia"},
            {"source": "ot_scheduling", "target": "staff_roster", "condition": "Assign Surgical Scrub Nurse Team"}
        ]
        summary = "Coordinated operating suite booking, pre-anesthetic clearance, surgical team rostering, and post-op ICU bed reservation."

    else:
        # General Operational Coordination Pipeline
        selected_agents = [
            get_agent_by_id("er_triage"),
            get_agent_by_id("bed_management"),
            get_agent_by_id("billing_review")
        ]
        edges = [
            {"source": "er_triage", "target": "bed_management", "condition": "Admission Decision"},
            {"source": "bed_management", "target": "billing_review", "condition": "Admission Registration"}
        ]
        summary = "General admission and bed management pipeline with administrative verification."

    # Format nodes for @xyflow/react canvas
    nodes = []
    for i, a in enumerate(selected_agents):
        nodes.append({
            "id": a["id"],
            "type": "agentNode",
            "position": {"x": 100 + (i * 240), "y": 150 + ((i % 2) * 60)},
            "data": {
                "label": a["name"],
                "role": a["role"],
                "department": a["department"],
                "color": a["color"],
                "status": "pending" if i > 0 else "executing",
                "tools": a["tools"],
                "findings": []
            }
        })

    # Prepare pending approval checkpoint if critical
    approvals = []
    if "bed_management" in [a["id"] for a in selected_agents]:
        approvals.append({
            "id": f"appr-{uuid.uuid4().hex[:6]}",
            "session_id": session_id,
            "agent_id": "bed_management",
            "action_type": "RESERVE_BED",
            "proposed_action_summary": "Reserve ICU Bed #02 and assign Attending Intensivist",
            "payload": {"ward": "ICU", "bed_number": "ICU-BED-02", "priority": priority},
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat()
        })

    return {
        "session_id": session_id,
        "goal": goal,
        "priority": priority,
        "status": "in_progress",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "pipeline": {
            "nodes": nodes,
            "edges": edges
        },
        "pending_approvals": approvals
    }
