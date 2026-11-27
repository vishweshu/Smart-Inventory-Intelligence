import hashlib
import json
import random
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.models import (
    Alert,
    CustomerOrder,
    Event,
    EventProcessingLog,
    FeedHeartbeat,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    OrderItem,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierDelivery,
    SystemSetting,
)
from app.services.inventory_service import classify_inventory_status, compute_net_availability

SUPPORTED_EVENT_TYPES = {
    "InventoryReceived",
    "InventoryAdjusted",
    "CustomerOrderCreated",
    "CustomerOrderUpdated",
    "CustomerOrderCancelled",
    "OrderCancelled",
    "PurchaseOrderCreated",
    "PurchaseOrderApproved",
    "PurchaseOrderRejected",
    "SupplierShipmentDispatched",
    "SupplierDeliveryConfirmed",
    "SupplierDeliveryReceived",
    "SupplierDeliveryDelayed",
    "MaterialConsumed",
    "ProductionCompleted",
}


def _update_feed_heartbeat(db: Session, source: str, success: bool) -> None:
    now = datetime.now(timezone.utc)
    hb = db.query(FeedHeartbeat).filter(FeedHeartbeat.source == source).first()
    if not hb:
        hb = FeedHeartbeat(source=source, expected_interval_minutes=15)
        db.add(hb)
    hb.last_event_received_at = now
    if success:
        hb.last_successful_event_at = now
        hb.consecutive_failures = 0
        hb.status = "HEALTHY"
    else:
        hb.consecutive_failures = (hb.consecutive_failures or 0) + 1
        hb.status = "DEGRADED" if hb.consecutive_failures < 3 else "OFFLINE"
    hb.updated_at = now


