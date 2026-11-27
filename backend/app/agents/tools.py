import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.engines.inventory_engine import compute_material_snapshot
from app.engines.simulation_engine import run_what_if_simulation
from app.engines.supplier_engine import get_supplier_analytics
from app.models.inventory import Material
from app.models.operations import DeadLetterEvent, OperationalEvent
from app.models.orders import CustomerOrder, OrderMaterialRequirement
from app.models.procurement import IncomingShipment, PurchaseRecommendation, Supplier


# Read-only tool registry exposed to AI Agents.
# SECURITY GOVERNANCE: No PO creation, no approval, no email sending tools exist here.
AGENT_TOOL_PERMISSIONS = {
    "InventoryWatcher": ["query_inventory_status", "query_data_quality"],
    "OrderRiskAnalyst": ["query_orders_at_risk", "query_inventory_status"],
    "ProcurementIntelligenceAgent": ["query_procurement_recommendations", "query_supplier_performance"],
    "SupplierMonitor": ["query_supplier_performance", "query_orders_at_risk"],
    "OperationsCopilot": [
        "query_inventory_status",
        "query_orders_at_risk",
        "query_procurement_recommendations",
        "query_supplier_performance",
        "simulate_delay_impact",
        "generate_role_briefing",
    ],
    "DataQualityGuardian": ["query_data_quality", "query_inventory_status"],
}


def query_inventory_status(db: Session, search: Optional[str] = None) -> List[Dict[str, Any]]:
    mats = db.query(Material).all()
    snaps = [compute_material_snapshot(db, m) for m in mats]
    if search:
        q = search.lower()
        snaps = [s for s in snaps if q in s["name"].lower() or q in s["sku"].lower() or q in s["material_code"].lower()]
    snaps.sort(key=lambda x: (x["days_of_inventory_remaining"], x["net_availability_qty"]))
    return snaps


