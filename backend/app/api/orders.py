from datetime import timedelta
import math
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.websocket_manager import ws_manager
from app.engines.alert_engine import evaluate_alerts
from app.engines.allocation_engine import (
    lock_order_allocation,
    recalculate_allocations,
    simulate_allocation_policy,
)
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import generate_purchase_recommendations
from app.models.identity import Role, User, utcnow
from app.models.orders import (
    Customer,
    CustomerOrder,
    MaterialAllocation,
    OrderItem,
    OrderMaterialRequirement,
    Product,
)
from app.schemas.api import AllocationSimulateRequest, CreateOrderRequest
from app.security.auth import get_current_user, record_audit_log, require_permission

router = APIRouter(prefix="/api", tags=["Orders & Material Allocation"])


def _serialize_order(o: CustomerOrder, now=None):
    now = now or utcnow()
    days_remaining = math.floor((o.crd - now).total_seconds() / 86400.0)
    return {
        "id": o.id,
        "order_number": o.order_number,
        "customer_id": o.customer_id,
        "customer_name": o.customer.name if o.customer else "",
        "customer_city": o.customer.city if o.customer else "",
        "status": o.status,
        "priority_rank": o.priority_rank,
        "order_date": o.order_date.isoformat(),
        "crd": o.crd.isoformat(),
        "days_remaining": days_remaining,
        "production_lead_time_days": o.production_lead_time_days,
        "material_readiness_date": o.material_readiness_date.isoformat() if o.material_readiness_date else None,
        "expected_completion_date": o.expected_completion_date.isoformat() if o.expected_completion_date else None,
        "projected_ship_date": o.projected_ship_date.isoformat() if o.projected_ship_date else None,
        "predicted_delay_days": o.predicted_delay_days,
        "risk_score": o.risk_score,
        "risk_level": o.risk_level,
        "risk_explanation": o.risk_explanation,
        "recommended_action": o.recommended_action,
        "allocation_status": o.allocation_status,
        "total_value": o.total_value,
        "items": [
            {
                "product_id": it.product_id,
                "product_code": it.product.product_code if it.product else "",
                "product_name": it.product.name if it.product else "",
                "quantity": it.quantity,
                "unit_price": it.unit_price,
            }
            for it in o.items
        ],
        "requirements": [
            {
                "material_id": req.material_id,
                "material_code": req.material.material_code if req.material else "",
                "material_name": req.material.name if req.material else "",
                "unit": req.material.unit if req.material else "units",
                "required_qty": req.required_qty,
                "allocated_qty": req.allocated_qty,
                "shortage_qty": req.shortage_qty,
            }
            for req in o.requirements
        ],
        "is_locked": any(a.is_locked == 1 for a in o.allocations),
    }


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    now = utcnow()
    orders = db.query(CustomerOrder).order_by(CustomerOrder.crd.asc(), CustomerOrder.order_number.asc()).all()
    return [_serialize_order(o, now=now) for o in orders]


