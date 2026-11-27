from datetime import date, timedelta
import uuid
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
    SupplierDelivery,
    User,
)
from app.services.allocation_service import compare_allocation_scenarios, run_milp_optimized_allocation
from app.services.anomaly_service import detect_demand_anomalies
from app.services.decision_agent_service import run_decision_agent_cycle
from app.services.event_service import ingest_event
from app.services.forecasting_service import forecast_material_and_stockout, run_all_stockout_forecasts
from app.services.risk_service import evaluate_order_risk, predict_all_suppliers_risk


def test_stockout_forecast_and_chronological_validation(db_session):
    results = run_all_stockout_forecasts(db_session, commit=True)
    assert len(results) >= 16
    rm102 = next(r for r in results if r["material_code"] == "RM-102")
    assert rm102["current_net_availability"] == 30.0
    assert rm102["forecast_daily_demand"] > 0
    assert rm102["days_remaining"] is not None
    assert rm102["latest_safe_procurement_date"] is not None
    assert rm102["procurement_urgent"] is True
    assert rm102["is_fallback"] is False
    assert rm102["rmse"] is not None and rm102["mae"] is not None


def test_forecasting_fallback_when_insufficient_history(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "RM-101").first()
    # Delete historical consumption for RM-101 to verify insufficient-data fallback
    from app.models.models import InventoryMovement
    db_session.query(InventoryMovement).filter(
        InventoryMovement.material_id == mat.id,
        InventoryMovement.movement_type == "CONSUMPTION",
    ).delete()
    db_session.commit()

    res = forecast_material_and_stockout(db_session, mat, commit=True)
    assert res["is_fallback"] is True
    assert "Fallback" in res["confidence_label"]


def test_demand_spike_detection_and_affected_orders(db_session):
    anomalies = detect_demand_anomalies(db_session, commit=True)
    codes = [a["material_code"] for a in anomalies]
    assert "RM-102" in codes
    rm102_anom = next(a for a in anomalies if a["material_code"] == "RM-102")
    assert rm102_anom["deviation_pct"] > 35.0
    assert "ORD-1005" in rm102_anom["affected_orders"]


def test_supplier_ml_chronological_and_fallback(db_session):
    res = predict_all_suppliers_risk(db_session, persist_version=True)
    meta = res["model_metadata"]
    assert meta["status"] == "ACTIVE"
    assert meta["training_size"] >= 12
    assert "precision" in meta["metrics"]
    assert "f1" in meta["metrics"]

    # Test single-class fallback safety
    db_session.query(SupplierDelivery).update({"status": "DELIVERED", "delay_days": 0})
    db_session.commit()
    fb = predict_all_suppliers_risk(db_session, persist_version=True)
    assert fb["model_metadata"]["status"] == "FALLBACK"
    assert fb["model_metadata"]["fallback_reason"] is not None


def test_order_latest_safe_procurement_date(db_session):
    ord_1005 = db_session.query(CustomerOrder).filter(CustomerOrder.order_code == "ORD-1005").first()
    risk = evaluate_order_risk(db_session, ord_1005)
    assert risk["latest_safe_procurement_date"] is not None
    assert risk["procurement_deadline_countdown_days"] is not None
    assert len(risk["shortage_materials"]) >= 1


def test_milp_vs_crd_comparison_non_mutating(db_session):
    rm102 = db_session.query(Material).filter(Material.material_code == "RM-102").first()
    alloc_before = rm102.balance.allocated_qty

    comp = compare_allocation_scenarios(db_session)
    assert "crd_first" in comp and "milp_optimized" in comp
    assert comp["milp_optimized"]["solver_status"] == "OPTIMAL"

    # Simulation must not mutate DB
    db_session.refresh(rm102.balance)
    assert rm102.balance.allocated_qty == alloc_before

    sim_milp = run_milp_optimized_allocation(db_session, simulate=True)
    assert sim_milp["total_orders_evaluated"] > 0


def test_event_impact_cascade_and_decision_agent(db_session):
    cycle = run_decision_agent_cycle(db_session, trigger_event_id="test-cycle", run_forecasting=True, commit=True)
    assert cycle["decisions_generated"] >= 1
    assert db_session.query(AgentDecision).count() >= 1
    assert db_session.query(RecommendationEvidence).count() >= 1

    # Ingest MaterialConsumed event and verify event-to-impact cascade
    evt_res = ingest_event(
        db_session,
        event_id=f"EVT-TEST-{uuid.uuid4().hex[:6]}",
        event_type="MaterialConsumed",
        source="WMS-Scanner",
        entity_id="RM-101",
        payload={"quantity": 10},
    )
    assert evt_res["outcome"] == "PROCESSED"


def test_end_to_end_predictive_procurement_lifecycle():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        def _login(email: str, password: str) -> dict:
            resp = client.post("/api/auth/login", json={"email": email, "password": password})
            assert resp.status_code == 200
            return {"Authorization": f"Bearer {resp.json()['access_token']}"}

        planner_hdr = _login("planner@claritystock.ai", "Planner123!")
        proc_hdr = _login("procurement@claritystock.ai", "Procure123!")

        # 1. Run agent cycle to identify RM-102 shortage & generate evidence-backed recommendation
        r_agent = client.post("/api/predictive/agent/run", headers=planner_hdr)
        assert r_agent.status_code == 200

        # 2. Verify evaluation dashboard endpoint
        r_eval = client.get("/api/predictive/evaluation", headers=planner_hdr)
        assert r_eval.status_code == 200
        assert "forecast_metrics" in r_eval.json()
        assert "baseline_vs_intelligent" in r_eval.json()

        # 3. Create proposal, verify unauthorized role cannot approve, then Procurement Manager approves
        mat_resp = client.get("/api/inventory/RM-102", headers=planner_hdr)
        assert mat_resp.status_code == 200
        mat_id = mat_resp.json()["id"]

        r_prop = client.post(
            "/api/proposals",
            json={"material_id": mat_id, "proposed_qty": 80, "reason": "E2E test replenishment"},
            headers=planner_hdr,
        )
        assert r_prop.status_code == 201
        prop_code = r_prop.json()["proposal_code"]

        props = client.get("/api/proposals", headers=proc_hdr).json()
        prop_id = next(p["id"] for p in props if p["proposal_code"] == prop_code)

        # Planner cannot approve
        r_unauth = client.post(
            f"/api/proposals/{prop_id}/decision",
            json={"decision": "Approved", "confirmed": True},
            headers=planner_hdr,
        )
        assert r_unauth.status_code == 403

        # Procurement Manager approves -> PO created
        r_appr = client.post(
            f"/api/proposals/{prop_id}/decision",
            json={"decision": "Approved", "confirmed": True, "comment": "Approved in E2E"},
            headers=proc_hdr,
        )
        assert r_appr.status_code == 200
        assert r_appr.json()["status"] == "Approved"
        assert r_appr.json()["created_po_id"] is not None
