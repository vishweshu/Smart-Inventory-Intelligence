from datetime import timedelta
import json
import math
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.engines.inventory_engine import compute_material_snapshot
from app.engines.supplier_engine import recommend_alternative_suppliers
from app.models.identity import User, utcnow
from app.models.inventory import Material
from app.models.orders import CustomerOrder, OrderMaterialRequirement
from app.models.procurement import (
    Approval,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseRecommendation,
    Supplier,
    SupplierMaterial,
)
from app.security.auth import record_audit_log


def generate_purchase_recommendations(db: Session) -> List[PurchaseRecommendation]:
    """
    Deterministic Purchase Recommendation Engine.
    Calculates:
      Suggested Purchase Quantity = Required Material Quantity + Safety Stock Target - Projected Available Inventory
    Applies MOQ, existing open POs, and dedupe keys to avoid duplicate recommendations.
    NOTE: Only creates recommendations (`PENDING_APPROVAL`). NEVER creates a PO or sends emails autonomously.
    """
    now = utcnow()
    materials = db.query(Material).all()
    created_or_updated: List[PurchaseRecommendation] = []

    # Open approved POs not yet received count towards pipeline supply
    open_pos = db.query(PurchaseOrder).filter(PurchaseOrder.status.in_(("APPROVED", "SENT_MANUAL"))).all()
    open_po_qty_by_mat: Dict[int, float] = {}
    for po in open_pos:
        for item in po.items:
            open_po_qty_by_mat[item.material_id] = open_po_qty_by_mat.get(item.material_id, 0.0) + item.quantity

    for mat in materials:
        snap = compute_material_snapshot(db, mat, now=now)
        # Uncovered order demand = total shortage across open orders for this material
        reqs = (
            db.query(OrderMaterialRequirement, CustomerOrder)
            .join(CustomerOrder, CustomerOrder.id == OrderMaterialRequirement.order_id)
            .filter(
                OrderMaterialRequirement.material_id == mat.id,
                CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK", "PENDING")),
            )
            .all()
        )
        total_required = round(sum(r.required_qty for r, _ in reqs), 2)
        related_orders = sorted({o.order_number for r, o in reqs if r.shortage_qty > 0})

        open_po_qty = open_po_qty_by_mat.get(mat.id, 0.0)
        # Projected Available Inventory = on_hand + confirmed_incoming + open_po - allocated
        projected_available = round(snap["net_availability_qty"] + open_po_qty, 2)

        # Required Material Quantity for uncovered orders + Safety Stock Target - Projected Available Inventory
        # Since net_availability already subtracts allocated from on_hand+incoming,
        # let's express required_uncovered cleanly:
        total_shortage = round(sum(r.shortage_qty for r, _ in reqs), 2)
        unallocated_incoming_buffer = max(0.0, snap["confirmed_incoming_qty"] - total_shortage)
        # Canonical formula: Required Material Quantity + Safety Stock Target - Projected Available Inventory
        # Using physical + incoming + open PO before allocation:
        gross_available = round(snap["on_hand_qty"] + snap["confirmed_incoming_qty"] + open_po_qty, 2)
        raw_needed = round(total_required + mat.safety_stock - gross_available, 2)

        needs_replenishment = (
            raw_needed > 0
            or (projected_available < mat.reorder_point and snap["stock_status"] in ("LOW", "CRITICAL", "OUT_OF_STOCK"))
        )
        if not needs_replenishment:
            continue

        base_qty = max(raw_needed, mat.safety_stock - projected_available, 0.0)
        if base_qty <= 0:
            base_qty = mat.min_order_qty

        # Apply supplier MOQ
        sup_comp = recommend_alternative_suppliers(db, mat.id, exclude_supplier_id=mat.primary_supplier_id)
        pref_sup_id = mat.primary_supplier_id
        alt_sup = sup_comp.get("recommended")
        alt_sup_id = alt_sup["supplier_id"] if alt_sup and alt_sup["supplier_id"] != pref_sup_id else None

        # Check if primary supplier is unreliable/delayed and alternative is faster
        pref_link = (
            db.query(SupplierMaterial)
            .filter(SupplierMaterial.material_id == mat.id, SupplierMaterial.supplier_id == pref_sup_id)
            .first()
        )
        moq = pref_link.min_order_qty if pref_link else mat.min_order_qty
        unit_cost = pref_link.unit_cost if pref_link else mat.unit_cost
        lead_time = pref_link.lead_time_days if pref_link else mat.lead_time_days

        suggested_qty = float(max(moq, math.ceil(base_qty / 10.0) * 10.0))
        dedupe_key = f"SHORTAGE-{mat.material_code}-{int(round(suggested_qty))}"

        # Prevent duplicate active recommendation for the same material
        existing_pending = (
            db.query(PurchaseRecommendation)
            .filter(
                PurchaseRecommendation.material_id == mat.id,
                PurchaseRecommendation.status == "PENDING_APPROVAL",
            )
            .first()
        )
        if existing_pending:
            existing_pending.required_qty = max(total_shortage, round(base_qty, 2))
            existing_pending.suggested_qty = suggested_qty
            existing_pending.total_estimated_cost = round(suggested_qty * unit_cost, 2)
            existing_pending.related_orders_json = json.dumps(related_orders)
            existing_pending.alternative_supplier_id = alt_sup_id
            created_or_updated.append(existing_pending)
            continue

        # Check exact dedupe_key in case already approved/converted recently
        if db.query(PurchaseRecommendation).filter(PurchaseRecommendation.dedupe_key == dedupe_key).first():
            dedupe_key = f"{dedupe_key}-{int(now.timestamp())}"

        pref_sup = db.query(Supplier).filter(Supplier.id == pref_sup_id).first()
        sup_name = pref_sup.name if pref_sup else "Preferred Supplier"
        sup_email = pref_sup.contact_email if pref_sup else "procurement@supplier.example"

        rec_count = db.query(PurchaseRecommendation).count() + 1
        rec_code = f"PR-{1000 + rec_count}"
        expected_delivery = now + timedelta(days=lead_time)

        reason = (
            f"{mat.name} ({mat.sku}) net availability is {snap['net_availability_qty']:.0f} {mat.unit} "
            f"vs safety stock {mat.safety_stock:.0f} {mat.unit} and reorder point {mat.reorder_point:.0f} {mat.unit}. "
            f"Open order shortage: {total_shortage:.0f} {mat.unit}. "
            f"Calculated requirement ({total_required:.0f} + {mat.safety_stock:.0f} safety - {gross_available:.0f} gross supply) "
            f"adjusted for MOQ ({moq:.0f} {mat.unit}) = {suggested_qty:.0f} {mat.unit}."
        )
        crd_impact = (
            f"Protects CRD delivery for {', '.join(related_orders)}."
            if related_orders
            else f"Restores buffer above safety stock ({mat.safety_stock:.0f} {mat.unit}) and prevents projected stock-out."
        )
        email_draft = (
            f"TO: {sup_email}\n"
            f"SUBJECT: [DRAFT - REQUIRES HUMAN APPROVAL] Purchase Order Request for {mat.name} ({mat.sku})\n\n"
            f"Dear {sup_name} Team,\n\n"
            f"Please confirm availability and earliest dispatch for:\n"
            f"- Material: {mat.name} ({mat.sku})\n"
            f"- Quantity: {suggested_qty:.0f} {mat.unit}\n"
            f"- Estimated Unit Price: INR {unit_cost:,.2f}\n"
            f"- Target Delivery Date: {expected_delivery.strftime('%d %b %Y')}\n\n"
            f"Note: This is a system-prepared draft awaiting human Procurement Manager sign-off before dispatch."
        )

        rec = PurchaseRecommendation(
            recommendation_code=rec_code,
            material_id=mat.id,
            preferred_supplier_id=pref_sup_id,
            alternative_supplier_id=alt_sup_id,
            required_qty=max(total_shortage, round(base_qty, 2)),
            suggested_qty=suggested_qty,
            estimated_unit_cost=unit_cost,
            total_estimated_cost=round(suggested_qty * unit_cost, 2),
            recommended_order_date=now,
            expected_delivery_date=expected_delivery,
            reason=reason,
            related_orders_json=json.dumps(related_orders),
            expected_crd_impact=crd_impact,
            status="PENDING_APPROVAL",
            dedupe_key=dedupe_key,
            email_draft_preview=email_draft,
        )
        db.add(rec)
        db.flush()
        created_or_updated.append(rec)

    return created_or_updated


