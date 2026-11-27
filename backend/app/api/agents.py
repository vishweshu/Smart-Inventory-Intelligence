from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import (
    AgentStateTransition,
    AgentTask,
    AuditLog,
    InteractionBenchmarkRun,
    User,
)
from app.services.hai_service import (
    _serialize_task,
    approve_task_proposal,
    control_agent_task,
    create_and_run_agent_task,
    get_hai_evaluation_metrics,
    modify_task_proposal,
    reject_task_proposal,
)

router = APIRouter(prefix="/api/agents", tags=["human-agent-interaction"])


class CreateAgentTaskRequest(BaseModel):
    task_type: str = "INVESTIGATE_STOCKOUT"
    title: str
    material_code: Optional[str] = None
    order_code: Optional[str] = None
    input_instruction: Optional[str] = None
    ambiguity_record_id: Optional[int] = None


class ModifyProposalRequest(BaseModel):
    proposed_qty: Optional[float] = Field(default=None, gt=0)
    supplier_id: Optional[int] = None
    expected_delivery_date: Optional[date] = None
    reason: Optional[str] = None


class ApproveProposalRequest(BaseModel):
    confirmed: bool = False
    comment: Optional[str] = None


class RejectProposalRequest(BaseModel):
    reason: Optional[str] = None


class EscalateTaskRequest(BaseModel):
    target_role: str = "PROCUREMENT_MANAGER"


class RecordBenchmarkRequest(BaseModel):
    protocol_name: str
    mode: str  # BASELINE_CHATBOT | AGENT_WORKSPACE
    task_completed: bool = True
    completion_time_sec: float = Field(gt=0)
    user_interactions_count: int = Field(ge=1)
    decision_accurate: bool = True
    trust_score: int = Field(ge=1, le=5)
    control_score: int = Field(ge=1, le=5)
    effort_score: int = Field(ge=1, le=5)
    recovered_from_error: bool = True
    notes: Optional[str] = None


