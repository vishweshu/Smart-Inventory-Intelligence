from typing import Any, Dict
from sqlalchemy.orm import Session

from app.models.models import (
    AIRecommendation,
    Alert,
    AuditLog,
    CustomerOrder,
    DemandAnomaly,
    PurchaseOrder,
    PurchaseOrderProposal,
    StockoutPrediction,
    User,
)
from app.services.ai_agent_service import tool_get_supplier_performance
from app.services.event_service import get_feed_health
from app.services.inventory_service import list_materials


def generate_role_briefing(db: Session, role_name: str) -> Dict[str, Any]:
    mats = list_materials(db)
    critical_mats = [m for m in mats if m["status"] in ("Critical", "Out of Stock")]
    low_mats = [m for m in mats if m["status"] == "Low Stock"]
    orders = db.query(CustomerOrder).filter(CustomerOrder.status != "Cancelled").all()
    at_risk_orders = [o for o in orders if o.risk_level in ("HIGH RISK", "CRITICAL", "MEDIUM RISK")]
    pending_props = db.query(PurchaseOrderProposal).filter(PurchaseOrderProposal.status == "Pending Approval").all()
    open_recs = db.query(AIRecommendation).filter(AIRecommendation.status == "OPEN").count()
    urgent_stockouts = db.query(StockoutPrediction).filter(StockoutPrediction.procurement_urgent.is_(True)).all()
    open_anomalies = db.query(DemandAnomaly).filter(DemandAnomaly.status == "OPEN").all()

    if role_name == "INVENTORY_PLANNER":
        return {
            "role": role_name,
            "title": "Inventory Planner Daily Briefing",
            "highlights": [
                f"{len(critical_mats)} material(s) in Critical / Out-of-Stock status and {len(low_mats)} Low Stock.",
                f"{len(urgent_stockouts)} material(s) have urgent predicted stock-outs within supplier lead time; {len(open_anomalies)} active demand spike(s).",
                f"{len(at_risk_orders)} customer order(s) face CRD delivery risk; {open_recs} agent recommendation(s) await review.",
            ],
            "focus_items": [
                {"label": m["material_code"], "detail": f"{m['name']} — Net {m['net_availability']} {m['unit']} (Shortage {m['projected_shortage_qty']})"}
                for m in critical_mats[:5]
            ],
        }

    if role_name == "PROCUREMENT_MANAGER":
        delayed_pos = db.query(PurchaseOrder).filter(PurchaseOrder.status == "DELAYED").all()
        sup_perf = tool_get_supplier_performance(db)
        return {
            "role": role_name,
            "title": "Procurement Manager Daily Briefing",
            "highlights": [
                f"{len(pending_props)} purchase order proposal(s) awaiting your approval.",
                f"{len(delayed_pos)} active purchase order(s) currently delayed.",
                f"Lowest on-time supplier: {sup_perf[0]['name']} ({sup_perf[0]['on_time_delivery_rate']}% on-time)." if sup_perf else "No supplier delays recorded.",
            ],
            "focus_items": [
                {"label": p.proposal_code, "detail": f"{p.proposed_qty:g} {p.unit} of {p.material.material_code} — {p.reason[:80]}"}
                for p in pending_props[:5]
            ],
        }

    if role_name == "OPERATIONS_MANAGER":
        missed = [o for o in orders if o.risk_level == "CRITICAL" or o.status == "Delayed"]
        on_track = [o for o in orders if o.risk_level == "ON TRACK"]
        return {
            "role": role_name,
            "title": "Operations Manager Daily Briefing",
            "highlights": [
                f"{len(on_track)} of {len(orders)} active orders are On Track.",
                f"{len(missed)} order(s) are Critical / likely to miss CRD.",
                f"{len(critical_mats)} raw material bottleneck(s) impacting production schedules.",
            ],
            "focus_items": [
                {"label": o.order_code, "detail": f"{o.customer_name} — CRD {o.crd_date} ({o.risk_level})"}
                for o in missed[:5]
            ],
        }

    # ADMIN
    feed = get_feed_health(db)
    unhealthy = [f for f in feed["feeds"] if f["status"] != "Healthy"]
    recent_audits = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(5).all()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    return {
        "role": role_name,
        "title": "System Administrator Daily Briefing",
        "highlights": [
            f"{len(unhealthy)} data feed(s) require attention (Delayed/Degraded/Offline).",
            f"{feed['summary']['failed_events']} failed/DLQ events and {feed['summary']['duplicate_events']} idempotently blocked duplicates.",
            f"{active_users} active user account(s) configured with RBAC.",
        ],
        "focus_items": [
            {"label": a.action, "detail": f"{a.user_email} on {a.entity_type} ({a.entity_id or '-'})"}
            for a in recent_audits
        ],
    }
