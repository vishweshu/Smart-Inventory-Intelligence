from datetime import date, timedelta
from app.models.models import CustomerOrder
from app.services.risk_service import evaluate_order_risk, recalculate_all_order_risks


def test_delivery_risk_and_projected_ship_date(db_session):
    results = recalculate_all_order_risks(db_session, commit=True)
    assert len(results) >= 20

    ord_1005 = next(r for r in results if r["order_code"] == "ORD-1005")
    assert ord_1005["risk_level"] in ("HIGH RISK", "CRITICAL")
    assert ord_1005["days_early_or_late"] < 0
    assert len(ord_1005["timeline"]) == 5

    # Verify projected ship date respects CRD comparison
    ship = date.fromisoformat(ord_1005["projected_ship_date"])
    crd = date.fromisoformat(ord_1005["crd_date"])
    assert (crd - ship).days == ord_1005["days_early_or_late"]
