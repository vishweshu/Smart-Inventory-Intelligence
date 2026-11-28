from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.orm import Session, joinedload

from app.core.security import require_roles
from app.models.models import (
    AIRecommendation,
    Alert,
    Allocation,
    AuditLog,
    CustomerOrder,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderProposal,
    Supplier,
    SupplierDelivery,
    User,
)
from app.services.allocation_service import run_allocation
from app.services.audit_service import record_audit_log
from app.services.inventory_service import compute_net_availability, get_material_detail
from app.services.realtime_service import realtime_hub
from app.services.risk_service import evaluate_order_risk, recalculate_all_order_risks


def extract_material_from_recommendation(rec: AIRecommendation) -> Optional[str]:
    """Extracts target material code from recommendation payload or related records."""
    payload = rec.action_payload or {}
    mcode = payload.get("material_code")
    if mcode:
        return str(mcode).strip().upper()
    for item in rec.related_records or []:
        s = str(item).strip().upper()
        if s.startswith("RM-") or s.startswith("MAT-"):
            return s
    return None


def extract_order_from_recommendation(rec: AIRecommendation) -> Optional[str]:
    """Extracts target customer order code from recommendation payload or related records."""
    payload = rec.action_payload or {}
    ocode = payload.get("order_code")
    if ocode:
        return str(ocode).strip().upper()
    for item in rec.related_records or []:
        s = str(item).strip().upper()
        if s.startswith("ORD-") or s.startswith("SO-"):
            return s
    return None


