from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    Allocation,
    CustomerOrder,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    SystemSetting,
)

DEFAULT_ALLOCATION_POLICY = {
    "policy_name": "CRD-First Deterministic Allocation",
    "version": "default-crd-priority-ts",
    "exclude_statuses": ["Cancelled", "Shipped"],
    "include_confirmed_incoming": True,
    "sort_keys": ["crd_date", "priority_rank", "order_created_at"],
    "tie_breaker": "customer_priority_then_created_at",
}


def get_allocation_policy(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "allocation_policy").first()
    if setting and isinstance(setting.value, dict):
        return {**DEFAULT_ALLOCATION_POLICY, **setting.value}
    return dict(DEFAULT_ALLOCATION_POLICY)


def _rank_orders(orders: List[CustomerOrder], policy: Dict[str, Any]) -> List[CustomerOrder]:
    sort_keys = policy.get("sort_keys", ["crd_date", "priority_rank", "order_created_at"])

    def key_fn(order: CustomerOrder):
        parts = []
        for k in sort_keys:
            if k == "crd_date":
                parts.append(order.crd_date)
            elif k == "priority_rank":
                parts.append(order.priority_rank)
            elif k == "order_created_at":
                parts.append(order.order_created_at)
            elif k == "customer_tier":
                tier_map = {"STRATEGIC": 1, "ENTERPRISE": 2, "STANDARD": 3}
                parts.append(tier_map.get(order.customer_tier, 3))
        parts.append(order.id)
        return tuple(parts)

    return sorted(orders, key=key_fn)


