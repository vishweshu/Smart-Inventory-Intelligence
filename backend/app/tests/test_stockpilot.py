import json
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.tools import AGENT_TOOL_PERMISSIONS
from app.core.database import Base, get_db
from app.engines.alert_engine import evaluate_alerts
from app.engines.allocation_engine import recalculate_allocations
from app.engines.inventory_engine import apply_inventory_mutation, compute_material_snapshot
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import (
    approve_purchase_recommendation,
    generate_purchase_recommendations,
)
from app.engines.supplier_engine import recommend_alternative_suppliers
from app.main import app
from app.models.identity import Role, User, utcnow
from app.models.inventory import Material
from app.models.operations import Alert, DeadLetterEvent
from app.models.orders import CustomerOrder
from app.models.procurement import IncomingShipment, PurchaseOrder, PurchaseRecommendation
from app.services.seed_service import seed_database
from app.streaming.processor import ingest_operational_event, replay_dead_letter_event


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_stockpilot.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    seed_database(db, force=True)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client(db_session):
    def _override_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _login(client: TestClient, username: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": "StockPilot@2026"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


# 1. Net availability calculation (excludes CANCELLED shipments)
def test_net_availability_calculation(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-001").first()
    snap = compute_material_snapshot(db_session, mat)
    expected = round(snap["on_hand_qty"] + snap["confirmed_incoming_qty"] - snap["allocated_qty"], 2)
    assert snap["net_availability_qty"] == expected

    # Add a CANCELLED shipment — must NOT count toward confirmed incoming or net availability
    db_session.add(
        IncomingShipment(
            shipment_number="SHP-CANCEL-TEST",
            supplier_id=mat.primary_supplier_id,
            material_id=mat.id,
            warehouse_id=mat.primary_warehouse_id,
            quantity=500.0,
            status="CANCELLED",
            promised_date=utcnow() + timedelta(days=2),
            expected_arrival_date=utcnow() + timedelta(days=2),
        )
    )
    db_session.flush()
    snap_after = compute_material_snapshot(db_session, mat)
    assert snap_after["confirmed_incoming_qty"] == snap["confirmed_incoming_qty"]
    assert snap_after["net_availability_qty"] == snap["net_availability_qty"]


# 2. Inventory consumption & negative guard
def test_inventory_consumption_and_negative_guard(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-005").first()
    before = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    apply_inventory_mutation(db_session, mat.id, mat.primary_warehouse_id, "CONSUME", 100.0, notes="Test consume")
    after = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    assert after == round(before - 100.0, 2)

    with pytest.raises(ValueError):
        apply_inventory_mutation(db_session, mat.id, mat.primary_warehouse_id, "CONSUME", after + 500.0)


# 3. Duplicate event handling (idempotency)
def test_duplicate_event_handling(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-005").first()
    before = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    ev = {
        "event_id": "EVT-IDEM-999",
        "event_type": "InventoryReceived",
        "entity_id": "MAT-005",
        "source": "wms_test",
        "timestamp": utcnow().isoformat(),
        "payload": {"quantity": 50.0},
    }
    res1 = ingest_operational_event(db_session, ev)
    assert res1["status"] == "PROCESSED"
    mid = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    assert mid == round(before + 50.0, 2)

    res2 = ingest_operational_event(db_session, ev)
    assert res2["status"] == "DUPLICATE"
    after = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    assert after == mid


# 4 & 5. Malformed event handling + DLQ Replay
def test_malformed_event_and_replay(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-005").first()
    before = compute_material_snapshot(db_session, mat)["on_hand_qty"]

    bad_ev = {
        "event_id": "EVT-BAD-777",
        "event_type": "InventoryConsumed",
        "entity_id": "MAT-005",
        "source": "faulty_scanner",
        "timestamp": utcnow().isoformat(),
        "payload": {"quantity": -30},
    }
    res = ingest_operational_event(db_session, bad_ev)
    assert res["status"] == "FAILED"

    dlq = db_session.query(DeadLetterEvent).filter(DeadLetterEvent.event_id == "EVT-BAD-777").first()
    assert dlq is not None
    assert dlq.status == "QUARANTINED"

    corrected = json.loads(dlq.raw_payload)
    corrected["payload"]["quantity"] = 30
    replay_res = replay_dead_letter_event(db_session, dlq.id, corrected_payload=corrected)
    assert replay_res["status"] == "REPLAYED"
    assert dlq.status == "REPLAYED"
    after = compute_material_snapshot(db_session, mat)["on_hand_qty"]
    assert after == round(before - 30.0, 2)


# 6, 7, 8. Order allocation priority, partial allocation, and shortage detection
def test_order_allocation_priority_and_partial_shortage(db_session):
    recalculate_allocations(db_session)
    orders = (
        db_session.query(CustomerOrder)
        .filter(CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK")))
        .order_by(CustomerOrder.priority_rank.asc())
        .all()
    )
    # Priority ranks must strictly follow CRD ascending
    for i in range(len(orders) - 1):
        assert orders[i].crd <= orders[i + 1].crd

    statuses = {o.allocation_status for o in orders}
    assert "FULL" in statuses
    assert ("PARTIAL" in statuses) or ("SHORTAGE" in statuses)


# 9 & 10. CRD risk calculation & projected ship date
def test_crd_risk_and_projected_ship_date(db_session):
    evaluate_all_order_risks(db_session)
    ord_1024 = db_session.query(CustomerOrder).filter(CustomerOrder.order_number == "ORD-1024").first()
    assert ord_1024 is not None
    assert ord_1024.risk_level in ("ORANGE", "RED")
    assert ord_1024.projected_ship_date is not None
    assert ord_1024.predicted_delay_days >= 0
    assert ord_1024.risk_explanation and len(ord_1024.risk_explanation) > 20


# 11. Purchase quantity recommendation & deduplication
def test_purchase_quantity_recommendation(db_session):
    recs_first = generate_purchase_recommendations(db_session)
    count_before = db_session.query(PurchaseRecommendation).count()
    assert count_before > 0
    for r in recs_first:
        assert r.status == "PENDING_APPROVAL"
        assert r.suggested_qty >= r.material.min_order_qty

    # Re-running must not create duplicate recommendations for the same material
    generate_purchase_recommendations(db_session)
    count_after = db_session.query(PurchaseRecommendation).count()
    assert count_after == count_before


# 12. Supplier comparison
def test_supplier_comparison(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-002").first()
    comp = recommend_alternative_suppliers(db_session, mat.id, exclude_supplier_id=mat.primary_supplier_id)
    assert len(comp["options"]) >= 2
    assert comp["recommended"] is not None
    assert comp["recommended"]["supplier_id"] != mat.primary_supplier_id


# 13 & 14. Human approval enforcement & prevention of unauthorized purchase orders
def test_human_approval_enforcement_and_rbac(client, db_session):
    # Verify AI agents have NO PO creation or email sending tools
    for agent_name, tools in AGENT_TOOL_PERMISSIONS.items():
        for t in tools:
            assert "approve" not in t.lower()
            assert "create_po" not in t.lower()
            assert "send_email" not in t.lower()

    rec = db_session.query(PurchaseRecommendation).filter(PurchaseRecommendation.status == "PENDING_APPROVAL").first()
    assert rec is not None

    # Planner cannot approve PO (403 Forbidden)
    planner_token = _login(client, "planner")
    resp_forbidden = client.post(
        f"/api/procurement/recommendations/{rec.id}/approve",
        headers={"Authorization": f"Bearer {planner_token}"},
        json={"comments": "Trying unauthorized approval"},
    )
    assert resp_forbidden.status_code == 403

    # Operations manager cannot approve PO (403 Forbidden)
    ops_token = _login(client, "operations")
    resp_ops = client.post(
        f"/api/procurement/recommendations/{rec.id}/approve",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={"comments": "Unauthorized"},
    )
    assert resp_ops.status_code == 403

    # Procurement Manager CAN approve PO -> creates PurchaseOrder
    proc_token = _login(client, "procurement")
    po_count_before = db_session.query(PurchaseOrder).count()
    resp_ok = client.post(
        f"/api/procurement/recommendations/{rec.id}/approve",
        headers={"Authorization": f"Bearer {proc_token}"},
        json={"comments": "Approved after supplier verification"},
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["po_number"].startswith("PO-")
    assert db_session.query(PurchaseOrder).count() == po_count_before + 1


# 15. Stale feed detection separate from genuine stock shortage
def test_stale_feed_detection(db_session):
    mat = db_session.query(Material).filter(Material.material_code == "MAT-005").first()
    # MAT-005 has healthy stock (4200 units vs 1000 safety stock)
    mat.last_feed_at = utcnow() - timedelta(minutes=180)
    db_session.flush()

    snap = compute_material_snapshot(db_session, mat)
    assert snap["is_feed_stale"] is True
    assert snap["stock_status"] == "HEALTHY"  # Must NOT mark healthy stock as shortage

    evaluate_alerts(db_session)
    stale_alert = (
        db_session.query(Alert)
        .filter(Alert.alert_type == "INVENTORY_FEED_STOPPED", Alert.affected_entity_id == "MAT-005")
        .first()
    )
    assert stale_alert is not None
