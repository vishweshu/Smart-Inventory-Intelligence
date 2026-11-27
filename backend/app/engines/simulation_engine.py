from datetime import timedelta
import math
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.engines.inventory_engine import ACTIVE_INCOMING_STATUSES, compute_material_snapshot
from app.models.identity import utcnow
from app.models.inventory import InventoryBalance, Material
from app.models.orders import CustomerOrder, OrderMaterialRequirement
from app.models.procurement import IncomingShipment, Supplier, SupplierMaterial


def run_what_if_simulation(
    db: Session,
    material_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    supplier_delay_days: int = 0,
    demand_increase_pct: float = 0.0,
    inventory_reduction_pct: float = 0.0,
    production_lead_time_delta_days: int = 0,
    additional_incoming_qty: float = 0.0,
    additional_incoming_days: int = 2,
    alternative_supplier_id: Optional[int] = None,
    purchase_qty: float = 0.0,
) -> Dict[str, Any]:
    """
    Non-destructive What-If Simulation Engine.
    Does NOT modify live database records. Compares current baseline against simulated scenario.
    """
    now = utcnow()
    materials = db.query(Material).all()
    mat_map = {m.id: m for m in materials}
    orders = (
        db.query(CustomerOrder)
        .filter(CustomerOrder.status.in_(("CONFIRMED", "IN_PRODUCTION", "AT_RISK", "PENDING")))
        .order_by(CustomerOrder.crd.asc(), CustomerOrder.order_date.asc(), CustomerOrder.order_number.asc())
        .all()
    )

    # Baseline snapshots
    base_snaps = {m.id: compute_material_snapshot(db, m, now=now) for m in materials}
    base_on_hand = {m.id: base_snaps[m.id]["on_hand_qty"] for m in materials}

    # Simulated on-hand pool
    sim_on_hand = dict(base_on_hand)
    for m_id, qty in sim_on_hand.items():
        if material_id is None or m_id == material_id:
            if inventory_reduction_pct > 0:
                sim_on_hand[m_id] = round(max(0.0, qty * (1.0 - inventory_reduction_pct / 100.0)), 2)

    # Build simulated incoming shipments list
    raw_ships = (
        db.query(IncomingShipment)
        .filter(IncomingShipment.status.in_(ACTIVE_INCOMING_STATUSES))
        .order_by(IncomingShipment.expected_arrival_date.asc())
        .all()
    )
    sim_ships: List[Dict[str, Any]] = []
    for s in raw_ships:
        delay = supplier_delay_days if (supplier_id is None or s.supplier_id == supplier_id) and (material_id is None or s.material_id == material_id) else 0
        arr = s.expected_arrival_date + timedelta(days=delay)
        sim_ships.append(
            {
                "material_id": s.material_id,
                "supplier_id": s.supplier_id,
                "quantity": s.quantity,
                "arrival": arr,
                "delayed": delay > 0 or s.status == "DELAYED",
            }
        )

    # Inject simulated additional incoming or emergency purchase order
    target_mat_id = material_id or (materials[0].id if materials else None)
    if target_mat_id and additional_incoming_qty > 0:
        sim_ships.append(
            {
                "material_id": target_mat_id,
                "supplier_id": supplier_id or 0,
                "quantity": additional_incoming_qty,
                "arrival": now + timedelta(days=max(0, additional_incoming_days)),
                "delayed": False,
            }
        )

    financial_impact_inr = 0.0
    if target_mat_id and purchase_qty > 0:
        chosen_sup_id = alternative_supplier_id or mat_map[target_mat_id].primary_supplier_id
        link = (
            db.query(SupplierMaterial)
            .filter(SupplierMaterial.material_id == target_mat_id, SupplierMaterial.supplier_id == chosen_sup_id)
            .first()
        )
        lt = link.lead_time_days if link else mat_map[target_mat_id].lead_time_days
        uc = link.unit_cost if link else mat_map[target_mat_id].unit_cost
        financial_impact_inr += round(purchase_qty * uc, 2)
        sim_ships.append(
            {
                "material_id": target_mat_id,
                "supplier_id": chosen_sup_id or 0,
                "quantity": purchase_qty,
                "arrival": now + timedelta(days=lt),
                "delayed": False,
            }
        )

    sim_ships.sort(key=lambda x: x["arrival"])

    # Simulate allocation & order risks in-memory
    pool = dict(sim_on_hand)
    ship_pool = [dict(s) for s in sim_ships]
    demand_mult = 1.0 + (demand_increase_pct / 100.0)

    order_comparisons: List[Dict[str, Any]] = []
    before_at_risk = 0
    after_at_risk = 0
    before_late = 0
    after_late = 0
    revenue_at_risk_before = 0.0
    revenue_at_risk_after = 0.0

    for o in orders:
        if o.risk_level in ("ORANGE", "RED"):
            before_at_risk += 1
        if o.predicted_delay_days > 0:
            before_late += 1
            revenue_at_risk_before += o.total_value

        reqs = db.query(OrderMaterialRequirement).filter(OrderMaterialRequirement.order_id == o.id).all()
        readiness_dates = [now]
        max_short_ratio = 0.0

        for r in reqs:
            eff_req = round(r.required_qty * (demand_mult if (material_id is None or r.material_id == material_id) else 1.0), 2)
            avail = pool.get(r.material_id, 0.0)
            take = min(eff_req, avail)
            pool[r.material_id] = round(avail - take, 2)
            shortage = round(max(0.0, eff_req - take), 2)
            if shortage > 0:
                max_short_ratio = max(max_short_ratio, shortage / max(eff_req, 1.0))
                rem_short = shortage
                for sh in ship_pool:
                    if sh["material_id"] == r.material_id and sh["quantity"] > 0:
                        use = min(rem_short, sh["quantity"])
                        sh["quantity"] = round(sh["quantity"] - use, 2)
                        rem_short = round(rem_short - use, 2)
                        readiness_dates.append(sh["arrival"])
                        if rem_short <= 0:
                            break
                if rem_short > 0:
                    mat = mat_map.get(r.material_id)
                    lt = mat.lead_time_days if mat else 5
                    if alternative_supplier_id and (material_id is None or r.material_id == material_id):
                        alt_link = (
                            db.query(SupplierMaterial)
                            .filter(
                                SupplierMaterial.material_id == r.material_id,
                                SupplierMaterial.supplier_id == alternative_supplier_id,
                            )
                            .first()
                        )
                        if alt_link:
                            lt = alt_link.lead_time_days
                    readiness_dates.append(now + timedelta(days=lt))

        sim_prod_lt = max(1, o.production_lead_time_days + production_lead_time_delta_days)
        sim_ready = max(readiness_dates)
        sim_ship_date = sim_ready + timedelta(days=sim_prod_lt)
        sim_delay = max(0, (sim_ship_date.date() - o.crd.date()).days)

        # Match order_risk_engine deterministic thresholds
        shortage_pts = max_short_ratio * 35.0
        delay_pts = min(35.0, sim_delay * 7.0)
        sim_score = shortage_pts + delay_pts + (15.0 if max_short_ratio > 0 else 0.0)

        if sim_delay >= 2 or sim_score >= 65.0:
            sim_risk = "RED"
        elif sim_delay >= 1 or sim_score >= 40.0:
            sim_risk = "ORANGE"
        elif max_short_ratio > 0 or sim_score >= 15.0:
            sim_risk = "YELLOW"
        else:
            sim_risk = "GREEN"

        # Ensure a purely worsening scenario never artificially lowers risk below baseline
        risk_rank = {"GREEN": 0, "YELLOW": 1, "ORANGE": 2, "RED": 3}
        is_pure_worsening = (
            supplier_delay_days >= 0
            and demand_increase_pct >= 0
            and inventory_reduction_pct >= 0
            and production_lead_time_delta_days >= 0
            and additional_incoming_qty == 0
            and purchase_qty == 0
            and not alternative_supplier_id
        )
        if is_pure_worsening:
            if risk_rank[sim_risk] < risk_rank.get(o.risk_level, 0):
                sim_risk = o.risk_level
            sim_delay = max(sim_delay, o.predicted_delay_days)

        if sim_risk in ("ORANGE", "RED"):
            after_at_risk += 1
        if sim_delay > 0:
            after_late += 1
            revenue_at_risk_after += o.total_value

        order_comparisons.append(
            {
                "order_number": o.order_number,
                "customer_name": o.customer.name if o.customer else "",
                "crd": o.crd.isoformat(),
                "total_value": o.total_value,
                "before_ship_date": o.projected_ship_date.isoformat() if o.projected_ship_date else None,
                "after_ship_date": sim_ship_date.isoformat(),
                "before_delay_days": o.predicted_delay_days,
                "after_delay_days": sim_delay,
                "before_risk": o.risk_level,
                "after_risk": sim_risk,
                "impact_changed": (sim_delay != o.predicted_delay_days) or (sim_risk != o.risk_level),
            }
        )

    # Material before/after comparison
    material_comparisons: List[Dict[str, Any]] = []
    for m in materials:
        if material_id is not None and m.id != material_id:
            continue
        b = base_snaps[m.id]
        sim_incoming = sum(s["quantity"] for s in sim_ships if s["material_id"] == m.id)
        sim_net = round(sim_on_hand[m.id] + sim_incoming - b["allocated_qty"], 2)
        eff_demand = round(b["avg_daily_demand"] * demand_mult, 2)
        sim_phys = max(0.0, round(sim_on_hand[m.id] - b["allocated_qty"], 2))
        sim_days = round(sim_phys / eff_demand, 1) if eff_demand > 0 else 999.0
        sim_stock_out = (now + timedelta(days=sim_days)).isoformat() if eff_demand > 0 else None

        material_comparisons.append(
            {
                "material_id": m.id,
                "material_code": m.material_code,
                "name": m.name,
                "unit": m.unit,
                "before_net_availability": b["net_availability_qty"],
                "after_net_availability": sim_net,
                "before_days_remaining": b["days_of_inventory_remaining"],
                "after_days_remaining": sim_days,
                "before_stock_out_date": b["projected_stock_out_date"],
                "after_stock_out_date": sim_stock_out,
            }
        )

    return {
        "parameters": {
            "material_id": material_id,
            "supplier_id": supplier_id,
            "supplier_delay_days": supplier_delay_days,
            "demand_increase_pct": demand_increase_pct,
            "inventory_reduction_pct": inventory_reduction_pct,
            "production_lead_time_delta_days": production_lead_time_delta_days,
            "additional_incoming_qty": additional_incoming_qty,
            "alternative_supplier_id": alternative_supplier_id,
            "purchase_qty": purchase_qty,
        },
        "summary": {
            "orders_at_risk_before": before_at_risk,
            "orders_at_risk_after": after_at_risk,
            "late_orders_before": before_late,
            "late_orders_after": after_late,
            "revenue_at_risk_before_inr": round(revenue_at_risk_before, 2),
            "revenue_at_risk_after_inr": round(revenue_at_risk_after, 2),
            "procurement_spend_added_inr": round(financial_impact_inr, 2),
        },
        "materials": material_comparisons[:8],
        "orders": order_comparisons,
    }