def _canonical_hash(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _create_alert_if_needed(
    db: Session,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    entity_type: str,
    entity_id: str,
    root_cause: str,
    recommended_response: str,
    target_roles: List[str],
) -> None:
    alert = Alert(
        alert_code=f"ALT-{uuid.uuid4().hex[:6].upper()}",
        alert_type=alert_type,
        severity=severity,
        title=title,
        description=description,
        related_entity_type=entity_type,
        related_entity_id=entity_id,
        root_cause=root_cause,
        recommended_response=recommended_response,
        target_roles=target_roles,
    )
    db.add(alert)


def _validate_event_payload(event_type: str, entity_id: str, payload: Dict[str, Any]) -> Optional[str]:
    if event_type not in SUPPORTED_EVENT_TYPES:
        return f"Unsupported event_type '{event_type}'."
    if not entity_id or not str(entity_id).strip():
        return "Missing entity_id."
    if not isinstance(payload, dict):
        return "Payload must be a JSON object."

    if event_type == "InventoryReceived":
        qty = payload.get("quantity")
        if qty is None or not isinstance(qty, (int, float)) or qty <= 0:
            return "InventoryReceived requires positive numeric 'quantity'."
    elif event_type == "InventoryAdjusted":
        delta = payload.get("delta")
        if delta is None or not isinstance(delta, (int, float)):
            return "InventoryAdjusted requires numeric 'delta'."
    elif event_type == "CustomerOrderCreated":
        if not payload.get("customer_name") or not payload.get("crd_date") or not payload.get("requirements"):
            return "CustomerOrderCreated requires 'customer_name', 'crd_date', and 'requirements'."
    elif event_type == "SupplierDeliveryDelayed":
        delay_days = payload.get("delay_days")
        if delay_days is None or not isinstance(delay_days, int) or delay_days <= 0:
            return "SupplierDeliveryDelayed requires positive integer 'delay_days'."
    elif event_type == "SupplierDeliveryReceived":
        qty = payload.get("quantity")
        if qty is not None and (not isinstance(qty, (int, float)) or qty <= 0):
            return "SupplierDeliveryReceived 'quantity' must be positive."
    elif event_type == "MaterialConsumed":
        qty = payload.get("quantity")
        if qty is None or not isinstance(qty, (int, float)) or qty <= 0:
            return "MaterialConsumed requires positive numeric 'quantity'."
    return None


def _apply_event_business_logic(db: Session, evt: Event) -> str:
    """Applies domain state changes inside the current DB transaction."""
    p = evt.payload
    etype = evt.event_type

    if etype == "InventoryReceived":
        material = db.query(Material).filter(Material.material_code == evt.entity_id).first()
        if not material:
            raise ValueError(f"Material '{evt.entity_id}' not found.")
        bal = material.balance
        qty = float(p["quantity"])
        bal.on_hand_qty = round(bal.on_hand_qty + qty, 4)
        if p.get("from_confirmed_incoming", False):
            bal.confirmed_incoming_qty = max(0.0, round(bal.confirmed_incoming_qty - qty, 4))
        bal.last_updated_at = datetime.now(timezone.utc)
        db.add(
            InventoryMovement(
                material_id=material.id,
                movement_type="RECEIPT",
                quantity_delta=qty,
                balance_after=bal.on_hand_qty,
                reference_type="EVENT",
                reference_id=evt.event_id,
                notes=p.get("notes", f"Received via event {evt.event_id}"),
                created_by=evt.source,
            )
        )
        return f"Added {qty:g} {material.unit} to {material.material_code}."

    if etype == "InventoryAdjusted":
        material = db.query(Material).filter(Material.material_code == evt.entity_id).first()
        if not material:
            raise ValueError(f"Material '{evt.entity_id}' not found.")
        bal = material.balance
        delta = float(p["delta"])
        new_qty = round(bal.on_hand_qty + delta, 4)
        if new_qty < 0:
            raise ValueError(f"Adjustment would make on-hand negative ({new_qty}) for {material.material_code}.")
        bal.on_hand_qty = new_qty
        bal.last_updated_at = datetime.now(timezone.utc)
        db.add(
            InventoryMovement(
                material_id=material.id,
                movement_type="ADJUSTMENT",
                quantity_delta=delta,
                balance_after=new_qty,
                reference_type="EVENT",
                reference_id=evt.event_id,
                notes=p.get("reason", "Cycle count / inventory adjustment"),
                created_by=evt.source,
            )
        )
        net = compute_net_availability(bal.on_hand_qty, bal.confirmed_incoming_qty, bal.allocated_qty)
        status = classify_inventory_status(
            bal.on_hand_qty, bal.confirmed_incoming_qty, net, material.safety_stock, material.reorder_point
        )
        if status in ("Critical", "Out of Stock"):
            _create_alert_if_needed(
                db,
                alert_type="Critical Stock Shortage",
                severity="CRITICAL",
                title=f"{material.material_code} entered {status} status",
                description=f"After adjustment ({delta:+g}), net availability is {net:g} {material.unit} vs safety stock {material.safety_stock:g}.",
                entity_type="MATERIAL",
                entity_id=material.material_code,
                root_cause=p.get("reason", "Inventory adjustment"),
                recommended_response=f"Review allocations or raise a purchase order proposal for {material.material_code}.",
                target_roles=["INVENTORY_PLANNER", "OPERATIONS_MANAGER", "PROCUREMENT_MANAGER"],
            )
        return f"Adjusted {material.material_code} by {delta:+g} -> On-hand {new_qty:g}."

    if etype == "CustomerOrderCreated":
        existing = db.query(CustomerOrder).filter(CustomerOrder.order_code == evt.entity_id).first()
        if existing:
            raise ValueError(f"Order '{evt.entity_id}' already exists.")
        priority_map = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
        prio_label = str(p.get("priority_label", "MEDIUM")).upper()
        crd = date.fromisoformat(str(p["crd_date"])[:10])
        order = CustomerOrder(
            order_code=evt.entity_id,
            customer_name=p["customer_name"],
            customer_tier=p.get("customer_tier", "STANDARD"),
            priority_label=prio_label,
            priority_rank=priority_map.get(prio_label, 3),
            crd_date=crd,
            production_duration_days=int(p.get("production_duration_days", 3)),
            shipping_lead_days=int(p.get("shipping_lead_days", 1)),
            status="Pending Allocation",
            allocation_status="Unallocated",
            is_demo=evt.is_simulated,
        )
        db.add(order)
        db.flush()
        db.add(
            OrderItem(
                order_id=order.id,
                sku_code=p.get("sku_code", f"ASM-{order.order_code}"),
                product_name=p.get("product_name", "Custom Industrial Assembly"),
                quantity=float(p.get("order_qty", 10)),
                unit="units",
            )
        )
        for req in p["requirements"]:
            mat = db.query(Material).filter(Material.material_code == req["material_code"]).first()
            if not mat:
                raise ValueError(f"Required material '{req['material_code']}' not found.")
            db.add(
                MaterialRequirement(
                    order_id=order.id,
                    material_id=mat.id,
                    required_qty=float(req["required_qty"]),
                    allocated_qty=0.0,
                    shortage_qty=0.0,
                )
            )
        return f"Created customer order {order.order_code} for {order.customer_name} (CRD {crd})."

    if etype == "CustomerOrderUpdated":
        order = db.query(CustomerOrder).filter(CustomerOrder.order_code == evt.entity_id).first()
        if not order:
            raise ValueError(f"Order '{evt.entity_id}' not found.")
        if "crd_date" in p:
            order.crd_date = date.fromisoformat(str(p["crd_date"])[:10])
        if "priority_label" in p:
            priority_map = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
            order.priority_label = str(p["priority_label"]).upper()
            order.priority_rank = priority_map.get(order.priority_label, 3)
        if "status" in p:
            order.status = p["status"]
        return f"Updated customer order {order.order_code}."

    if etype in ("OrderCancelled", "CustomerOrderCancelled"):
        order = db.query(CustomerOrder).filter(CustomerOrder.order_code == evt.entity_id).first()
        if not order:
            raise ValueError(f"Order '{evt.entity_id}' not found.")
        if order.status == "Cancelled":
            return f"Order {order.order_code} already cancelled."
        for req in order.requirements:
            if req.allocated_qty > 0 and req.material and req.material.balance:
                bal = req.material.balance
                bal.allocated_qty = max(0.0, round(bal.allocated_qty - req.allocated_qty, 4))
                db.add(
                    InventoryMovement(
                        material_id=req.material_id,
                        movement_type="RELEASE",
                        quantity_delta=req.allocated_qty,
                        balance_after=bal.on_hand_qty,
                        reference_type="ORDER",
                        reference_id=order.order_code,
                        notes=f"Released allocation on cancellation of {order.order_code}",
                        created_by=evt.source,
                    )
                )
                req.allocated_qty = 0.0
                req.shortage_qty = 0.0
        order.status = "Cancelled"
        order.allocation_status = "Unallocated"
        order.risk_level = "ON TRACK"
        return f"Cancelled order {order.order_code} and released allocated inventory."

    if etype == "PurchaseOrderCreated":
        existing = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == evt.entity_id).first()
        if existing:
            raise ValueError(f"Purchase order '{evt.entity_id}' already exists.")
        sup = db.query(Supplier).filter(Supplier.supplier_code == p.get("supplier_code")).first()
        mat = db.query(Material).filter(Material.material_code == p.get("material_code")).first()
        if not sup or not mat:
            raise ValueError("PurchaseOrderCreated requires valid 'supplier_code' and 'material_code'.")
        qty = float(p.get("quantity", 50))
        is_confirmed = bool(p.get("is_confirmed", False))
        po = PurchaseOrder(
            po_number=evt.entity_id,
            supplier_id=sup.id,
            status="CONFIRMED" if is_confirmed else "DRAFT",
            is_confirmed=is_confirmed,
            expected_delivery_date=date.fromisoformat(str(p.get("expected_delivery_date", date.today() + timedelta(days=sup.standard_lead_time_days)))[:10]),
            total_cost=round(qty * mat.unit_cost, 2),
            notes=p.get("notes", "Created via event"),
            created_by=evt.source,
            is_demo=evt.is_simulated,
        )
        db.add(po)
        db.flush()
        db.add(PurchaseOrderItem(purchase_order_id=po.id, material_id=mat.id, ordered_qty=qty, unit_cost=mat.unit_cost))
        if is_confirmed:
            mat.balance.confirmed_incoming_qty = round(mat.balance.confirmed_incoming_qty + qty, 4)
        else:
            mat.balance.unconfirmed_po_qty = round(mat.balance.unconfirmed_po_qty + qty, 4)
        return f"Created PO {po.po_number} ({'confirmed' if is_confirmed else 'draft/unconfirmed'}) for {qty:g} {mat.unit} of {mat.material_code}."

    if etype == "SupplierShipmentDispatched":
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == evt.entity_id).first()
        if not po:
            raise ValueError(f"PO '{evt.entity_id}' not found.")
        po.status = "IN_TRANSIT"
        if not po.is_confirmed:
            po.is_confirmed = True
            for item in po.items:
                bal = item.material.balance
                remaining = max(0.0, item.ordered_qty - item.received_qty)
                bal.unconfirmed_po_qty = max(0.0, round(bal.unconfirmed_po_qty - remaining, 4))
                bal.confirmed_incoming_qty = round(bal.confirmed_incoming_qty + remaining, 4)
        return f"PO {po.po_number} marked IN_TRANSIT."

    if etype in ("SupplierDeliveryReceived", "SupplierDeliveryConfirmed"):
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == evt.entity_id).first()
        if not po:
            raise ValueError(f"PO '{evt.entity_id}' not found.")
        
        # Prevent duplicate receipt processing if already fully received
        if po.status == "RECEIVED" or (po.items and all(item.received_qty >= item.ordered_qty for item in po.items)):
            raise ValueError(f"Purchase Order '{po.po_number}' has already been fully received. Duplicate receipt prevented.")

        total_received_in_batch = 0.0
        for item in po.items:
            remaining_to_receive = max(0.0, item.ordered_qty - item.received_qty)
            if remaining_to_receive <= 0:
                continue

            # Support specified partial quantity from payload, else receive remaining
            qty_requested = p.get("quantity")
            if qty_requested is not None:
                qty = min(float(qty_requested), remaining_to_receive)
            else:
                qty = remaining_to_receive

            if qty <= 0:
                continue

            total_received_in_batch += qty
            item.received_qty = round(item.received_qty + qty, 4)
            bal = item.material.balance

            # Transfer from incoming to on-hand (exactly once, never duplicating)
            bal.on_hand_qty = round(bal.on_hand_qty + qty, 4)
            if po.is_confirmed:
                bal.confirmed_incoming_qty = max(0.0, round(bal.confirmed_incoming_qty - qty, 4))

            db.add(
                InventoryMovement(
                    material_id=item.material_id,
                    movement_type="RECEIPT",
                    quantity_delta=qty,
                    balance_after=bal.on_hand_qty,
                    reference_type="PO",
                    reference_id=po.po_number,
                    notes=f"Supplier delivery received for {po.po_number} ({qty:g} {item.material.unit})",
                    created_by=evt.source,
                )
            )
            db.add(
                SupplierDelivery(
                    delivery_code=f"DEL-{uuid.uuid4().hex[:6].upper()}",
                    supplier_id=po.supplier_id,
                    material_id=item.material_id,
                    purchase_order_id=po.id,
                    quantity=qty,
                    expected_date=po.expected_delivery_date,
                    actual_date=date.today(),
                    status="DELIVERED",
                    delay_days=max(0, (date.today() - po.expected_delivery_date).days),
                    is_demo=evt.is_simulated,
                )
            )

        # Check if fully or partially received
        is_all_received = all(item.received_qty >= item.ordered_qty for item in po.items)
        if is_all_received:
            po.status = "RECEIVED"
            po.actual_delivery_date = date.today()
        else:
            po.status = "PARTIALLY_RECEIVED"

        return f"Received {total_received_in_batch:g} units for PO {po.po_number}. Status is now {po.status}."

    if etype == "SupplierDeliveryDelayed":
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == evt.entity_id).first()
        if not po:
            raise ValueError(f"PO '{evt.entity_id}' not found.")
        delay_days = int(p["delay_days"])
        po.status = "DELAYED"
        po.expected_delivery_date = po.expected_delivery_date + timedelta(days=delay_days)
        for item in po.items:
            db.add(
                SupplierDelivery(
                    delivery_code=f"DEL-{uuid.uuid4().hex[:6].upper()}",
                    supplier_id=po.supplier_id,
                    material_id=item.material_id,
                    purchase_order_id=po.id,
                    quantity=max(0.0, item.ordered_qty - item.received_qty),
                    expected_date=po.expected_delivery_date - timedelta(days=delay_days),
                    status="DELAYED",
                    delay_days=delay_days,
                    delay_reason=p.get("reason", "Carrier / customs delay reported by supplier"),
                    is_demo=evt.is_simulated,
                )
            )
        _create_alert_if_needed(
            db,
            alert_type="Supplier Delivery Delay",
            severity="HIGH",
            title=f"PO {po.po_number} delayed by {delay_days} days",
            description=f"Supplier {po.supplier.name if po.supplier else po.supplier_id} reported a {delay_days}-day delay on {po.po_number}. New ETA: {po.expected_delivery_date}.",
            entity_type="SUPPLIER",
            entity_id=po.supplier.supplier_code if po.supplier else str(po.supplier_id),
            root_cause=p.get("reason", "Supplier shipment delay"),
            recommended_response="Re-evaluate dependent customer order CRDs and consider expediting or alternate sourcing.",
            target_roles=["PROCUREMENT_MANAGER", "INVENTORY_PLANNER", "OPERATIONS_MANAGER"],
        )
        return f"PO {po.po_number} delayed by {delay_days} days (new ETA {po.expected_delivery_date})."

    if etype == "MaterialConsumed":
        material = db.query(Material).filter(Material.material_code == evt.entity_id).first()
        if not material:
            raise ValueError(f"Material '{evt.entity_id}' not found.")
        bal = material.balance
        qty = float(p["quantity"])
        if bal.on_hand_qty < qty:
            raise ValueError(f"Insufficient on-hand stock ({bal.on_hand_qty}) to consume {qty} of {material.material_code}.")
        bal.on_hand_qty = round(bal.on_hand_qty - qty, 4)
        bal.last_updated_at = datetime.now(timezone.utc)
        db.add(
            InventoryMovement(
                material_id=material.id,
                movement_type="CONSUMPTION",
                quantity_delta=-qty,
                balance_after=bal.on_hand_qty,
                reference_type="EVENT",
                reference_id=evt.event_id,
                notes=p.get("notes", f"Production consumption via event {evt.event_id}"),
                created_by=evt.source,
            )
        )
        return f"Consumed {qty:g} {material.unit} of {material.material_code}."

    if etype == "ProductionCompleted":
        order = db.query(CustomerOrder).filter(CustomerOrder.order_code == evt.entity_id).first()
        if not order:
            raise ValueError(f"Order '{evt.entity_id}' not found.")
        order.status = "Ready to Ship"
        return f"Production completed for {order.order_code}; marked Ready to Ship."

    if etype in ("PurchaseOrderApproved", "PurchaseOrderRejected"):
        return f"Recorded {etype} event for {evt.entity_id}."

    raise ValueError(f"Unhandled event type {etype}")


