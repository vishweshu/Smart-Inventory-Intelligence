from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.websocket_manager import ws_manager
from app.engines.alert_engine import evaluate_alerts
from app.engines.allocation_engine import recalculate_allocations
from app.engines.inventory_engine import apply_inventory_mutation, compute_material_snapshot
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import generate_purchase_recommendations
from app.models.identity import Role, User
from app.models.inventory import InventoryTransaction, Material, Warehouse
from app.schemas.api import InventoryAdjustRequest
from app.security.auth import get_current_user, record_audit_log, require_permission

router = APIRouter(prefix="/api/inventory", tags=["Inventory Intelligence"])


@router.get("/materials")
def list_materials(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    materials = db.query(Material).order_by(Material.material_code.asc()).all()
    return [compute_material_snapshot(db, m) for m in materials]


@router.get("/materials/{material_id}")
def get_material_detail(material_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    mat = db.query(Material).filter(Material.id == material_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")
    snap = compute_material_snapshot(db, mat)
    txs = (
        db.query(InventoryTransaction)
        .filter(InventoryTransaction.material_id == mat.id)
        .order_by(InventoryTransaction.created_at.desc())
        .limit(40)
        .all()
    )
    snap["transactions"] = [
        {
            "id": t.id,
            "tx_type": t.tx_type,
            "quantity": t.quantity,
            "balance_after": t.balance_after,
            "reference_type": t.reference_type,
            "reference_id": t.reference_id,
            "notes": t.notes,
            "created_by": t.created_by,
            "created_at": t.created_at.isoformat(),
        }
        for t in txs
    ]
    return snap


@router.post("/adjust")
def adjust_inventory(
    body: InventoryAdjustRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("inventory:adjust")),
):
    mat = db.query(Material).filter(Material.id == body.material_id).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found")

    try:
        bal = apply_inventory_mutation(
            db,
            material_id=mat.id,
            warehouse_id=mat.primary_warehouse_id,
            tx_type=body.tx_type,
            quantity=body.quantity,
            reference_type="MANUAL",
            reference_id=mat.material_code,
            notes=body.notes or f"Manual {body.tx_type} by {current_user.username}",
            actor=current_user.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    record_audit_log(
        db,
        actor_username=current_user.username,
        actor_role=role.name if role else "",
        action=f"INVENTORY_{body.tx_type}",
        entity_type="Material",
        entity_id=mat.material_code,
        details={"quantity": body.quantity, "balance_after": bal.on_hand_qty, "notes": body.notes},
    )

    recalculate_allocations(db, actor_username=current_user.username, actor_role=role.name if role else "")
    evaluate_all_order_risks(db)
    generate_purchase_recommendations(db)
    evaluate_alerts(db)
    db.commit()

    ws_manager.broadcast_sync("INVENTORY_UPDATED", {"material_code": mat.material_code, "on_hand": bal.on_hand_qty})
    return compute_material_snapshot(db, mat)


@router.get("/warehouses")
def list_warehouses(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    whs = db.query(Warehouse).all()
    return [
        {
            "id": w.id,
            "code": w.code,
            "name": w.name,
            "location": w.location,
            "capacity_units": w.capacity_units,
            "feed_status": w.feed_status,
            "last_feed_at": w.last_feed_at.isoformat(),
        }
        for w in whs
    ]
