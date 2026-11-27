import json
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.engines.inventory_engine import compute_material_snapshot
from app.models.identity import utcnow
from app.models.inventory import Material
from app.models.operations import Alert, DeadLetterEvent
from app.models.orders import CustomerOrder
from app.models.procurement import IncomingShipment, Supplier


def _upsert_open_alert(
    db: Session,
    alert_type: str,
    severity: str,
    entity_type: str,
    entity_id: str,
    title: str,
    reason: str,
    supporting_data: Dict[str, Any],
    recommended_action: str,
    assigned_role: str,
) -> Alert:
    existing = (
        db.query(Alert)
        .filter(
            Alert.alert_type == alert_type,
            Alert.affected_entity_id == entity_id,
            Alert.resolution_status.in_(("OPEN", "ACKNOWLEDGED")),
        )
        .first()
    )
    if existing:
        existing.severity = severity
        existing.title = title
        existing.reason = reason
        existing.supporting_data_json = json.dumps(supporting_data, default=str)
        existing.recommended_action = recommended_action
        return existing

    code = f"ALT-{1000 + db.query(Alert).count() + 1}"
    alert = Alert(
        alert_code=code,
        alert_type=alert_type,
        severity=severity,
        affected_entity_type=entity_type,
        affected_entity_id=entity_id,
        title=title,
        reason=reason,
        supporting_data_json=json.dumps(supporting_data, default=str),
        recommended_action=recommended_action,
        assigned_role=assigned_role,
        resolution_status="OPEN",
    )
    db.add(alert)
    db.flush()
    return alert