def ingest_event(
    db: Session,
    event_id: str,
    event_type: str,
    source: str,
    entity_id: str,
    payload: Dict[str, Any],
    timestamp: Optional[datetime] = None,
    schema_version: str = "1.0",
    is_simulated: bool = False,
) -> Dict[str, Any]:
    start = time.perf_counter()
    payload_hash = _canonical_hash(payload if isinstance(payload, dict) else {"raw": str(payload)})

    # 1. Duplicate / Idempotency check
    existing = db.query(Event).filter(Event.event_id == event_id).first()
    if existing:
        latency = round((time.perf_counter() - start) * 1000, 2)
        db.add(
            EventProcessingLog(
                event_id=event_id,
                event_type=event_type,
                source=source,
                outcome="DUPLICATE",
                latency_ms=latency,
                detail="Duplicate event_id rejected cleanly (idempotent no-op).",
                is_simulated=is_simulated,
            )
        )
        db.commit()
        return {
            "event_id": event_id,
            "outcome": "DUPLICATE",
            "idempotent": True,
            "latency_ms": latency,
            "message": f"Duplicate event '{event_id}' ignored; inventory was not double-counted.",
        }

    # 2. Validation check
    validation_err = _validate_event_payload(event_type, entity_id, payload)
    evt = Event(
        event_id=event_id,
        event_type=event_type,
        timestamp=timestamp or datetime.now(timezone.utc),
        source=source,
        entity_id=entity_id,
        payload=payload if isinstance(payload, dict) else {"raw": payload},
        payload_hash=payload_hash,
        schema_version=schema_version,
        status="PENDING",
        is_simulated=is_simulated,
    )
    db.add(evt)
    db.flush()

    if validation_err:
        latency = round((time.perf_counter() - start) * 1000, 2)
        evt.status = "DEAD_LETTER"
        evt.error_message = validation_err
        evt.processing_latency_ms = latency
        db.add(
            EventProcessingLog(
                event_id=event_id,
                event_type=event_type,
                source=source,
                outcome="DEAD_LETTER",
                latency_ms=latency,
                detail=f"Malformed event: {validation_err}",
                is_simulated=is_simulated,
            )
        )
        _create_alert_if_needed(
            db,
            alert_type="Malformed Event",
            severity="MEDIUM",
            title=f"Malformed event from {source}",
            description=f"Event {event_id} ({event_type}) failed schema validation: {validation_err}",
            entity_type="EVENT_FEED",
            entity_id=source,
            root_cause=validation_err,
            recommended_response="Inspect upstream payload schema and replay corrected event.",
            target_roles=["ADMIN", "OPERATIONS_MANAGER"],
        )
        _update_feed_heartbeat(db, source, success=False)
        db.commit()
        return {
            "event_id": event_id,
            "outcome": "DEAD_LETTER",
            "idempotent": False,
            "latency_ms": latency,
            "message": validation_err,
        }

    # 3. Transactional domain execution with retry support
    try:
        with db.begin_nested():
            detail = _apply_event_business_logic(db, evt)
        latency = round((time.perf_counter() - start) * 1000, 2)
        evt.status = "PROCESSED"
        evt.processed_at = datetime.now(timezone.utc)
        evt.processing_latency_ms = latency
        db.add(
            EventProcessingLog(
                event_id=event_id,
                event_type=event_type,
                source=source,
                outcome="PROCESSED",
                latency_ms=latency,
                detail=detail,
                is_simulated=is_simulated,
            )
        )
        _update_feed_heartbeat(db, source, success=True)
        db.commit()

        # Event-to-impact automation: recalculate affected stock-out forecasts, anomalies, allocations, risks, and agent decisions
        if evt.event_type in (
            "SupplierDeliveryReceived",
            "SupplierDeliveryConfirmed",
            "SupplierDeliveryDelayed",
            "InventoryReceived",
            "InventoryAdjusted",
            "MaterialConsumed",
            "CustomerOrderCreated",
            "CustomerOrderUpdated",
            "CustomerOrderCancelled",
            "OrderCancelled",
        ):
            try:
                from app.services.allocation_service import run_allocation
                from app.services.anomaly_service import detect_demand_anomalies
                from app.services.decision_agent_service import run_decision_agent_cycle
                from app.services.forecasting_service import forecast_material_and_stockout
                from app.services.risk_service import recalculate_all_order_risks

                if evt.event_type in ("InventoryReceived", "InventoryAdjusted", "MaterialConsumed"):
                    mat = db.query(Material).filter(Material.material_code == evt.entity_id).first()
                    if mat:
                        forecast_material_and_stockout(db, mat, commit=False)
                        detect_demand_anomalies(db, material_code=mat.material_code, commit=False)
                elif evt.event_type in ("CustomerOrderCreated", "CustomerOrderUpdated", "CustomerOrderCancelled", "OrderCancelled"):
                    detect_demand_anomalies(db, commit=False)

                if evt.event_type in (
                    "SupplierDeliveryReceived",
                    "SupplierDeliveryConfirmed",
                    "InventoryReceived",
                    "InventoryAdjusted",
                    "MaterialConsumed",
                    "CustomerOrderCancelled",
                    "OrderCancelled",
                ):
                    run_allocation(db, simulate=False, actor=evt.source)

                recalculate_all_order_risks(db, commit=False)
                run_decision_agent_cycle(db, trigger_event_id=evt.event_id, run_forecasting=False, commit=True)
            except Exception:
                pass

        return {
            "event_id": event_id,
            "outcome": "PROCESSED",
            "idempotent": False,
            "latency_ms": latency,
            "message": detail,
        }
    except Exception as exc:
        latency = round((time.perf_counter() - start) * 1000, 2)
        evt.retry_count += 1
        evt.status = "FAILED" if evt.retry_count < 3 else "DEAD_LETTER"
        evt.error_message = str(exc)
        evt.processing_latency_ms = latency
        db.add(
            EventProcessingLog(
                event_id=event_id,
                event_type=event_type,
                source=source,
                outcome=evt.status,
                latency_ms=latency,
                detail=str(exc),
                is_simulated=is_simulated,
            )
        )
        db.commit()
        return {
            "event_id": event_id,
            "outcome": evt.status,
            "idempotent": False,
            "latency_ms": latency,
            "message": str(exc),
        }


