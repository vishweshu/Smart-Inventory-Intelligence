import json
import re
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.agents.llm_provider import get_llm_provider
from app.agents.tools import (
    AGENT_TOOL_PERMISSIONS,
    generate_role_briefing,
    query_data_quality,
    query_inventory_status,
    query_orders_at_risk,
    query_procurement_recommendations,
    query_supplier_performance,
    simulate_delay_impact,
)
from app.engines.allocation_engine import recalculate_allocations
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import generate_purchase_recommendations
from app.models.identity import utcnow
from app.models.operations import AgentRecommendation, AgentRun
from app.models.procurement import IncomingShipment


def run_all_agents(db: Session) -> List[Dict[str, Any]]:
    """
    Execute all 6 specialized AI agents sequentially using deterministic backend tools.
    Agents operate strictly with READ and RECOMMEND permissions.
    """
    now = utcnow()
    # Refresh deterministic calculations first
    recalculate_allocations(db, actor_username="agent_orchestrator", actor_role="SYSTEM")
    evaluate_all_order_risks(db, now=now)
    recs = generate_purchase_recommendations(db)

    inv = query_inventory_status(db)
    orders = query_orders_at_risk(db)
    pending_recs = query_procurement_recommendations(db)
    sups = query_supplier_performance(db)
    dq = query_data_quality(db)

    # Clear old per-run recommendations to keep list crisp
    db.query(AgentRecommendation).delete(synchronize_session=False)

    # 1. Inventory Watcher
    critical_mats = [m for m in inv if m["stock_status"] in ("CRITICAL", "OUT_OF_STOCK", "LOW")]
    spike_mats = [m for m in inv if m["avg_daily_demand"] > 0 and m["days_of_inventory_remaining"] <= 3.0]
    iw_summary = (
        f"Monitored {len(inv)} SKUs. Detected {len(critical_mats)} low/critical stock items; "
        f"{len(spike_mats)} item(s) face stock-out within 3 days."
    )
    for m in critical_mats[:3]:
        db.add(
            AgentRecommendation(
                agent_name="InventoryWatcher",
                entity_type="Material",
                entity_id=m["material_code"],
                recommendation_text=(
                    f"{m['name']} ({m['material_code']}) has {m['physical_available_qty']:.0f} {m['unit']} physical available "
                    f"(Net: {m['net_availability_qty']:.0f}). Projected stock-out in {m['days_of_inventory_remaining']} days."
                ),
                supporting_facts_json=json.dumps({"on_hand": m["on_hand_qty"], "safety_stock": m["safety_stock"]}),
                confidence="HIGH",
            )
        )

    # 2. Order Risk Analyst
    at_risk_orders = [o for o in orders if o["risk_level"] in ("RED", "ORANGE", "YELLOW")]
    late_orders = [o for o in orders if o["predicted_delay_days"] > 0]
    ora_summary = (
        f"Evaluated {len(orders)} open orders. {len(late_orders)} order(s) predicted to miss CRD; "
        f"{len(at_risk_orders)} total orders show elevated risk."
    )
    for o in late_orders[:3]:
        db.add(
            AgentRecommendation(
                agent_name="OrderRiskAnalyst",
                entity_type="CustomerOrder",
                entity_id=o["order_number"],
                recommendation_text=(
                    f"{o['order_number']} projected to ship {o['projected_ship_date']} vs CRD {o['crd']} "
                    f"(+{o['predicted_delay_days']}d delay). {o['recommended_action']}"
                ),
                supporting_facts_json=json.dumps({"risk_score": o["risk_score"], "shortages": o["shortages"]}),
                confidence="HIGH",
            )
        )

    # 3. Procurement Intelligence Agent
    total_spend = sum(r["total_estimated_cost"] for r in pending_recs)
    pia_summary = (
        f"Prepared {len(pending_recs)} pending purchase recommendation(s) totaling INR {total_spend:,.0f}. "
        "Awaiting human Procurement Manager approval (PO auto-creation blocked by policy)."
    )
    for r in pending_recs[:3]:
        db.add(
            AgentRecommendation(
                agent_name="ProcurementIntelligenceAgent",
                entity_type="PurchaseRecommendation",
                entity_id=r["recommendation_code"],
                recommendation_text=(
                    f"Recommend ordering {r['suggested_qty']:.0f} {r['unit']} of {r['material']} via {r['preferred_supplier']} "
                    f"(Est. INR {r['total_estimated_cost']:,.0f})."
                ),
                supporting_facts_json=json.dumps({"related_orders": r["related_orders"]}),
                confidence="HIGH",
            )
        )

    # 4. Supplier Monitor
    delayed_shipments = db.query(IncomingShipment).filter(IncomingShipment.status == "DELAYED").all()
    risky_sups = [s for s in sups if s["on_time_delivery_rate"] < 85.0]
    sm_summary = (
        f"Tracked {len(sups)} suppliers. Flagged {len(delayed_shipments)} delayed incoming shipment(s) and "
        f"{len(risky_sups)} supplier(s) with OTD below 85%."
    )
    for sh in delayed_shipments[:3]:
        db.add(
            AgentRecommendation(
                agent_name="SupplierMonitor",
                entity_type="IncomingShipment",
                entity_id=sh.shipment_number,
                recommendation_text=(
                    f"Shipment {sh.shipment_number} delayed by {sh.delay_days} days "
                    f"(new ETA {sh.expected_arrival_date.strftime('%Y-%m-%d')}). Evaluate backup supplier."
                ),
                supporting_facts_json=json.dumps({"delay_days": sh.delay_days}),
                confidence="HIGH",
            )
        )

    # 5. Operations Copilot
    brief = generate_role_briefing(db, "OPERATIONS_MANAGER")
    oc_summary = f"Executive readiness briefing synthesized. {brief['headline']}"

    # 6. Data Quality Guardian
    dq_issues = dq["quarantined_events"] + dq["stale_feeds_count"] + dq["inconsistent_stock_records"]
    dq_summary = (
        f"Audited event pipeline and feeds: {dq['quarantined_events']} quarantined DLQ event(s), "
        f"{dq['stale_feeds_count']} stale feed(s), {dq['duplicate_events_blocked']} duplicate(s) safely blocked."
    )

    runs_spec = [
        ("InventoryWatcher", len(critical_mats), len(critical_mats[:3]), iw_summary),
        ("OrderRiskAnalyst", len(at_risk_orders), len(late_orders[:3]), ora_summary),
        ("ProcurementIntelligenceAgent", len(pending_recs), len(recs), pia_summary),
        ("SupplierMonitor", len(delayed_shipments) + len(risky_sups), len(delayed_shipments[:3]), sm_summary),
        ("OperationsCopilot", len(late_orders), 1, oc_summary),
        ("DataQualityGuardian", dq_issues, 1 if dq_issues > 0 else 0, dq_summary),
    ]

    results = []
    for name, issues, rec_cnt, summary in runs_spec:
        run = AgentRun(
            agent_name=name,
            status="ACTIVE",
            issues_detected=issues,
            recommendations_generated=rec_cnt,
            summary=summary,
            confidence="HIGH",
            executed_at=now,
        )
        db.add(run)
        results.append(
            {
                "agent_name": name,
                "status": "ACTIVE",
                "last_execution": now.isoformat(),
                "issues_detected": issues,
                "recommendations_generated": rec_cnt,
                "summary": summary,
                "allowed_tools": AGENT_TOOL_PERMISSIONS.get(name, []),
            }
        )

    db.flush()
    return results


