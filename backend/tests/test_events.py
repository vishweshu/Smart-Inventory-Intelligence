from app.models.models import Event, Material
from app.services.event_service import get_feed_health, ingest_event, replay_event


def test_duplicate_event_idempotency(db_session):
    before = db_session.query(Material).filter(Material.material_code == "RM-102").first().balance.on_hand_qty

    r1 = ingest_event(
        db_session,
        event_id="TEST-EVT-DUP-1",
        event_type="InventoryReceived",
        source="WMS-Scanner",
        entity_id="RM-102",
        payload={"quantity": 25},
    )
    assert r1["outcome"] == "PROCESSED"

    r2 = ingest_event(
        db_session,
        event_id="TEST-EVT-DUP-1",
        event_type="InventoryReceived",
        source="WMS-Scanner",
        entity_id="RM-102",
        payload={"quantity": 25},
    )
    assert r2["outcome"] == "DUPLICATE"
    assert r2["idempotent"] is True

    after = db_session.query(Material).filter(Material.material_code == "RM-102").first().balance.on_hand_qty
    assert after == before + 25.0


def test_malformed_event_and_replay(db_session):
    bad = ingest_event(
        db_session,
        event_id="TEST-EVT-BAD-1",
        event_type="InventoryReceived",
        source="WMS-Scanner",
        entity_id="RM-102",
        payload={"quantity": -5},
    )
    assert bad["outcome"] == "DEAD_LETTER"

    # Fix payload and replay
    evt = db_session.query(Event).filter(Event.event_id == "TEST-EVT-BAD-1").first()
    evt.payload = {"quantity": 10}
    db_session.commit()

    rep = replay_event(db_session, "TEST-EVT-BAD-1")
    assert rep["outcome"] == "REPLAYED"

    # Replaying an already processed event must remain idempotent
    rep2 = replay_event(db_session, "TEST-EVT-BAD-1")
    assert rep2["outcome"] == "DUPLICATE"


def test_feed_health_monitoring(db_session):
    health = get_feed_health(db_session)
    assert health["summary"]["total_events"] >= 5
    sources = {f["source"]: f for f in health["feeds"]}
    assert "WMS-Scanner" in sources
    assert sources["Supplier-EDI"]["status"] in ("Delayed", "Degraded", "Offline", "Healthy")