def replay_event(db: Session, event_id: str) -> Dict[str, Any]:
    evt = db.query(Event).filter(Event.event_id == event_id).first()
    if not evt:
        raise ValueError(f"Event '{event_id}' not found.")
    if evt.status == "PROCESSED":
        db.add(
            EventProcessingLog(
                event_id=evt.event_id,
                event_type=evt.event_type,
                source=evt.source,
                outcome="DUPLICATE",
                latency_ms=0.5,
                detail="Replay skipped: event already PROCESSED (idempotency preserved).",
                is_simulated=evt.is_simulated,
            )
        )
        db.commit()
        return {
            "event_id": evt.event_id,
            "outcome": "DUPLICATE",
            "message": "Event already processed; replay prevented double-counting.",
        }

    validation_err = _validate_event_payload(evt.event_type, evt.entity_id, evt.payload)
    if validation_err:
        evt.retry_count += 1
        evt.status = "DEAD_LETTER"
        evt.error_message = validation_err
        db.add(
            EventProcessingLog(
                event_id=evt.event_id,
                event_type=evt.event_type,
                source=evt.source,
                outcome="DEAD_LETTER",
                latency_ms=1.0,
                detail=f"Replay failed validation: {validation_err}",
                is_simulated=evt.is_simulated,
            )
        )
        db.commit()
        return {"event_id": evt.event_id, "outcome": "DEAD_LETTER", "message": validation_err}

    start = time.perf_counter()
    try:
        with db.begin_nested():
            detail = _apply_event_business_logic(db, evt)
        latency = round((time.perf_counter() - start) * 1000, 2)
        evt.status = "PROCESSED"
        evt.error_message = None
        evt.processed_at = datetime.now(timezone.utc)
        evt.processing_latency_ms = latency
        db.add(
            EventProcessingLog(
                event_id=evt.event_id,
                event_type=evt.event_type,
                source=evt.source,
                outcome="REPLAYED",
                latency_ms=latency,
                detail=detail,
                is_simulated=evt.is_simulated,
            )
        )
        db.commit()
        return {"event_id": evt.event_id, "outcome": "REPLAYED", "message": detail}
    except Exception as exc:
        evt.retry_count += 1
        evt.status = "DEAD_LETTER" if evt.retry_count >= 3 else "FAILED"
        evt.error_message = str(exc)
        db.add(
            EventProcessingLog(
                event_id=evt.event_id,
                event_type=evt.event_type,
                source=evt.source,
                outcome=evt.status,
                latency_ms=1.0,
                detail=f"Replay error: {exc}",
                is_simulated=evt.is_simulated,
            )
        )
        db.commit()
        return {"event_id": evt.event_id, "outcome": evt.status, "message": str(exc)}