def query_orders_at_risk(db: Session, order_number: Optional[str] = None) -> List[Dict[str, Any]]:
    q = db.query(CustomerOrder).filter(CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK", "PENDING")))
    if order_number:
        q = q.filter(CustomerOrder.order_number.ilike(f"%{order_number}%"))
    orders = q.order_by(CustomerOrder.risk_score.desc(), CustomerOrder.crd.asc()).all()
    out: List[Dict[str, Any]] = []
    for o in orders:
        reqs = db.query(OrderMaterialRequirement).filter(OrderMaterialRequirement.order_id == o.id).all()
        out.append(
            {
                "order_number": o.order_number,
                "customer": o.customer.name if o.customer else "",
                "crd": o.crd.strftime("%Y-%m-%d"),
                "projected_ship_date": o.projected_ship_date.strftime("%Y-%m-%d") if o.projected_ship_date else None,
                "predicted_delay_days": o.predicted_delay_days,
                "risk_score": o.risk_score,
                "risk_level": o.risk_level,
                "allocation_status": o.allocation_status,
                "total_value": o.total_value,
                "risk_explanation": o.risk_explanation,
                "recommended_action": o.recommended_action,
                "shortages": [
                    {
                        "material": r.material.name if r.material else str(r.material_id),
                        "required": r.required_qty,
                        "allocated": r.allocated_qty,
                        "shortage": r.shortage_qty,
                    }
                    for r in reqs
                    if r.shortage_qty > 0
                ],
            }
        )
    return out


def query_procurement_recommendations(db: Session) -> List[Dict[str, Any]]:
    recs = (
        db.query(PurchaseRecommendation)
        .filter(PurchaseRecommendation.status == "PENDING_APPROVAL")
        .order_by(PurchaseRecommendation.total_estimated_cost.desc())
        .all()
    )
    return [
        {
            "recommendation_code": r.recommendation_code,
            "material": r.material.name if r.material else str(r.material_id),
            "sku": r.material.sku if r.material else "",
            "suggested_qty": r.suggested_qty,
            "unit": r.material.unit if r.material else "units",
            "preferred_supplier": r.preferred_supplier.name if r.preferred_supplier else "",
            "alternative_supplier": r.alternative_supplier.name if r.alternative_supplier else None,
            "total_estimated_cost": r.total_estimated_cost,
            "expected_delivery_date": r.expected_delivery_date.strftime("%Y-%m-%d"),
            "related_orders": json.loads(r.related_orders_json or "[]"),
            "reason": r.reason,
        }
        for r in recs
    ]


def query_supplier_performance(db: Session) -> List[Dict[str, Any]]:
    return get_supplier_analytics(db)


def query_data_quality(db: Session) -> Dict[str, Any]:
    dlq = db.query(DeadLetterEvent).filter(DeadLetterEvent.status == "QUARANTINED").all()
    duplicates = db.query(OperationalEvent).filter(OperationalEvent.processing_status == "DUPLICATE").count()
    snaps = query_inventory_status(db)
    stale_feeds = [s for s in snaps if s["is_feed_stale"]]
    negative_or_invalid = [s for s in snaps if s["on_hand_qty"] < 0 or s["allocated_qty"] > s["on_hand_qty"]]
    return {
        "quarantined_events": len(dlq),
        "quarantined_ids": [d.event_id for d in dlq],
        "duplicate_events_blocked": duplicates,
        "stale_feeds_count": len(stale_feeds),
        "stale_materials": [s["material_code"] for s in stale_feeds],
        "inconsistent_stock_records": len(negative_or_invalid),
    }


def simulate_delay_impact(db: Session, supplier_query: Optional[str] = None, delay_days: int = 5) -> Dict[str, Any]:
    sup_id = None
    sup_name = "All Suppliers"
    if supplier_query:
        sup = db.query(Supplier).filter(Supplier.name.ilike(f"%{supplier_query}%")).first()
        if sup:
            sup_id = sup.id
            sup_name = sup.name
    sim = run_what_if_simulation(db, supplier_id=sup_id, supplier_delay_days=delay_days)
    sim["target_supplier_name"] = sup_name
    return sim


def generate_role_briefing(db: Session, role_name: str) -> Dict[str, Any]:
    inv = query_inventory_status(db)
    orders = query_orders_at_risk(db)
    recs = query_procurement_recommendations(db)
    sups = query_supplier_performance(db)
    dq = query_data_quality(db)

    below_safety = [m for m in inv if m["on_hand_qty"] <= m["safety_stock"]]
    stockout_within_2d = [m for m in inv if m["days_of_inventory_remaining"] <= 2.0]
    crd_risk_orders = [o for o in orders if o["predicted_delay_days"] > 0 or o["risk_level"] in ("ORANGE", "RED")]
    pending_cost = sum(r["total_estimated_cost"] for r in recs)
    delayed_ships = db.query(IncomingShipment).filter(IncomingShipment.status == "DELAYED").count()

    if role_name == "INVENTORY_PLANNER":
        headline = (
            f"{len(below_safety)} materials are below safety stock. "
            f"{len(stockout_within_2d)} material(s) projected to stock out within 2 days."
        )
        focus_items = [
            f"{m['name']} ({m['material_code']}): On-Hand {m['on_hand_qty']:.0f} {m['unit']}, Net {m['net_availability_qty']:.0f}, {m['days_of_inventory_remaining']} days left."
            for m in below_safety[:4]
        ]
    elif role_name == "PROCUREMENT_MANAGER":
        headline = (
            f"{len(recs)} purchase recommendations require approval, with an estimated combined procurement cost of "
            f"INR {pending_cost:,.0f}."
        )
        focus_items = [
            f"{r['recommendation_code']}: {r['suggested_qty']:.0f} {r['unit']} {r['material']} via {r['preferred_supplier']} (INR {r['total_estimated_cost']:,.0f})"
            for r in recs[:4]
        ]
    elif role_name == "OPERATIONS_MANAGER":
        headline = (
            f"{len(crd_risk_orders)} customer orders are at risk of missing their requested delivery dates (CRD)."
        )
        focus_items = [
            f"{o['order_number']} ({o['customer']}): CRD {o['crd']}, Projected {o['projected_ship_date']}, Delay +{o['predicted_delay_days']}d ({o['risk_level']})."
            for o in crd_risk_orders[:4]
        ]
    else:  # ADMINISTRATOR
        headline = (
            f"System healthy. {dq['quarantined_events']} DLQ event(s), {dq['stale_feeds_count']} stale feed(s), "
            f"{len(crd_risk_orders)} orders at risk, {len(recs)} pending PO approvals."
        )
        focus_items = [
            f"Delayed incoming shipments: {delayed_ships}",
            f"Duplicate events blocked safely: {dq['duplicate_events_blocked']}",
            f"Suppliers below 80% OTD: {sum(1 for s in sups if s['on_time_delivery_rate'] < 80)}",
        ]

    return {
        "role": role_name,
        "headline": headline,
        "metrics": {
            "materials_below_safety": len(below_safety),
            "stockout_within_2_days": len(stockout_within_2d),
            "orders_at_risk": len(crd_risk_orders),
            "pending_recommendations": len(recs),
            "pending_procurement_cost_inr": round(pending_cost, 2),
            "delayed_shipments": delayed_ships,
            "quarantined_events": dq["quarantined_events"],
            "stale_feeds": dq["stale_feeds_count"],
        },
        "focus_items": focus_items,
    }