def evaluate_alerts(db: Session) -> List[Alert]:
    """Scan current operational state and generate/update explainable early-warning alerts."""
    now = utcnow()
    alerts: List[Alert] = []

    # 1. Material stock & stale-feed checks (kept strictly separate!)
    for mat in db.query(Material).all():
        snap = compute_material_snapshot(db, mat, now=now)

        if snap["is_feed_stale"]:
            alerts.append(
                _upsert_open_alert(
                    db,
                    alert_type="INVENTORY_FEED_STOPPED",
                    severity="HIGH",
                    entity_type="Material",
                    entity_id=mat.material_code,
                    title=f"Inventory feed stale for {mat.name}",
                    reason=(
                        f"Last warehouse telemetry update was {snap['feed_age_minutes']:.0f} minutes ago "
                        f"(threshold: {snap['freshness_threshold_minutes']} min). "
                        f"Stock levels shown may be outdated; do not treat as confirmed shortage until feed is restored."
                    ),
                    supporting_data={
                        "feed_age_minutes": snap["feed_age_minutes"],
                        "threshold_minutes": snap["freshness_threshold_minutes"],
                        "last_recorded_on_hand": snap["on_hand_qty"],
                    },
                    recommended_action="Inspect warehouse scanner/ERP connector and restore live inventory feed.",
                    assigned_role="ADMINISTRATOR",
                )
            )
        else:
            # Resolve old stale feed alerts if feed recovered
            stale_open = (
                db.query(Alert)
                .filter(
                    Alert.alert_type == "INVENTORY_FEED_STOPPED",
                    Alert.affected_entity_id == mat.material_code,
                    Alert.resolution_status == "OPEN",
                )
                .all()
            )
            for a in stale_open:
                a.resolution_status = "RESOLVED"
                a.resolved_by = "system_monitor"
                a.resolved_at = now

        if snap["stock_status"] in ("OUT_OF_STOCK", "CRITICAL"):
            alerts.append(
                _upsert_open_alert(
                    db,
                    alert_type="STOCK_OUT_PREDICTED",
                    severity="CRITICAL",
                    entity_type="Material",
                    entity_id=mat.material_code,
                    title=f"Critical stock risk: {mat.name}",
                    reason=(
                        f"Physical available stock is {snap['physical_available_qty']:.0f} {mat.unit} "
                        f"(On-Hand: {snap['on_hand_qty']:.0f}, Allocated: {snap['allocated_qty']:.0f}, "
                        f"Safety Stock: {mat.safety_stock:.0f}). "
                        f"Projected days remaining: {snap['days_of_inventory_remaining']} days."
                    ),
                    supporting_data={
                        "on_hand": snap["on_hand_qty"],
                        "allocated": snap["allocated_qty"],
                        "net_availability": snap["net_availability_qty"],
                        "days_remaining": snap["days_of_inventory_remaining"],
                    },
                    recommended_action="Review procurement recommendation and expedite replenishment.",
                    assigned_role="INVENTORY_PLANNER",
                )
            )
        elif snap["on_hand_qty"] <= mat.safety_stock:
            alerts.append(
                _upsert_open_alert(
                    db,
                    alert_type="SAFETY_STOCK_BREACHED",
                    severity="MEDIUM",
                    entity_type="Material",
                    entity_id=mat.material_code,
                    title=f"Safety stock breached: {mat.name}",
                    reason=(
                        f"On-hand inventory ({snap['on_hand_qty']:.0f} {mat.unit}) is below safety stock "
                        f"threshold ({mat.safety_stock:.0f} {mat.unit})."
                    ),
                    supporting_data={"on_hand": snap["on_hand_qty"], "safety_stock": mat.safety_stock},
                    recommended_action="Schedule replenishment PO within supplier lead time.",
                    assigned_role="INVENTORY_PLANNER",
                )
            )

    # 2. Order CRD risk alerts
    for order in db.query(CustomerOrder).filter(CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK"))).all():
        if order.risk_level in ("RED", "ORANGE"):
            is_miss = order.predicted_delay_days > 0
            alerts.append(
                _upsert_open_alert(
                    db,
                    alert_type="CRD_MISS_PREDICTED" if is_miss else "ORDER_AT_RISK",
                    severity="CRITICAL" if order.risk_level == "RED" else "HIGH",
                    entity_type="CustomerOrder",
                    entity_id=order.order_number,
                    title=(
                        f"{order.order_number} predicted to miss CRD by {order.predicted_delay_days} days"
                        if is_miss
                        else f"{order.order_number} flagged at high delivery risk"
                    ),
                    reason=order.risk_explanation or "Material shortage detected.",
                    supporting_data={
                        "crd": order.crd.isoformat(),
                        "projected_ship_date": order.projected_ship_date.isoformat() if order.projected_ship_date else None,
                        "predicted_delay_days": order.predicted_delay_days,
                        "risk_score": order.risk_score,
                    },
                    recommended_action=order.recommended_action or "Expedite material allocation or procurement.",
                    assigned_role="OPERATIONS_MANAGER",
                )
            )

    # 3. Incoming shipment delays
    for ship in db.query(IncomingShipment).filter(IncomingShipment.status == "DELAYED").all():
        sup = db.query(Supplier).filter(Supplier.id == ship.supplier_id).first()
        alerts.append(
            _upsert_open_alert(
                db,
                alert_type="SHIPMENT_DELAYED",
                severity="HIGH" if ship.delay_days >= 3 else "MEDIUM",
                entity_type="IncomingShipment",
                entity_id=ship.shipment_number,
                title=f"Shipment {ship.shipment_number} delayed by {ship.delay_days} days",
                reason=ship.delay_reason or f"Supplier {sup.name if sup else ''} missed promised date.",
                supporting_data={"delay_days": ship.delay_days, "expected_arrival": ship.expected_arrival_date.isoformat()},
                recommended_action="Evaluate alternative supplier or re-sequence downstream orders.",
                assigned_role="PROCUREMENT_MANAGER",
            )
        )

    # 4. Supplier reliability declining
    for sup in db.query(Supplier).filter(Supplier.on_time_delivery_rate < 80.0).all():
        alerts.append(
            _upsert_open_alert(
                db,
                alert_type="SUPPLIER_RELIABILITY_DECLINING",
                severity="MEDIUM",
                entity_type="Supplier",
                entity_id=sup.supplier_code,
                title=f"Supplier reliability below threshold: {sup.name}",
                reason=(
                    f"On-time delivery rate is {sup.on_time_delivery_rate:.1f}% with average delay of "
                    f"{sup.avg_delay_days:.1f} days."
                ),
                supporting_data={"otd_rate": sup.on_time_delivery_rate, "avg_delay_days": sup.avg_delay_days},
                recommended_action="Diversify sourcing share to higher-reliability backup suppliers.",
                assigned_role="PROCUREMENT_MANAGER",
            )
        )

    # 5. Dead-letter queue failures
    quarantined = db.query(DeadLetterEvent).filter(DeadLetterEvent.status == "QUARANTINED").all()
    for dlq in quarantined:
        alerts.append(
            _upsert_open_alert(
                db,
                alert_type="EVENT_PROCESSING_FAILURE",
                severity="HIGH",
                entity_type="DeadLetterEvent",
                entity_id=dlq.event_id,
                title=f"Malformed event quarantined: {dlq.event_id}",
                reason=dlq.error_reason,
                supporting_data={"source": dlq.source, "event_type": dlq.event_type},
                recommended_action="Inspect payload in Live Event Stream and replay after correction.",
                assigned_role="ADMINISTRATOR",
            )
        )

    db.flush()
    return alerts
