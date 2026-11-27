import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.websocket_manager import ws_manager
from app.engines.alert_engine import evaluate_alerts
from app.engines.procurement_engine import (
    approve_purchase_recommendation,
    generate_purchase_recommendations,
    reject_purchase_recommendation,
)
from app.engines.supplier_engine import get_supplier_analytics, recommend_alternative_suppliers
from app.models.identity import Role, User
from app.models.procurement import PurchaseOrder, PurchaseRecommendation
from app.schemas.api import ApprovalDecisionRequest
from app.security.auth import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api", tags=["Suppliers & Procurement"])


@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_supplier_analytics(db)


@router.get("/suppliers/{material_id}/alternatives")
def get_alternative_suppliers(
    material_id: int,
    exclude_supplier_id: int = 0,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return recommend_alternative_suppliers(db, material_id, exclude_supplier_id or None)


@router.get("/procurement/recommendations")
def list_recommendations(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    recs = (
        db.query(PurchaseRecommendation)
        .order_by(PurchaseRecommendation.status.asc(), PurchaseRecommendation.created_at.desc())
        .all()
    )
    out = []
    for r in recs:
        alt_options = recommend_alternative_suppliers(db, r.material_id, r.preferred_supplier_id)
        out.append(
            {
                "id": r.id,
                "recommendation_code": r.recommendation_code,
                "material_id": r.material_id,
                "material_code": r.material.material_code if r.material else "",
                "material_name": r.material.name if r.material else "",
                "sku": r.material.sku if r.material else "",
                "unit": r.material.unit if r.material else "units",
                "preferred_supplier_id": r.preferred_supplier_id,
                "preferred_supplier_name": r.preferred_supplier.name if r.preferred_supplier else "",
                "alternative_supplier_id": r.alternative_supplier_id,
                "alternative_supplier_name": r.alternative_supplier.name if r.alternative_supplier else None,
                "supplier_options": alt_options["options"],
                "required_qty": r.required_qty,
                "suggested_qty": r.suggested_qty,
                "approved_qty": r.approved_qty,
                "estimated_unit_cost": r.estimated_unit_cost,
                "total_estimated_cost": r.total_estimated_cost,
                "recommended_order_date": r.recommended_order_date.isoformat(),
                "expected_delivery_date": r.expected_delivery_date.isoformat(),
                "reason": r.reason,
                "related_orders": json.loads(r.related_orders_json or "[]"),
                "expected_crd_impact": r.expected_crd_impact,
                "status": r.status,
                "email_draft_preview": r.email_draft_preview,
                "created_by_agent": r.created_by_agent,
                "reviewed_by": r.reviewed_by,
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                "created_at": r.created_at.isoformat(),
            }
        )
    return out


@router.post("/procurement/recommendations/refresh")
def refresh_recommendations(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    recs = generate_purchase_recommendations(db)
    db.commit()
    return {"generated_or_updated": len(recs)}


@router.post("/procurement/recommendations/{rec_id}/approve")
def approve_recommendation(
    rec_id: int,
    body: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["PROCUREMENT_MANAGER", "ADMINISTRATOR"])),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    try:
        res = approve_purchase_recommendation(
            db,
            rec_id=rec_id,
            approver=current_user,
            approver_role=role.name if role else "",
            approved_qty=body.approved_qty,
            supplier_id=body.supplier_id,
            comments=body.comments,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    evaluate_alerts(db)
    db.commit()

    po = res["purchase_order"]
    ws_manager.broadcast_sync("PO_APPROVED", {"po_number": po.po_number, "approved_by": current_user.username})
    return {
        "status": "CONVERTED",
        "po_number": po.po_number,
        "total_amount": po.total_amount,
        "approved_by": po.approved_by,
    }


@router.post("/procurement/recommendations/{rec_id}/reject")
def reject_recommendation(
    rec_id: int,
    body: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["PROCUREMENT_MANAGER", "ADMINISTRATOR"])),
):
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    try:
        rec = reject_purchase_recommendation(
            db, rec_id=rec_id, reviewer=current_user, reviewer_role=role.name if role else "", comments=body.comments
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    return {"status": rec.status, "recommendation_code": rec.recommendation_code}


@router.get("/procurement/purchase-orders")
def list_purchase_orders(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    pos = db.query(PurchaseOrder).order_by(PurchaseOrder.created_at.desc()).all()
    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "supplier_name": po.supplier.name if po.supplier else "",
            "supplier_email": po.supplier.contact_email if po.supplier else "",
            "status": po.status,
            "total_amount": po.total_amount,
            "expected_delivery_date": po.expected_delivery_date.isoformat(),
            "approved_by": po.approved_by,
            "approved_at": po.approved_at.isoformat(),
            "email_dispatched_by_human": bool(po.email_dispatched_by_human),
            "items": [
                {
                    "material_name": it.material.name if it.material else "",
                    "quantity": it.quantity,
                    "unit_cost": it.unit_cost,
                    "line_total": it.line_total,
                }
                for it in po.items
            ],
        }
        for po in pos
    ]


@router.post("/procurement/purchase-orders/{po_id}/mark-emailed")
def human_dispatch_email(
    po_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["PROCUREMENT_MANAGER", "ADMINISTRATOR"])),
):
    po = db.query(PurchaseOrder).filter(PurchaseOrder.id == po_id).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    po.email_dispatched_by_human = 1
    po.status = "SENT_MANUAL"
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    record_audit_log(
        db,
        actor_username=current_user.username,
        actor_role=role.name if role else "",
        action="HUMAN_EMAIL_DISPATCH_APPROVED",
        entity_type="PurchaseOrder",
        entity_id=po.po_number,
        details={"supplier_email": po.supplier.contact_email if po.supplier else ""},
    )
    db.commit()
    return {"po_number": po.po_number, "email_dispatched_by_human": True}
