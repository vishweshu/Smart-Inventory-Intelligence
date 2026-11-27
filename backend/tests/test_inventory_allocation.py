from app.models.models import CustomerOrder, Material
from app.services.allocation_service import run_allocation
from app.services.inventory_service import (
    classify_inventory_status,
    compute_net_availability,
    get_material_detail,
)


def test_net_availability_formula_excludes_unconfirmed_po():
    # On-hand 100 + Confirmed Incoming 50 - Allocated 120 = 30
    assert compute_net_availability(100, 50, 120) == 30.0
    assert classify_inventory_status(100, 50, 30.0, safety_stock=40, reorder_point=80) == "Critical"
    assert classify_inventory_status(0, 0, 0.0, safety_stock=40, reorder_point=80) == "Out of Stock"


def test_rm102_seeded_shortage_scenario(db_session):
    rm102 = get_material_detail(db_session, "RM-102")
    assert rm102 is not None
    assert rm102["on_hand_qty"] == 100.0
    assert rm102["confirmed_incoming_qty"] == 50.0
    assert rm102["unconfirmed_po_qty"] == 25.0  # excluded from net availability
    assert rm102["allocated_qty"] == 120.0
    assert rm102["net_availability"] == 30.0
    assert rm102["projected_shortage_qty"] == 30.0


def test_allocation_deterministic_and_no_double_allocation(db_session):
    sim1 = run_allocation(db_session, simulate=True)
    sim2 = run_allocation(db_session, simulate=True)
    assert sim1["allocations"] == sim2["allocations"]

    # Ensure total allocated per material never exceeds on_hand + confirmed_incoming pool
    for m_comp in sim1["material_comparison"]:
        assert m_comp["allocated_after"] <= m_comp["pool_total"] + 1e-6

    # Ensure cancelled orders are excluded
    cancelled = db_session.query(CustomerOrder).filter(CustomerOrder.status == "Cancelled").first()
    assert all(row["order_code"] != cancelled.order_code for row in sim1["allocations"])
