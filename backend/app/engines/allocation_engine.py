from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.identity import utcnow
from app.models.inventory import InventoryBalance, Material
from app.models.orders import CustomerOrder, MaterialAllocation, OrderMaterialRequirement
from app.security.auth import record_audit_log

ACTIVE_ORDER_STATUSES = ("CONFIRMED", "IN_PRODUCTION", "AT_RISK", "PENDING")


def recalculate_allocations(
    db: Session,
    actor_username: str = "allocation_engine",
    actor_role: str = "SYSTEM",
    allow_unlock: bool = False,
) -> Dict[str, Any]:
    """
    Transparent deterministic allocation policy:
      1. Sort open orders by earliest CRD ascending.
      2. Tie-breaker: earliest order_date ascending.
      3. Tie-breaker: order_number ascending.
      4. Respect locked allocations unless explicitly authorized (`allow_unlock=True`).
      5. Never over-allocate physical on-hand inventory.
    """
    orders = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.status.in_(ACTIVE_ORDER_STATUSES))
        .order_by(CustomerOrder.crd.asc(), CustomerOrder.order_date.asc(), CustomerOrder.order_number.asc())
        .all()
    )

    # Compute locked allocations per material & warehouse so confirmed locked reservations are never silently overwritten
    locked_allocs = (
        db.query(MaterialAllocation)
        .filter(MaterialAllocation.is_locked == 1)
        .all()
    )
    if allow_unlock:
        for la in locked_allocs:
            la.is_locked = 0
        locked_allocs = []

    locked_by_order_mat: Dict[tuple, float] = {}
    locked_by_mat: Dict[int, float] = {}
    for la in locked_allocs:
        locked_by_order_mat[(la.order_id, la.material_id)] = (
            locked_by_order_mat.get((la.order_id, la.material_id), 0.0) + la.allocated_qty
        )
        locked_by_mat[la.material_id] = locked_by_mat.get(la.material_id, 0.0) + la.allocated_qty

    # Clear unlocked allocations so we can recompute cleanly
    db.query(MaterialAllocation).filter(MaterialAllocation.is_locked == 0).delete(synchronize_session=False)

    # Track physical on-hand remaining per material across all balances
    balances = db.query(InventoryBalance).all()
    on_hand_by_mat: Dict[int, float] = {}
    primary_wh_by_mat: Dict[int, int] = {}
    for b in balances:
        on_hand_by_mat[b.material_id] = on_hand_by_mat.get(b.material_id, 0.0) + b.on_hand_qty
        if b.material_id not in primary_wh_by_mat:
            primary_wh_by_mat[b.material_id] = b.warehouse_id

    available_pool: Dict[int, float] = {
        mat_id: max(0.0, round(on_hand - locked_by_mat.get(mat_id, 0.0), 2))
        for mat_id, on_hand in on_hand_by_mat.items()
    }
    total_allocated_by_mat: Dict[int, float] = dict(locked_by_mat)

    allocation_rows: List[Dict[str, Any]] = []
    full_count = 0
    partial_count = 0
    shortage_count = 0

    for rank, order in enumerate(orders, start=1):
        order.priority_rank = rank
        reqs = db.query(OrderMaterialRequirement).filter(OrderMaterialRequirement.order_id == order.id).all()
        if not reqs:
            order.allocation_status = "FULL"
            full_count += 1
            continue

        order_fully_covered = True
        order_any_allocated = False

        for req in reqs:
            already_locked = locked_by_order_mat.get((order.id, req.material_id), 0.0)
            remaining_needed = max(0.0, round(req.required_qty - already_locked, 2))
            pool_avail = available_pool.get(req.material_id, 0.0)
            newly_allocated = round(min(remaining_needed, pool_avail), 2)

            if newly_allocated > 0:
                available_pool[req.material_id] = round(pool_avail - newly_allocated, 2)
                total_allocated_by_mat[req.material_id] = round(
                    total_allocated_by_mat.get(req.material_id, 0.0) + newly_allocated, 2
                )
                wh_id = primary_wh_by_mat.get(req.material_id, 1)
                db.add(
                    MaterialAllocation(
                        order_id=order.id,
                        material_id=req.material_id,
                        warehouse_id=wh_id,
                        allocated_qty=newly_allocated,
                        status="RESERVED" if (already_locked + newly_allocated) >= req.required_qty else "PARTIAL",
                        is_locked=0,
                        allocated_by=actor_username,
                    )
                )

            total_for_req = round(already_locked + newly_allocated, 2)
            shortage = round(max(0.0, req.required_qty - total_for_req), 2)
            req.allocated_qty = total_for_req
            req.shortage_qty = shortage

            if total_for_req > 0:
                order_any_allocated = True
            if shortage > 0:
                order_fully_covered = False

            allocation_rows.append(
                {
                    "order_number": order.order_number,
                    "priority_rank": rank,
                    "material_id": req.material_id,
                    "required_qty": req.required_qty,
                    "allocated_qty": total_for_req,
                    "shortage_qty": shortage,
                }
            )

        if order_fully_covered:
            order.allocation_status = "FULL"
            full_count += 1
        elif order_any_allocated:
            order.allocation_status = "PARTIAL"
            partial_count += 1
        else:
            order.allocation_status = "SHORTAGE"
            shortage_count += 1

    # Persist exact allocated_qty onto inventory_balances (never exceeding on_hand_qty)
    for b in balances:
        mat_total_alloc = total_allocated_by_mat.get(b.material_id, 0.0)
        # Assign to primary/matching balance capped by on_hand_qty
        mat_balances = [x for x in balances if x.material_id == b.material_id]
        if len(mat_balances) == 1:
            b.allocated_qty = round(min(b.on_hand_qty, mat_total_alloc), 2)
        else:
            # Distribute proportionally up to on_hand_qty
            if b == mat_balances[0]:
                first_take = min(b.on_hand_qty, mat_total_alloc)
                b.allocated_qty = round(first_take, 2)
            else:
                prev_taken = sum(x.allocated_qty for x in mat_balances if x.id < b.id)
                rem = max(0.0, mat_total_alloc - prev_taken)
                b.allocated_qty = round(min(b.on_hand_qty, rem), 2)
        b.updated_at = utcnow()

    db.flush()
    return {
        "orders_processed": len(orders),
        "full_allocations": full_count,
        "partial_allocations": partial_count,
        "shortage_orders": shortage_count,
        "allocations": allocation_rows,
    }


