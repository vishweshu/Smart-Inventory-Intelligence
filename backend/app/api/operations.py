import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import (
    Allocation,
    CustomerOrder,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    Supplier,
    SupplierDelivery,
    SystemSetting,
    User,
)
from app.schemas.schemas import AllocationRunRequest
from app.services.allocation_service import get_allocation_policy, run_allocation
from app.services.analytics_service import get_overview_dashboard
from app.services.audit_service import record_audit_log
from app.services.briefing_service import generate_role_briefing
from app.services.event_service import ingest_event
from app.services.inventory_service import get_material_detail, list_materials
from app.services.realtime_service import realtime_hub
from app.services.risk_service import evaluate_order_risk, recalculate_all_order_risks

router = APIRouter(prefix="/api", tags=["operations"])


class CustomerOrderReqLine(BaseModel):
    material_code: str
    required_qty: float = Field(gt=0)


class CustomerOrderCreateRequest(BaseModel):
    order_code: Optional[str] = None
    customer_name: str = Field(min_length=2)
    customer_tier: str = "ENTERPRISE"
    priority_label: str = "HIGH"
    crd_date: str
    production_duration_days: int = Field(default=3, ge=1)
    shipping_lead_days: int = Field(default=1, ge=0)
    product_name: Optional[str] = None
    requirements: List[CustomerOrderReqLine] = Field(min_length=1)


class CustomerOrderUpdateRequest(BaseModel):
    action: str = "update"  # update | cancel
    crd_date: Optional[str] = None
    priority_label: Optional[str] = None


class MaterialCreateRequest(BaseModel):
    material_code: str = Field(min_length=2)
    name: str = Field(min_length=2)
    category: str = "Metals"
    unit: str = "units"
    unit_cost: float = Field(gt=0, default=10.0)
    on_hand_qty: float = Field(ge=0, default=0.0)
    safety_stock: float = Field(ge=0, default=20.0)
    reorder_point: float = Field(ge=0, default=50.0)
    lead_time_days: int = Field(ge=1, default=7)
    supplier_id: int
    description: Optional[str] = None


class SupplierCreateRequest(BaseModel):
    supplier_code: str = Field(min_length=2)
    name: str = Field(min_length=2)
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    country: str = "USA"
    standard_lead_time_days: int = Field(ge=1, default=7)


