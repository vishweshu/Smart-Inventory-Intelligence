import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import (
    Alert,
    AuditLog,
    Event,
    EventProcessingLog,
    Material,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderProposal,
    SystemSetting,
    User,
)
from app.schemas.schemas import (
    EventIngestRequest,
    ProposalCreateRequest,
    ProposalDecisionRequest,
    SettingUpdateRequest,
)
from app.services.ai_agent_service import tool_generate_purchase_order_proposal
from app.services.analytics_service import export_report_csv, get_full_analytics
from app.services.audit_service import record_audit_log
from app.services.event_service import get_feed_health, ingest_event, replay_event, simulate_demo_event
from app.services.realtime_service import realtime_hub
from app.services.risk_service import recalculate_all_order_risks
from app.services.tracking_service import get_po_location_tracking

router = APIRouter(prefix="/api", tags=["procurement-events-admin"])


# --- Purchase Order Proposals & Purchase Orders ---

@router.get("/proposals")
def list_proposals(
    status: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(PurchaseOrderProposal).options(
        joinedload(PurchaseOrderProposal.supplier),
        joinedload(PurchaseOrderProposal.material),
    )
    if status and status != "ALL":
        query = query.filter(PurchaseOrderProposal.status == status)
    rows = query.order_by(PurchaseOrderProposal.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "proposal_code": p.proposal_code,
            "supplier_id": p.supplier_id,
            "supplier_name": p.supplier.name if p.supplier else "",
            "supplier_code": p.supplier.supplier_code if p.supplier else "",
            "material_id": p.material_id,
            "material_code": p.material.material_code if p.material else "",
            "material_name": p.material.name if p.material else "",
            "proposed_qty": p.proposed_qty,
            "unit": p.unit,
            "estimated_unit_cost": p.estimated_unit_cost,
            "estimated_total_cost": round(p.proposed_qty * (p.estimated_unit_cost or 0), 2),
            "expected_delivery_date": p.expected_delivery_date.isoformat() if p.expected_delivery_date else None,
            "related_shortages": p.related_shortages,
            "related_orders": p.related_orders,
            "reason": p.reason,
            "supporting_data": p.supporting_data,
            "status": p.status,
            "review_comment": p.review_comment,
            "created_po_id": p.created_po_id,
            "created_at": p.created_at,
            "reviewed_at": p.reviewed_at,
        }
        for p in rows
    ]


@router.post("/proposals", status_code=201)
def create_proposal(
    body: ProposalCreateRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    mat = db.query(Material).filter(Material.id == body.material_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found.")
    return tool_generate_purchase_order_proposal(
        db,
        material_code=mat.material_code,
        proposed_qty=body.proposed_qty,
        reason=body.reason,
        user=user,
        expected_delivery_date=body.expected_delivery_date,
    )


@router.post("/proposals/{proposal_id}/decision")
async def decide_proposal(
    proposal_id: int,
    body: ProposalDecisionRequest,
    user: User = Depends(require_roles("PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    proposal = (
        db.query(PurchaseOrderProposal)
        .options(joinedload(PurchaseOrderProposal.material), joinedload(PurchaseOrderProposal.supplier))
        .filter(PurchaseOrderProposal.id == proposal_id)
        .first()
    )
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    if proposal.status not in ("Draft", "Pending Approval"):
        raise HTTPException(status_code=400, detail=f"Proposal already in terminal status '{proposal.status}'.")

    decision = body.decision
    if decision not in ("Approved", "Rejected", "Cancelled"):
        raise HTTPException(status_code=400, detail="Decision must be Approved, Rejected, or Cancelled.")

    if decision == "Approved":
        if not body.confirmed:
            raise HTTPException(status_code=400, detail="Explicit confirmation (confirmed=true) is required to approve and commit a purchase order.")
        po = PurchaseOrder(
            po_number=f"PO-{date.today().year}-{uuid.uuid4().hex[:4].upper()}",
            supplier_id=proposal.supplier_id,
            status="CONFIRMED",
            is_confirmed=True,
            expected_delivery_date=proposal.expected_delivery_date or (date.today() + timedelta(days=proposal.material.lead_time_days)),
            total_cost=round(proposal.proposed_qty * (proposal.estimated_unit_cost or proposal.material.unit_cost), 2),
            notes=f"Approved from proposal {proposal.proposal_code}. No automated supplier email sent; ready for buyer dispatch.",
            created_by=user.email,
            approved_by=user.full_name,
            is_demo=False,
        )
        db.add(po)
        db.flush()
        db.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                material_id=proposal.material_id,
                ordered_qty=proposal.proposed_qty,
                unit_cost=proposal.estimated_unit_cost or proposal.material.unit_cost,
            )
        )
        # Update confirmed incoming stock atomically
        proposal.material.balance.confirmed_incoming_qty = round(
            proposal.material.balance.confirmed_incoming_qty + proposal.proposed_qty, 4
        )
        proposal.created_po_id = po.id
        recalculate_all_order_risks(db, commit=False)

    proposal.status = decision
    proposal.reviewed_by_id = user.id
    proposal.review_comment = body.comment
    proposal.reviewed_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action=f"PROPOSAL_{decision.upper()}",
        entity_type="PurchaseOrderProposal",
        entity_id=proposal.proposal_code,
        details={"decision": decision, "comment": body.comment, "created_po_id": proposal.created_po_id},
        user=user,
    )
    db.commit()
    await realtime_hub.broadcast("proposal_updated", {"proposal_code": proposal.proposal_code, "status": proposal.status})
    return {"proposal_code": proposal.proposal_code, "status": proposal.status, "created_po_id": proposal.created_po_id}


@router.get("/purchase-orders")
def list_purchase_orders(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pos = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material))
        .order_by(PurchaseOrder.created_at.desc())
        .all()
    )
    return [
        {
            "id": p.id,
            "po_number": p.po_number,
            "supplier_code": p.supplier.supplier_code if p.supplier else "",
            "supplier_name": p.supplier.name if p.supplier else "",
            "status": p.status,
            "is_confirmed": p.is_confirmed,
            "expected_delivery_date": p.expected_delivery_date.isoformat(),
            "actual_delivery_date": p.actual_delivery_date.isoformat() if p.actual_delivery_date else None,
            "total_cost": p.total_cost,
            "approved_by": p.approved_by,
            "notes": p.notes,
            "is_demo": p.is_demo,
            "created_at": p.created_at,
            "items": [
                {
                    "material_code": i.material.material_code,
                    "material_name": i.material.name,
                    "unit": i.material.unit,
                    "ordered_qty": i.ordered_qty,
                    "received_qty": i.received_qty,
                    "unit_cost": i.unit_cost,
                }
                for i in p.items
            ],
        }
        for p in pos
    ]