def lock_order_allocation(
    db: Session,
    order_id: int,
    actor_username: str,
    actor_role: str,
    lock: bool = True,
) -> CustomerOrder:
    order = db.query(CustomerOrder).filter(CustomerOrder.id == order_id).first()
    if not order:
        raise ValueError("Order not found")

    allocs = db.query(MaterialAllocation).filter(MaterialAllocation.order_id == order_id).all()
    for alloc in allocs:
        alloc.is_locked = 1 if lock else 0
        alloc.status = "CONFIRMED_LOCKED" if lock else "RESERVED"
        alloc.updated_at = utcnow()

    record_audit_log(
        db,
        actor_username=actor_username,
        actor_role=actor_role,
        action="LOCK_ALLOCATION" if lock else "UNLOCK_ALLOCATION",
        entity_type="CustomerOrder",
        entity_id=order.order_number,
        details={"allocations_affected": len(allocs), "locked": lock},
    )
    db.flush()
    return order


def simulate_allocation_policy(
    db: Session,
    policy: str = "EARLIEST_CRD",
    prioritize_order_number: Optional[str] = None,
) -> Dict[str, Any]:
    """
    In-memory visual allocation simulator.
    Compares current allocation against alternative policies (EARLIEST_CRD, HIGHEST_VALUE, SHORTEST_LEAD_TIME, CUSTOM_BOOST)
    without mutating live database records.
    """
    orders = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.status.in_(ACTIVE_ORDER_STATUSES))
        .all()
    )

    if policy == "HIGHEST_VALUE":
        sorted_orders = sorted(orders, key=lambda o: (-o.total_value, o.crd, o.order_number))
    elif policy == "SHORTEST_LEAD_TIME":
        sorted_orders = sorted(orders, key=lambda o: (o.production_lead_time_days, o.crd, o.order_number))
    else:
        sorted_orders = sorted(orders, key=lambda o: (o.crd, o.order_date, o.order_number))

    if prioritize_order_number:
        boosted = [o for o in sorted_orders if o.order_number == prioritize_order_number]
        others = [o for o in sorted_orders if o.order_number != prioritize_order_number]
        sorted_orders = boosted + others

    balances = db.query(InventoryBalance).all()
    pool: Dict[int, float] = {}
    for b in balances:
        pool[b.material_id] = round(pool.get(b.material_id, 0.0) + b.on_hand_qty, 2)

    materials = {m.id: m for m in db.query(Material).all()}

    results = []
    at_risk_after = 0
    at_risk_before = sum(1 for o in orders if o.risk_level in ("ORANGE", "RED"))

    for rank, o in enumerate(sorted_orders, start=1):
        reqs = db.query(OrderMaterialRequirement).filter(OrderMaterialRequirement.order_id == o.id).all()
        shortage_items = []
        fully_covered = True
        any_covered = False

        for req in reqs:
            avail = pool.get(req.material_id, 0.0)
            take = round(min(req.required_qty, avail), 2)
            pool[req.material_id] = round(avail - take, 2)
            short = round(max(0.0, req.required_qty - take), 2)
            if take > 0:
                any_covered = True
            if short > 0:
                fully_covered = False
                mat = materials.get(req.material_id)
                shortage_items.append(f"{mat.name if mat else req.material_id} (-{short})")

        sim_status = "FULL" if fully_covered else ("PARTIAL" if any_covered else "SHORTAGE")
        sim_risk = "GREEN" if fully_covered else ("RED" if o.predicted_delay_days > 0 or not any_covered else "ORANGE")
        if sim_risk in ("ORANGE", "RED"):
            at_risk_after += 1

        results.append(
            {
                "order_number": o.order_number,
                "customer_name": o.customer.name if o.customer else "",
                "crd": o.crd.isoformat(),
                "total_value": o.total_value,
                "current_rank": o.priority_rank,
                "simulated_rank": rank,
                "current_status": o.allocation_status,
                "simulated_status": sim_status,
                "current_risk": o.risk_level,
                "simulated_risk": sim_risk,
                "shortages": shortage_items,
            }
        )

    return {
        "policy": policy,
        "prioritize_order_number": prioritize_order_number,
        "at_risk_before": at_risk_before,
        "at_risk_after": at_risk_after,
        "orders": results,
    }