@router.get("/orders/meta")
def get_order_meta(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    customers = db.query(Customer).all()
    products = db.query(Product).all()
    return {
        "customers": [{"id": c.id, "customer_code": c.customer_code, "name": c.name} for c in customers],
        "products": [
            {
                "id": p.id,
                "product_code": p.product_code,
                "name": p.name,
                "unit_price": p.unit_price,
                "production_lead_time_days": p.production_lead_time_days,
            }
            for p in products
        ],
    }


@router.post("/orders/create")
def create_order(
    body: CreateOrderRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("orders:write")),
):
    customer = db.query(Customer).filter(Customer.id == body.customer_id).first()
    product = db.query(Product).filter(Product.id == body.product_id).first()
    if not customer or not product:
        raise HTTPException(status_code=404, detail="Customer or Product not found")

    now = utcnow()
    count = db.query(CustomerOrder).count() + 1018
    order_number = body.order_number or f"ORD-{count}"
    while db.query(CustomerOrder).filter(CustomerOrder.order_number == order_number).first():
        count += 1
        order_number = f"ORD-{count}"

    order = CustomerOrder(
        order_number=order_number,
        customer_id=customer.id,
        status="CONFIRMED",
        order_date=now,
        crd=now + timedelta(days=body.crd_days_from_now),
        production_lead_time_days=product.production_lead_time_days,
        total_value=round(body.quantity * product.unit_price, 2),
    )
    db.add(order)
    db.flush()
    db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=body.quantity, unit_price=product.unit_price))
    for bom in product.bom_items:
        db.add(
            OrderMaterialRequirement(
                order_id=order.id,
                material_id=bom.material_id,
                required_qty=round(bom.qty_per_unit * body.quantity, 2),
            )
        )

    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    record_audit_log(
        db,
        actor_username=current_user.username,
        actor_role=role.name if role else "",
        action="CREATE_ORDER",
        entity_type="CustomerOrder",
        entity_id=order_number,
        details={"product": product.product_code, "quantity": body.quantity, "crd_days": body.crd_days_from_now},
    )

    recalculate_allocations(db, actor_username=current_user.username, actor_role=role.name if role else "")
    evaluate_all_order_risks(db, now=now)
    generate_purchase_recommendations(db)
    evaluate_alerts(db)
    db.commit()

    ws_manager.broadcast_sync("ORDER_CREATED", {"order_number": order_number, "risk_level": order.risk_level})
    return _serialize_order(order, now=now)


@router.get("/allocations")
def list_allocations(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    orders = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.status != "CANCELLED")
        .order_by(CustomerOrder.priority_rank.asc(), CustomerOrder.crd.asc())
        .all()
    )
    rows = []
    for o in orders:
        locked = any(a.is_locked == 1 for a in o.allocations)
        for req in o.requirements:
            mat = req.material
            rows.append(
                {
                    "order_id": o.id,
                    "order_number": o.order_number,
                    "customer_name": o.customer.name if o.customer else "",
                    "crd": o.crd.isoformat(),
                    "priority_rank": o.priority_rank,
                    "material_id": req.material_id,
                    "material_code": mat.material_code if mat else "",
                    "material_name": mat.name if mat else "",
                    "unit": mat.unit if mat else "units",
                    "required_qty": req.required_qty,
                    "allocated_qty": req.allocated_qty,
                    "shortage_qty": req.shortage_qty,
                    "allocation_status": o.allocation_status,
                    "risk_level": o.risk_level,
                    "is_locked": locked,
                }
            )
    return rows


@router.post("/allocations/recalculate")
def trigger_recalculate_allocations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("allocation:manage")),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    res = recalculate_allocations(db, actor_username=current_user.username, actor_role=role.name if role else "")
    evaluate_all_order_risks(db)
    generate_purchase_recommendations(db)
    evaluate_alerts(db)
    record_audit_log(
        db,
        actor_username=current_user.username,
        actor_role=role.name if role else "",
        action="RECALCULATE_ALLOCATIONS",
        entity_type="AllocationEngine",
        entity_id="GLOBAL",
        details={"orders_processed": res["orders_processed"], "shortage_orders": res["shortage_orders"]},
    )
    db.commit()
    ws_manager.broadcast_sync("ALLOCATION_UPDATED", res)
    return res


@router.post("/allocations/lock/{order_id}")
def toggle_lock_allocation(
    order_id: int,
    lock: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("allocation:manage")),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    try:
        order = lock_order_allocation(db, order_id, current_user.username, role.name if role else "", lock=lock)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    db.commit()
    return {"order_number": order.order_number, "locked": lock}


@router.post("/allocations/simulate")
def simulate_allocations(
    body: AllocationSimulateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return simulate_allocation_policy(
        db, policy=body.policy, prioritize_order_number=body.prioritize_order_number
    )
