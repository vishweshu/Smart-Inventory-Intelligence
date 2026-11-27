from datetime import timedelta
import json
import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.orchestrator import ask_stockpilot_copilot, run_all_agents
from app.agents.tools import AGENT_TOOL_PERMISSIONS, generate_role_briefing
from app.core.config import get_settings
from app.core.database import get_db
from app.core.websocket_manager import ws_manager
from app.engines.alert_engine import evaluate_alerts
from app.engines.simulation_engine import run_what_if_simulation
from app.models.identity import Role, User, utcnow
from app.models.inventory import Material, Warehouse
from app.models.operations import (
    AgentRecommendation,
    AgentRun,
    Alert,
    AuditLog,
    DeadLetterEvent,
    OperationalEvent,
)
from app.models.orders import Customer, Product
from app.models.procurement import IncomingShipment
from app.schemas.api import (
    AlertStatusRequest,
    CopilotQueryRequest,
    DemoTriggerRequest,
    EventIngestRequest,
    ReplayDlqRequest,
    UserRoleUpdateRequest,
    WhatIfRequest,
)
from app.security.auth import get_current_user, record_audit_log, require_roles
from app.services.seed_service import seed_database
from app.streaming.bus import get_event_bus
from app.streaming.processor import ingest_operational_event, replay_dead_letter_event

router = APIRouter(prefix="/api", tags=["Events, Alerts, Agents, Simulation & Admin"])
settings = get_settings()