def approve_purchase_recommendation(
    db: Session,
    rec_id: int,
    approver: User,
    approver_role: str,
    approved_qty: Optional[float] = None,
    supplier_id: Optional[int] = None,
    comments: str = "",
) -> Dict[str, Any]:
    """
    Human-only Purchase Order approval gate.
    AI agents can NEVER call this endpoint or create PurchaseOrder rows.
    """
    if approver_role not in ("PROCUREMENT_MANAGER", "ADMINISTRATOR"):
        raise PermissionError("Only Procurement Manager or Administrator can approve purchase recommendations")

    rec = db.query(PurchaseRecommendation).filter(PurchaseRecommendation.id == rec_id).first()
    if not rec:
        raise ValueError("Purchase recommendation not found")
    if rec.status != "PENDING_APPROVAL":
        raise ValueError(f"Recommendation is already {rec.status}")

    final_qty = float(approved_qty) if approved_qty and approved_qty > 0 else rec.suggested_qty
    chosen_supplier_id = supplier_id or rec.preferred_supplier_id
    sup_link = (
        db.query(SupplierMaterial)
        .filter(SupplierMaterial.material_id == rec.material_id, SupplierMaterial.supplier_id == chosen_supplier_id)
        .first()
    )
    unit_cost = sup_link.unit_cost if sup_link else rec.estimated_unit_cost
    lead_time = sup_link.lead_time_days if sup_link else 5
    total_amount = round(final_qty * unit_cost, 2)
    now = utcnow()

    rec.status = "CONVERTED"
    rec.approved_qty = final_qty
    rec.reviewed_by = approver.username
    rec.reviewed_at = now

    po_count = db.query(PurchaseOrder).count() + 1
    po_number = f"PO-{202600 + po_count}"
    po = PurchaseOrder(
        po_number=po_number,
        recommendation_id=rec.id,
        supplier_id=chosen_supplier_id,
        status="APPROVED",
        total_amount=total_amount,
        expected_delivery_date=now + timedelta(days=lead_time),
        approved_by=approver.username,
        approved_at=now,
        email_dispatched_by_human=0,
    )
    db.add(po)
    db.flush()

    db.add(
        PurchaseOrderItem(
            purchase_order_id=po.id,
            material_id=rec.material_id,
            quantity=final_qty,
            unit_cost=unit_cost,
            line_total=total_amount,
        )
    )

    db.add(
        Approval(
            entity_type="PurchaseRecommendation",
            entity_id=rec.recommendation_code,
            decision="APPROVED",
            approved_by_user_id=approver.id,
            approved_by_username=approver.username,
            comments=comments or f"Approved {final_qty} units -> {po_number}",
        )
    )

    record_audit_log(
        db,
        actor_username=approver.username,
        actor_role=approver_role,
        action="APPROVE_PURCHASE_RECOMMENDATION",
        entity_type="PurchaseOrder",
        entity_id=po_number,
        details={
            "recommendation_code": rec.recommendation_code,
            "approved_qty": final_qty,
            "supplier_id": chosen_supplier_id,
            "total_amount_inr": total_amount,
        },
    )
    db.flush()
    return {"recommendation": rec, "purchase_order": po}


