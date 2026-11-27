from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.inventory import Material
from app.models.procurement import IncomingShipment, Supplier, SupplierMaterial


def get_supplier_analytics(db: Session) -> List[Dict[str, Any]]:
    """Compute supplier performance analytics from persisted supplier and shipment records."""
    suppliers = db.query(Supplier).all()
    results: List[Dict[str, Any]] = []

    for sup in suppliers:
        shipments = db.query(IncomingShipment).filter(IncomingShipment.supplier_id == sup.id).all()
        delayed_shipments = [s for s in shipments if s.status == "DELAYED" or s.delay_days > 0]
        supplied_links = db.query(SupplierMaterial).filter(SupplierMaterial.supplier_id == sup.id).all()
        mat_ids = [sm.material_id for sm in supplied_links]
        mats = db.query(Material).filter(Material.id.in_(mat_ids)).all() if mat_ids else []

        results.append(
            {
                "id": sup.id,
                "supplier_code": sup.supplier_code,
                "name": sup.name,
                "contact_name": sup.contact_name,
                "contact_email": sup.contact_email,
                "contact_phone": sup.contact_phone,
                "city": sup.city,
                "avg_lead_time_days": sup.avg_lead_time_days,
                "on_time_delivery_rate": sup.on_time_delivery_rate,
                "avg_delay_days": sup.avg_delay_days,
                "quality_score": sup.quality_score,
                "reliability_score": sup.reliability_score,
                "risk_score": sup.risk_score,
                "total_shipments": len(shipments),
                "delayed_shipments_count": len(delayed_shipments),
                "supplied_materials": [
                    {"id": m.id, "material_code": m.material_code, "name": m.name, "sku": m.sku}
                    for m in mats
                ],
                "late_shipment_history": [
                    {
                        "shipment_number": s.shipment_number,
                        "material_id": s.material_id,
                        "quantity": s.quantity,
                        "promised_date": s.promised_date.isoformat(),
                        "expected_arrival_date": s.expected_arrival_date.isoformat(),
                        "actual_arrival_date": s.actual_arrival_date.isoformat() if s.actual_arrival_date else None,
                        "delay_days": s.delay_days,
                        "status": s.status,
                        "delay_reason": s.delay_reason,
                    }
                    for s in delayed_shipments
                ],
            }
        )

    results.sort(key=lambda x: (-x["reliability_score"], x["risk_score"]))
    return results


def recommend_alternative_suppliers(db: Session, material_id: int, exclude_supplier_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Compare actual registered suppliers for a material by cost, lead time, and reliability.
    Never invents supplier data.
    """
    material = db.query(Material).filter(Material.id == material_id).first()
    if not material:
        return {"material_id": material_id, "options": [], "recommended": None}

    links = (
        db.query(SupplierMaterial)
        .filter(SupplierMaterial.material_id == material_id)
        .all()
    )
    options: List[Dict[str, Any]] = []
    min_cost = min((l.unit_cost for l in links), default=1.0) or 1.0
    min_lt = min((l.lead_time_days for l in links), default=1) or 1

    for link in links:
        sup = db.query(Supplier).filter(Supplier.id == link.supplier_id).first()
        if not sup:
            continue
        # Composite score: 45% reliability, 35% lead-time competitiveness, 20% cost competitiveness
        lt_score = (min_lt / max(link.lead_time_days, 1)) * 100.0
        cost_score = (min_cost / max(link.unit_cost, 1.0)) * 100.0
        composite = round(0.45 * sup.reliability_score + 0.35 * lt_score + 0.20 * cost_score, 1)

        options.append(
            {
                "supplier_id": sup.id,
                "supplier_code": sup.supplier_code,
                "supplier_name": sup.name,
                "city": sup.city,
                "unit_cost": link.unit_cost,
                "lead_time_days": link.lead_time_days,
                "min_order_qty": link.min_order_qty,
                "is_preferred": bool(link.is_preferred),
                "is_excluded_primary": sup.id == exclude_supplier_id,
                "reliability_score": sup.reliability_score,
                "on_time_delivery_rate": sup.on_time_delivery_rate,
                "avg_delay_days": sup.avg_delay_days,
                "composite_score": composite,
            }
        )

    options.sort(key=lambda x: (-x["composite_score"], x["lead_time_days"], x["unit_cost"]))
    alternatives = [o for o in options if not o["is_excluded_primary"]]
    recommended = alternatives[0] if alternatives else (options[0] if options else None)

    return {
        "material_id": material.id,
        "material_code": material.material_code,
        "material_name": material.name,
        "unit": material.unit,
        "options": options,
        "recommended": recommended,
    }