def run_allocation(
    db: Session,
    simulate: bool = True,
    policy_override: Optional[Dict[str, Any]] = None,
    actor: str = "system",
) -> Dict[str, Any]:
    """Deterministic material allocation engine.
    - Excludes Cancelled / Shipped orders.
    - Ranks active orders by CRD -> customer priority -> creation timestamp (configurable).
    - Allocates from On-hand (+ Confirmed Incoming if enabled) without double-allocating.
    - Supports simulate=True (non-mutating before/after preview) and simulate=False (atomic commit).
    """
    policy = {**get_allocation_policy(db), **(policy_override or {})}
    excluded = set(policy.get("exclude_statuses", ["Cancelled", "Shipped"]))
    include_incoming = bool(policy.get("include_confirmed_incoming", True))

    materials = db.query(Material).options(joinedload(Material.balance)).all()
    supply_pool: Dict[int, float] = {}
    before_state: Dict[str, Dict[str, float]] = {}

    for m in materials:
        bal = m.balance
        on_hand = bal.on_hand_qty if bal else 0.0
        incoming = bal.confirmed_incoming_qty if (bal and include_incoming) else 0.0
        pool = round(max(0.0, on_hand + incoming), 4)
        supply_pool[m.id] = pool
        before_state[m.material_code] = {
            "on_hand_qty": round(on_hand, 2),
            "confirmed_incoming_qty": round(bal.confirmed_incoming_qty if bal else 0.0, 2),
            "allocated_before": round(bal.allocated_qty if bal else 0.0, 2),
            "pool_total": round(pool, 2),
        }

    orders = (
        db.query(CustomerOrder)
        .options(joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material))
        .filter(CustomerOrder.status.notin_(list(excluded)))
        .all()
    )
    ranked_orders = _rank_orders(orders, policy)

    allocation_rows: List[Dict[str, Any]] = []
    material_allocated_totals: Dict[int, float] = {m.id: 0.0 for m in materials}
    before_order_status: Dict[str, str] = {o.order_code: o.allocation_status for o in ranked_orders}
    order_results: Dict[int, Dict[str, Any]] = {}

    for seq_idx, order in enumerate(ranked_orders, start=1):
        order_reqs = sorted(order.requirements, key=lambda r: r.material.material_code if r.material else str(r.material_id))
        order_full = True
        order_any = False
        for req in order_reqs:
            available_before = round(supply_pool.get(req.material_id, 0.0), 4)
            alloc_qty = round(min(req.required_qty, available_before), 4)
            unfulfilled_qty = round(max(0.0, req.required_qty - alloc_qty), 4)
            supply_pool[req.material_id] = round(max(0.0, available_before - alloc_qty), 4)
            material_allocated_totals[req.material_id] = round(
                material_allocated_totals.get(req.material_id, 0.0) + alloc_qty, 4
            )

            if alloc_qty > 0:
                order_any = True
            if unfulfilled_qty > 0:
                order_full = False

            if unfulfilled_qty == 0:
                reason = (
                    f"Rank #{seq_idx} (CRD {order.crd_date}, Priority {order.priority_label}): "
                    f"Fully allocated {alloc_qty:g} of {req.required_qty:g} {req.material.unit}."
                )
            elif alloc_qty > 0:
                reason = (
                    f"Rank #{seq_idx} (CRD {order.crd_date}, Priority {order.priority_label}): "
                    f"Partial allocation {alloc_qty:g}/{req.required_qty:g}; shortage of {unfulfilled_qty:g} {req.material.unit}."
                )
            else:
                reason = (
                    f"Rank #{seq_idx} (CRD {order.crd_date}, Priority {order.priority_label}): "
                    f"0 available in pool; full shortage of {unfulfilled_qty:g} {req.material.unit}."
                )

            allocation_rows.append(
                {
                    "order_id": order.id,
                    "order_code": order.order_code,
                    "customer_name": order.customer_name,
                    "crd_date": order.crd_date.isoformat(),
                    "priority_label": order.priority_label,
                    "sequence_rank": seq_idx,
                    "material_id": req.material_id,
                    "material_code": req.material.material_code,
                    "material_name": req.material.name,
                    "unit": req.material.unit,
                    "required_qty": round(req.required_qty, 2),
                    "available_before_qty": round(available_before, 2),
                    "allocated_qty": round(alloc_qty, 2),
                    "unfulfilled_qty": round(unfulfilled_qty, 2),
                    "allocation_reason": reason,
                }
            )

            if not simulate:
                req.allocated_qty = alloc_qty
                req.shortage_qty = unfulfilled_qty

        new_alloc_status = "Fully Allocated" if (order_full and order_reqs) else ("Partial" if order_any else "Unallocated")
        order_results[order.id] = {
            "order_code": order.order_code,
            "before_allocation_status": before_order_status[order.order_code],
            "after_allocation_status": new_alloc_status,
        }
        if not simulate:
            order.allocation_status = new_alloc_status
            if order.status in ("New", "Pending Allocation") and new_alloc_status == "Fully Allocated":
                order.status = "Allocated"
            elif order.status == "Allocated" and new_alloc_status != "Fully Allocated":
                order.status = "Pending Allocation"

    if not simulate:
        # Replace Allocation rows atomically
        db.query(Allocation).delete()
        for row in allocation_rows:
            db.add(
                Allocation(
                    order_id=row["order_id"],
                    material_id=row["material_id"],
                    allocated_qty=row["allocated_qty"],
                    unfulfilled_qty=row["unfulfilled_qty"],
                    sequence_rank=row["sequence_rank"],
                    allocation_reason=row["allocation_reason"],
                    policy_version=policy.get("version", "default-crd-priority-ts"),
                )
            )
        for m in materials:
            if m.balance:
                prev_alloc = m.balance.allocated_qty
                new_alloc = round(material_allocated_totals.get(m.id, 0.0), 4)
                m.balance.allocated_qty = new_alloc
                m.balance.last_updated_at = datetime.now(timezone.utc)
                if abs(new_alloc - prev_alloc) > 1e-6:
                    db.add(
                        InventoryMovement(
                            material_id=m.id,
                            movement_type="ALLOCATION",
                            quantity_delta=round(new_alloc - prev_alloc, 2),
                            balance_after=m.balance.on_hand_qty,
                            reference_type="ALLOCATION",
                            reference_id=policy.get("version", "default"),
                            notes=f"Deterministic allocation run committed ({prev_alloc:g} -> {new_alloc:g} allocated)",
                            created_by=actor,
                        )
                    )
        db.commit()

    material_comparison = []
    for m in materials:
        b = before_state[m.material_code]
        after_alloc = round(material_allocated_totals.get(m.id, 0.0), 2)
        material_comparison.append(
            {
                "material_code": m.material_code,
                "name": m.name,
                "pool_total": b["pool_total"],
                "allocated_before": b["allocated_before"],
                "allocated_after": after_alloc,
                "net_remaining_after": round(b["pool_total"] - after_alloc, 2),
            }
        )

    return {
        "simulated": simulate,
        "policy": policy,
        "total_orders_evaluated": len(ranked_orders),
        "total_lines": len(allocation_rows),
        "fully_allocated_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Fully Allocated"),
        "partial_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Partial"),
        "unallocated_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Unallocated"),
        "allocations": allocation_rows,
        "order_comparison": list(order_results.values()),
        "material_comparison": material_comparison,
    }


