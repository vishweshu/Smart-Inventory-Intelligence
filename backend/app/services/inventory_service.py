from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    CustomerOrder,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderItem,
)


def compute_net_availability(on_hand: float, confirmed_incoming: float, allocated: float) -> float:
    """CORE FORMULA: Net Availability = On-hand + Confirmed Incoming - Allocated.
    Unconfirmed purchase orders are intentionally excluded.
    """
    return round(float(on_hand) + float(confirmed_incoming) - float(allocated), 4)


def classify_inventory_status(
    on_hand: float,
    confirmed_incoming: float,
    net_availability: float,
    safety_stock: float,
    reorder_point: float,
) -> str:
    if on_hand <= 0 and confirmed_incoming <= 0:
        return "Out of Stock"
    if net_availability <= 0 or net_availability < safety_stock:
        return "Critical"
    if net_availability < reorder_point:
        return "Low Stock"
    return "Healthy"


def serialize_material(db: Session, material: Material) -> Dict[str, Any]:
    bal = material.balance
    on_hand = bal.on_hand_qty if bal else 0.0
    confirmed_incoming = bal.confirmed_incoming_qty if bal else 0.0
    unconfirmed_po = bal.unconfirmed_po_qty if bal else 0.0
    allocated = bal.allocated_qty if bal else 0.0

    net_avail = compute_net_availability(on_hand, confirmed_incoming, allocated)
    status = classify_inventory_status(
        on_hand, confirmed_incoming, net_avail, material.safety_stock, material.reorder_point
    )

    # Calculate total unfulfilled demand across active orders
    active_reqs = (
        db.query(MaterialRequirement)
        .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
        .filter(
            MaterialRequirement.material_id == material.id,
            CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
        )
        .all()
    )
    total_required = sum(r.required_qty for r in active_reqs)
    total_shortage = max(0.0, round(sum(r.shortage_qty for r in active_reqs), 2))
    # Also detect pre-allocation demand gap when net_avail < pending unallocated reqs
    unallocated_demand = sum(max(0.0, r.required_qty - r.allocated_qty) for r in active_reqs)
    if unallocated_demand > max(0.0, net_avail) and total_shortage == 0:
        total_shortage = round(unallocated_demand - max(0.0, net_avail), 2)

    formula = (
        f"{on_hand:g} (On-hand) + {confirmed_incoming:g} (Confirmed Incoming) "
        f"- {allocated:g} (Allocated) = {net_avail:g} {material.unit}"
    )

    return {
        "id": material.id,
        "material_code": material.material_code,
        "name": material.name,
        "category": material.category,
        "unit": material.unit,
        "unit_cost": material.unit_cost,
        "on_hand_qty": round(on_hand, 2),
        "confirmed_incoming_qty": round(confirmed_incoming, 2),
        "unconfirmed_po_qty": round(unconfirmed_po, 2),
        "allocated_qty": round(allocated, 2),
        "net_availability": round(net_avail, 2),
        "safety_stock": material.safety_stock,
        "reorder_point": material.reorder_point,
        "lead_time_days": material.lead_time_days,
        "status": status,
        "formula_breakdown": formula,
        "supplier_id": material.supplier_id,
        "supplier_name": material.supplier.name if material.supplier else "Unassigned",
        "supplier_code": material.supplier.supplier_code if material.supplier else "",
        "projected_shortage_qty": total_shortage,
        "total_active_demand_qty": round(total_required, 2),
        "description": material.description,
        "is_demo": material.is_demo,
        "last_updated_at": bal.last_updated_at if bal else material.updated_at,
    }


def list_materials(
    db: Session,
    search: Optional[str] = None,
    category: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = db.query(Material).options(joinedload(Material.balance), joinedload(Material.supplier))
    if category and category != "ALL":
        query = query.filter(Material.category == category)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            (Material.material_code.ilike(pattern)) | (Material.name.ilike(pattern))
        )
    materials = query.order_by(Material.material_code.asc()).all()
    results = [serialize_material(db, m) for m in materials]
    if status_filter and status_filter != "ALL":
        results = [r for r in results if r["status"] == status_filter]
    return results


def get_material_detail(db: Session, material_code_or_id: str) -> Optional[Dict[str, Any]]:
    query = db.query(Material).options(joinedload(Material.balance), joinedload(Material.supplier))
    if material_code_or_id.isdigit():
        material = query.filter(Material.id == int(material_code_or_id)).first()
    else:
        material = query.filter(Material.material_code == material_code_or_id.upper()).first()
    if not material:
        return None

    base = serialize_material(db, material)
    movements = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.material_id == material.id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(40)
        .all()
    )
    reqs = (
        db.query(MaterialRequirement)
        .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
        .filter(
            MaterialRequirement.material_id == material.id,
            CustomerOrder.status != "Cancelled",
        )
        .order_by(CustomerOrder.crd_date.asc())
        .all()
    )
    po_items = (
        db.query(PurchaseOrderItem)
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
        .filter(
            PurchaseOrderItem.material_id == material.id,
            PurchaseOrder.status.notin_(["CANCELLED", "RECEIVED"]),
        )
        .all()
    )

    base["movements"] = [
        {
            "id": mv.id,
            "movement_type": mv.movement_type,
            "quantity_delta": mv.quantity_delta,
            "balance_after": mv.balance_after,
            "reference_type": mv.reference_type,
            "reference_id": mv.reference_id,
            "notes": mv.notes,
            "created_by": mv.created_by,
            "created_at": mv.created_at,
        }
        for mv in movements
    ]
    base["related_orders"] = [
        {
            "order_id": r.order.id,
            "order_code": r.order.order_code,
            "customer_name": r.order.customer_name,
            "crd_date": r.order.crd_date.isoformat(),
            "priority_label": r.order.priority_label,
            "order_status": r.order.status,
            "risk_level": r.order.risk_level,
            "required_qty": r.required_qty,
            "allocated_qty": r.allocated_qty,
            "shortage_qty": r.shortage_qty,
        }
        for r in reqs
    ]
    base["incoming_purchase_orders"] = [
        {
            "po_id": pi.purchase_order.id,
            "po_number": pi.purchase_order.po_number,
            "status": pi.purchase_order.status,
            "is_confirmed": pi.purchase_order.is_confirmed,
            "ordered_qty": pi.ordered_qty,
            "received_qty": pi.received_qty,
            "remaining_qty": max(0.0, pi.ordered_qty - pi.received_qty),
            "expected_delivery_date": pi.purchase_order.expected_delivery_date.isoformat(),
        }
        for pi in po_items
    ]
    base["supplier"] = {
        "id": material.supplier.id,
        "supplier_code": material.supplier.supplier_code,
        "name": material.supplier.name,
        "contact_name": material.supplier.contact_name,
        "contact_email": material.supplier.contact_email,
        "standard_lead_time_days": material.supplier.standard_lead_time_days,
    } if material.supplier else None
    return base