@router.get("/dashboard")
def get_dashboard(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_overview_dashboard(db)


@router.get("/briefing")
def get_briefing(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_role_briefing(db, current_user.role.name)


@router.get("/search")
def global_search(
    q: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    mats = db.query(Material).filter((Material.material_code.ilike(term)) | (Material.name.ilike(term))).limit(5).all()
    ords = db.query(CustomerOrder).filter((CustomerOrder.order_code.ilike(term)) | (CustomerOrder.customer_name.ilike(term))).limit(5).all()
    sups = db.query(Supplier).filter((Supplier.supplier_code.ilike(term)) | (Supplier.name.ilike(term))).limit(5).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.po_number.ilike(term)).limit(5).all()
    return {
        "materials": [{"code": m.material_code, "label": f"{m.material_code} - {m.name}", "path": f"/inventory/{m.material_code}"} for m in mats],
        "orders": [{"code": o.order_code, "label": f"{o.order_code} - {o.customer_name}", "path": f"/orders/{o.order_code}"} for o in ords],
        "suppliers": [{"code": s.supplier_code, "label": f"{s.supplier_code} - {s.name}", "path": "/suppliers"} for s in sups],
        "purchase_orders": [{"code": p.po_number, "label": f"{p.po_number} ({p.status})", "path": f"/purchase-orders/{p.po_number}"} for p in pos],
    }


@router.get("/inventory")
def get_inventory(
    search: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_materials(db, search=search, category=category, status_filter=status)
    categories = sorted({r[0] for r in db.query(Material.category).distinct().all()})
    return {"items": items, "categories": categories}


@router.post("/inventory", status_code=201)
async def create_material(
    body: MaterialCreateRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    code = body.material_code.strip().upper()
    if db.query(Material).filter(Material.material_code == code).first():
        raise HTTPException(status_code=400, detail=f"Material '{code}' already exists.")
    supplier = db.query(Supplier).filter(Supplier.id == body.supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    mat = Material(
        material_code=code,
        name=body.name.strip(),
        category=body.category.strip(),
        unit=body.unit.strip(),
        unit_cost=body.unit_cost,
        safety_stock=body.safety_stock,
        reorder_point=body.reorder_point,
        lead_time_days=body.lead_time_days,
        supplier_id=supplier.id,
        description=body.description,
        is_demo=False,
    )
    db.add(mat)
    db.flush()
    db.add(
        InventoryBalance(
            material_id=mat.id,
            on_hand_qty=body.on_hand_qty,
            confirmed_incoming_qty=0.0,
            unconfirmed_po_qty=0.0,
            allocated_qty=0.0,
        )
    )
    if body.on_hand_qty > 0:
        db.add(
            InventoryMovement(
                material_id=mat.id,
                movement_type="RECEIPT",
                quantity_delta=body.on_hand_qty,
                balance_after=body.on_hand_qty,
                reference_type="INITIAL",
                reference_id=code,
                notes="Initial stock entered during material creation",
                created_by=user.email,
            )
        )
    record_audit_log(db, action="MATERIAL_CREATED", entity_type="Material", entity_id=code, user=user)
    db.commit()
    await realtime_hub.broadcast("inventory_updated", {"material_code": code})
    return get_material_detail(db, code)


@router.get("/inventory/{material_ref}")
def get_inventory_detail(
    material_ref: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detail = get_material_detail(db, material_ref)
    if not detail:
        raise HTTPException(status_code=404, detail="Material not found.")
    return detail


@router.get("/inventory/{material_code}/shortage-plan")
def get_inventory_shortage_plan(
    material_code: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.problem_solving_service import calculate_material_shortage
    try:
        return calculate_material_shortage(db, material_code)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


class BuyMaterialRequest(BaseModel):
    supplier_id: int
    quantity: Optional[float] = None
    reason: Optional[str] = None
    expected_delivery_date: Optional[date] = None


@router.post("/inventory/{material_code}/buy-required-material")
def buy_required_material_endpoint(
    material_code: str,
    body: BuyMaterialRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    from app.services.problem_solving_service import (
        calculate_material_shortage,
        create_verified_purchase_proposal,
    )
    shortage = calculate_material_shortage(db, material_code)
    target_qty = body.quantity or shortage["calculation"]["recommended_purchase_qty"]
    if target_qty <= 0:
        raise HTTPException(status_code=400, detail="Calculated purchase quantity is zero. Material has no uncovered demand.")

    try:
        return create_verified_purchase_proposal(
            db,
            material_code=material_code,
            supplier_id=body.supplier_id,
            proposed_qty=target_qty,
            reason=body.reason or f"Automatic replenishment for {material_code}",
            user=user,
            expected_delivery_date=body.expected_delivery_date,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/orders")
def list_orders(
    search: Optional[str] = None,
    status: Optional[str] = None,
    risk: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(CustomerOrder).options(
        joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material)
    )
    if status and status != "ALL":
        query = query.filter(CustomerOrder.status == status)
    if risk and risk != "ALL":
        query = query.filter(CustomerOrder.risk_level == risk)
    if search:
        pat = f"%{search.strip()}%"
        query = query.filter((CustomerOrder.order_code.ilike(pat)) | (CustomerOrder.customer_name.ilike(pat)))
    orders = query.order_by(CustomerOrder.crd_date.asc(), CustomerOrder.priority_rank.asc()).all()
    return [
        {
            "id": o.id,
            "order_code": o.order_code,
            "customer_name": o.customer_name,
            "customer_tier": o.customer_tier,
            "priority_label": o.priority_label,
            "priority_rank": o.priority_rank,
            "order_created_at": o.order_created_at,
            "crd_date": o.crd_date.isoformat(),
            "projected_ship_date": o.projected_ship_date.isoformat() if o.projected_ship_date else None,
            "status": o.status,
            "allocation_status": o.allocation_status,
            "risk_level": o.risk_level,
            "risk_probability": o.risk_probability,
            "risk_explanation": o.risk_explanation,
            "is_demo": o.is_demo,
            "requirements": [
                {
                    "material_code": r.material.material_code,
                    "material_name": r.material.name,
                    "unit": r.material.unit,
                    "required_qty": r.required_qty,
                    "allocated_qty": r.allocated_qty,
                    "shortage_qty": r.shortage_qty,
                }
                for r in o.requirements
            ],
        }
        for o in orders
    ]


@router.post("/orders", status_code=201)
async def create_customer_order(
    body: CustomerOrderCreateRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    order_code = (body.order_code or f"ORD-{uuid.uuid4().hex[:4].upper()}").strip().upper()
    res = ingest_event(
        db,
        event_id=f"UI-ORD-{uuid.uuid4().hex[:8].upper()}",
        event_type="CustomerOrderCreated",
        source="ERP-Orders",
        entity_id=order_code,
        payload={
            "customer_name": body.customer_name.strip(),
            "customer_tier": body.customer_tier,
            "priority_label": body.priority_label,
            "crd_date": body.crd_date,
            "production_duration_days": body.production_duration_days,
            "shipping_lead_days": body.shipping_lead_days,
            "product_name": body.product_name or f"{body.customer_name.strip()} Custom Assembly",
            "requirements": [
                {"material_code": r.material_code.upper(), "required_qty": r.required_qty}
                for r in body.requirements
            ],
        },
        is_simulated=False,
    )
    if res["outcome"] != "PROCESSED":
        raise HTTPException(status_code=400, detail=res["message"])
    recalculate_all_order_risks(db, commit=True)
    record_audit_log(db, action="CUSTOMER_ORDER_CREATED", entity_type="CustomerOrder", entity_id=order_code, user=user)
    db.commit()
    await realtime_hub.broadcast("order_created", {"order_code": order_code})
    return {"order_code": order_code, "event_id": res["event_id"], "message": res["message"]}


class ExtendCRDRequest(BaseModel):
    new_crd_date: date
    reason: Optional[str] = None


@router.post("/orders/{order_ref}/extend-crd")
async def extend_order_crd_endpoint(
    order_ref: str,
    body: ExtendCRDRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    from app.services.problem_solving_service import extend_customer_order_crd
    try:
        res = extend_customer_order_crd(
            db,
            order_code=order_ref,
            new_crd_date=body.new_crd_date,
            user=user,
            reason=body.reason,
        )
        await realtime_hub.broadcast("order_updated", {"order_code": order_ref.upper()})
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/orders/{order_ref}")
async def update_or_cancel_order(
    order_ref: str,
    body: CustomerOrderUpdateRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    order = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.order_code == order_ref.upper())
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Customer order not found.")
    if body.action == "cancel":
        res = ingest_event(
            db,
            event_id=f"UI-CAN-{uuid.uuid4().hex[:8].upper()}",
            event_type="OrderCancelled",
            source="ERP-Orders",
            entity_id=order.order_code,
            payload={"reason": f"Cancelled in UI by {user.email}"},
            is_simulated=False,
        )
    else:
        payload: Dict[str, Any] = {}
        if body.crd_date:
            payload["crd_date"] = body.crd_date
        if body.priority_label:
            payload["priority_label"] = body.priority_label
        res = ingest_event(
            db,
            event_id=f"UI-UPD-{uuid.uuid4().hex[:8].upper()}",
            event_type="CustomerOrderUpdated",
            source="ERP-Orders",
            entity_id=order.order_code,
            payload=payload,
            is_simulated=False,
        )
    if res["outcome"] != "PROCESSED":
        raise HTTPException(status_code=400, detail=res["message"])
    recalculate_all_order_risks(db, commit=True)
    record_audit_log(db, action=f"CUSTOMER_ORDER_{body.action.upper()}", entity_type="CustomerOrder", entity_id=order.order_code, user=user)
    db.commit()
    await realtime_hub.broadcast("order_updated", {"order_code": order.order_code})
    return {"order_code": order.order_code, "message": res["message"]}


@router.get("/orders/{order_ref}")
def get_order_detail(
    order_ref: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(CustomerOrder).options(
        joinedload(CustomerOrder.items),
        joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material).joinedload(Material.balance),
        joinedload(CustomerOrder.allocations).joinedload(Allocation.material),
    )
    order = query.filter(CustomerOrder.id == int(order_ref)).first() if order_ref.isdigit() else query.filter(CustomerOrder.order_code == order_ref.upper()).first()
    if not order:
        raise HTTPException(status_code=404, detail="Customer order not found.")
    risk_eval = evaluate_order_risk(db, order)
    return {
        "id": order.id,
        "order_code": order.order_code,
        "customer_name": order.customer_name,
        "customer_tier": order.customer_tier,
        "priority_label": order.priority_label,
        "order_created_at": order.order_created_at,
        "crd_date": order.crd_date.isoformat(),
        "production_duration_days": order.production_duration_days,
        "shipping_lead_days": order.shipping_lead_days,
        "status": order.status,
        "allocation_status": order.allocation_status,
        "is_demo": order.is_demo,
        "items": [{"sku_code": i.sku_code, "product_name": i.product_name, "quantity": i.quantity, "unit": i.unit} for i in order.items],
        "requirements": [
            {
                "material_id": r.material_id,
                "material_code": r.material.material_code,
                "material_name": r.material.name,
                "unit": r.material.unit,
                "required_qty": r.required_qty,
                "allocated_qty": r.allocated_qty,
                "shortage_qty": r.shortage_qty,
            }
            for r in order.requirements
        ],
        "allocations": [
            {
                "material_code": a.material.material_code,
                "allocated_qty": a.allocated_qty,
                "unfulfilled_qty": a.unfulfilled_qty,
                "sequence_rank": a.sequence_rank,
                "allocation_reason": a.allocation_reason,
                "policy_version": a.policy_version,
                "allocated_at": a.allocated_at,
            }
            for a in order.allocations
        ],
        "delivery_risk": risk_eval,
    }


@router.get("/allocations/policy")
def read_allocation_policy(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_allocation_policy(db)


@router.put("/allocations/policy")
def update_allocation_policy(
    policy: dict,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == "allocation_policy").first()
    if not setting:
        setting = SystemSetting(key="allocation_policy", value=policy, category="allocation", updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = policy
        setting.updated_by = admin.email
    record_audit_log(db, action="ALLOCATION_POLICY_UPDATED", entity_type="SystemSetting", entity_id="allocation_policy", details=policy, user=admin)
    db.commit()
    return setting.value


@router.get("/allocations/current")
def current_allocations(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Allocation)
        .options(joinedload(Allocation.order), joinedload(Allocation.material))
        .order_by(Allocation.sequence_rank.asc())
        .all()
    )
    return {
        "policy": get_allocation_policy(db),
        "allocations": [
            {
                "order_code": r.order.order_code,
                "customer_name": r.order.customer_name,
                "crd_date": r.order.crd_date.isoformat(),
                "priority_label": r.order.priority_label,
                "sequence_rank": r.sequence_rank,
                "material_code": r.material.material_code,
                "material_name": r.material.name,
                "unit": r.material.unit,
                "required_qty": round(r.allocated_qty + r.unfulfilled_qty, 2),
                "allocated_qty": r.allocated_qty,
                "unfulfilled_qty": r.unfulfilled_qty,
                "allocation_reason": r.allocation_reason,
            }
            for r in rows
        ],
    }


@router.post("/allocations/run")
def run_allocation_endpoint(
    body: AllocationRunRequest,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = run_allocation(db, simulate=body.simulate, policy_override=body.policy, actor=user.email)
    if not body.simulate:
        recalculate_all_order_risks(db, commit=True)
        record_audit_log(
            db,
            action="ALLOCATION_COMMITTED",
            entity_type="Allocation",
            entity_id=res["policy"].get("version", "default"),
            details={"orders": res["total_orders_evaluated"], "fully_allocated": res["fully_allocated_orders"]},
            user=user,
        )
        db.commit()
    return res


@router.get("/delivery-risk")
def get_delivery_risks(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return recalculate_all_order_risks(db, commit=True)


@router.post("/suppliers", status_code=201)
def create_supplier(
    body: SupplierCreateRequest,
    user: User = Depends(require_roles("PROCUREMENT_MANAGER", "INVENTORY_PLANNER", "ADMIN")),
    db: Session = Depends(get_db),
):
    code = body.supplier_code.strip().upper()
    if db.query(Supplier).filter(Supplier.supplier_code == code).first():
        raise HTTPException(status_code=400, detail=f"Supplier '{code}' already exists.")
    sup = Supplier(
        supplier_code=code,
        name=body.name.strip(),
        contact_name=body.contact_name,
        contact_email=body.contact_email,
        contact_phone=body.contact_phone,
        country=body.country,
        standard_lead_time_days=body.standard_lead_time_days,
        is_demo=False,
    )
    db.add(sup)
    record_audit_log(db, action="SUPPLIER_CREATED", entity_type="Supplier", entity_id=code, user=user)
    db.commit()
    db.refresh(sup)
    return {"id": sup.id, "supplier_code": sup.supplier_code, "name": sup.name}


@router.get("/suppliers")
def list_suppliers(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    suppliers = db.query(Supplier).options(joinedload(Supplier.materials)).order_by(Supplier.supplier_code.asc()).all()
    out = []
    for s in suppliers:
        deliveries = db.query(SupplierDelivery).filter(SupplierDelivery.supplier_id == s.id).order_by(SupplierDelivery.expected_date.desc()).all()
        completed = [d for d in deliveries if d.status in ("DELIVERED", "DELAYED")]
        total = len(completed)
        delayed = sum(1 for d in completed if d.delay_days > 0 or d.status == "DELAYED")
        on_time_rate = round(((total - delayed) / total) * 100, 1) if total > 0 else None
        avg_delay = round(sum(d.delay_days for d in completed) / delayed, 1) if delayed > 0 else 0.0
        hist_lead = round(s.standard_lead_time_days + (sum(d.delay_days for d in completed) / total), 1) if total > 0 else None
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == s.id, PurchaseOrder.status.notin_(["RECEIVED", "CANCELLED"])).all()

        out.append(
            {
                "id": s.id,
                "supplier_code": s.supplier_code,
                "name": s.name,
                "contact_name": s.contact_name,
                "contact_email": s.contact_email,
                "contact_phone": s.contact_phone,
                "country": s.country,
                "standard_lead_time_days": s.standard_lead_time_days,
                "historical_lead_time_days": hist_lead,
                "on_time_delivery_rate": on_time_rate,
                "total_deliveries": total,
                "delayed_deliveries": delayed,
                "avg_delay_days": avg_delay,
                "risk_indicator": "HIGH" if (on_time_rate is not None and on_time_rate < 65) else ("MEDIUM" if (on_time_rate is not None and on_time_rate < 85) else "LOW"),
                "materials_supplied": [{"material_code": m.material_code, "name": m.name} for m in s.materials],
                "incoming_pos": [{"po_number": p.po_number, "status": p.status, "expected_delivery_date": p.expected_delivery_date.isoformat(), "is_confirmed": p.is_confirmed} for p in pos],
                "deliveries": [
                    {
                        "delivery_code": d.delivery_code,
                        "material_code": d.material.material_code if d.material else "",
                        "quantity": d.quantity,
                        "expected_date": d.expected_date.isoformat(),
                        "actual_date": d.actual_date.isoformat() if d.actual_date else None,
                        "status": d.status,
                        "delay_days": d.delay_days,
                        "delay_reason": d.delay_reason,
                    }
                    for d in deliveries[:10]
                ],
            }
        )
    return out