def calculate_material_shortage(
    db: Session,
    material_code: str,
    target_order_code: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculates true mathematical shortage and returns comprehensive supplier options.
    
    Formula:
      Net Availability = On-Hand + Confirmed Incoming - Allocated
      Unallocated Demand = Sum(req.required_qty - req.allocated_qty across open orders)
      Usable Net Supply = Max(0, Net Availability)
      Gross Shortage = Max(0, Unallocated Demand + Target Safety Stock - Usable Net Supply)
    """
    mat = (
        db.query(Material)
        .options(joinedload(Material.balance), joinedload(Material.supplier))
        .filter(Material.material_code == material_code.upper())
        .first()
    )
    if not mat:
        raise ValueError(f"Material '{material_code}' not found.")

    bal = mat.balance
    on_hand = float(bal.on_hand_qty) if bal else 0.0
    confirmed_incoming = float(bal.confirmed_incoming_qty) if bal else 0.0
    allocated = float(bal.allocated_qty) if bal else 0.0
    net_availability = compute_net_availability(on_hand, confirmed_incoming, allocated)
    safety_stock = float(mat.safety_stock)

    # 1. Inspect all active customer orders needing this material
    open_reqs = (
        db.query(MaterialRequirement)
        .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
        .filter(
            MaterialRequirement.material_id == mat.id,
            CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
        )
        .order_by(CustomerOrder.crd_date.asc())
        .all()
    )

    affected_orders: List[Dict[str, Any]] = []
    total_unallocated_demand = 0.0
    target_order_shortage = 0.0

    for req in open_reqs:
        order = req.order
        unfulfilled = max(0.0, float(req.required_qty) - float(req.allocated_qty))
        total_unallocated_demand += unfulfilled
        is_target = target_order_code and order.order_code == target_order_code.upper()
        if is_target:
            target_order_shortage = unfulfilled

        affected_orders.append({
            "order_code": order.order_code,
            "customer_name": order.customer_name,
            "crd_date": order.crd_date.isoformat(),
            "priority_rank": order.priority_rank,
            "required_qty": float(req.required_qty),
            "allocated_qty": float(req.allocated_qty),
            "shortage_qty": round(unfulfilled, 2),
            "risk_level": order.risk_level,
            "is_target_order": bool(is_target),
        })

    # 2. Existing pending proposals and confirmed POs for this material
    pending_proposals = (
        db.query(PurchaseOrderProposal)
        .filter(
            PurchaseOrderProposal.material_id == mat.id,
            PurchaseOrderProposal.status.in_(["Draft", "Pending Approval"]),
        )
        .all()
    )
    pending_proposal_qty = sum(float(p.proposed_qty) for p in pending_proposals)
    pending_proposal_codes = [p.proposal_code for p in pending_proposals]

    confirmed_pos = (
        db.query(PurchaseOrderItem)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
        .filter(
            PurchaseOrderItem.material_id == mat.id,
            PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT", "DELAYED"]),
        )
        .all()
    )
    in_transit_po_qty = sum(max(0.0, float(item.ordered_qty) - float(item.received_qty)) for item in confirmed_pos)

    # 3. Calculate exact purchase recommendation
    # Total Uncovered Demand = total unallocated demand across active orders
    # If a specific order is targeted, ensure at least that order's shortage is covered
    base_shortage = max(total_unallocated_demand, target_order_shortage)
    
    # Net shortage considering incoming and pending proposals
    existing_unreceived = confirmed_incoming + pending_proposal_qty
    net_shortage = max(0.0, (total_unallocated_demand + safety_stock) - (on_hand + existing_unreceived - allocated))

    # Recommended purchase quantity
    recommended_purchase_qty = round(max(target_order_shortage, net_shortage), 2)
    if recommended_purchase_qty <= 0 and total_unallocated_demand > 0:
        recommended_purchase_qty = round(total_unallocated_demand, 2)

    has_duplicate_proposal = pending_proposal_qty >= recommended_purchase_qty and recommended_purchase_qty > 0

    # 4. Gather all available suppliers
    all_suppliers = db.query(Supplier).all()
    supplier_options: List[Dict[str, Any]] = []

    for s in all_suppliers:
        # Check historical performance
        deliveries = db.query(SupplierDelivery).filter(SupplierDelivery.supplier_id == s.id).all()
        completed = [d for d in deliveries if d.status in ("DELIVERED", "DELAYED")]
        total_del = len(completed)
        delayed_del = sum(1 for d in completed if d.delay_days > 0 or d.status == "DELAYED")
        on_time_rate = round(((total_del - delayed_del) / total_del) * 100, 1) if total_del > 0 else None
        avg_delay = round(sum(d.delay_days for d in completed) / delayed_del, 1) if delayed_del > 0 else 0.0

        is_primary = (mat.supplier_id == s.id)
        unit_cost = float(mat.unit_cost)
        lead_days = int(s.standard_lead_time_days or mat.lead_time_days)
        expected_eta = date.today() + timedelta(days=lead_days)

        supplier_options.append({
            "supplier_id": s.id,
            "supplier_code": s.supplier_code,
            "supplier_name": s.name,
            "country": s.country,
            "is_primary": is_primary,
            "unit_cost": unit_cost,
            "lead_time_days": lead_days,
            "expected_delivery_date": expected_eta.isoformat(),
            "on_time_delivery_rate": on_time_rate,
            "total_deliveries": total_del,
            "avg_delay_days": avg_delay,
            "risk_rating": "LOW" if (on_time_rate is not None and on_time_rate >= 85) else ("MEDIUM" if on_time_rate is not None and on_time_rate >= 65 else "HIGH"),
        })

    # Sort suppliers: primary first, then highest on-time delivery rate, then shortest lead time
    supplier_options.sort(key=lambda s: (not s["is_primary"], -(s["on_time_delivery_rate"] or 0), s["lead_time_days"]))

    return {
        "material_id": mat.id,
        "material_code": mat.material_code,
        "material_name": mat.name,
        "unit": mat.unit,
        "unit_cost": float(mat.unit_cost),
        "safety_stock": safety_stock,
        "reorder_point": float(mat.reorder_point),
        "inventory": {
            "on_hand": on_hand,
            "confirmed_incoming": confirmed_incoming,
            "allocated": allocated,
            "net_availability": net_availability,
            "unconfirmed_po_qty": float(bal.unconfirmed_po_qty) if bal else 0.0,
            "pending_proposal_qty": pending_proposal_qty,
            "in_transit_po_qty": in_transit_po_qty,
        },
        "demand": {
            "total_unallocated_demand": round(total_unallocated_demand, 2),
            "target_order_shortage": round(target_order_shortage, 2),
            "affected_orders_count": len(affected_orders),
            "affected_orders": affected_orders,
        },
        "calculation": {
            "formula": "Purchase Qty = Max(0, Unallocated Demand + Safety Stock - (On-Hand + Confirmed Incoming + Pending Proposals - Allocated))",
            "net_shortage": round(net_shortage, 2),
            "recommended_purchase_qty": recommended_purchase_qty,
            "estimated_total_cost": round(recommended_purchase_qty * float(mat.unit_cost), 2),
        },
        "duplicate_prevention": {
            "has_duplicate_proposal": has_duplicate_proposal,
            "pending_proposals_count": len(pending_proposals),
            "pending_proposal_codes": pending_proposal_codes,
            "message": f"Proposal {', '.join(pending_proposal_codes)} is already pending approval for {pending_proposal_qty:g} {mat.unit}." if has_duplicate_proposal else "No duplicate pending proposals exist.",
        },
        "suppliers": supplier_options,
        "requires_manual_supplier": len(supplier_options) == 0,
    }


def create_verified_purchase_proposal(
    db: Session,
    material_code: str,
    supplier_id: int,
    proposed_qty: float,
    reason: str,
    user: User,
    expected_delivery_date: Optional[date] = None,
    related_orders: Optional[List[str]] = None,
    recommendation_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Generates a genuine PurchaseOrderProposal in 'Pending Approval' status with anti-duplicate validation."""
    if proposed_qty <= 0:
        raise ValueError("Purchase quantity must be greater than zero.")

    mat = db.query(Material).filter(Material.material_code == material_code.upper()).first()
    if not mat:
        raise ValueError(f"Material '{material_code}' not found.")

    supplier = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not supplier:
        raise ValueError(f"Supplier ID {supplier_id} not found. Please assign a valid supplier.")

    # Check for existing duplicate proposals for this exact material in Pending Approval status
    existing_duplicate = (
        db.query(PurchaseOrderProposal)
        .filter(
            PurchaseOrderProposal.material_id == mat.id,
            PurchaseOrderProposal.status.in_(["Draft", "Pending Approval"]),
        )
        .first()
    )
    if existing_duplicate and existing_duplicate.proposed_qty >= proposed_qty:
        raise ValueError(
            f"Duplicate prevented: Proposal '{existing_duplicate.proposal_code}' for {existing_duplicate.proposed_qty:g} {mat.unit} is already awaiting approval."
        )

    # Calculate ETA based on supplier lead time if not explicitly provided
    lead_time = supplier.standard_lead_time_days or mat.lead_time_days
    eta = expected_delivery_date or (date.today() + timedelta(days=lead_time))

    # Pull current inventory state
    bal = mat.balance
    detail = get_material_detail(db, mat.material_code)

    orders_list = related_orders or []
    if not orders_list and detail.get("related_orders"):
        orders_list = [o["order_code"] for o in detail["related_orders"] if o.get("shortage_qty", 0) > 0]

    proposal_code = f"PROP-{date.today().year}-{uuid.uuid4().hex[:5].upper()}"
    unit_cost = float(mat.unit_cost)
    total_cost = round(proposed_qty * unit_cost, 2)

    proposal = PurchaseOrderProposal(
        proposal_code=proposal_code,
        supplier_id=supplier.id,
        material_id=mat.id,
        proposed_qty=round(float(proposed_qty), 2),
        unit=mat.unit,
        estimated_unit_cost=unit_cost,
        expected_delivery_date=eta,
        related_shortages=[{
            "material_code": mat.material_code,
            "on_hand": detail.get("on_hand_qty", 0),
            "net_availability": detail.get("net_availability", 0),
            "shortage_qty": proposed_qty,
        }],
        related_orders=orders_list,
        reason=reason or f"Procurement proposal to resolve material shortage for {mat.material_code}",
        supporting_data={
            "on_hand": detail.get("on_hand_qty", 0),
            "confirmed_incoming": detail.get("confirmed_incoming_qty", 0),
            "allocated": detail.get("allocated_qty", 0),
            "net_availability": detail.get("net_availability", 0),
            "safety_stock": mat.safety_stock,
            "supplier_lead_time_days": lead_time,
            "created_from_recommendation_id": recommendation_id,
        },
        status="Pending Approval",
        created_by_id=user.id,
    )
    db.add(proposal)
    db.flush()

    # Link recommendation if created from one
    rec = None
    if recommendation_id:
        rec = db.query(AIRecommendation).filter(AIRecommendation.id == recommendation_id).first()
        if rec:
            rec.status = "PROPOSAL_CREATED"
            rec.action_payload = {
                **(rec.action_payload or {}),
                "generated_proposal_code": proposal.proposal_code,
                "proposal_id": proposal.id,
                "proposed_qty": proposal.proposed_qty,
                "supplier_name": supplier.name,
                "estimated_total_cost": total_cost,
            }

    record_audit_log(
        db,
        action="PURCHASE_PROPOSAL_GENERATED",
        entity_type="PurchaseOrderProposal",
        entity_id=proposal.proposal_code,
        details={
            "material_code": mat.material_code,
            "proposed_qty": proposed_qty,
            "supplier_name": supplier.name,
            "total_estimated_cost": total_cost,
            "recommendation_id": recommendation_id,
        },
        user=user,
    )
    db.commit()
    db.refresh(proposal)

    return {
        "id": proposal.id,
        "proposal_code": proposal.proposal_code,
        "material_code": mat.material_code,
        "material_name": mat.name,
        "supplier_id": supplier.id,
        "supplier_name": supplier.name,
        "proposed_qty": proposal.proposed_qty,
        "unit": proposal.unit,
        "estimated_unit_cost": unit_cost,
        "estimated_total_cost": total_cost,
        "expected_delivery_date": proposal.expected_delivery_date.isoformat() if proposal.expected_delivery_date else None,
        "status": proposal.status,
        "related_orders": proposal.related_orders,
        "reason": proposal.reason,
        "recommendation_updated": bool(rec),
    }


def verify_recommendation_resolution(
    db: Session,
    recommendation_id: int,
) -> Dict[str, Any]:
    """Inspects live database state to verify whether a recommendation's problem is genuinely resolved.
    
    Checks:
      1. Material Availability & Shortage Coverage
      2. Approved PO existence & Material Receipt status
      3. Customer order requirement satisfaction
    """
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == recommendation_id).first()
    if not rec:
        raise ValueError("Recommendation not found.")

    mcode = extract_material_from_recommendation(rec)
    ocode = extract_order_from_recommendation(rec)

    if not mcode:
        # If recommendation is not material-centric, check if orders are on track
        if ocode:
            order = db.query(CustomerOrder).filter(CustomerOrder.order_code == ocode).first()
            if order and order.risk_level in ("ON TRACK", "LOW RISK"):
                return {
                    "can_resolve": True,
                    "condition": "ORDER_ON_TRACK",
                    "status_label": "Fully Resolved",
                    "message": f"Customer order {order.order_code} is currently on track ({order.risk_level}).",
                    "details": {"order_code": order.order_code, "risk_level": order.risk_level},
                }
        return {
            "can_resolve": True,
            "condition": "OPERATIONAL_ACTION",
            "status_label": "Ready to Resolve",
            "message": "Operational task can be confirmed by authorized personnel.",
            "details": {},
        }

    mat = db.query(Material).options(joinedload(Material.balance)).filter(Material.material_code == mcode).first()
    if not mat:
        return {
            "can_resolve": True,
            "condition": "MATERIAL_REMOVED",
            "status_label": "Resolved",
            "message": f"Target material '{mcode}' no longer exists in database.",
            "details": {},
        }

    bal = mat.balance
    on_hand = float(bal.on_hand_qty) if bal else 0.0
    confirmed_incoming = float(bal.confirmed_incoming_qty) if bal else 0.0
    allocated = float(bal.allocated_qty) if bal else 0.0
    net_availability = compute_net_availability(on_hand, confirmed_incoming, allocated)

    # Check unfulfilled demand for this material across active orders
    open_reqs = (
        db.query(MaterialRequirement)
        .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
        .filter(
            MaterialRequirement.material_id == mat.id,
            CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
        )
        .all()
    )
    total_unfulfilled = sum(max(0.0, float(r.required_qty) - float(r.allocated_qty)) for r in open_reqs)

    # Check proposals and confirmed POs
    pending_proposal = (
        db.query(PurchaseOrderProposal)
        .filter(
            PurchaseOrderProposal.material_id == mat.id,
            PurchaseOrderProposal.status.in_(["Draft", "Pending Approval"]),
        )
        .first()
    )
    confirmed_po = (
        db.query(PurchaseOrderItem)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
        .filter(
            PurchaseOrderItem.material_id == mat.id,
            PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT", "DELAYED"]),
        )
        .first()
    )

    # Decision Tree:
    if total_unfulfilled <= 0 and (on_hand - allocated) >= 0:
        return {
            "can_resolve": True,
            "condition": "GENUINELY_RESOLVED",
            "status_label": "Fully Resolved",
            "message": f"All customer order requirements for {mat.material_code} are 100% satisfied. No shortage remains.",
            "details": {
                "material_code": mat.material_code,
                "on_hand": on_hand,
                "allocated": allocated,
                "available_unallocated": round(on_hand - allocated, 2),
                "unfulfilled_demand": 0.0,
            },
        }

    if confirmed_incoming > 0 and confirmed_po:
        return {
            "can_resolve": False,
            "condition": "WAITING_FOR_MATERIAL",
            "status_label": "Waiting for Material",
            "message": f"This problem has not been resolved yet. Purchase order {confirmed_po.purchase_order.po_number} is confirmed ({confirmed_incoming:g} {mat.unit} in transit), but materials have not yet arrived at the warehouse.",
            "details": {
                "material_code": mat.material_code,
                "po_number": confirmed_po.purchase_order.po_number,
                "confirmed_incoming": confirmed_incoming,
                "on_hand": on_hand,
                "unfulfilled_demand": round(total_unfulfilled, 2),
            },
        }

    if pending_proposal:
        return {
            "can_resolve": False,
            "condition": "AWAITING_APPROVAL",
            "status_label": "Awaiting Purchase Approval",
            "message": f"This problem has not been resolved yet. Purchase proposal {pending_proposal.proposal_code} is pending approval. Materials have not yet been purchased.",
            "details": {
                "material_code": mat.material_code,
                "proposal_id": pending_proposal.id,
                "proposal_code": pending_proposal.proposal_code,
                "proposed_qty": pending_proposal.proposed_qty,
                "unfulfilled_demand": round(total_unfulfilled, 2),
            },
        }

    return {
        "can_resolve": False,
        "condition": "SHORTAGE_EXISTS",
        "status_label": "Shortage Still Exists",
        "message": f"This problem has not been resolved yet. Additional material is still required ({total_unfulfilled:g} {mat.unit} unfulfilled demand).",
        "details": {
            "material_code": mat.material_code,
            "unfulfilled_demand": round(total_unfulfilled, 2),
            "on_hand": on_hand,
            "net_availability": net_availability,
        },
    }


