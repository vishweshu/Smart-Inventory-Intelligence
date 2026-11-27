from datetime import datetime, timedelta
import math
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.engines.inventory_engine import ACTIVE_INCOMING_STATUSES, get_material_demand_stats
from app.models.identity import utcnow
from app.models.inventory import InventoryBalance, Material
from app.models.orders import CustomerOrder, OrderMaterialRequirement, ProductionCalendar
from app.models.procurement import IncomingShipment, Supplier


def _adjust_to_working_day(db: Session, dt: datetime) -> datetime:
    """Shift projected ship date forward if calendar marks a date as non-working."""
    cal_map = {
        c.calendar_date.strftime("%Y-%m-%d"): c.is_working_day
        for c in db.query(ProductionCalendar).all()
    }
    candidate = dt
    for _ in range(7):
        key = candidate.strftime("%Y-%m-%d")
        if cal_map.get(key, 1) == 1:
            return candidate
        candidate += timedelta(days=1)
    return dt


def evaluate_all_order_risks(db: Session, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """
    Deterministic Order Risk Engine.
    Calculates material readiness date, expected completion date, projected ship date,
    predicted delay, risk score (0-100), risk level (GREEN/YELLOW/ORANGE/RED),
    and factual explanation grounded in DB records.
    """
    now = now or utcnow()
    orders = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK", "PENDING")))
        .order_by(CustomerOrder.priority_rank.asc(), CustomerOrder.crd.asc())
        .all()
    )

    # Pre-fetch incoming shipments per material sorted by expected arrival date
    all_shipments = (
        db.query(IncomingShipment)
        .filter(IncomingShipment.status.in_(ACTIVE_INCOMING_STATUSES))
        .order_by(IncomingShipment.expected_arrival_date.asc())
        .all()
    )
    shipments_by_mat: Dict[int, List[IncomingShipment]] = {}
    for s in all_shipments:
        shipments_by_mat.setdefault(s.material_id, []).append(s)

    # Track remaining incoming shipment quantities across priority-sorted orders
    incoming_remaining: Dict[int, float] = {s.id: s.quantity for s in all_shipments}

    balances = db.query(InventoryBalance).all()
    on_hand_by_mat: Dict[int, float] = {}
    allocated_by_mat: Dict[int, float] = {}
    for b in balances:
        on_hand_by_mat[b.material_id] = on_hand_by_mat.get(b.material_id, 0.0) + b.on_hand_qty
        allocated_by_mat[b.material_id] = allocated_by_mat.get(b.material_id, 0.0) + b.allocated_qty

    materials = {m.id: m for m in db.query(Material).all()}
    suppliers = {s.id: s for s in db.query(Supplier).all()}

    evaluated: List[Dict[str, Any]] = []

    for order in orders:
        reqs = db.query(OrderMaterialRequirement).filter(OrderMaterialRequirement.order_id == order.id).all()

        readiness_dates: List[datetime] = [now]
        shortage_reasons: List[str] = []
        action_items: List[str] = []
        max_shortage_ratio = 0.0
        supplier_delay_impact = 0
        shipment_uncertainty_pts = 0.0
        consumption_pressure_pts = 0.0

        for req in reqs:
            mat = materials.get(req.material_id)
            if not mat:
                continue

            if req.shortage_qty <= 0:
                continue

            ratio = min(1.0, req.shortage_qty / max(req.required_qty, 1.0))
            if ratio > max_shortage_ratio:
                max_shortage_ratio = ratio

            mat_ships = shipments_by_mat.get(req.material_id, [])
            still_needed = req.shortage_qty
            covering_date: Optional[datetime] = None
            delayed_ship_found = False

            for s in mat_ships:
                avail_from_ship = incoming_remaining.get(s.id, 0.0)
                if avail_from_ship <= 0:
                    continue
                take = min(still_needed, avail_from_ship)
                incoming_remaining[s.id] = round(avail_from_ship - take, 2)
                still_needed = round(still_needed - take, 2)
                covering_date = s.expected_arrival_date
                if s.status == "DELAYED" or s.delay_days > 0:
                    delayed_ship_found = True
                    supplier_delay_impact = max(supplier_delay_impact, s.delay_days)
                    shipment_uncertainty_pts += 8.0
                else:
                    shipment_uncertainty_pts += 4.0
                if still_needed <= 0:
                    break

            if still_needed <= 0 and covering_date is not None:
                readiness_dates.append(covering_date)
                ship_date_str = covering_date.strftime("%d %b")
                shortage_reasons.append(
                    f"Required {mat.name} quantity is {req.required_qty:.0f} {mat.unit}, "
                    f"but only {req.allocated_qty:.0f} {mat.unit} could be allocated from physical stock "
                    f"(shortage: {req.shortage_qty:.0f} {mat.unit}). "
                    f"Next confirmed shipment arrives on {ship_date_str}"
                    + (f" (delayed by {supplier_delay_impact} days)." if delayed_ship_found else ".")
                )
                action_items.append(
                    f"Expedite incoming {mat.name} shipment or procure {req.shortage_qty:.0f} {mat.unit} from an alternative supplier."
                )
            else:
                # No sufficient incoming shipment; must procure fresh order + supplier lead time
                proc_ready = now + timedelta(days=mat.lead_time_days)
                readiness_dates.append(proc_ready)
                shipment_uncertainty_pts += 15.0
                sup = suppliers.get(mat.primary_supplier_id)
                sup_name = sup.name if sup else "primary supplier"
                shortage_reasons.append(
                    f"Required {mat.name} quantity is {req.required_qty:.0f} {mat.unit}, "
                    f"with {req.allocated_qty:.0f} {mat.unit} allocated and an uncovered shortage of {still_needed:.0f} {mat.unit}. "
                    f"No confirmed incoming shipment covers the full deficit; {sup_name} lead time is {mat.lead_time_days} days."
                )
                action_items.append(
                    f"Raise urgent Purchase Order for {still_needed:.0f} {mat.unit} of {mat.name} (check faster alternative suppliers)."
                )

            stats = get_material_demand_stats(db, mat.id)
            phys_rem = max(0.0, on_hand_by_mat.get(mat.id, 0.0) - allocated_by_mat.get(mat.id, 0.0))
            if stats["avg_daily_demand"] > 0 and (phys_rem / stats["avg_daily_demand"]) < 3:
                consumption_pressure_pts = max(consumption_pressure_pts, 10.0)

        material_readiness = max(readiness_dates)
        expected_completion = material_readiness + timedelta(days=order.production_lead_time_days)
        projected_ship = _adjust_to_working_day(db, expected_completion)

        days_remaining = (order.crd.date() - now.date()).days
        predicted_delay_days = max(0, (projected_ship.date() - order.crd.date()).days)

        # Score calculation (0 - 100)
        shortage_pts = max_shortage_ratio * 35.0
        delay_pts = min(35.0, predicted_delay_days * 7.0)
        crd_proximity_pts = 10.0 if days_remaining <= 3 and max_shortage_ratio > 0 else (5.0 if days_remaining <= 5 and max_shortage_ratio > 0 else 0.0)
        raw_score = shortage_pts + delay_pts + min(15.0, shipment_uncertainty_pts) + min(15.0, consumption_pressure_pts + crd_proximity_pts)
        risk_score = round(min(100.0, raw_score), 1)

        if predicted_delay_days >= 2 or risk_score >= 65.0:
            risk_level = "RED"
        elif predicted_delay_days >= 1 or risk_score >= 40.0:
            risk_level = "ORANGE"
        elif max_shortage_ratio > 0 or risk_score >= 15.0:
            risk_level = "YELLOW"
        else:
            risk_level = "GREEN"

        if not shortage_reasons:
            if predicted_delay_days > 0:
                explanation = (
                    f"All raw materials are fully allocated, but production lead time ({order.production_lead_time_days} days) "
                    f"pushes projected ship date ({projected_ship.strftime('%d %b')}) past CRD ({order.crd.strftime('%d %b')})."
                )
                recommended_action = "Authorize overtime shift or split batch to pull production completion forward."
            else:
                explanation = (
                    f"All required materials are 100% allocated from physical stock. "
                    f"Production completes by {projected_ship.strftime('%d %b')}, ahead of CRD {order.crd.strftime('%d %b')}."
                )
                recommended_action = "No corrective action needed; proceed with scheduled production."
        else:
            explanation = " ".join(shortage_reasons)
            recommended_action = " ".join(action_items)

        order.material_readiness_date = material_readiness
        order.expected_completion_date = expected_completion
        order.projected_ship_date = projected_ship
        order.predicted_delay_days = predicted_delay_days
        order.risk_score = risk_score
        order.risk_level = risk_level
        order.risk_explanation = explanation
        order.recommended_action = recommended_action
        order.updated_at = now

        evaluated.append(
            {
                "order_number": order.order_number,
                "crd": order.crd.isoformat(),
                "projected_ship_date": projected_ship.isoformat(),
                "predicted_delay_days": predicted_delay_days,
                "risk_score": risk_score,
                "risk_level": risk_level,
            }
        )

    db.flush()
    return evaluated