def ask_stockpilot_copilot(db: Session, question: str, role_name: str = "OPERATIONS_MANAGER") -> Dict[str, Any]:
    """
    Grounded tool-based conversational Copilot.
    Routes the user's question to deterministic backend queries, computes exact figures,
    and optionally formats via configured LLMProvider (never inventing data).
    """
    q = question.strip()
    ql = q.lower()
    provider = get_llm_provider()

    source_records: List[Dict[str, Any]] = []
    calculations: Dict[str, Any] = {}
    recommended_actions: List[str] = []
    confidence = "HIGH"
    uncertainty_note = "All figures retrieved directly from live database tables."

    # 1. Specific order query (e.g. ORD-1024)
    ord_match = re.search(r"ord-\d+", ql)
    if ord_match:
        code = ord_match.group(0).upper()
        matches = query_orders_at_risk(db, order_number=code)
        if not matches:
            return {
                "question": q,
                "answer": f"Insufficient data: No customer order matching '{code}' was found in the database.",
                "source_records": [],
                "calculations": {},
                "confidence": "LOW",
                "uncertainty_note": "Order ID not present in customer_orders table.",
                "recommended_actions": [],
                "provider": provider.provider_name,
            }
        o = matches[0]
        source_records = [{"type": "CustomerOrder", "id": o["order_number"], "crd": o["crd"], "risk": o["risk_level"]}]
        calculations = {
            "crd": o["crd"],
            "projected_ship_date": o["projected_ship_date"],
            "predicted_delay_days": o["predicted_delay_days"],
            "risk_score": o["risk_score"],
            "shortages": o["shortages"],
        }
        grounded = (
            f"Order **{o['order_number']}** ({o['customer']}) is **{o['risk_level']}** (Risk Score: {o['risk_score']}/100).\n"
            f"- **CRD:** {o['crd']} | **Projected Ship Date:** {o['projected_ship_date']} | **Expected Delay:** {o['predicted_delay_days']} days\n"
            f"- **Root Cause:** {o['risk_explanation']}\n"
            f"- **Recommended Action:** {o['recommended_action']}"
        )
        recommended_actions = [o["recommended_action"]]

    # 2. What-if / supplier delay simulation query
    elif "what happens if" in ql or ("delay" in ql and ("day" in ql or "supplier" in ql)):
        day_m = re.search(r"(\d+)\s*day", ql)
        delay_days = int(day_m.group(1)) if day_m else 5
        sup_query = None
        for sup in query_supplier_performance(db):
            if sup["name"].lower().split()[0] in ql or sup["supplier_code"].lower() in ql:
                sup_query = sup["name"]
                break
        sim = simulate_delay_impact(db, supplier_query=sup_query, delay_days=delay_days)
        newly_delayed = [
            o for o in sim["orders"] if o["after_delay_days"] > o["before_delay_days"]
        ]
        source_records = [{"type": "CustomerOrder", "id": o["order_number"]} for o in newly_delayed[:6]]
        calculations = sim["summary"]
        grounded = (
            f"Simulated a **+{delay_days}-day** delivery delay for **{sim['target_supplier_name']}** (live DB unchanged):\n"
            f"- Orders at risk rise from **{sim['summary']['orders_at_risk_before']}** to **{sim['summary']['orders_at_risk_after']}**.\n"
            f"- Late deliveries rise from **{sim['summary']['late_orders_before']}** to **{sim['summary']['late_orders_after']}**.\n"
            f"- Revenue exposed to delay increases from **INR {sim['summary']['revenue_at_risk_before_inr']:,.0f}** to **INR {sim['summary']['revenue_at_risk_after_inr']:,.0f}**.\n"
            + (
                "Newly impacted orders: "
                + ", ".join(f"{o['order_number']} (+{o['after_delay_days']}d)" for o in newly_delayed[:5])
                if newly_delayed
                else "No additional orders shift past CRD under current safety buffers."
            )
        )
        recommended_actions = [
            "Open What-If Simulation Lab to test alternative supplier expediting.",
            "Review pending Purchase Recommendations for exposed raw materials.",
        ]

    # 3. Raw material stock-out / run out first
    elif "run out" in ql or "stock out" in ql or "stockout" in ql or "first" in ql and "material" in ql:
        inv = query_inventory_status(db)
        with_demand = [m for m in inv if m["avg_daily_demand"] > 0]
        top = with_demand[:4] if with_demand else inv[:4]
        source_records = [{"type": "Material", "id": m["material_code"], "sku": m["sku"]} for m in top]
        calculations = {
            m["material_code"]: {
                "physical_available": m["physical_available_qty"],
                "avg_daily_demand": m["avg_daily_demand"],
                "days_remaining": m["days_of_inventory_remaining"],
                "net_availability": m["net_availability_qty"],
            }
            for m in top
        }
        first = top[0]
        grounded = (
            f"**{first['name']} ({first['material_code']})** is projected to run out first in "
            f"**{first['days_of_inventory_remaining']} days** (Physical Available: {first['physical_available_qty']:.0f} {first['unit']}, "
            f"Avg Daily Demand: {first['avg_daily_demand']:.1f} {first['unit']}/day, Net Availability: {first['net_availability_qty']:.0f} {first['unit']}).\n"
            + "Next closest risks: "
            + "; ".join(f"{m['name']} ({m['days_of_inventory_remaining']}d)" for m in top[1:3])
        )
        recommended_actions = [f"Review procurement recommendation for {first['name']} ({first['material_code']})."]

    # 4. Procurement / purchase today
    elif "purchase" in ql or "buy" in ql or "procurement" in ql or "procure" in ql:
        recs = query_procurement_recommendations(db)
        total_cost = sum(r["total_estimated_cost"] for r in recs)
        source_records = [{"type": "PurchaseRecommendation", "id": r["recommendation_code"]} for r in recs[:6]]
        calculations = {"pending_count": len(recs), "total_estimated_cost_inr": round(total_cost, 2)}
        if not recs:
            grounded = "There are currently 0 pending purchase recommendations; all materials are covered above safety stock."
        else:
            lines = [
                f"- **{r['recommendation_code']}**: {r['suggested_qty']:.0f} {r['unit']} of {r['material']} from {r['preferred_supplier']} — **INR {r['total_estimated_cost']:,.0f}** (protects {', '.join(r['related_orders']) or 'safety stock'})"
                for r in recs[:5]
            ]
            grounded = (
                f"Procurement has **{len(recs)} pending recommendation(s)** totaling **INR {total_cost:,.0f}** (human approval required):\n"
                + "\n".join(lines)
            )
            recommended_actions = ["Review and approve/modify recommendations in Purchase Recommendations (AI cannot auto-approve)."]

    # 5. Supplier performance
    elif "supplier" in ql or "vendor" in ql:
        sups = query_supplier_performance(db)
        worst = sorted(sups, key=lambda s: (s["on_time_delivery_rate"], -s["avg_delay_days"]))[:3]
        source_records = [{"type": "Supplier", "id": s["supplier_code"], "name": s["name"]} for s in worst]
        calculations = {s["supplier_code"]: {"otd": s["on_time_delivery_rate"], "avg_delay": s["avg_delay_days"]} for s in worst}
        grounded = (
            f"Lowest-performing supplier by On-Time Delivery is **{worst[0]['name']}** "
            f"(OTD: **{worst[0]['on_time_delivery_rate']:.1f}%**, Avg Delay: **{worst[0]['avg_delay_days']:.1f} days**, "
            f"Reliability: {worst[0]['reliability_score']:.1f}/100).\n"
            + "Other watch-list suppliers: "
            + "; ".join(f"{s['name']} ({s['on_time_delivery_rate']:.1f}% OTD)" for s in worst[1:])
        )
        recommended_actions = ["Use Alternative Supplier Engine in Supplier Intelligence to shift urgent orders."]

    # 6. Orders saved with additional inventory / orders likely to miss CRD
    elif "miss" in ql or "crd" in ql or "saved" in ql or "risk" in ql:
        orders = query_orders_at_risk(db)
        late = [o for o in orders if o["predicted_delay_days"] > 0 or o["risk_level"] in ("RED", "ORANGE")]
        source_records = [{"type": "CustomerOrder", "id": o["order_number"]} for o in late[:6]]
        calculations = {"total_open": len(orders), "at_risk_or_late": len(late)}
        if not late:
            grounded = f"All {len(orders)} open customer orders are currently on track to meet their CRD."
        else:
            lines = [
                f"- **{o['order_number']}** ({o['customer']}): CRD {o['crd']}, Projected {o['projected_ship_date']} (+{o['predicted_delay_days']}d, {o['risk_level']})"
                for o in late[:6]
            ]
            grounded = f"**{len(late)} of {len(orders)} open orders** are at risk or predicted to miss CRD:\n" + "\n".join(lines)
            recommended_actions = ["Prioritize incoming allocations or expedite shortage SKUs for RED orders."]

    # 7. Briefing / default overview
    else:
        brief = generate_role_briefing(db, role_name)
        calculations = brief["metrics"]
        source_records = [{"type": "RoleBriefing", "id": role_name}]
        grounded = f"**{role_name.replace('_', ' ')} Briefing:** {brief['headline']}\n" + "\n".join(
            f"- {item}" for item in brief["focus_items"]
        )
        recommended_actions = brief["focus_items"][:2]

    tool_context = {
        "grounded_summary": grounded,
        "source_records": source_records,
        "calculations": calculations,
    }
    final_answer = provider.synthesize_copilot_response(q, tool_context)

    return {
        "question": q,
        "answer": final_answer,
        "source_records": source_records,
        "calculations": calculations,
        "confidence": confidence,
        "uncertainty_note": uncertainty_note,
        "recommended_actions": recommended_actions,
        "provider": provider.provider_name,
    }