def reject_purchase_recommendation(
    db: Session,
    rec_id: int,
    reviewer: User,
    reviewer_role: str,
    comments: str = "",
) -> PurchaseRecommendation:
    if reviewer_role not in ("PROCUREMENT_MANAGER", "ADMINISTRATOR"):
        raise PermissionError("Only Procurement Manager or Administrator can reject purchase recommendations")

    rec = db.query(PurchaseRecommendation).filter(PurchaseRecommendation.id == rec_id).first()
    if not rec:
        raise ValueError("Purchase recommendation not found")
    if rec.status != "PENDING_APPROVAL":
        raise ValueError(f"Recommendation is already {rec.status}")

    rec.status = "REJECTED"
    rec.reviewed_by = reviewer.username
    rec.reviewed_at = utcnow()

    db.add(
        Approval(
            entity_type="PurchaseRecommendation",
            entity_id=rec.recommendation_code,
            decision="REJECTED",
            approved_by_user_id=reviewer.id,
            approved_by_username=reviewer.username,
            comments=comments or "Rejected by procurement manager",
        )
    )
    record_audit_log(
        db,
        actor_username=reviewer.username,
        actor_role=reviewer_role,
        action="REJECT_PURCHASE_RECOMMENDATION",
        entity_type="PurchaseRecommendation",
        entity_id=rec.recommendation_code,
        details={"comments": comments},
    )
    db.flush()
    return rec