@router.get("/events")
def list_events(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    events = db.query(OperationalEvent).order_by(OperationalEvent.created_at.desc()).limit(100).all()
    dlq = db.query(DeadLetterEvent).order_by(DeadLetterEvent.failed_at.desc()).all()
    bus = get_event_bus()
    return {
        "stream_health": bus.health(),
        "events": [
            {
                "id": e.id,
                "event_id": e.event_id,
                "event_type": e.event_type,
                "entity_id": e.entity_id,
                "entity_version": e.entity_version,
                "source": e.source,
                "processing_status": e.processing_status,
                "error_message": e.error_message,
                "payload": json.loads(e.payload_json or "{}"),
                "event_timestamp": e.event_timestamp.isoformat(),
            }
            for e in events
        ],
        "dead_letter_queue": [
            {
                "id": d.id,
                "event_id": d.event_id,
                "event_type": d.event_type,
                "source": d.source,
                "error_reason": d.error_reason,
                "status": d.status,
                "raw_payload": json.loads(d.raw_payload or "{}"),
                "failed_at": d.failed_at.isoformat(),
                "replayed_at": d.replayed_at.isoformat() if d.replayed_at else None,
            }
            for d in dlq
        ],
    }


@router.post("/events/ingest")
def ingest_event_endpoint(
    body: EventIngestRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    raw = body.model_dump()
    if not raw.get("timestamp"):
        raw["timestamp"] = utcnow().isoformat()
    res = ingest_operational_event(db, raw)
    db.commit()
    return res


@router.post("/events/dlq/{dlq_id}/replay")
def replay_dlq(
    dlq_id: int,
    body: ReplayDlqRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["ADMINISTRATOR", "INVENTORY_PLANNER"])),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    try:
        res = replay_dead_letter_event(db, dlq_id, corrected_payload=body.corrected_payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    record_audit_log(
        db,
        actor_username=current_user.username,
        actor_role=role.name if role else "",
        action="REPLAY_DLQ_EVENT",
        entity_type="DeadLetterEvent",
        entity_id=str(dlq_id),
        details=res,
    )
    db.commit()
    return res


@router.get("/alerts")
def list_alerts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    alerts = db.query(Alert).order_by(Alert.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "affected_entity_type": a.affected_entity_type,
            "affected_entity_id": a.affected_entity_id,
            "title": a.title,
            "reason": a.reason,
            "supporting_data": json.loads(a.supporting_data_json or "{}"),
            "recommended_action": a.recommended_action,
            "assigned_role": a.assigned_role,
            "resolution_status": a.resolution_status,
            "resolved_by": a.resolved_by,
            "created_at": a.created_at.isoformat(),
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        }
        for a in alerts
    ]


@router.post("/alerts/{alert_id}/status")
def update_alert_status(
    alert_id: int,
    body: AlertStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.resolution_status = body.status
    if body.status == "RESOLVED":
        alert.resolved_by = current_user.username
        alert.resolved_at = utcnow()
    db.commit()
    return {"alert_code": alert.alert_code, "resolution_status": alert.resolution_status}


@router.get("/agents")
def list_agents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    agent_names = [
        "InventoryWatcher",
        "OrderRiskAnalyst",
        "ProcurementIntelligenceAgent",
        "SupplierMonitor",
        "OperationsCopilot",
        "DataQualityGuardian",
    ]
    cards = []
    for name in agent_names:
        latest = (
            db.query(AgentRun)
            .filter(AgentRun.agent_name == name)
            .order_by(AgentRun.executed_at.desc())
            .first()
        )
        recs = (
            db.query(AgentRecommendation)
            .filter(AgentRecommendation.agent_name == name)
            .order_by(AgentRecommendation.created_at.desc())
            .limit(4)
            .all()
        )
        cards.append(
            {
                "agent_name": name,
                "status": latest.status if latest else "IDLE",
                "last_execution": latest.executed_at.isoformat() if latest else None,
                "issues_detected": latest.issues_detected if latest else 0,
                "recommendations_generated": latest.recommendations_generated if latest else 0,
                "summary": latest.summary if latest else "Ready",
                "allowed_tools": AGENT_TOOL_PERMISSIONS.get(name, []),
                "recent_activity": [
                    {
                        "entity_type": r.entity_type,
                        "entity_id": r.entity_id,
                        "text": r.recommendation_text,
                        "confidence": r.confidence,
                    }
                    for r in recs
                ],
            }
        )
    return cards


@router.post("/agents/run")
def execute_agents(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    res = run_all_agents(db)
    db.commit()
    ws_manager.broadcast_sync("AGENTS_EXECUTED", {"count": len(res)})
    return {"agents": res}


@router.post("/agents/copilot")
def query_copilot(
    body: CopilotQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    return ask_stockpilot_copilot(db, body.question, role_name=role.name if role else "OPERATIONS_MANAGER")


@router.get("/agents/briefing")
def get_role_briefing(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    return generate_role_briefing(db, role.name if role else "OPERATIONS_MANAGER")


@router.post("/simulation/what-if")
def what_if_simulation(body: WhatIfRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return run_what_if_simulation(
        db,
        material_id=body.material_id,
        supplier_id=body.supplier_id,
        supplier_delay_days=body.supplier_delay_days,
        demand_increase_pct=body.demand_increase_pct,
        inventory_reduction_pct=body.inventory_reduction_pct,
        production_lead_time_delta_days=body.production_lead_time_delta_days,
        additional_incoming_qty=body.additional_incoming_qty,
        additional_incoming_days=body.additional_incoming_days,
        alternative_supplier_id=body.alternative_supplier_id,
        purchase_qty=body.purchase_qty,
    )


@router.post("/demo/trigger")
def trigger_demo_action(
    body: DemoTriggerRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    now = utcnow()
    action = body.action
    ev_id = f"EVT-DEMO-{uuid.uuid4().hex[:8].upper()}"

    if action == "CONSUME_INVENTORY":
        qty = body.quantity or 45.0
        res = ingest_operational_event(
            db,
            {
                "event_id": ev_id,
                "event_type": "InventoryConsumed",
                "entity_id": body.material_code or "MAT-001",
                "source": "demo_floor_plc",
                "timestamp": now.isoformat(),
                "payload": {"quantity": qty, "notes": "Simulated consumption event"},
            },
        )
    elif action == "DEMAND_SPIKE":
        qty = body.quantity or 95.0
        res = ingest_operational_event(
            db,
            {
                "event_id": ev_id,
                "event_type": "InventoryConsumed",
                "entity_id": body.material_code or "MAT-001",
                "source": "demo_demand_spike",
                "timestamp": now.isoformat(),
                "payload": {"quantity": qty, "notes": "Sudden production line demand spike"},
            },
        )
    elif action == "RECEIVE_STOCK":
        qty = body.quantity or 120.0
        res = ingest_operational_event(
            db,
            {
                "event_id": ev_id,
                "event_type": "InventoryReceived",
                "entity_id": body.material_code or "MAT-001",
                "source": "demo_wms_dock",
                "timestamp": now.isoformat(),
                "payload": {"quantity": qty, "notes": "Simulated incoming goods receipt"},
            },
        )
    elif action == "DELAY_SHIPMENT":
        ship = db.query(IncomingShipment).filter(IncomingShipment.status != "RECEIVED").first()
        ship_num = body.shipment_number or (ship.shipment_number if ship else "SHP-9001")
        res = ingest_operational_event(
            db,
            {
                "event_id": ev_id,
                "event_type": "ShipmentDelayed",
                "entity_id": ship_num,
                "source": "demo_carrier_gps",
                "timestamp": now.isoformat(),
                "payload": {"delay_days": body.delay_days or 4, "reason": "Simulated transit congestion"},
            },
        )
    elif action == "CREATE_ORDER":
        cust = db.query(Customer).first()
        prod = db.query(Product).first()
        ord_num = f"ORD-{2000 + uuid.uuid4().int % 900}"
        res = ingest_operational_event(
            db,
            {
                "event_id": ev_id,
                "event_type": "OrderCreated",
                "entity_id": ord_num,
                "source": "demo_crm_portal",
                "timestamp": now.isoformat(),
                "payload": {
                    "customer_code": cust.customer_code if cust else "CUST-01",
                    "product_code": prod.product_code if prod else "PRD-001",
                    "quantity": body.quantity or 15,
                    "crd_days_from_now": 3,
                },
            },
        )
    elif action == "TRIGGER_FEED_FAILURE":
        mat = db.query(Material).filter(Material.material_code == (body.material_code or "MAT-005")).first()
        if not mat:
            raise HTTPException(status_code=404, detail="Material not found")
        mat.last_feed_at = now - timedelta(minutes=180)
        wh = db.query(Warehouse).filter(Warehouse.id == mat.primary_warehouse_id).first()
        if wh:
            wh.feed_status = "STALE"
        evaluate_alerts(db)
        res = {"status": "FEED_STALE_TRIGGERED", "material_code": mat.material_code}
    elif action == "RESTORE_FEED":
        for mat in db.query(Material).all():
            mat.last_feed_at = now
        for wh in db.query(Warehouse).all():
            wh.feed_status = "ONLINE"
            wh.last_feed_at = now
        evaluate_alerts(db)
        res = {"status": "FEED_RESTORED"}
    elif action == "REPLAY_FAILED_EVENT":
        dlq = (
            db.query(DeadLetterEvent).filter(DeadLetterEvent.id == body.dlq_id).first()
            if body.dlq_id
            else db.query(DeadLetterEvent).filter(DeadLetterEvent.status == "QUARANTINED").first()
        )
        if not dlq:
            raise HTTPException(status_code=404, detail="No quarantined DLQ event available to replay")
        corrected = json.loads(dlq.raw_payload)
        corrected["payload"]["quantity"] = abs(float(corrected.get("payload", {}).get("quantity", 25))) or 25
        corrected["payload"]["notes"] = "Corrected & replayed via Demo Mode"
        res = replay_dead_letter_event(db, dlq.id, corrected_payload=corrected)
    elif action == "RESET_DEMO":
        seed_database(db, force=True)
        res = {"status": "DEMO_RESET_COMPLETE"}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown demo action: {action}")

    run_all_agents(db)
    db.commit()
    ws_manager.broadcast_sync("DEMO_ACTION_COMPLETED", {"action": action, "actor": current_user.username})
    return res


@router.get("/admin/users")
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    users = db.query(User).all()
    roles = {r.id: r.name for r in db.query(Role).all()}
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "email": u.email,
            "role": roles.get(u.role_id, ""),
            "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in users
    ]


@router.post("/admin/users/{user_id}")
def update_user_role(
    user_id: int,
    body: UserRoleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["ADMINISTRATOR"])),
):
    user = db.query(User).filter(User.id == user_id).first()
    role = db.query(Role).filter(Role.name == body.role_name).first()
    if not user or not role:
        raise HTTPException(status_code=404, detail="User or Role not found")
    user.role_id = role.id
    if body.is_active is not None:
        user.is_active = body.is_active
    record_audit_log(
        db, current_user.username, "ADMINISTRATOR", "UPDATE_USER_ROLE", "User", user.username, {"role": role.name}
    )
    db.commit()
    return {"username": user.username, "role": role.name, "is_active": user.is_active}


@router.get("/admin/audit-logs")
def list_audit_logs(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "actor_username": l.actor_username,
            "actor_role": l.actor_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": json.loads(l.details_json or "{}"),
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/admin/settings")
def get_system_settings(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    bus = get_event_bus()
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "currency": settings.DEFAULT_CURRENCY,
        "database_backend": "PostgreSQL" if "postgres" in settings.DATABASE_URL else "SQLite (Local Demo)",
        "stream_backend": bus.health(),
        "llm_provider": settings.LLM_PROVIDER,
        "ollama_model": settings.OLLAMA_MODEL,
        "openai_model": settings.OPENAI_MODEL,
        "inventory_feed_stale_minutes": settings.INVENTORY_FEED_STALE_MINUTES,
        "human_approval_enforced": True,
        "autonomous_po_blocked": True,
        "autonomous_email_blocked": True,
    }