def run_milp_optimized_allocation(
    db: Session,
    simulate: bool = True,
    actor: str = "milp-optimizer",
) -> Dict[str, Any]:
    """Optional Mixed-Integer Linear Programming (MILP) allocation engine.
    Maximizes weighted full-order completion and CRD urgency without double-allocating.
    Preserves the default CRD-first policy unless explicitly executed.
    """
    policy = {
        **get_allocation_policy(db),
        "policy_name": "MILP Multi-Constraint Order Completion Optimizer",
        "version": "milp-v2.0",
    }
    excluded = set(policy.get("exclude_statuses", ["Cancelled", "Shipped"]))
    include_incoming = bool(policy.get("include_confirmed_incoming", True))

    materials = db.query(Material).options(joinedload(Material.balance)).all()
    supply_pool: Dict[int, float] = {}
    for m in materials:
        bal = m.balance
        on_hand = bal.on_hand_qty if bal else 0.0
        incoming = bal.confirmed_incoming_qty if (bal and include_incoming) else 0.0
        supply_pool[m.id] = round(max(0.0, on_hand + incoming), 4)

    orders = (
        db.query(CustomerOrder)
        .options(joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material))
        .filter(CustomerOrder.status.notin_(list(excluded)))
        .order_by(CustomerOrder.crd_date.asc(), CustomerOrder.priority_rank.asc(), CustomerOrder.id.asc())
        .all()
    )

    if not orders:
        return {
            "simulated": simulate,
            "policy": policy,
            "total_orders_evaluated": 0,
            "total_lines": 0,
            "fully_allocated_orders": 0,
            "partial_orders": 0,
            "unallocated_orders": 0,
            "allocations": [],
            "order_comparison": [],
            "material_comparison": [],
        }

    # Decision variables: [z_0..z_{O-1}, x_0..x_{R-1}]
    # z_o in {0, 1}: 1 if order o is 100% allocated
    # x_r in [0, req_r]: allocated qty for requirement r
    req_list: List[tuple] = []
    for o_idx, o in enumerate(orders):
        for r in o.requirements:
            req_list.append((o_idx, o, r))

    n_orders = len(orders)
    n_reqs = len(req_list)
    n_vars = n_orders + n_reqs
    today = date.today()

    # Objective: minimize -sum(w_o * z_o) - 0.01 * sum(w_o / req * x_r)
    c = np.zeros(n_vars, dtype=float)
    integrality = np.zeros(n_vars, dtype=int)
    lb = np.zeros(n_vars, dtype=float)
    ub = np.ones(n_vars, dtype=float)

    order_weights: List[float] = []
    for o_idx, o in enumerate(orders):
        days_to_crd = max(1, (o.crd_date - today).days + 10)
        prio_mult = max(1.0, 5.0 - float(o.priority_rank))
        tier_mult = 1.5 if o.customer_tier == "STRATEGIC" else (1.2 if o.customer_tier == "ENTERPRISE" else 1.0)
        w = round((prio_mult * tier_mult * 100.0) / days_to_crd, 4)
        order_weights.append(w)
        c[o_idx] = -w
        integrality[o_idx] = 1
        lb[o_idx] = 0.0
        ub[o_idx] = 1.0

    for r_idx, (o_idx, o, r) in enumerate(req_list):
        var_idx = n_orders + r_idx
        c[var_idx] = -0.01 * (order_weights[o_idx] / max(1.0, float(r.required_qty)))
        integrality[var_idx] = 0
        lb[var_idx] = 0.0
        ub[var_idx] = float(r.required_qty)

    rows_A = []
    rows_lb = []
    rows_ub = []

    # 1. Material capacity constraints: sum(x_r for mat m) <= pool_m
    mat_to_req_indices: Dict[int, List[int]] = {}
    for r_idx, (_o_idx, _o, r) in enumerate(req_list):
        mat_to_req_indices.setdefault(r.material_id, []).append(r_idx)

    for m_id, r_indices in mat_to_req_indices.items():
        row = np.zeros(n_vars, dtype=float)
        for r_idx in r_indices:
            row[n_orders + r_idx] = 1.0
        rows_A.append(row)
        rows_lb.append(-np.inf)
        rows_ub.append(supply_pool.get(m_id, 0.0))

    # 2. Full-order linkage: x_r - req_r * z_o >= 0
    for r_idx, (o_idx, _o, r) in enumerate(req_list):
        row = np.zeros(n_vars, dtype=float)
        row[n_orders + r_idx] = 1.0
        row[o_idx] = -float(r.required_qty)
        rows_A.append(row)
        rows_lb.append(0.0)
        rows_ub.append(np.inf)

    constraints = LinearConstraint(np.array(rows_A, dtype=float), np.array(rows_lb, dtype=float), np.array(rows_ub, dtype=float))
    res = milp(c=c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)

    sol = res.x if res.success and res.x is not None else np.zeros(n_vars, dtype=float)

    allocation_rows: List[Dict[str, Any]] = []
    material_allocated_totals: Dict[int, float] = {m.id: 0.0 for m in materials}
    order_results: Dict[int, Dict[str, Any]] = {}
    order_alloc_flags: Dict[int, Dict[str, bool]] = {o.id: {"full": True, "any": False} for o in orders}

    for r_idx, (o_idx, o, r) in enumerate(req_list):
        alloc_qty = round(max(0.0, min(float(r.required_qty), float(sol[n_orders + r_idx]))), 2)
        unfulfilled_qty = round(max(0.0, float(r.required_qty) - alloc_qty), 2)
        material_allocated_totals[r.material_id] = round(material_allocated_totals.get(r.material_id, 0.0) + alloc_qty, 4)

        if alloc_qty > 0:
            order_alloc_flags[o.id]["any"] = True
        if unfulfilled_qty > 0.01:
            order_alloc_flags[o.id]["full"] = False

        allocation_rows.append(
            {
                "order_id": o.id,
                "order_code": o.order_code,
                "customer_name": o.customer_name,
                "crd_date": o.crd_date.isoformat(),
                "priority_label": o.priority_label,
                "sequence_rank": o_idx + 1,
                "material_id": r.material_id,
                "material_code": r.material.material_code,
                "material_name": r.material.name,
                "unit": r.material.unit,
                "required_qty": round(r.required_qty, 2),
                "available_before_qty": round(supply_pool.get(r.material_id, 0.0), 2),
                "allocated_qty": alloc_qty,
                "unfulfilled_qty": unfulfilled_qty,
                "allocation_reason": f"MILP Optimized (Full-order completion objective, weight={order_weights[o_idx]:g}).",
            }
        )
        if not simulate:
            r.allocated_qty = alloc_qty
            r.shortage_qty = unfulfilled_qty

    for o in orders:
        flags = order_alloc_flags[o.id]
        new_st = "Fully Allocated" if (flags["full"] and o.requirements) else ("Partial" if flags["any"] else "Unallocated")
        order_results[o.id] = {
            "order_code": o.order_code,
            "before_allocation_status": o.allocation_status,
            "after_allocation_status": new_st,
        }
        if not simulate:
            o.allocation_status = new_st
            if o.status in ("New", "Pending Allocation") and new_st == "Fully Allocated":
                o.status = "Allocated"

    if not simulate:
        db.query(Allocation).delete()
        for row in allocation_rows:
            db.add(
                Allocation(
                    order_id=row["order_id"],
                    material_id=row["material_id"],
                    allocated_qty=row["allocated_qty"],
                    unfulfilled_qty=row["unfulfilled_qty"],
                    sequence_rank=row["sequence_rank"],
                    allocation_reason=row["allocation_reason"],
                    policy_version="milp-v2.0",
                )
            )
        for m in materials:
            if m.balance:
                m.balance.allocated_qty = round(material_allocated_totals.get(m.id, 0.0), 4)
                m.balance.last_updated_at = datetime.now(timezone.utc)
        db.commit()

    return {
        "simulated": simulate,
        "policy": policy,
        "solver_status": "OPTIMAL" if res.success else "FALLBACK",
        "total_orders_evaluated": len(orders),
        "total_lines": len(allocation_rows),
        "fully_allocated_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Fully Allocated"),
        "partial_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Partial"),
        "unallocated_orders": sum(1 for r in order_results.values() if r["after_allocation_status"] == "Unallocated"),
        "total_unfulfilled_qty": round(sum(r["unfulfilled_qty"] for r in allocation_rows), 2),
        "allocations": allocation_rows,
        "order_comparison": list(order_results.values()),
    }