class PurchaseOrderActionRequest(BaseModel):
    action: str  # confirm | dispatch | receive | delay
    delay_days: Optional[int] = None
    reason: Optional[str] = None
    quantity: Optional[float] = None


@router.post("/purchase-orders/{po_ref}/action")
async def purchase_order_lifecycle_action(
    po_ref: str,
    body: PurchaseOrderActionRequest,
    user: User = Depends(require_roles("PROCUREMENT_MANAGER", "INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    po = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material).joinedload(Material.balance))
        .filter(PurchaseOrder.po_number == po_ref.upper())
        .first()
    )
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")

    action = body.action.lower()
    if action == "confirm":
        if user.role.name not in ("PROCUREMENT_MANAGER", "ADMIN"):
            raise HTTPException(status_code=403, detail="Only Procurement Manager or Admin can confirm a draft Purchase Order.")
        if po.is_confirmed:
            raise HTTPException(status_code=400, detail="Purchase order is already confirmed.")
        po.is_confirmed = True
        po.status = "CONFIRMED"
        po.approved_by = user.full_name
        for item in po.items:
            bal = item.material.balance
            remaining = max(0.0, item.ordered_qty - item.received_qty)
            bal.unconfirmed_po_qty = max(0.0, round(bal.unconfirmed_po_qty - remaining, 4))
            bal.confirmed_incoming_qty = round(bal.confirmed_incoming_qty + remaining, 4)
        recalculate_all_order_risks(db, commit=False)
        record_audit_log(db, action="PO_CONFIRMED", entity_type="PurchaseOrder", entity_id=po.po_number, user=user)
        db.commit()
        await realtime_hub.broadcast("po_updated", {"po_number": po.po_number, "status": po.status})
        return {"po_number": po.po_number, "status": po.status, "message": f"PO {po.po_number} confirmed; incoming supply added to Net Availability."}

    if action == "dispatch":
        res = ingest_event(
            db,
            event_id=f"UI-DSP-{uuid.uuid4().hex[:8].upper()}",
            event_type="SupplierShipmentDispatched",
            source="Supplier-EDI",
            entity_id=po.po_number,
            payload={"actor": user.email},
        )
    elif action == "receive":
        rcv_payload = {"actor": user.email}
        if body.quantity is not None and body.quantity > 0:
            rcv_payload["quantity"] = body.quantity
        res = ingest_event(
            db,
            event_id=f"UI-RCV-{uuid.uuid4().hex[:8].upper()}",
            event_type="SupplierDeliveryReceived",
            source="WMS-Scanner",
            entity_id=po.po_number,
            payload=rcv_payload,
        )
    elif action == "delay":
        res = ingest_event(
            db,
            event_id=f"UI-DLY-{uuid.uuid4().hex[:8].upper()}",
            event_type="SupplierDeliveryDelayed",
            source="Supplier-EDI",
            entity_id=po.po_number,
            payload={"delay_days": body.delay_days or 3, "reason": body.reason or "Reported delay in UI"},
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported action '{body.action}'.")

    if res["outcome"] != "PROCESSED":
        raise HTTPException(status_code=400, detail=res["message"])
    recalculate_all_order_risks(db, commit=True)
    record_audit_log(db, action=f"PO_{action.upper()}", entity_type="PurchaseOrder", entity_id=po.po_number, user=user)
    db.commit()
    await realtime_hub.broadcast("po_updated", {"po_number": po.po_number, "action": action})
    return {"po_number": po.po_number, "message": res["message"]}


@router.get("/purchase-orders/{po_ref}")
def get_purchase_order_detail(po_ref: str, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(PurchaseOrder).options(
        joinedload(PurchaseOrder.supplier),
        joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material),
    )
    po = q.filter(PurchaseOrder.id == int(po_ref)).first() if po_ref.isdigit() else q.filter(PurchaseOrder.po_number == po_ref.upper()).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return {
        "id": po.id,
        "po_number": po.po_number,
        "supplier": {
            "supplier_code": po.supplier.supplier_code,
            "name": po.supplier.name,
            "contact_name": po.supplier.contact_name,
            "contact_email": po.supplier.contact_email,
        } if po.supplier else None,
        "status": po.status,
        "is_confirmed": po.is_confirmed,
        "expected_delivery_date": po.expected_delivery_date.isoformat(),
        "actual_delivery_date": po.actual_delivery_date.isoformat() if po.actual_delivery_date else None,
        "total_cost": po.total_cost,
        "created_by": po.created_by,
        "approved_by": po.approved_by,
        "notes": po.notes,
        "created_at": po.created_at,
        "items": [
            {
                "material_code": i.material.material_code,
                "material_name": i.material.name,
                "unit": i.material.unit,
                "ordered_qty": i.ordered_qty,
                "received_qty": i.received_qty,
                "unit_cost": i.unit_cost,
            }
            for i in po.items
        ],
        "tracking": get_po_location_tracking(po),
    }


@router.get("/purchase-orders/{po_ref}/tracking")
def get_purchase_order_tracking(po_ref: str, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(PurchaseOrder).options(
        joinedload(PurchaseOrder.supplier),
        joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material),
    )
    po = q.filter(PurchaseOrder.id == int(po_ref)).first() if po_ref.isdigit() else q.filter(PurchaseOrder.po_number == po_ref.upper()).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return get_po_location_tracking(po)


@router.post("/purchase-orders/{po_ref}/tracking/ping")
def ping_purchase_order_gps(po_ref: str, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(PurchaseOrder).options(
        joinedload(PurchaseOrder.supplier),
        joinedload(PurchaseOrder.items).joinedload(PurchaseOrderItem.material),
    )
    po = q.filter(PurchaseOrder.id == int(po_ref)).first() if po_ref.isdigit() else q.filter(PurchaseOrder.po_number == po_ref.upper()).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    tracking = get_po_location_tracking(po)
    tracking["current_position"]["last_ping"] = f"Live GPS Signal Refreshed at {datetime.now(timezone.utc).strftime('%I:%M:%S %p UTC')}"
    return tracking


# --- Streaming Events & Feed Health ---

@router.get("/events")
def list_events(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    events = db.query(Event).order_by(Event.created_at.desc()).limit(60).all()
    logs = db.query(EventProcessingLog).order_by(EventProcessingLog.created_at.desc()).limit(80).all()
    return {
        "events": [
            {
                "id": e.id,
                "event_id": e.event_id,
                "event_type": e.event_type,
                "timestamp": e.timestamp,
                "source": e.source,
                "entity_id": e.entity_id,
                "payload": e.payload,
                "status": e.status,
                "is_simulated": e.is_simulated,
                "retry_count": e.retry_count,
                "processing_latency_ms": e.processing_latency_ms,
                "error_message": e.error_message,
                "processed_at": e.processed_at,
            }
            for e in events
        ],
        "logs": [
            {
                "id": l.id,
                "event_id": l.event_id,
                "event_type": l.event_type,
                "source": l.source,
                "outcome": l.outcome,
                "latency_ms": l.latency_ms,
                "detail": l.detail,
                "is_simulated": l.is_simulated,
                "created_at": l.created_at,
            }
            for l in logs
        ],
    }


@router.get("/events/feed-health")
def feed_health(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_feed_health(db)


@router.post("/events/ingest")
async def ingest_event_endpoint(
    body: EventIngestRequest,
    user: User = Depends(require_roles("ADMIN", "INVENTORY_PLANNER", "OPERATIONS_MANAGER")),
    db: Session = Depends(get_db),
):
    res = ingest_event(
        db,
        event_id=body.event_id,
        event_type=body.event_type,
        source=body.source,
        entity_id=body.entity_id,
        payload=body.payload,
        timestamp=body.timestamp,
        schema_version=body.schema_version,
        is_simulated=body.is_simulated,
    )
    if res["outcome"] == "PROCESSED":
        recalculate_all_order_risks(db, commit=True)
    await realtime_hub.broadcast("event_processed", res)
    return res


@router.post("/events/simulate")
async def simulate_event_endpoint(
    scenario: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = simulate_demo_event(db, scenario=scenario)
    if res["outcome"] == "PROCESSED":
        recalculate_all_order_risks(db, commit=True)
    record_audit_log(db, action="DEMO_EVENT_SIMULATED", entity_type="Event", entity_id=res["event_id"], details=res, user=user)
    db.commit()
    await realtime_hub.broadcast("event_processed", res)
    return res


@router.post("/events/replay/{event_id}")
async def replay_event_endpoint(
    event_id: str,
    user: User = Depends(require_roles("ADMIN", "OPERATIONS_MANAGER")),
    db: Session = Depends(get_db),
):
    try:
        res = replay_event(db, event_id)
        if res["outcome"] == "REPLAYED":
            recalculate_all_order_risks(db, commit=True)
        record_audit_log(db, action="EVENT_REPLAYED", entity_type="Event", entity_id=event_id, details=res, user=user)
        db.commit()
        await realtime_hub.broadcast("event_replayed", res)
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# --- Alerts ---

@router.get("/alerts")
def list_alerts(
    severity: Optional[str] = None,
    unread_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Alert)
    if severity and severity != "ALL":
        query = query.filter(Alert.severity == severity)
    if unread_only:
        query = query.filter(Alert.is_read.is_(False))
    alerts = query.order_by(Alert.created_at.desc()).limit(100).all()
    role = current_user.role.name
    return [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "description": a.description,
            "related_entity_type": a.related_entity_type,
            "related_entity_id": a.related_entity_id,
            "root_cause": a.root_cause,
            "recommended_response": a.recommended_response,
            "target_roles": a.target_roles,
            "relevant_to_me": (not a.target_roles) or (role in a.target_roles),
            "is_read": a.is_read,
            "is_acknowledged": a.is_acknowledged,
            "acknowledged_by": a.acknowledged_by,
            "acknowledged_at": a.acknowledged_at,
            "created_at": a.created_at,
        }
        for a in alerts
    ]


@router.post("/alerts/{alert_id}/read")
def mark_alert_read(alert_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.query(Alert).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found.")
    a.is_read = True
    db.commit()
    return {"id": a.id, "is_read": True}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.query(Alert).filter(Alert.id == alert_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Alert not found.")
    a.is_read = True
    a.is_acknowledged = True
    a.acknowledged_by = user.full_name
    a.acknowledged_at = datetime.now(timezone.utc)
    record_audit_log(db, action="ALERT_ACKNOWLEDGED", entity_type="Alert", entity_id=a.alert_code, user=user)
    db.commit()
    return {"id": a.id, "is_acknowledged": True}


# --- Analytics, Settings, Audit Logs, Realtime ---

@router.get("/analytics")
def analytics_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_full_analytics(db)


@router.get("/analytics/export")
def analytics_export(report: str = "inventory", _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    csv_text = export_report_csv(db, report)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="claritystock-{report}-report.csv"'},
    )


@router.get("/settings")
def list_settings(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SystemSetting).order_by(SystemSetting.category.asc()).all()
    return [
        {
            "key": r.key,
            "value": r.value,
            "category": r.category,
            "description": r.description,
            "updated_by": r.updated_by,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


@router.put("/settings/{key}")
def update_setting(
    key: str,
    body: SettingUpdateRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found.")
    setting.value = body.value
    setting.updated_by = admin.email
    record_audit_log(db, action="SETTING_UPDATED", entity_type="SystemSetting", entity_id=key, details={"value": body.value}, user=admin)
    db.commit()
    return {"key": setting.key, "value": setting.value}


@router.get("/audit-logs")
def list_audit_logs(_admin: User = Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "user_email": l.user_email,
            "user_role": l.user_role,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.get("/realtime/stream")
async def sse_stream():
    q = realtime_hub.subscribe_sse()

    async def event_gen():
        try:
            yield 'data: {"topic":"connected","payload":{"status":"ok"}}\n\n'
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield 'data: {"topic":"heartbeat","payload":{}}\n\n'
        finally:
            realtime_hub.unsubscribe_sse(q)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.websocket("/ws/updates")
async def websocket_updates(ws: WebSocket):
    await realtime_hub.connect_ws(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        realtime_hub.disconnect_ws(ws)