def get_feed_health(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "event_feed_thresholds").first()
    thresholds = setting.value if setting else {"delayed_minutes": 15, "degraded_minutes": 45, "offline_minutes": 120}

    sources = ["WMS-Scanner", "ERP-Orders", "Supplier-EDI", "Simulator"]
    now = datetime.now(timezone.utc)
    feeds = []

    for src in sources:
        logs = (
            db.query(EventProcessingLog)
            .filter(EventProcessingLog.source == src)
            .order_by(EventProcessingLog.created_at.desc())
            .limit(50)
            .all()
        )
        last_log = logs[0] if logs else None
        last_ts = last_log.created_at if last_log else None
        if last_ts and last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        age_minutes = ((now - last_ts).total_seconds() / 60.0) if last_ts else 9999.0

        total = len(logs)
        failed = sum(1 for l in logs if l.outcome in ("FAILED", "DEAD_LETTER"))
        dups = sum(1 for l in logs if l.outcome == "DUPLICATE")
        avg_lat = round(sum((l.latency_ms or 0.0) for l in logs) / total, 2) if total else 0.0
        fail_rate = round((failed / total) * 100, 1) if total else 0.0
        dup_rate = round((dups / total) * 100, 1) if total else 0.0

        if not last_log or age_minutes >= thresholds.get("offline_minutes", 120):
            status = "Offline"
        elif age_minutes >= thresholds.get("degraded_minutes", 45) or fail_rate >= 25.0:
            status = "Degraded"
        elif age_minutes >= thresholds.get("delayed_minutes", 15) or fail_rate >= 10.0:
            status = "Delayed"
        else:
            status = "Healthy"

        feeds.append(
            {
                "source": src,
                "status": status,
                "last_event_at": last_ts,
                "minutes_since_last_event": round(age_minutes, 1) if last_ts else None,
                "recent_events": total,
                "failure_rate_pct": fail_rate,
                "duplicate_rate_pct": dup_rate,
                "avg_latency_ms": avg_lat,
                "is_simulated": src == "Simulator",
            }
        )

    all_logs = db.query(EventProcessingLog).all()
    total_events = len(all_logs)
    processed = sum(1 for l in all_logs if l.outcome in ("PROCESSED", "REPLAYED"))
    failed_cnt = sum(1 for l in all_logs if l.outcome in ("FAILED", "DEAD_LETTER"))
    dup_cnt = sum(1 for l in all_logs if l.outcome == "DUPLICATE")
    avg_latency = round(sum((l.latency_ms or 0.0) for l in all_logs) / total_events, 2) if total_events else 0.0

    return {
        "summary": {
            "total_events": total_events,
            "successful_events": processed,
            "failed_events": failed_cnt,
            "duplicate_events": dup_cnt,
            "avg_latency_ms": avg_latency,
        },
        "thresholds": thresholds,
        "feeds": feeds,
    }


