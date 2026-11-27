from datetime import datetime, timedelta
import json
from typing import Any, Dict, Optional
import uuid
from sqlalchemy.orm import Session

from app.core.websocket_manager import ws_manager
from app.engines.alert_engine import evaluate_alerts
from app.engines.allocation_engine import recalculate_allocations
from app.engines.inventory_engine import apply_inventory_mutation
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import generate_purchase_recommendations
from app.models.identity import utcnow
from app.models.inventory import Material, Warehouse
from app.models.operations import DeadLetterEvent, OperationalEvent, ProcessedEvent
from app.models.orders import Customer, CustomerOrder, OrderItem, OrderMaterialRequirement, Product
from app.models.procurement import IncomingShipment, ShipmentEvent, Supplier
from app.streaming.bus import get_event_bus

SUPPORTED_EVENT_TYPES = {
    "InventoryReceived",
    "InventoryConsumed",
    "InventoryAdjusted",
    "OrderCreated",
    "OrderUpdated",
    "OrderCancelled",
    "ShipmentDispatched",
    "ShipmentDelayed",
    "ShipmentReceived",
    "SupplierUpdated",
}

STREAM_KEY = "stockpilot:operational_events"


def _parse_ts(ts_val: Any) -> datetime:
    if isinstance(ts_val, datetime):
        return ts_val.replace(tzinfo=None)
    if isinstance(ts_val, str) and ts_val.strip():
        cleaned = ts_val.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt.replace(tzinfo=None)
    raise ValueError("Missing or invalid event timestamp")


def _quarantine_dlq(
    db: Session,
    event_id: str,
    event_type: Optional[str],
    source: Optional[str],
    raw_payload: Dict[str, Any],
    error_reason: str,
) -> OperationalEvent:
    now = utcnow()
    existing_dlq = db.query(DeadLetterEvent).filter(DeadLetterEvent.event_id == event_id).first()
    if not existing_dlq:
        db.add(
            DeadLetterEvent(
                event_id=event_id,
                event_type=event_type or "UNKNOWN",
                source=source or "unknown",
                raw_payload=json.dumps(raw_payload, default=str),
                error_reason=error_reason,
                status="QUARANTINED",
                failed_at=now,
            )
        )
    else:
        existing_dlq.error_reason = error_reason
        existing_dlq.status = "QUARANTINED"

    existing_op = db.query(OperationalEvent).filter(OperationalEvent.event_id == event_id).first()
    if existing_op:
        existing_op.processing_status = "FAILED"
        existing_op.error_message = error_reason
        op_ev = existing_op
    else:
        op_ev = OperationalEvent(
            event_id=event_id,
            event_type=event_type or "INVALID_EVENT",
            entity_id=str(raw_payload.get("entity_id") or "UNKNOWN"),
            entity_version=int(raw_payload.get("entity_version") or 1),
            source=source or "unknown",
            payload_json=json.dumps(raw_payload, default=str),
            processing_status="FAILED",
            error_message=error_reason,
            event_timestamp=now,
        )
        db.add(op_ev)

    evaluate_alerts(db)
    db.flush()
    ws_manager.broadcast_sync(
        "EVENT_FAILED",
        {"event_id": event_id, "event_type": event_type, "error": error_reason},
    )
    return op_ev


