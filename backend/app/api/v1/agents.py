"""ANVAYA SAṂHATI — PostgreSQL-Backed Multi-Agent Orchestration & Human-Approval API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.bed import Bed
from app.models.identity import User
from app.models.patient import Patient
from app.models.platform_ops import AgentApproval, AgentSession
from app.services.agents.planner import plan_operational_pipeline
from app.services.agents.registry import HOSPITAL_AGENTS
from app.services.audit_service import log_audit

router = APIRouter(prefix="/agents", tags=["Agentic AI Orchestrator"])


class SessionCreateInput(BaseModel):
    goal: str = Field(..., min_length=5, description="Operational hospital goal description")
    priority: str = Field(default="normal", pattern="^(normal|high|urgent)$")
    patient_id: Optional[str] = None


class ApprovalDecisionInput(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    notes: Optional[str] = None


def _ser_session(s: AgentSession) -> Dict[str, Any]:
    return {
        "session_id": s.id,
        "goal": s.goal,
        "priority": s.priority,
        "patient_id": s.patient_id,
        "status": s.status,
        "summary": s.summary,
        "pipeline": s.pipeline_json,
        "execution_logs": s.execution_logs_json,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "pending_approvals": [
            {
                "id": a.id,
                "session_id": a.session_id,
                "agent_id": a.agent_id,
                "action_type": a.action_type,
                "proposed_action_summary": a.proposed_action_summary,
                "payload": a.payload_json,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in s.approvals
        ],
    }


@router.get("/catalog")
def get_agents_catalog(
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    return {
        "total_agents": len(HOSPITAL_AGENTS),
        "agents": HOSPITAL_AGENTS,
    }


@router.post("/sessions")
def create_agent_session(
    payload: SessionCreateInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    """Plans multi-agent DAG, queries real DB capacity context, and persists session & approval gates."""
    plan = plan_operational_pipeline(payload.goal, payload.priority)
    avail_beds = db.query(Bed).filter(Bed.status == "AVAILABLE").count()
    total_beds = db.query(Bed).count()

    logs = [
        {
            "step": 1,
            "agent": "planner",
            "status": "completed",
            "message": f"Decomposed goal into {len(plan['pipeline']['nodes'])} agent nodes.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        {
            "step": 2,
            "agent": "bed_management",
            "status": "completed",
            "message": f"Queried PostgreSQL live capacity: {avail_beds}/{total_beds} beds AVAILABLE.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    ]

    patient_uuid = None
    if payload.patient_id:
        p = db.query(Patient).filter((Patient.id == payload.patient_id) | (Patient.patient_id == payload.patient_id)).first()
        if p:
            patient_uuid = p.id

    sess = AgentSession(
        id=plan["session_id"],
        goal=payload.goal,
        priority=payload.priority,
        patient_id=patient_uuid,
        status=plan["status"],
        summary=plan["summary"],
        pipeline_json=plan["pipeline"],
        execution_logs_json=logs,
        created_by_id=current_user.id,
    )
    db.add(sess)
    db.flush()

    for appr in plan.get("pending_approvals", []):
        db.add(AgentApproval(
            id=appr["id"],
            session_id=sess.id,
            agent_id=appr["agent_id"],
            action_type=appr["action_type"],
            proposed_action_summary=f"{appr['proposed_action_summary']} (Live DB available beds: {avail_beds})",
            payload_json={**appr.get("payload", {}), "live_available_beds": avail_beds},
            status="pending",
        ))

    log_audit(
        db,
        action="AGENT_SESSION_CREATED",
        entity_type="AGENT_SESSION",
        entity_id=sess.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        notes=payload.goal[:200],
    )
    db.commit()
    db.refresh(sess)
    return _ser_session(sess)


@router.get("/sessions")
def list_agent_sessions(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> List[Dict[str, Any]]:
    rows = (
        db.query(AgentSession)
        .options(joinedload(AgentSession.approvals))
        .order_by(desc(AgentSession.created_at))
        .limit(limit)
        .all()
    )
    return [_ser_session(r) for r in rows]


@router.get("/sessions/{session_id}")
def get_agent_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    sess = (
        db.query(AgentSession)
        .options(joinedload(AgentSession.approvals))
        .filter(AgentSession.id == session_id)
        .first()
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Agent session not found.")
    return _ser_session(sess)


@router.get("/approvals")
def get_pending_approvals(
    session_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> List[Dict[str, Any]]:
    q = db.query(AgentApproval)
    if session_id:
        q = q.filter(AgentApproval.session_id == session_id)
    rows = q.order_by(desc(AgentApproval.created_at)).limit(50).all()
    return [
        {
            "id": a.id,
            "session_id": a.session_id,
            "agent_id": a.agent_id,
            "action_type": a.action_type,
            "proposed_action_summary": a.proposed_action_summary,
            "payload": a.payload_json,
            "status": a.status,
            "decision_notes": a.decision_notes,
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        }
        for a in rows
    ]


@router.post("/approvals/{approval_id}/decide")
def decide_agent_approval(
    approval_id: str,
    payload: ApprovalDecisionInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("ops.view")),
) -> Dict[str, Any]:
    appr = db.query(AgentApproval).filter(AgentApproval.id == approval_id).first()
    if not appr:
        raise HTTPException(status_code=404, detail="Approval checkpoint not found.")

    appr.status = payload.decision
    appr.decision_by_id = current_user.id
    appr.decision_notes = payload.notes
    appr.decided_at = datetime.now(timezone.utc)

    sess = db.get(AgentSession, appr.session_id)
    if sess:
        logs = list(sess.execution_logs_json or [])
        logs.append({
            "step": len(logs) + 1,
            "agent": appr.agent_id,
            "status": payload.decision,
            "message": f"Human gate {payload.decision} by {current_user.full_name}: {payload.notes or 'No notes'}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        sess.execution_logs_json = logs
        sess.status = "completed" if payload.decision == "approved" else "rejected"
        sess.summary += f" ({payload.decision.title()} by {current_user.full_name})"

    log_audit(
        db,
        action="AGENT_APPROVAL_DECIDED",
        entity_type="AGENT_APPROVAL",
        entity_id=appr.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        new_state={"decision": payload.decision, "session_id": appr.session_id},
    )
    db.commit()
    return {
        "approval_id": appr.id,
        "decision": appr.status,
        "decided_by": current_user.full_name,
        "message": f"Action {payload.decision} and persisted to audit log.",
    }
