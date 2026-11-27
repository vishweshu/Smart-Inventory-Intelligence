from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.models import (
    AIRecommendation,
    AgentDecision,
    Alert,
    CustomerOrder,
    DemandAnomaly,
    DemandForecast,
    Event,
    EventProcessingLog,
    ForecastEvaluation,
    MLModelVersion,
    Material,
    PurchaseOrderProposal,
    RecommendationEvidence,
    StockoutPrediction,
    User,
)
from app.services.allocation_service import compare_allocation_scenarios, run_milp_optimized_allocation
from app.services.anomaly_service import detect_demand_anomalies
from app.services.audit_service import record_audit_log
from app.services.decision_agent_service import run_decision_agent_cycle
from app.services.forecasting_service import (
    forecast_material_and_stockout,
    get_daily_consumption_series,
    run_all_stockout_forecasts,
)
from app.services.risk_service import predict_all_suppliers_risk

router = APIRouter(prefix="/api/predictive", tags=["predictive-intelligence"])


@router.get("/stockouts")
def list_stockout_predictions(
    risk_level: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preds = (
        db.query(StockoutPrediction)
        .options(joinedload(StockoutPrediction.material).joinedload(Material.supplier))
        .all()
    )
    if not preds:
        run_all_stockout_forecasts(db, commit=True)
        preds = (
            db.query(StockoutPrediction)
            .options(joinedload(StockoutPrediction.material).joinedload(Material.supplier))
            .all()
        )
    out = []
    for p in preds:
        if risk_level and risk_level != "ALL" and p.risk_level != risk_level:
            continue
        m = p.material
        out.append(
            {
                "material_id": p.material_id,
                "material_code": m.material_code if m else "",
                "material_name": m.name if m else "",
                "category": m.category if m else "",
                "unit": m.unit if m else "units",
                "supplier_name": m.supplier.name if (m and m.supplier) else "",
                "current_net_availability": p.current_net_availability,
                "forecast_daily_demand": p.forecast_daily_demand,
                "days_remaining": p.days_remaining,
                "expected_stockout_date": p.expected_stockout_date.isoformat() if p.expected_stockout_date else None,
                "supplier_lead_time_days": p.supplier_lead_time_days,
                "latest_safe_procurement_date": p.latest_safe_procurement_date.isoformat() if p.latest_safe_procurement_date else None,
                "expected_shortage_qty": p.expected_shortage_qty,
                "safety_stock": p.safety_stock,
                "risk_level": p.risk_level,
                "procurement_urgent": p.procurement_urgent,
                "confidence_label": p.confidence_label,
                "assumptions": p.assumptions,
                "updated_at": p.updated_at,
            }
        )
    out.sort(key=lambda r: (r["days_remaining"] if r["days_remaining"] is not None else 9999))
    return out


@router.post("/stockouts/refresh")
def refresh_stockouts(
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = run_all_stockout_forecasts(db, commit=True)
    record_audit_log(db, action="STOCKOUT_FORECAST_REFRESH", entity_type="StockoutPrediction", details={"count": len(res)}, user=user)
    db.commit()
    return {"refreshed": len(res), "items": res}


@router.get("/forecasts/{material_code}")
def get_material_forecast_detail(
    material_code: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mat = db.query(Material).filter(Material.material_code == material_code.upper()).first()
    if not mat:
        raise HTTPException(status_code=404, detail="Material not found.")

    forecasts = (
        db.query(DemandForecast)
        .filter(DemandForecast.material_id == mat.id)
        .order_by(DemandForecast.forecast_date.asc())
        .all()
    )
    if not forecasts:
        forecast_material_and_stockout(db, mat, commit=True)
        forecasts = (
            db.query(DemandForecast)
            .filter(DemandForecast.material_id == mat.id)
            .order_by(DemandForecast.forecast_date.asc())
            .all()
        )

    history = get_daily_consumption_series(db, mat.id, lookback_days=30)
    evals = (
        db.query(ForecastEvaluation)
        .filter(ForecastEvaluation.material_id == mat.id)
        .order_by(ForecastEvaluation.created_at.desc())
        .limit(3)
        .all()
    )
    stockout = db.query(StockoutPrediction).filter(StockoutPrediction.material_id == mat.id).first()

    return {
        "material_code": mat.material_code,
        "material_name": mat.name,
        "unit": mat.unit,
        "historical_series": [{"date": d.isoformat(), "actual_qty": round(q, 2), "type": "historical"} for d, q in history],
        "forecast_series": [
            {
                "date": f.forecast_date.isoformat(),
                "forecast_qty": f.forecast_daily_demand,
                "lower": f.confidence_lower,
                "upper": f.confidence_upper,
                "model_name": f.model_name,
                "is_fallback": f.is_fallback,
                "type": "forecast",
            }
            for f in forecasts
        ],
        "model_evaluations": [
            {
                "model_name": e.model_name,
                "mae": e.mae,
                "rmse": e.rmse,
                "mape": e.mape,
                "holdout_days": e.holdout_days,
                "is_best_model": e.is_best_model,
            }
            for e in evals
        ],
        "stockout_prediction": {
            "days_remaining": stockout.days_remaining if stockout else None,
            "expected_stockout_date": stockout.expected_stockout_date.isoformat() if (stockout and stockout.expected_stockout_date) else None,
            "latest_safe_procurement_date": stockout.latest_safe_procurement_date.isoformat() if (stockout and stockout.latest_safe_procurement_date) else None,
            "risk_level": stockout.risk_level if stockout else None,
            "confidence_label": stockout.confidence_label if stockout else None,
            "assumptions": stockout.assumptions if stockout else [],
        },
    }


@router.get("/anomalies")
def list_anomalies(
    status: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(DemandAnomaly).options(joinedload(DemandAnomaly.material))
    if status and status != "ALL":
        query = query.filter(DemandAnomaly.status == status)
    rows = query.order_by(DemandAnomaly.detected_at.desc()).all()
    return [
        {
            "id": a.id,
            "anomaly_code": a.anomaly_code,
            "material_code": a.material.material_code if a.material else "",
            "material_name": a.material.name if a.material else "",
            "unit": a.material.unit if a.material else "units",
            "detection_method": a.detection_method,
            "severity": a.severity,
            "baseline_daily_demand": a.baseline_daily_demand,
            "observed_daily_demand": a.observed_daily_demand,
            "deviation_pct": a.deviation_pct,
            "z_score": a.z_score,
            "affected_orders": a.affected_orders,
            "status": a.status,
            "description": a.description,
            "detected_at": a.detected_at,
        }
        for a in rows
    ]


@router.post("/anomalies/scan")
def scan_anomalies(
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = detect_demand_anomalies(db, commit=True)
    record_audit_log(db, action="DEMAND_ANOMALY_SCAN", entity_type="DemandAnomaly", details={"detected": len(res)}, user=user)
    db.commit()
    return {"detected_count": len(res), "anomalies": res}


@router.get("/supplier-risk")
def get_supplier_risk(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return predict_all_suppliers_risk(db, persist_version=False)


@router.get("/allocation/compare")
def compare_allocations(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compare_allocation_scenarios(db)


class MilpRunBody(BaseModel):
    simulate: bool = True


@router.post("/allocation/milp")
def run_milp_allocation(
    body: MilpRunBody,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = run_milp_optimized_allocation(db, simulate=body.simulate, actor=user.email)
    if not body.simulate:
        record_audit_log(db, action="MILP_ALLOCATION_EXECUTED", entity_type="Allocation", details={"fully_allocated": res["fully_allocated_orders"]}, user=user)
        db.commit()
    return res


@router.get("/agent/decisions")
def list_agent_decisions(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    decisions = (
        db.query(AgentDecision)
        .options(joinedload(AgentDecision.material), joinedload(AgentDecision.order))
        .order_by(AgentDecision.created_at.desc())
        .limit(50)
        .all()
    )
    evidences = (
        db.query(RecommendationEvidence)
        .options(joinedload(RecommendationEvidence.recommendation))
        .order_by(RecommendationEvidence.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "decisions": [
            {
                "id": d.id,
                "decision_code": d.decision_code,
                "cycle_id": d.cycle_id,
                "trigger_event_id": d.trigger_event_id,
                "decision_type": d.decision_type,
                "severity": d.severity,
                "material_code": d.material.material_code if d.material else None,
                "order_code": d.order.order_code if d.order else None,
                "summary": d.summary,
                "evidence": d.evidence,
                "simulated_impact": d.simulated_impact,
                "status": d.status,
                "created_at": d.created_at,
            }
            for d in decisions
        ],
        "recommendation_evidence": [
            {
                "recommendation_id": e.recommendation_id,
                "recommendation_code": e.recommendation.recommendation_code if e.recommendation else None,
                "title": e.recommendation.title if e.recommendation else None,
                "status": e.recommendation.status if e.recommendation else None,
                "triggering_event": e.triggering_event,
                "affected_material": e.affected_material,
                "affected_orders": e.affected_orders,
                "current_stock": e.current_stock,
                "net_availability": e.net_availability,
                "shortage_qty": e.shortage_qty,
                "forecasted_stockout_date": e.forecasted_stockout_date.isoformat() if e.forecasted_stockout_date else None,
                "supplier_lead_time": e.supplier_lead_time,
                "expected_delivery_date": e.expected_delivery_date.isoformat() if e.expected_delivery_date else None,
                "latest_safe_procurement_date": e.latest_safe_procurement_date.isoformat() if e.latest_safe_procurement_date else None,
                "risk_factors": e.risk_factors,
                "approval_required": e.approval_required,
            }
            for e in evidences
        ],
    }


@router.post("/agent/run")
def trigger_agent_cycle(
    user: User = Depends(require_roles("INVENTORY_PLANNER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    res = run_decision_agent_cycle(db, trigger_event_id=f"manual-{user.email}", run_forecasting=True, commit=True)
    record_audit_log(db, action="AGENT_CYCLE_TRIGGERED", entity_type="AgentDecision", details={"cycle_id": res["cycle_id"]}, user=user)
    db.commit()
    return res


@router.get("/evaluation")
def get_measurable_outcomes(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Module 16: Measurable Hackathon Outcomes & Baseline vs Intelligent System Comparison."""
    best_evals = db.query(ForecastEvaluation).filter(ForecastEvaluation.is_best_model.is_(True)).all()
    avg_mae = round(sum(e.mae for e in best_evals) / len(best_evals), 3) if best_evals else None
    avg_rmse = round(sum(e.rmse for e in best_evals) / len(best_evals), 3) if best_evals else None

    sup_model = (
        db.query(MLModelVersion)
        .filter(MLModelVersion.model_name == "supplier-delay-classifier", MLModelVersion.is_active.is_(True))
        .first()
    )

    total_logs = db.query(EventProcessingLog).count()
    dup_logs = db.query(EventProcessingLog).filter(EventProcessingLog.outcome == "DUPLICATE").count()
    replayed_logs = db.query(EventProcessingLog).filter(EventProcessingLog.outcome == "REPLAYED").count()
    dlq_events = db.query(Event).filter(Event.status == "DEAD_LETTER").count()

    orders = db.query(CustomerOrder).filter(CustomerOrder.status != "Cancelled").all()
    total_orders = len(orders)
    on_track_orders = sum(1 for o in orders if o.risk_level in ("ON TRACK", "LOW RISK"))
    projected_late = sum(1 for o in orders if o.risk_level in ("HIGH RISK", "CRITICAL"))
    projected_otd = round((on_track_orders / total_orders) * 100.0, 1) if total_orders > 0 else 0.0

    stockouts = db.query(StockoutPrediction).all()
    urgent_stockouts = sum(1 for s in stockouts if s.procurement_urgent)
    anomalies_open = db.query(DemandAnomaly).filter(DemandAnomaly.status == "OPEN").count()
    resolved_recs = db.query(AIRecommendation).filter(AIRecommendation.status == "RESOLVED").count()
    pending_props = db.query(PurchaseOrderProposal).filter(PurchaseOrderProposal.status == "Pending Approval").count()

    # Baseline vs Intelligent System Comparison (measured from current DB state)
    # Baseline = passive static safety-stock check (only flags when on_hand <= safety_stock, no lead-time or allocation awareness)
    materials = db.query(Material).options(joinedload(Material.balance)).all()
    baseline_flagged = sum(1 for m in materials if m.balance and m.balance.on_hand_qty <= m.safety_stock)
    intelligent_flagged = sum(1 for s in stockouts if s.risk_level in ("CRITICAL", "HIGH") or s.procurement_urgent)

    return {
        "forecast_metrics": {
            "evaluated_materials": len(best_evals),
            "avg_mae": avg_mae,
            "avg_rmse": avg_rmse,
        },
        "supplier_ml_metrics": {
            "model_name": sup_model.model_name if sup_model else "not-trained",
            "version": sup_model.version if sup_model else "-",
            "status": sup_model.status if sup_model else "FALLBACK",
            "training_size": sup_model.training_size if sup_model else 0,
            "metrics": sup_model.metrics if sup_model else {},
        },
        "event_reliability": {
            "total_event_logs": total_logs,
            "duplicates_blocked": dup_logs,
            "duplicate_rejection_rate_pct": round((dup_logs / total_logs) * 100.0, 1) if total_logs > 0 else 0.0,
            "events_replayed": replayed_logs,
            "dead_letter_queue_count": dlq_events,
        },
        "operational_outcomes": {
            "total_active_orders": total_orders,
            "projected_on_time_delivery_pct": projected_otd,
            "projected_late_orders": projected_late,
            "urgent_stockout_materials": urgent_stockouts,
            "open_demand_anomalies": anomalies_open,
            "risks_resolved": resolved_recs,
            "pending_procurement_approvals": pending_props,
        },
        "baseline_vs_intelligent": [
            {
                "dimension": "Shortage & Stock-Out Detection",
                "baseline_system": f"Reactive on-hand <= safety stock only ({baseline_flagged} material(s) flagged)",
                "claritystock_2_0": f"Predictive net-avail + lead-time + forecast horizon ({intelligent_flagged} material(s) flagged early)",
            },
            {
                "dimension": "Allocation Policy",
                "baseline_system": "Static manual FIFO / unranked",
                "claritystock_2_0": "Deterministic CRD-first + optional MILP optimizer with zero double-allocation",
            },
            {
                "dimension": "Event & Feed Reliability",
                "baseline_system": "Unchecked webhook writes (risk of double-counting)",
                "claritystock_2_0": f"Idempotent event_id gate ({dup_logs} duplicate(s) blocked) + DLQ ({dlq_events} quarantined)",
            },
            {
                "dimension": "Procurement Control",
                "baseline_system": "Manual spreadsheet POs or unguarded automation",
                "claritystock_2_0": "Evidence-backed proposals with strict human approval lifecycle",
            },
        ],
    }
