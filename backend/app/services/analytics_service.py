import csv
import io
from typing import Any, Dict
from sqlalchemy.orm import Session

from app.models.models import (
    AIRecommendation,
    Allocation,
    AmbiguityRecord,
    ClarificationRecord,
    CustomerOrder,
    EventProcessingLog,
    PurchaseOrderProposal,
    Supplier,
    SupplierDelivery,
)
from app.services.ambiguity_service import evaluate_ambiguity_benchmark
from app.services.inventory_service import list_materials


def get_overview_dashboard(db: Session) -> Dict[str, Any]:
    materials = list_materials(db)
    total_items = len(materials)
    total_on_hand = round(sum(m["on_hand_qty"] for m in materials), 2)
    total_incoming = round(sum(m["confirmed_incoming_qty"] for m in materials), 2)
    total_allocated = round(sum(m["allocated_qty"] for m in materials), 2)
    total_net_avail = round(sum(m["net_availability"] for m in materials), 2)

    healthy_mats = sum(1 for m in materials if m["status"] == "Healthy")
    low_mats = sum(1 for m in materials if m["status"] == "Low Stock")
    critical_mats = sum(1 for m in materials if m["status"] in ("Critical", "Out of Stock"))

    orders = db.query(CustomerOrder).filter(CustomerOrder.status != "Cancelled").all()
    orders_on_track = sum(1 for o in orders if o.risk_level in ("ON TRACK", "LOW RISK"))
    orders_at_risk = sum(1 for o in orders if o.risk_level in ("MEDIUM RISK", "HIGH RISK"))
    orders_likely_miss = sum(1 for o in orders if o.risk_level == "CRITICAL")
    orders_delayed = sum(1 for o in orders if o.status == "Delayed")
    at_risk_total = sum(1 for o in orders if o.risk_level in ("MEDIUM RISK", "HIGH RISK", "CRITICAL"))

    pending_approvals = db.query(PurchaseOrderProposal).filter(PurchaseOrderProposal.status == "Pending Approval").count()

    # Supplier metrics from actual SupplierDelivery records
    deliveries = db.query(SupplierDelivery).filter(SupplierDelivery.status.in_(["DELIVERED", "DELAYED"])).all()
    total_del = len(deliveries)
    late_del = sum(1 for d in deliveries if d.delay_days > 0 or d.status == "DELAYED")
    on_time_rate = round(((total_del - late_del) / total_del) * 100, 1) if total_del > 0 else None
    suppliers = db.query(Supplier).all()
    avg_lead_time = round(sum(s.standard_lead_time_days for s in suppliers) / len(suppliers), 1) if suppliers else 0.0

    # Grounded AI Insights generated directly from current DB state
    insights = []
    for m in sorted(materials, key=lambda x: x["net_availability"])[:3]:
        if m["projected_shortage_qty"] > 0 or m["status"] in ("Critical", "Low Stock"):
            insights.append(
                {
                    "severity": "CRITICAL" if m["status"] in ("Critical", "Out of Stock") else "WARNING",
                    "message": (
                        f"Material {m['material_code']} ({m['name']}) has Net Availability of {m['net_availability']:g} {m['unit']} "
                        f"({m['formula_breakdown']}) and a projected shortage of {m['projected_shortage_qty']:g} {m['unit']}."
                    ),
                    "link": f"/inventory/{m['material_code']}",
                }
            )
    if orders_likely_miss > 0:
        crit_codes = [o.order_code for o in orders if o.risk_level == "CRITICAL"][:3]
        insights.append(
            {
                "severity": "CRITICAL",
                "message": f"{orders_likely_miss} customer order(s) ({', '.join(crit_codes)}) are projected to miss their CRD unless blocking materials are replenished or reallocated.",
                "link": "/delivery-risk",
            }
        )

    # Recent activity across orders, events, recommendations, proposals
    recent_logs = db.query(EventProcessingLog).order_by(EventProcessingLog.created_at.desc()).limit(6).all()
    recent_recs = db.query(AIRecommendation).order_by(AIRecommendation.created_at.desc()).limit(3).all()
    recent_props = db.query(PurchaseOrderProposal).order_by(PurchaseOrderProposal.created_at.desc()).limit(3).all()

    activity = []
    for l in recent_logs:
        activity.append(
            {
                "type": "EVENT",
                "title": f"{l.event_type} ({l.outcome})",
                "detail": l.detail,
                "timestamp": l.created_at,
                "is_simulated": l.is_simulated,
            }
        )
    for r in recent_recs:
        activity.append(
            {
                "type": "RECOMMENDATION",
                "title": r.title,
                "detail": r.suggested_action,
                "timestamp": r.created_at,
                "is_simulated": False,
            }
        )
    for p in recent_props:
        activity.append(
            {
                "type": "PROPOSAL",
                "title": f"Proposal {p.proposal_code} ({p.status})",
                "detail": f"{p.proposed_qty:g} {p.unit} of {p.material.material_code if p.material else ''}",
                "timestamp": p.created_at,
                "is_simulated": False,
            }
        )
    activity.sort(key=lambda x: x["timestamp"], reverse=True)

    return {
        "kpis": {
            "total_inventory_items": total_items,
            "total_on_hand_stock": total_on_hand,
            "incoming_stock": total_incoming,
            "allocated_stock": total_allocated,
            "net_available_inventory": total_net_avail,
            "at_risk_customer_orders": at_risk_total,
            "critical_material_shortages": critical_mats,
            "pending_po_approvals": pending_approvals,
        },
        "inventory_health": {
            "healthy": healthy_mats,
            "low_stock": low_mats,
            "critical_shortages": critical_mats,
            "incoming_inventory": total_incoming,
        },
        "order_fulfillment_health": {
            "total_active": len(orders),
            "on_track": orders_on_track,
            "at_risk": orders_at_risk,
            "likely_to_miss_crd": orders_likely_miss,
            "delayed": orders_delayed,
        },
        "supplier_performance": {
            "on_time_delivery_rate": on_time_rate,
            "late_deliveries": late_del,
            "total_deliveries": total_del,
            "average_lead_time_days": avg_lead_time,
        },
        "ai_insights": insights,
        "recent_activity": activity[:10],
    }