def execute_recommendation_resolution(
    db: Session,
    recommendation_id: int,
    user: User,
    force: bool = False,
    reason: Optional[str] = None,
    evidence: Optional[str] = None,
) -> Dict[str, Any]:
    """Applies resolution with business logic verification or authorized manual override."""
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == recommendation_id).first()
    if not rec:
        raise ValueError("Recommendation not found.")

    verification = verify_recommendation_resolution(db, recommendation_id)

    if not verification["can_resolve"] and not force:
        # Prevent false resolution
        return {
            "resolved": False,
            "message": verification["message"],
            "condition": verification["condition"],
            "status_label": verification["status_label"],
            "verification": verification,
        }

    # If force=True, require reason for audit compliance
    if force and not verification["can_resolve"]:
        if not reason or len(reason.strip()) < 5:
            raise ValueError("A documented explanation is required when manually overriding an unresolved shortage.")

    rec.status = "RESOLVED"
    rec.action_payload = {
        **(rec.action_payload or {}),
        "resolved_at": datetime.now(timezone.utc).isoformat(),
        "resolved_by": user.email,
        "resolved_by_name": user.full_name,
        "manual_override": bool(force and not verification["can_resolve"]),
        "resolution_reason": reason or "Verified problem resolution",
        "resolution_evidence": evidence or "Automated inventory & requirement satisfaction check",
    }

    record_audit_log(
        db,
        action="RECOMMENDATION_RESOLVED",
        entity_type="AIRecommendation",
        entity_id=rec.recommendation_code,
        details={
            "forced": bool(force),
            "reason": reason,
            "evidence": evidence,
            "condition_before": verification["condition"],
        },
        user=user,
    )
    db.commit()

    # Recalculate risks after resolution
    recalculate_all_order_risks(db, commit=True)

    return {
        "resolved": True,
        "recommendation_code": rec.recommendation_code,
        "status": "RESOLVED",
        "message": "Recommendation successfully verified and marked as resolved.",
        "resolved_at": rec.action_payload["resolved_at"],
    }