def simulate_demo_event(db: Session, scenario: Optional[str] = None) -> Dict[str, Any]:
    """Generates and ingests a realistic simulated event clearly tagged is_simulated=True."""
    scenario = scenario or random.choice(
        ["inventory_receipt", "inventory_adjustment", "supplier_delay", "new_order", "duplicate_test"]
    )
    uid = uuid.uuid4().hex[:6].upper()

    if scenario == "inventory_receipt":
        return ingest_event(
            db,
            event_id=f"SIM-EVT-{uid}",
            event_type="InventoryReceived",
            source="Simulator",
            entity_id="RM-102",
            payload={"quantity": 25, "notes": "Simulated partial receipt at Dock B"},
            is_simulated=True,
        )
    if scenario == "inventory_adjustment":
        return ingest_event(
            db,
            event_id=f"SIM-EVT-{uid}",
            event_type="InventoryAdjusted",
            source="Simulator",
            entity_id="RM-205",
            payload={"delta": -10, "reason": "Simulated quality inspection scrap"},
            is_simulated=True,
        )
    if scenario == "supplier_delay":
        po = db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT"])).first()
        po_num = po.po_number if po else "PO-2026-101"
        return ingest_event(
            db,
            event_id=f"SIM-EVT-{uid}",
            event_type="SupplierDeliveryDelayed",
            source="Simulator",
            entity_id=po_num,
            payload={"delay_days": 4, "reason": "Simulated port congestion delay"},
            is_simulated=True,
        )
    if scenario == "new_order":
        return ingest_event(
            db,
            event_id=f"SIM-EVT-{uid}",
            event_type="CustomerOrderCreated",
            source="Simulator",
            entity_id=f"ORD-SIM-{uid[:4]}",
            payload={
                "customer_name": "Apex Robotics Corp",
                "customer_tier": "ENTERPRISE",
                "priority_label": "HIGH",
                "crd_date": (date.today() + timedelta(days=6)).isoformat(),
                "order_qty": 30,
                "requirements": [{"material_code": "RM-102", "required_qty": 30}],
            },
            is_simulated=True,
        )
    # duplicate_test: re-send an existing event_id to demonstrate idempotency
    existing = db.query(Event).filter(Event.status == "PROCESSED").first()
    dup_id = existing.event_id if existing else f"SIM-EVT-{uid}"
    return ingest_event(
        db,
        event_id=dup_id,
        event_type=existing.event_type if existing else "InventoryReceived",
        source="Simulator",
        entity_id=existing.entity_id if existing else "RM-102",
        payload=existing.payload if existing else {"quantity": 10},
        is_simulated=True,
    )