def get_full_analytics(db: Session) -> Dict[str, Any]:
    materials = list_materials(db)
    orders = db.query(CustomerOrder).filter(CustomerOrder.status != "Cancelled").all()
    allocations = db.query(Allocation).all()
    logs = db.query(EventProcessingLog).all()
    ambiguities = db.query(AmbiguityRecord).all()
    clarifications = db.query(ClarificationRecord).all()
    benchmark = evaluate_ambiguity_benchmark(db)

    # Inventory category breakdown
    cat_map: Dict[str, Dict[str, float]] = {}
    for m in materials:
        c = cat_map.setdefault(m["category"], {"category": m["category"], "on_hand": 0.0, "allocated": 0.0, "net_available": 0.0})
        c["on_hand"] += m["on_hand_qty"]
        c["allocated"] += m["allocated_qty"]
        c["net_available"] += m["net_availability"]

    # Allocation efficiency
    total_req_qty = sum(a.allocated_qty + a.unfulfilled_qty for a in allocations)
    total_alloc_qty = sum(a.allocated_qty for a in allocations)
    alloc_efficiency = round((total_alloc_qty / total_req_qty) * 100, 1) if total_req_qty > 0 else 0.0

    # Ambiguity live stats
    total_analyzed = len(ambiguities)
    detected_amb = sum(1 for a in ambiguities if a.is_ambiguous)
    non_amb = total_analyzed - detected_amb
    resolved_amb = sum(1 for a in ambiguities if a.resolution_status in ("RESOLVED", "CORRECTED"))
    completion_rate = round((resolved_amb / detected_amb) * 100, 1) if detected_amb > 0 else 100.0

    category_dist: Dict[str, int] = {}
    for a in ambiguities:
        category_dist[a.ambiguity_category] = category_dist.get(a.ambiguity_category, 0) + 1

    # Risk breakdown
    risk_dist: Dict[str, int] = {}
    for o in orders:
        risk_dist[o.risk_level] = risk_dist.get(o.risk_level, 0) + 1

    # Event pipeline breakdown
    evt_outcomes: Dict[str, int] = {}
    for l in logs:
        evt_outcomes[l.outcome] = evt_outcomes.get(l.outcome, 0) + 1

    return {
        "inventory_by_category": list(cat_map.values()),
        "stockout_risk_materials": [
            {"material_code": m["material_code"], "name": m["name"], "net_availability": m["net_availability"], "safety_stock": m["safety_stock"], "status": m["status"]}
            for m in materials
            if m["status"] != "Healthy"
        ],
        "order_risk_distribution": [{"risk_level": k, "count": v} for k, v in risk_dist.items()],
        "allocation_efficiency": {
            "total_required_units": round(total_req_qty, 2),
            "total_allocated_units": round(total_alloc_qty, 2),
            "fill_rate_pct": alloc_efficiency,
        },
        "event_pipeline_outcomes": [{"outcome": k, "count": v} for k, v in evt_outcomes.items()],
        "ambiguity_analytics": {
            "live_summary": {
                "total_inputs_analyzed": total_analyzed,
                "ambiguous_inputs_detected": detected_amb,
                "non_ambiguous_inputs": non_amb,
                "clarification_requests_generated": detected_amb,
                "clarifications_completed": len(clarifications),
                "clarification_completion_rate_pct": completion_rate,
                "category_distribution": [{"category": k, "count": v} for k, v in category_dist.items()],
            },
            "benchmark_evaluation": benchmark,
        },
    }


def export_report_csv(db: Session, report_type: str) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)

    if report_type == "orders":
        writer.writerow(["Order Code", "Customer", "Priority", "CRD", "Projected Ship Date", "Status", "Allocation Status", "Risk Level"])
        for o in db.query(CustomerOrder).order_by(CustomerOrder.crd_date.asc()).all():
            writer.writerow([o.order_code, o.customer_name, o.priority_label, o.crd_date, o.projected_ship_date, o.status, o.allocation_status, o.risk_level])
    elif report_type == "ambiguity":
        writer.writerow(["ID", "Input", "Ambiguous", "Category", "Uncertainty Score", "Band", "Status"])
        for a in db.query(AmbiguityRecord).order_by(AmbiguityRecord.created_at.desc()).all():
            writer.writerow([a.id, a.original_input, a.is_ambiguous, a.ambiguity_category, a.uncertainty_score, a.uncertainty_band, a.resolution_status])
    else:
        writer.writerow(["Material Code", "Name", "Category", "On-Hand", "Confirmed Incoming", "Allocated", "Net Availability", "Safety Stock", "Status", "Supplier"])
        for m in list_materials(db):
            writer.writerow([
                m["material_code"], m["name"], m["category"], m["on_hand_qty"],
                m["confirmed_incoming_qty"], m["allocated_qty"], m["net_availability"],
                m["safety_stock"], m["status"], m["supplier_name"],
            ])
    return buf.getvalue()