@router.get("")
def list_agents_roster(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tasks = db.query(AgentTask).filter(AgentTask.user_id == user.id).all()
    by_agent: Dict[str, List[AgentTask]] = {}
    for t in tasks:
        by_agent.setdefault(t.agent_name, []).append(t)

    roster = [
        {
            "agent_name": "InventoryDecisionAgent",
            "role": "Background Monitoring, Stock-Out & Alert Intelligence",
            "active_tasks": sum(1 for t in by_agent.get("InventoryDecisionAgent", []) if t.state not in ("COMPLETED", "FAILED")),
            "current_state": by_agent.get("InventoryDecisionAgent", [None])[-1].state if by_agent.get("InventoryDecisionAgent") else "MONITORING",
        },
        {
            "agent_name": "InventoryInvestigationAgent",
            "role": "Shortage Root-Cause, Order CRD Risk & Supplier Comparison",
            "active_tasks": sum(1 for t in by_agent.get("InventoryInvestigationAgent", []) if t.state not in ("COMPLETED", "FAILED")),
            "current_state": by_agent.get("InventoryInvestigationAgent", [None])[-1].state if by_agent.get("InventoryInvestigationAgent") else "IDLE",
        },
        {
            "agent_name": "ProcurementPlannerAgent",
            "role": "Collaborative Replenishment Simulation & Proposal Preparation",
            "active_tasks": sum(1 for t in by_agent.get("ProcurementPlannerAgent", []) if t.state not in ("COMPLETED", "FAILED")),
            "current_state": by_agent.get("ProcurementPlannerAgent", [None])[-1].state if by_agent.get("ProcurementPlannerAgent") else "IDLE",
        },
    ]
    return {"agents": roster, "total_user_tasks": len(tasks)}


@router.get("/activity")
def get_live_agent_activity(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(AgentStateTransition)
        .join(AgentTask, AgentTask.id == AgentStateTransition.task_id)
        .options(joinedload(AgentStateTransition.task))
    )
    if user.role.name != "ADMIN":
        query = query.filter(AgentTask.user_id == user.id)
    rows = query.order_by(AgentStateTransition.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "task_id": r.task_id,
            "task_code": r.task.task_code if r.task else "",
            "agent_name": r.task.agent_name if r.task else "",
            "title": r.task.title if r.task else "",
            "material_code": r.task.material_code if r.task else None,
            "order_code": r.task.order_code if r.task else None,
            "from_state": r.from_state,
            "to_state": r.to_state,
            "reason": r.reason,
            "triggered_by": r.triggered_by,
            "progress_pct": r.task.progress_pct if r.task else 0,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/tasks")
def list_agent_tasks(
    state: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(AgentTask).options(joinedload(AgentTask.transitions))
    if user.role.name not in ("ADMIN", "PROCUREMENT_MANAGER", "OPERATIONS_MANAGER"):
        query = query.filter(AgentTask.user_id == user.id)
    if state and state != "ALL":
        query = query.filter(AgentTask.state == state)
    tasks = query.order_by(AgentTask.updated_at.desc()).limit(50).all()
    return [_serialize_task(t) for t in tasks]


@router.post("/tasks", status_code=201)
def create_agent_task(
    body: CreateAgentTaskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_and_run_agent_task(
        db,
        user=user,
        task_type=body.task_type,
        title=body.title,
        material_code=body.material_code,
        order_code=body.order_code,
        input_instruction=body.input_instruction,
        ambiguity_record_id=body.ambiguity_record_id,
    )


@router.get("/tasks/{task_id}")
def get_agent_task(
    task_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(AgentTask).options(joinedload(AgentTask.transitions)).filter(AgentTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Agent task not found.")
    return _serialize_task(task)


@router.post("/tasks/{task_id}/pause")
def pause_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return control_agent_task(db, task_id, "pause", user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/resume")
def resume_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return control_agent_task(db, task_id, "resume", user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return control_agent_task(db, task_id, "cancel", user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/retry")
def retry_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return control_agent_task(db, task_id, "retry", user)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/simulate")
def simulate_task(task_id: int, body: ModifyProposalRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return modify_task_proposal(
            db,
            task_id=task_id,
            user=user,
            proposed_qty=body.proposed_qty,
            supplier_id=body.supplier_id,
            expected_delivery_date=body.expected_delivery_date,
            reason=body.reason or "Alternative simulation requested",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/escalate")
def escalate_task(task_id: int, body: EscalateTaskRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return control_agent_task(db, task_id, "escalate", user, extra={"target_role": body.target_role})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{task_id}/modify")
def modify_task_recommendation(task_id: int, body: ModifyProposalRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return modify_task_proposal(
            db,
            task_id=task_id,
            user=user,
            proposed_qty=body.proposed_qty,
            supplier_id=body.supplier_id,
            expected_delivery_date=body.expected_delivery_date,
            reason=body.reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{task_id}/approve")
def approve_task_recommendation(
    task_id: int,
    body: ApproveProposalRequest,
    user: User = Depends(require_roles("PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        return approve_task_proposal(db, task_id, user, confirmed=body.confirmed, comment=body.comment)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{task_id}/reject")
def reject_task_recommendation(task_id: int, body: RejectProposalRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return reject_task_proposal(db, task_id, user, reason=body.reason)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/audit")
def get_agent_audit(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.action.like("AGENT_%") | AuditLog.action.like("AMBIGUITY_%"))
        .order_by(AuditLog.created_at.desc())
        .limit(60)
        .all()
    )
    return [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "user_email": l.user_email,
            "user_role": l.user_role,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.get("/metrics")
def get_agent_metrics(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_hai_evaluation_metrics(db)


@router.post("/metrics/record", status_code=201)
def record_agent_metric(
    body: RecordBenchmarkRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = InteractionBenchmarkRun(
        protocol_name=body.protocol_name,
        mode=body.mode,
        user_id=user.id,
        task_completed=body.task_completed,
        completion_time_sec=body.completion_time_sec,
        user_interactions_count=body.user_interactions_count,
        decision_accurate=body.decision_accurate,
        trust_score=body.trust_score,
        control_score=body.control_score,
        effort_score=body.effort_score,
        recovered_from_error=body.recovered_from_error,
        notes=body.notes,
    )
    db.add(run)
    db.commit()
    return {"id": run.id, "recorded": True}