def extend_customer_order_crd(
    db: Session,
    order_code: str,
    new_crd_date: date,
    user: User,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Extends CRD, evaluates delivery risk, and generates a structured Before-and-After comparison."""
    order = (
        db.query(CustomerOrder)
        .options(
            joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material),
            joinedload(CustomerOrder.allocations),
        )
        .filter(CustomerOrder.order_code == order_code.upper())
        .first()
    )
    if not order:
        raise ValueError(f"Customer order '{order_code}' not found.")

    if new_crd_date <= date.today():
        raise ValueError(f"New delivery date must be in the future (after {date.today()}).")

    # Capture BEFORE state
    orig_crd = order.crd_date
    orig_eval = evaluate_order_risk(db, order)
    orig_ship_date = order.projected_ship_date or orig_eval.get("projected_ship_date")
    orig_risk_level = order.risk_level
    orig_days_early_late = (orig_crd - (orig_ship_date if isinstance(orig_ship_date, date) else date.fromisoformat(str(orig_ship_date)))).days

    # Mutate CRD
    days_extended = (new_crd_date - orig_crd).days
    order.crd_date = new_crd_date

    # Recalculate delivery risk with new date
    new_eval = evaluate_order_risk(db, order)
    order.projected_ship_date = date.fromisoformat(new_eval["projected_ship_date"]) if isinstance(new_eval["projected_ship_date"], str) else new_eval["projected_ship_date"]
    order.risk_level = new_eval["risk_level"]
    order.risk_probability = new_eval.get("risk_probability")
    order.risk_explanation = new_eval.get("risk_explanation")

    new_days_early_late = (new_crd_date - order.projected_ship_date).days

    # Check whether material shortage still exists
    has_unfulfilled_material = any(
        max(0.0, float(r.required_qty) - float(r.allocated_qty)) > 0
        for r in order.requirements
    )

    # Plain-English impact message
    if new_days_early_late >= 0:
        if has_unfulfilled_material:
            impact_message = (
                f"Your delivery deadline was extended by {days_extended} days to {new_crd_date}. "
                f"The order is now projected to ship on time ({order.projected_ship_date}), "
                f"provided incoming material deliveries arrive as scheduled."
            )
        else:
            impact_message = (
                f"Your delivery deadline was extended by {days_extended} days. "
                f"Your order's projected delivery is now within the requested date with a {new_days_early_late}-day safety buffer."
            )
    else:
        impact_message = (
            f"Although the delivery date was extended by {days_extended} days to {new_crd_date}, "
            f"a material shortage still prevents the order from being completed on time "
            f"(projected ready: {order.projected_ship_date}, {abs(new_days_early_late)} days late). "
            f"Material replenishment is still required."
        )

    record_audit_log(
        db,
        action="CUSTOMER_ORDER_CRD_EXTENDED",
        entity_type="CustomerOrder",
        entity_id=order.order_code,
        details={
            "previous_crd": orig_crd.isoformat(),
            "new_crd": new_crd_date.isoformat(),
            "days_extended": days_extended,
            "previous_risk": orig_risk_level,
            "new_risk": order.risk_level,
            "reason": reason or "Customer requested schedule extension",
        },
        user=user,
    )
    db.commit()

    return {
        "order_code": order.order_code,
        "customer_name": order.customer_name,
        "days_extended": days_extended,
        "impact_message": impact_message,
        "has_unfulfilled_material": has_unfulfilled_material,
        "before": {
            "crd_date": orig_crd.isoformat(),
            "projected_ship_date": str(orig_ship_date),
            "days_early_or_late": orig_days_early_late,
            "schedule_buffer_days": orig_days_early_late,
            "risk_level": orig_risk_level,
        },
        "after": {
            "crd_date": new_crd_date.isoformat(),
            "projected_ship_date": order.projected_ship_date.isoformat(),
            "days_early_or_late": new_days_early_late,
            "schedule_buffer_days": new_days_early_late,
            "risk_level": order.risk_level,
        },
    }


def generate_recommendation_simulation(
    db: Session,
    recommendation_id: int,
) -> Dict[str, Any]:
    """Generates a non-mutating, mathematically grounded simulation specific to the selected recommendation.
    
    Zero live DB state changes.
    """
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == recommendation_id).first()
    if not rec:
        raise ValueError("Recommendation not found.")

    mcode = extract_material_from_recommendation(rec) or "RM-202"
    ocode = extract_order_from_recommendation(rec)

    # 1. Current situation
    shortage_data = calculate_material_shortage(db, mcode, target_order_code=ocode)
    mat_detail = get_material_detail(db, mcode)

    target_order = None
    if ocode:
        target_order = db.query(CustomerOrder).filter(CustomerOrder.order_code == ocode).first()
    elif shortage_data["demand"]["affected_orders"]:
        first_code = shortage_data["demand"]["affected_orders"][0]["order_code"]
        target_order = db.query(CustomerOrder).filter(CustomerOrder.order_code == first_code).first()

    today = date.today()
    crd_date = target_order.crd_date if target_order else (today + timedelta(days=10))
    current_ship_date = target_order.projected_ship_date if (target_order and target_order.projected_ship_date) else (today + timedelta(days=14))
    current_risk = target_order.risk_level if target_order else "HIGH RISK"
    current_buffer = (crd_date - current_ship_date).days

    recommended_qty = shortage_data["calculation"]["recommended_purchase_qty"]
    unit_cost = shortage_data["unit_cost"]
    primary_supplier = next((s for s in shortage_data["suppliers"] if s["is_primary"]), shortage_data["suppliers"][0] if shortage_data["suppliers"] else None)

    # 2. Scenario 1: No Action
    no_action = {
        "scenario_name": "Scenario 1: No Action (Do Nothing)",
        "description": "Maintain existing inventory and suppliers without placing new orders.",
        "projected_ship_date": current_ship_date.isoformat(),
        "days_early_or_late": current_buffer,
        "delivery_risk": current_risk,
        "estimated_additional_cost": 0.0,
        "is_feasible": current_buffer >= 0,
        "summary": f"Order will be {abs(current_buffer)} days late if no material is ordered." if current_buffer < 0 else "Order currently meets deadline.",
    }

    # 3. Scenario 2: Purchase from Primary Supplier
    primary_lead = primary_supplier["lead_time_days"] if primary_supplier else 7
    primary_eta = today + timedelta(days=primary_lead)
    production_days = target_order.production_duration_days if target_order else 3
    shipping_days = target_order.shipping_lead_days if target_order else 1
    sim_ship_date_primary = primary_eta + timedelta(days=production_days + shipping_days)
    sim_buffer_primary = (crd_date - sim_ship_date_primary).days
    sim_cost_primary = round(recommended_qty * unit_cost, 2)
    sim_risk_primary = "ON TRACK" if sim_buffer_primary >= 2 else ("MEDIUM RISK" if sim_buffer_primary >= 0 else "HIGH RISK")

    scenario_primary = {
        "scenario_name": f"Scenario 2: Purchase from {primary_supplier['supplier_name'] if primary_supplier else 'Standard Supplier'}",
        "description": f"Order {recommended_qty:g} {shortage_data['unit']} at ${unit_cost:g}/unit with standard {primary_lead}-day lead time.",
        "purchase_qty": recommended_qty,
        "supplier_eta": primary_eta.isoformat(),
        "materials_ready_date": primary_eta.isoformat(),
        "projected_ship_date": sim_ship_date_primary.isoformat(),
        "days_early_or_late": sim_buffer_primary,
        "delivery_risk": sim_risk_primary,
        "estimated_additional_cost": sim_cost_primary,
        "is_feasible": sim_buffer_primary >= 0,
        "summary": "Feasible! Order ships on time with positive schedule buffer." if sim_buffer_primary >= 0 else f"Shortens delay to {abs(sim_buffer_primary)} days.",
    }

    # 4. Scenario 3: Expedited / Alternative Supplier (if available)
    alt_supplier = next((s for s in shortage_data["suppliers"] if not s["is_primary"]), None)
    if alt_supplier:
        alt_lead = alt_supplier["lead_time_days"]
        alt_cost_unit = round(unit_cost * 1.15, 2)  # Slight expedited premium
        alt_eta = today + timedelta(days=alt_lead)
        sim_ship_alt = alt_eta + timedelta(days=production_days + shipping_days)
        sim_buffer_alt = (crd_date - sim_ship_alt).days
        sim_cost_alt = round(recommended_qty * alt_cost_unit, 2)
        sim_risk_alt = "ON TRACK" if sim_buffer_alt >= 2 else ("MEDIUM RISK" if sim_buffer_alt >= 0 else "HIGH RISK")

        scenario_expedited = {
            "scenario_name": f"Scenario 3: Fast-Track via {alt_supplier['supplier_name']}",
            "description": f"Fast-track delivery ({alt_lead} days lead time) at ${alt_cost_unit:g}/unit.",
            "purchase_qty": recommended_qty,
            "supplier_eta": alt_eta.isoformat(),
            "materials_ready_date": alt_eta.isoformat(),
            "projected_ship_date": sim_ship_alt.isoformat(),
            "days_early_or_late": sim_buffer_alt,
            "delivery_risk": sim_risk_alt,
            "estimated_additional_cost": sim_cost_alt,
            "is_feasible": sim_buffer_alt >= 0,
            "summary": "Faster delivery recovers deadline with increased material cost.",
        }
    else:
        # Synthetic expedite (air freight / rush fee: 4 days lead time)
        exp_lead = max(2, primary_lead - 3)
        exp_eta = today + timedelta(days=exp_lead)
        sim_ship_exp = exp_eta + timedelta(days=production_days + shipping_days)
        sim_buffer_exp = (crd_date - sim_ship_exp).days
        sim_cost_exp = round(recommended_qty * unit_cost * 1.2, 2)

        scenario_expedited = {
            "scenario_name": "Scenario 3: Expedited Supplier Freight",
            "description": f"Expedited transit reducing lead time to {exp_lead} days with 20% freight surcharge.",
            "purchase_qty": recommended_qty,
            "supplier_eta": exp_eta.isoformat(),
            "materials_ready_date": exp_eta.isoformat(),
            "projected_ship_date": sim_ship_exp.isoformat(),
            "days_early_or_late": sim_buffer_exp,
            "delivery_risk": "ON TRACK" if sim_buffer_exp >= 2 else ("MEDIUM RISK" if sim_buffer_exp >= 0 else "HIGH RISK"),
            "estimated_additional_cost": sim_cost_exp,
            "is_feasible": sim_buffer_exp >= 0,
            "summary": "Recovers delivery date through expedited logistics.",
        }

    # 5. Scenario 4: Extend Customer Delivery Date (+7 Days)
    ext_crd = crd_date + timedelta(days=7)
    ext_buffer = (ext_crd - current_ship_date).days
    scenario_crd = {
        "scenario_name": "Scenario 4: Extend Customer Deadline (+7 Days)",
        "description": f"Negotiate customer request date extension to {ext_crd.isoformat()}.",
        "new_crd_date": ext_crd.isoformat(),
        "projected_ship_date": current_ship_date.isoformat(),
        "days_early_or_late": ext_buffer,
        "delivery_risk": "ON TRACK" if ext_buffer >= 2 else ("MEDIUM RISK" if ext_buffer >= 0 else "HIGH RISK"),
        "estimated_additional_cost": 0.0,
        "is_feasible": ext_buffer >= 0,
        "summary": "Zero material cost; provides required breathing room if customer accepts schedule change.",
    }

    # Comparison Table Rows
    comparison_table = [
        {
            "metric": "Available Stock (Net)",
            "current": f"{shortage_data['inventory']['net_availability']:g} {shortage_data['unit']}",
            "simulated": f"{shortage_data['inventory']['net_availability'] + recommended_qty:g} {shortage_data['unit']}",
            "impact": f"+{recommended_qty:g} {shortage_data['unit']}",
        },
        {
            "metric": "Material Shortage",
            "current": f"{shortage_data['calculation']['net_shortage']:g} {shortage_data['unit']}",
            "simulated": "0 units (Fully Covered)",
            "impact": "100% shortage resolved",
        },
        {
            "metric": "Projected Ship Date",
            "current": current_ship_date.isoformat(),
            "simulated": sim_ship_date_primary.isoformat(),
            "impact": f"Ready {sim_ship_date_primary.isoformat()}",
        },
        {
            "metric": "Delivery Risk Level",
            "current": current_risk,
            "simulated": sim_risk_primary,
            "impact": f"Risk reduced to {sim_risk_primary}",
        },
        {
            "metric": "Schedule Buffer",
            "current": f"{current_buffer} days {'early' if current_buffer >= 0 else 'late'}",
            "simulated": f"{sim_buffer_primary} days {'early' if sim_buffer_primary >= 0 else 'late'}",
            "impact": f"{'+' if (sim_buffer_primary - current_buffer) >= 0 else ''}{sim_buffer_primary - current_buffer} days recovered",
        },
        {
            "metric": "Additional Estimated Cost",
            "current": "$0.00",
            "simulated": f"${sim_cost_primary:,.2f}",
            "impact": f"${sim_cost_primary:,.2f}",
        },
    ]

    return {
        "recommendation_id": rec.id,
        "recommendation_code": rec.recommendation_code,
        "title": rec.title,
        "current_situation": {
            "target_order_code": target_order.order_code if target_order else None,
            "customer_name": target_order.customer_name if target_order else None,
            "material_code": mcode,
            "material_name": shortage_data["material_name"],
            "unit": shortage_data["unit"],
            "on_hand": shortage_data["inventory"]["on_hand"],
            "allocated": shortage_data["inventory"]["allocated"],
            "confirmed_incoming": shortage_data["inventory"]["confirmed_incoming"],
            "net_availability": shortage_data["inventory"]["net_availability"],
            "material_shortage": shortage_data["calculation"]["net_shortage"],
            "original_crd": crd_date.isoformat(),
            "original_projected_ship_date": current_ship_date.isoformat(),
            "current_delivery_risk": current_risk,
            "schedule_buffer_days": current_buffer,
        },
        "proposed_action": {
            "action_type": "GENERATE_PURCHASE_ORDER",
            "recommended_qty": recommended_qty,
            "supplier_name": primary_supplier["supplier_name"] if primary_supplier else "Primary Supplier",
            "explanation": f"Purchase {recommended_qty:g} {shortage_data['unit']} of {mcode} to eliminate order shortfall.",
        },
        "comparison_table": comparison_table,
        "scenarios": [
            no_action,
            scenario_primary,
            scenario_expedited,
            scenario_crd,
        ],
        "is_safe_simulation": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def sync_recommendation_statuses(db: Session) -> None:
    """Synchronizes AIRecommendation statuses with live proposals, POs, and resolved inventory state."""
    active_recs = db.query(AIRecommendation).filter(AIRecommendation.status.in_(["ACTIVE", "PENDING", "PROPOSAL_CREATED"])).all()
    updated = False
    for rec in active_recs:
        mcode = extract_material_from_recommendation(rec)
        if not mcode:
            continue
        mat = db.query(Material).options(joinedload(Material.balance)).filter(Material.material_code == mcode).first()
        if not mat or not mat.balance:
            continue

        # Check if active proposal exists
        pending_proposal = (
            db.query(PurchaseOrderProposal)
            .filter(
                PurchaseOrderProposal.material_id == mat.id,
                PurchaseOrderProposal.status.in_(["Draft", "Pending Approval"]),
            )
            .first()
        )

        # Check confirmed PO
        confirmed_po = (
            db.query(PurchaseOrderItem)
            .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
            .filter(
                PurchaseOrderItem.material_id == mat.id,
                PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT", "DELAYED"]),
            )
            .first()
        )

        # Check open order shortages
        open_reqs = (
            db.query(MaterialRequirement)
            .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
            .filter(
                MaterialRequirement.material_id == mat.id,
                CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
            )
            .all()
        )
        total_unfulfilled = sum(max(0.0, float(r.required_qty) - float(r.allocated_qty)) for r in open_reqs)

        if total_unfulfilled <= 0 and (mat.balance.on_hand_qty - mat.balance.allocated_qty >= 0):
            if rec.status != "RESOLVED":
                rec.status = "RESOLVED"
                updated = True
        elif pending_proposal or confirmed_po:
            if rec.status != "PROPOSAL_CREATED":
                rec.status = "PROPOSAL_CREATED"
                code = pending_proposal.proposal_code if pending_proposal else (confirmed_po.purchase_order.po_number if confirmed_po else None)
                rec.action_payload = {
                    **(rec.action_payload or {}),
                    "generated_proposal_code": code,
                }
                updated = True

    if updated:
        try:
            db.commit()
        except Exception:
            db.rollback()

