import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    AIRecommendation,
    AgentDecision,
    Alert,
    CustomerOrder,
    DemandAnomaly,
    Material,
    PurchaseOrder,
    PurchaseOrderProposal,
    RecommendationEvidence,
    StockoutPrediction,
)
from app.services.anomaly_service import detect_demand_anomalies
from app.services.forecasting_service import run_all_stockout_forecasts
from app.services.inventory_service import list_materials
from app.services.problem_solving_service import calculate_material_shortage, generate_recommendation_simulation
from app.services.risk_service import predict_all_suppliers_risk, recalculate_all_order_risks


def run_decision_agent_cycle(
    db: Session,
    trigger_event_id: Optional[str] = None,
    run_forecasting: bool = True,
    commit: bool = True,
) -> Dict[str, Any]:
    """Autonomous Background Operational Decision Agent (non-chatbot).
    Evaluates inventory, stock-out forecasts, demand spikes, supplier delays,
    CRD risks, and latest safe procurement deadlines to produce evidence-backed
    decisions and recommendations requiring human approval.
    """
    cycle_id = f"CYC-{uuid.uuid4().hex[:8].upper()}"
    today = date.today()

    if run_forecasting:
        run_all_stockout_forecasts(db, commit=False)
        detect_demand_anomalies(db, commit=False)
        recalculate_all_order_risks(db, commit=False)
        db.flush()

    supplier_risk = predict_all_suppliers_risk(db, persist_version=True)
    sup_map = {s["supplier_id"]: s for s in supplier_risk["suppliers"]}

    stockouts = (
        db.query(StockoutPrediction)
        .options(joinedload(StockoutPrediction.material).joinedload(Material.supplier))
        .all()
    )
    anomalies = db.query(DemandAnomaly).filter(DemandAnomaly.status == "OPEN").all()
    anom_by_mat = {a.material_id: a for a in anomalies}

    decisions_created: List[Dict[str, Any]] = []
    recs_created: List[Dict[str, Any]] = []
    alerts_created = 0

    for sp in stockouts:
        mat = sp.material
        if not mat:
            continue
        is_risky = sp.risk_level in ("CRITICAL", "HIGH") or sp.procurement_urgent or (mat.id in anom_by_mat)
        if not is_risky:
            # Auto-resolve stock-shortage alerts if net availability is now healthy and no urgent shortage
            open_alerts = (
                db.query(Alert)
                .filter(
                    Alert.related_entity_id == mat.material_code,
                    Alert.alert_type.in_(["Predicted Stock-Out", "Critical Stock Shortage"]),
                    Alert.status != "RESOLVED",
                )
                .all()
            )
            for al in open_alerts:
                al.status = "RESOLVED"
                al.resolved_at = datetime.now(timezone.utc)
                al.resolution_note = "Auto-resolved by Decision Agent: net availability and stock-out horizon normalized."
            continue

        shortage_info = calculate_material_shortage(db, mat.material_code)
        calc = shortage_info["calculation"]
        demand_info = shortage_info["demand"]
        inv_info = shortage_info["inventory"]
        affected_orders = [o["order_code"] for o in demand_info["affected_orders"] if o["shortage_qty"] > 0]
        rec_qty = max(calc["recommended_purchase_qty"], sp.expected_shortage_qty)
        sup_info = sup_map.get(mat.supplier_id, {})
        expected_del = today + timedelta(days=int(round(mat.lead_time_days + (sup_info.get("expected_delay_days") or 0))))

        risk_factors: List[str] = []
        if sp.days_remaining is not None and sp.days_remaining <= sp.supplier_lead_time_days:
            risk_factors.append(
                f"Estimated stock-out in {sp.days_remaining}d <= {sp.supplier_lead_time_days}d supplier lead time."
            )
        if demand_info["total_unallocated_demand"] > max(0.0, sp.current_net_availability):
            risk_factors.append(
                f"Unallocated order demand ({demand_info['total_unallocated_demand']:g} {mat.unit}) exceeds net availability ({sp.current_net_availability:g})."
            )
        if mat.id in anom_by_mat:
            a = anom_by_mat[mat.id]
            risk_factors.append(f"Active demand spike (+{a.deviation_pct:g}% vs baseline).")
        if sup_info.get("delay_probability") and sup_info["delay_probability"] >= 0.45:
            risk_factors.append(
                f"Supplier {mat.supplier.name} has {round(sup_info['delay_probability']*100)}% delay probability."
            )

        # Deduplicate proactive stock-out alert
        if sp.risk_level in ("CRITICAL", "HIGH"):
            existing_alert = (
                db.query(Alert)
                .filter(
                    Alert.alert_type == "Predicted Stock-Out",
                    Alert.related_entity_id == mat.material_code,
                    Alert.status != "RESOLVED",
                )
                .first()
            )
            if not existing_alert:
                db.add(
                    Alert(
                        alert_code=f"ALT-{uuid.uuid4().hex[:6].upper()}",
                        alert_type="Predicted Stock-Out",
                        severity="CRITICAL" if sp.risk_level == "CRITICAL" else "HIGH",
                        title=f"Predicted stock-out for {mat.material_code} ({sp.days_remaining}d remaining)",
                        description=" ".join(risk_factors) or f"Net availability {sp.current_net_availability:g} {mat.unit}.",
                        related_entity_type="MATERIAL",
                        related_entity_id=mat.material_code,
                        root_cause=f"Forecast daily demand {sp.forecast_daily_demand:g}/day vs net avail {sp.current_net_availability:g}.",
                        recommended_response=f"Review and approve replenishment of {rec_qty:g} {mat.unit} (latest safe date: {sp.latest_safe_procurement_date}).",
                        target_roles=["INVENTORY_PLANNER", "PROCUREMENT_MANAGER"],
                        source="decision-agent",
                        status="OPEN",
                    )
                )
                alerts_created += 1

        # Create/update AgentDecision
        dec_code = f"DEC-{uuid.uuid4().hex[:6].upper()}"
        summary = (
            f"{mat.material_code} ({mat.name}): {sp.risk_level} stock-out risk "
            f"({sp.days_remaining}d left). Recommend {rec_qty:g} {mat.unit} replenishment."
        )
        evidence_payload = {
            "trigger_event_id": trigger_event_id or "scheduled-cycle",
            "material_code": mat.material_code,
            "current_net_availability": sp.current_net_availability,
            "forecast_daily_demand": sp.forecast_daily_demand,
            "days_remaining": sp.days_remaining,
            "expected_stockout_date": sp.expected_stockout_date.isoformat() if sp.expected_stockout_date else None,
            "latest_safe_procurement_date": sp.latest_safe_procurement_date.isoformat() if sp.latest_safe_procurement_date else None,
            "expected_shortage_qty": sp.expected_shortage_qty,
            "recommended_purchase_qty": rec_qty,
            "affected_orders": affected_orders,
            "risk_factors": risk_factors,
        }
        sim_impact = {
            "projected_net_after_receipt": round(sp.current_net_availability + rec_qty, 2),
            "estimated_cost": round(rec_qty * mat.unit_cost, 2),
            "orders_protected": len(affected_orders),
        }
        dec = AgentDecision(
            decision_code=dec_code,
            cycle_id=cycle_id,
            trigger_event_id=trigger_event_id,
            decision_type="REPLENISHMENT_RECOMMENDATION",
            severity=sp.risk_level if sp.risk_level in ("CRITICAL", "HIGH", "MEDIUM", "LOW") else "MEDIUM",
            material_id=mat.id,
            summary=summary,
            evidence=evidence_payload,
            simulated_impact=sim_impact,
            status="RECOMMENDED",
        )
        db.add(dec)
        decisions_created.append({"decision_code": dec_code, "material_code": mat.material_code, "severity": dec.severity})

        # Create deduplicated AIRecommendation + RecommendationEvidence if no OPEN/SIMULATED rec exists for this material
        existing_rec = (
            db.query(AIRecommendation)
            .filter(
                AIRecommendation.status.in_(["OPEN", "SIMULATED"]),
                AIRecommendation.title.ilike(f"%{mat.material_code}%"),
            )
            .first()
        )
        if not existing_rec and rec_qty > 0:
            rec_code = f"REC-{uuid.uuid4().hex[:6].upper()}"
            rec = AIRecommendation(
                recommendation_code=rec_code,
                category="Reorder Material",
                priority="CRITICAL" if sp.risk_level == "CRITICAL" else "HIGH",
                title=f"Replenish {mat.material_code} ({mat.name}) — {rec_qty:g} {mat.unit}",
                problem_description=" ".join(risk_factors) or f"Net availability {sp.current_net_availability:g} below safe threshold.",
                supporting_evidence=evidence_payload,
                suggested_action=f"Create Purchase Order Proposal for {rec_qty:g} {mat.unit} of {mat.material_code} from {mat.supplier.name if mat.supplier else 'assigned supplier'} (human approval required).",
                expected_impact=f"Covers {len(affected_orders)} at-risk order(s) and restores {mat.safety_stock:g} {mat.unit} safety stock.",
                uncertainty_score=12,
                related_records=[mat.material_code] + affected_orders[:4],
                action_payload={"material_code": mat.material_code, "proposed_qty": rec_qty},
                status="OPEN",
            )
            db.add(rec)
            db.flush()
            db.add(
                RecommendationEvidence(
                    recommendation_id=rec.id,
                    triggering_event=trigger_event_id or "scheduled-monitoring-cycle",
                    affected_material=mat.material_code,
                    affected_orders=affected_orders,
                    current_stock=inv_info["on_hand"],
                    net_availability=sp.current_net_availability,
                    shortage_qty=rec_qty,
                    forecasted_stockout_date=sp.expected_stockout_date,
                    supplier_lead_time=mat.lead_time_days,
                    expected_delivery_date=expected_del,
                    latest_safe_procurement_date=sp.latest_safe_procurement_date,
                    risk_factors=risk_factors,
                    supporting_calculations=calc,
                    approval_required=True,
                )
            )
            recs_created.append({"recommendation_code": rec_code, "material_code": mat.material_code, "proposed_qty": rec_qty})

    # Also check orders approaching Latest Safe Procurement Date (countdown <= 2 days)
    orders = db.query(CustomerOrder).filter(CustomerOrder.status.notin_(["Cancelled", "Shipped"])).all()
    for o in orders:
        if o.latest_safe_procurement_date and o.allocation_status != "Fully Allocated":
            countdown = (o.latest_safe_procurement_date - today).days
            if countdown <= 2:
                existing_al = (
                    db.query(Alert)
                    .filter(
                        Alert.alert_type == "Latest Safe Procurement Deadline",
                        Alert.related_entity_id == o.order_code,
                        Alert.status != "RESOLVED",
                    )
                    .first()
                )
                if not existing_al:
                    db.add(
                        Alert(
                            alert_code=f"ALT-{uuid.uuid4().hex[:6].upper()}",
                            alert_type="Latest Safe Procurement Deadline",
                            severity="CRITICAL" if countdown < 0 else "HIGH",
                            title=f"Procurement deadline {'OVERDUE' if countdown < 0 else f'in {countdown}d'} for {o.order_code}",
                            description=f"Order {o.order_code} ({o.customer_name}) latest safe procurement date is {o.latest_safe_procurement_date.isoformat()} to meet CRD {o.crd_date.isoformat()}.",
                            related_entity_type="ORDER",
                            related_entity_id=o.order_code,
                            root_cause=f"Order allocation is {o.allocation_status} and procurement window closes in {countdown} day(s).",
                            recommended_response="Approve pending PO proposals or expedite supplier lead time immediately.",
                            target_roles=["PROCUREMENT_MANAGER", "OPERATIONS_MANAGER", "INVENTORY_PLANNER"],
                            source="decision-agent",
                            status="OPEN",
                        )
                    )
                    alerts_created += 1

    if commit:
        db.commit()

    return {
        "cycle_id": cycle_id,
        "trigger_event_id": trigger_event_id or "manual-or-scheduled",
        "materials_evaluated": len(stockouts),
        "anomalies_open": len(anomalies),
        "decisions_generated": len(decisions_created),
        "recommendations_created": len(recs_created),
        "alerts_created": alerts_created,
        "decisions": decisions_created,
        "recommendations": recs_created,
    }