def compare_allocation_scenarios(db: Session) -> Dict[str, Any]:
    """Non-mutating comparison between default CRD-first and MILP-optimized allocation."""
    crd = run_allocation(db, simulate=True)
    milp_res = run_milp_optimized_allocation(db, simulate=True)
    crd_unfulfilled = round(sum(r["unfulfilled_qty"] for r in crd["allocations"]), 2)
    milp_unfulfilled = milp_res["total_unfulfilled_qty"]

    crd_by_order = {o["order_code"]: o["after_allocation_status"] for o in crd["order_comparison"]}
    milp_by_order = {o["order_code"]: o["after_allocation_status"] for o in milp_res["order_comparison"]}
    diffs = [
        {
            "order_code": code,
            "crd_first_status": crd_by_order.get(code),
            "milp_status": milp_by_order.get(code),
        }
        for code in sorted(set(crd_by_order) | set(milp_by_order))
        if crd_by_order.get(code) != milp_by_order.get(code)
    ]

    return {
        "crd_first": {
            "policy_name": crd["policy"]["policy_name"],
            "fully_allocated_orders": crd["fully_allocated_orders"],
            "partial_orders": crd["partial_orders"],
            "unallocated_orders": crd["unallocated_orders"],
            "total_unfulfilled_qty": crd_unfulfilled,
        },
        "milp_optimized": {
            "policy_name": milp_res["policy"]["policy_name"],
            "solver_status": milp_res["solver_status"],
            "fully_allocated_orders": milp_res["fully_allocated_orders"],
            "partial_orders": milp_res["partial_orders"],
            "unallocated_orders": milp_res["unallocated_orders"],
            "total_unfulfilled_qty": milp_unfulfilled,
        },
        "delta_fully_supported_orders": milp_res["fully_allocated_orders"] - crd["fully_allocated_orders"],
        "delta_unfulfilled_qty": round(milp_unfulfilled - crd_unfulfilled, 2),
        "order_differences": diffs,
    }