def ingest_operational_event(db: Session, raw_event: Dict[str, Any], is_replay: bool = False) -> Dict[str, Any]:
    """
    Process an operational event with:
      - Idempotency (ProcessedEvent check)
      - Schema validation & DLQ isolation
      - Version / timestamp ordering check
      - Cascade recalculation across inventory, allocation, order risk, procurement & alerts
    """
    event_id = str(raw_event.get("event_id") or f"EVT-{uuid.uuid4().hex[:10].upper()}")
    event_type = raw_event.get("event_type")
    entity_id = raw_event.get("entity_id")
    source = str(raw_event.get("source") or "erp_connector")
    payload = raw_event.get("payload")
    entity_version = raw_event.get("entity_version", 1)

    # 1. Idempotency check
    if not is_replay and db.query(ProcessedEvent).filter(ProcessedEvent.event_id == event_id).first():
        op_dup = OperationalEvent(
            event_id=f"{event_id}-DUP-{uuid.uuid4().hex[:4]}",
            event_type=str(event_type or "UNKNOWN"),
            entity_id=str(entity_id or "UNKNOWN"),
            entity_version=int(entity_version or 1),
            source=source,
            payload_json=json.dumps(raw_event, default=str),
            processing_status="DUPLICATE",
            error_message=f"Duplicate event_id '{event_id}' safely ignored (idempotency guard).",
            event_timestamp=utcnow(),
        )
        db.add(op_dup)
        db.flush()
        return {
            "status": "DUPLICATE",
            "event_id": event_id,
            "message": f"Event {event_id} already processed; idempotency preserved.",
        }

    # 2. Structural validation
    if not event_type or event_type not in SUPPORTED_EVENT_TYPES:
        _quarantine_dlq(db, event_id, event_type, source, raw_event, f"Unsupported or missing event_type: {event_type}")
        return {"status": "FAILED", "event_id": event_id, "error": f"Unsupported event_type: {event_type}"}

    if not entity_id:
        _quarantine_dlq(db, event_id, event_type, source, raw_event, "Missing required field: entity_id")
        return {"status": "FAILED", "event_id": event_id, "error": "Missing entity_id"}

    if not isinstance(payload, dict):
        _quarantine_dlq(db, event_id, event_type, source, raw_event, "Payload must be a JSON object")
        return {"status": "FAILED", "event_id": event_id, "error": "Invalid payload object"}

    try:
        ev_ts = _parse_ts(raw_event.get("timestamp") or utcnow().isoformat())
        ver = int(entity_version)
    except Exception as exc:
        _quarantine_dlq(db, event_id, event_type, source, raw_event, f"Timestamp/version validation error: {exc}")
        return {"status": "FAILED", "event_id": event_id, "error": str(exc)}

    # Publish to streaming bus (Redis Streams / InProcess / Kafka)
    bus = get_event_bus()
    try:
        bus.publish(
            STREAM_KEY,
            {
                "event_id": event_id,
                "event_type": event_type,
                "entity_id": entity_id,
                "source": source,
                "timestamp": ev_ts.isoformat(),
                "payload": payload,
            },
        )
    except Exception:
        pass

    # 3. Domain execution
    try:
        summary = _execute_domain_event(db, event_type, str(entity_id), ver, ev_ts, payload, source)
    except Exception as exc:
        _quarantine_dlq(db, event_id, event_type, source, raw_event, str(exc))
        return {"status": "FAILED", "event_id": event_id, "error": str(exc)}

    # 4. Persist operational event & idempotency marker
    status_label = "REPLAYED" if is_replay else "PROCESSED"
    op_row = db.query(OperationalEvent).filter(OperationalEvent.event_id == event_id).first()
    if op_row:
        op_row.event_type = event_type
        op_row.entity_id = str(entity_id)
        op_row.entity_version = ver
        op_row.payload_json = json.dumps(raw_event, default=str)
        op_row.processing_status = status_label
        op_row.error_message = None
    else:
        db.add(
            OperationalEvent(
                event_id=event_id,
                event_type=event_type,
                entity_id=str(entity_id),
                entity_version=ver,
                source=source,
                payload_json=json.dumps(raw_event, default=str),
                processing_status=status_label,
                event_timestamp=ev_ts,
            )
        )

    if not db.query(ProcessedEvent).filter(ProcessedEvent.event_id == event_id).first():
        db.add(
            ProcessedEvent(
                event_id=event_id,
                event_type=event_type,
                entity_id=str(entity_id),
                result_summary=summary,
            )
        )

    # 5. Cascade deterministic recalculation
    recalculate_allocations(db, actor_username=f"stream:{source}", actor_role="SYSTEM")
    evaluate_all_order_risks(db)
    generate_purchase_recommendations(db)
    evaluate_alerts(db)
    db.flush()

    ws_manager.broadcast_sync(
        "EVENT_PROCESSED",
        {
            "event_id": event_id,
            "event_type": event_type,
            "entity_id": entity_id,
            "status": status_label,
            "summary": summary,
        },
    )
    return {"status": status_label, "event_id": event_id, "summary": summary}


def _resolve_material(db: Session, entity_id: str) -> Material:
    mat = (
        db.query(Material)
        .filter((Material.material_code == entity_id) | (Material.sku == entity_id))
        .first()
    )
    if not mat and entity_id.isdigit():
        mat = db.query(Material).filter(Material.id == int(entity_id)).first()
    if not mat:
        raise ValueError(f"Material '{entity_id}' not found")
    return mat


def _execute_domain_event(
    db: Session,
    event_type: str,
    entity_id: str,
    entity_version: int,
    ev_ts: datetime,
    payload: Dict[str, Any],
    source: str,
) -> str:
    if event_type in ("InventoryReceived", "InventoryConsumed", "InventoryAdjusted"):
        mat = _resolve_material(db, entity_id)
        qty = float(payload.get("quantity", 0))
        if event_type == "InventoryReceived" and qty <= 0:
            raise ValueError("InventoryReceived requires positive quantity")
        if event_type == "InventoryConsumed" and qty <= 0:
            raise ValueError("InventoryConsumed requires positive quantity")
        if event_type == "InventoryAdjusted" and qty == 0:
            raise ValueError("InventoryAdjusted requires non-zero quantity")

        wh_code = payload.get("warehouse_code")
        wh = db.query(Warehouse).filter(Warehouse.code == wh_code).first() if wh_code else None
        wh_id = wh.id if wh else mat.primary_warehouse_id

        tx_map = {
            "InventoryReceived": "RECEIVE",
            "InventoryConsumed": "CONSUME",
            "InventoryAdjusted": "ADJUST",
        }
        bal = apply_inventory_mutation(
            db,
            material_id=mat.id,
            warehouse_id=wh_id,
            tx_type=tx_map[event_type],
            quantity=qty,
            reference_type="EVENT",
            reference_id=entity_id,
            notes=str(payload.get("notes") or f"Stream event {event_type} from {source}"),
            actor=source,
        )
        return f"{event_type} {qty} {mat.unit} on {mat.material_code}; on-hand now {bal.on_hand_qty}"

    if event_type == "OrderCreated":
        customer_code = payload.get("customer_code")
        customer = db.query(Customer).filter(Customer.customer_code == customer_code).first()
        if not customer:
            customer = db.query(Customer).first()
        product_code = payload.get("product_code")
        product = db.query(Product).filter(Product.product_code == product_code).first()
        if not product:
            raise ValueError(f"Product '{product_code}' not found")
        qty = float(payload.get("quantity", 0))
        if qty <= 0:
            raise ValueError("OrderCreated requires positive quantity")
        crd_days = int(payload.get("crd_days_from_now", 4))
        crd = _parse_ts(payload["crd"]) if payload.get("crd") else (utcnow() + timedelta(days=crd_days))

        if db.query(CustomerOrder).filter(CustomerOrder.order_number == entity_id).first():
            raise ValueError(f"Order {entity_id} already exists")

        order = CustomerOrder(
            order_number=entity_id,
            customer_id=customer.id,
            status="CONFIRMED",
            order_date=ev_ts,
            crd=crd,
            production_lead_time_days=int(payload.get("production_lead_time_days") or product.production_lead_time_days),
            total_value=round(qty * product.unit_price, 2),
        )
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=qty, unit_price=product.unit_price))
        for bom in product.bom_items:
            db.add(
                OrderMaterialRequirement(
                    order_id=order.id,
                    material_id=bom.material_id,
                    required_qty=round(bom.qty_per_unit * qty, 2),
                )
            )
        return f"Created order {entity_id} for {qty}x {product.name} (CRD {crd.strftime('%Y-%m-%d')})"

    if event_type == "OrderUpdated":
        order = db.query(CustomerOrder).filter(CustomerOrder.order_number == entity_id).first()
        if not order:
            raise ValueError(f"Order '{entity_id}' not found")
        if entity_version < order.version:
            raise ValueError(f"Stale out-of-order version {entity_version} < current {order.version}")
        if payload.get("crd"):
            order.crd = _parse_ts(payload["crd"])
        if payload.get("status"):
            order.status = str(payload["status"])
        order.version = max(order.version + 1, entity_version)
        return f"Updated order {entity_id} (v{order.version})"

    if event_type == "OrderCancelled":
        order = db.query(CustomerOrder).filter(CustomerOrder.order_number == entity_id).first()
        if not order:
            raise ValueError(f"Order '{entity_id}' not found")
        order.status = "CANCELLED"
        order.allocation_status = "RELEASED"
        order.risk_level = "GREEN"
        order.predicted_delay_days = 0
        return f"Cancelled order {entity_id} and released material reservations"

    if event_type == "ShipmentDispatched":
        ship = db.query(IncomingShipment).filter(IncomingShipment.shipment_number == entity_id).first()
        if ship:
            ship.status = "IN_TRANSIT"
            db.add(ShipmentEvent(shipment_id=ship.id, event_type="DISPATCHED", notes=str(payload.get("notes", "Dispatched"))))
            return f"Shipment {entity_id} marked IN_TRANSIT"
        mat = _resolve_material(db, str(payload.get("material_code", "")))
        sup = db.query(Supplier).filter(Supplier.supplier_code == payload.get("supplier_code")).first() or db.query(Supplier).first()
        qty = float(payload.get("quantity", 0))
        if qty <= 0:
            raise ValueError("ShipmentDispatched requires positive quantity")
        eta = utcnow() + timedelta(days=int(payload.get("eta_days", 3)))
        new_ship = IncomingShipment(
            shipment_number=entity_id,
            supplier_id=sup.id,
            material_id=mat.id,
            warehouse_id=mat.primary_warehouse_id,
            quantity=qty,
            status="IN_TRANSIT",
            promised_date=eta,
            expected_arrival_date=eta,
        )
        db.add(new_ship)
        db.flush()
        db.add(ShipmentEvent(shipment_id=new_ship.id, event_type="DISPATCHED", notes="New shipment dispatched"))
        return f"New shipment {entity_id} ({qty} {mat.unit} of {mat.name}) dispatched"

    if event_type == "ShipmentDelayed":
        ship = db.query(IncomingShipment).filter(IncomingShipment.shipment_number == entity_id).first()
        if not ship:
            raise ValueError(f"Shipment '{entity_id}' not found")
        delay_days = int(payload.get("delay_days", 0))
        if delay_days <= 0:
            raise ValueError("ShipmentDelayed requires delay_days > 0")
        ship.status = "DELAYED"
        ship.delay_days += delay_days
        ship.expected_arrival_date = ship.expected_arrival_date + timedelta(days=delay_days)
        ship.delay_reason = str(payload.get("reason") or f"Carrier/supplier delay (+{delay_days} days)")
        db.add(ShipmentEvent(shipment_id=ship.id, event_type="DELAYED", notes=ship.delay_reason))
        # Update supplier average delay metric
        sup = db.query(Supplier).filter(Supplier.id == ship.supplier_id).first()
        if sup:
            sup.avg_delay_days = round(sup.avg_delay_days + (delay_days * 0.25), 1)
            sup.on_time_delivery_rate = round(max(40.0, sup.on_time_delivery_rate - 3.5), 1)
            sup.reliability_score = round(max(40.0, sup.reliability_score - 3.0), 1)
            sup.risk_score = round(min(95.0, sup.risk_score + 6.0), 1)
        return f"Shipment {entity_id} delayed +{delay_days} days; new ETA {ship.expected_arrival_date.strftime('%Y-%m-%d')}"

    if event_type == "ShipmentReceived":
        ship = db.query(IncomingShipment).filter(IncomingShipment.shipment_number == entity_id).first()
        if not ship:
            raise ValueError(f"Shipment '{entity_id}' not found")
        if ship.status == "RECEIVED":
            raise ValueError(f"Shipment '{entity_id}' already received")
        ship.status = "RECEIVED"
        ship.actual_arrival_date = ev_ts
        apply_inventory_mutation(
            db,
            material_id=ship.material_id,
            warehouse_id=ship.warehouse_id,
            tx_type="RECEIVE",
            quantity=ship.quantity,
            reference_type="SHIPMENT",
            reference_id=ship.shipment_number,
            notes=f"Goods receipt for {ship.shipment_number}",
            actor=source,
        )
        db.add(ShipmentEvent(shipment_id=ship.id, event_type="RECEIVED", notes="Received into warehouse"))
        return f"Shipment {entity_id} received (+{ship.quantity} units into stock)"

    if event_type == "SupplierUpdated":
        sup = db.query(Supplier).filter(Supplier.supplier_code == entity_id).first()
        if not sup:
            raise ValueError(f"Supplier '{entity_id}' not found")
        if "avg_lead_time_days" in payload:
            sup.avg_lead_time_days = float(payload["avg_lead_time_days"])
        if "on_time_delivery_rate" in payload:
            sup.on_time_delivery_rate = float(payload["on_time_delivery_rate"])
        if "reliability_score" in payload:
            sup.reliability_score = float(payload["reliability_score"])
        return f"Updated supplier {sup.name} performance metrics"

    raise ValueError(f"Unhandled event type {event_type}")


def replay_dead_letter_event(db: Session, dlq_id: int, corrected_payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    dlq = db.query(DeadLetterEvent).filter(DeadLetterEvent.id == dlq_id).first()
    if not dlq:
        raise ValueError("Dead letter event not found")

    raw = corrected_payload if corrected_payload else json.loads(dlq.raw_payload)
    raw["event_id"] = dlq.event_id
    result = ingest_operational_event(db, raw, is_replay=True)
    if result.get("status") in ("REPLAYED", "PROCESSED"):
        dlq.status = "REPLAYED"
        dlq.replayed_at = utcnow()
        # Resolve associated failure alert
        from app.models.operations import Alert

        for a in db.query(Alert).filter(Alert.affected_entity_id == dlq.event_id, Alert.resolution_status == "OPEN").all():
            a.resolution_status = "RESOLVED"
            a.resolved_by = "admin_replay"
            a.resolved_at = utcnow()
        db.flush()
    return result
