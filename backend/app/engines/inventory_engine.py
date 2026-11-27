from datetime import datetime, timedelta
import math
import statistics
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.identity import utcnow
from app.models.inventory import InventoryBalance, InventoryTransaction, Material, Warehouse
from app.models.procurement import IncomingShipment, Supplier

settings = get_settings()

ACTIVE_INCOMING_STATUSES = ("CONFIRMED", "IN_TRANSIT", "DELAYED")


def get_material_demand_stats(db: Session, material_id: int, days: int = 30) -> Dict[str, float]:
    """Calculate historical daily consumption average and variability from CONSUME transactions."""
    cutoff = utcnow() - timedelta(days=days)
    txs = (
        db.query(InventoryTransaction)
        .filter(
            InventoryTransaction.material_id == material_id,
            InventoryTransaction.tx_type == "CONSUME",
            InventoryTransaction.created_at >= cutoff,
        )
        .all()
    )
    if not txs:
        return {"avg_daily_demand": 0.0, "demand_std_dev": 0.0, "total_consumed_30d": 0.0, "data_points": 0}

    daily_totals: Dict[str, float] = {}
    for tx in txs:
        day_key = tx.created_at.strftime("%Y-%m-%d")
        daily_totals[day_key] = daily_totals.get(day_key, 0.0) + abs(float(tx.quantity))

    total_consumed = sum(daily_totals.values())
    # Divide over active window (min 7 days, max 30 days) for realistic moving average
    first_tx_date = min(tx.created_at for tx in txs)
    span_days = max(1, min(days, (utcnow() - first_tx_date).days + 1))
    avg_daily = total_consumed / span_days
    values = list(daily_totals.values())
    std_dev = statistics.pstdev(values) if len(values) > 1 else 0.0

    return {
        "avg_daily_demand": round(avg_daily, 2),
        "demand_std_dev": round(std_dev, 2),
        "total_consumed_30d": round(total_consumed, 2),
        "data_points": len(txs),
    }


def compute_material_snapshot(db: Session, material: Material, now: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Compute full deterministic inventory metrics for a material:
      NET AVAILABILITY = ON-HAND + CONFIRMED INCOMING - ALLOCATED
    Separates physical available stock (ON-HAND - ALLOCATED) from future incoming stock.
    """
    now = now or utcnow()
    balances = db.query(InventoryBalance).filter(InventoryBalance.material_id == material.id).all()
    on_hand = round(sum(b.on_hand_qty for b in balances), 2)
    allocated = round(sum(b.allocated_qty for b in balances), 2)

    shipments = (
        db.query(IncomingShipment)
        .filter(
            IncomingShipment.material_id == material.id,
            IncomingShipment.status.in_(ACTIVE_INCOMING_STATUSES),
        )
        .order_by(IncomingShipment.expected_arrival_date.asc())
        .all()
    )
    confirmed_incoming = round(sum(s.quantity for s in shipments), 2)
    physical_available = round(max(0.0, on_hand - allocated), 2)
    net_availability = round(on_hand + confirmed_incoming - allocated, 2)

    demand_stats = get_material_demand_stats(db, material.id)
    avg_daily = demand_stats["avg_daily_demand"]

    if avg_daily > 0:
        days_remaining_physical = round(physical_available / avg_daily, 1)
        days_remaining_net = round(max(0.0, net_availability) / avg_daily, 1)
        projected_stock_out_date = (
            (now + timedelta(days=days_remaining_physical)).isoformat()
            if physical_available > 0
            else now.isoformat()
        )
    else:
        days_remaining_physical = 999.0
        days_remaining_net = 999.0
        projected_stock_out_date = None

    # Recommended dynamic reorder point = (avg_daily * lead_time) + safety_stock
    calculated_reorder_point = round((avg_daily * material.lead_time_days) + material.safety_stock, 2) if avg_daily > 0 else material.reorder_point

    # Determine stock status independently of feed freshness
    if on_hand <= 0 and physical_available <= 0:
        stock_status = "OUT_OF_STOCK"
    elif physical_available <= 0 or on_hand <= (material.safety_stock * 0.5) or days_remaining_physical <= 2.0:
        stock_status = "CRITICAL"
    elif net_availability <= material.reorder_point or on_hand <= material.safety_stock or days_remaining_physical <= 5.0:
        stock_status = "LOW"
    else:
        stock_status = "HEALTHY"

    # Freshness monitoring (never conflated with stock shortage)
    threshold_mins = material.freshness_threshold_minutes or settings.INVENTORY_FEED_STALE_MINUTES
    feed_age_minutes = round((now - material.last_feed_at).total_seconds() / 60.0, 1) if material.last_feed_at else 9999.0
    is_feed_stale = feed_age_minutes > threshold_mins

    warehouse = db.query(Warehouse).filter(Warehouse.id == material.primary_warehouse_id).first()
    supplier = db.query(Supplier).filter(Supplier.id == material.primary_supplier_id).first() if material.primary_supplier_id else None

    return {
        "id": material.id,
        "material_code": material.material_code,
        "name": material.name,
        "sku": material.sku,
        "category": material.category,
        "description": material.description,
        "unit": material.unit,
        "warehouse_id": material.primary_warehouse_id,
        "warehouse_name": warehouse.name if warehouse else "Main Warehouse",
        "supplier_id": material.primary_supplier_id,
        "supplier_name": supplier.name if supplier else "Unassigned",
        "on_hand_qty": on_hand,
        "allocated_qty": allocated,
        "physical_available_qty": physical_available,
        "confirmed_incoming_qty": confirmed_incoming,
        "net_availability_qty": net_availability,
        "safety_stock": material.safety_stock,
        "reorder_point": material.reorder_point,
        "calculated_reorder_point": calculated_reorder_point,
        "min_order_qty": material.min_order_qty,
        "lead_time_days": material.lead_time_days,
        "unit_cost": material.unit_cost,
        "inventory_value": round(on_hand * material.unit_cost, 2),
        "avg_daily_demand": avg_daily,
        "demand_std_dev": demand_stats["demand_std_dev"],
        "days_of_inventory_remaining": days_remaining_physical,
        "days_with_incoming": days_remaining_net,
        "projected_stock_out_date": projected_stock_out_date,
        "stock_status": stock_status,
        "is_feed_stale": is_feed_stale,
        "feed_age_minutes": feed_age_minutes,
        "freshness_threshold_minutes": threshold_mins,
        "last_feed_at": material.last_feed_at.isoformat() if material.last_feed_at else None,
        "updated_at": material.updated_at.isoformat() if material.updated_at else None,
        "incoming_shipments": [
            {
                "shipment_number": s.shipment_number,
                "quantity": s.quantity,
                "status": s.status,
                "expected_arrival_date": s.expected_arrival_date.isoformat(),
                "delay_days": s.delay_days,
            }
            for s in shipments
        ],
    }


def apply_inventory_mutation(
    db: Session,
    material_id: int,
    warehouse_id: int,
    tx_type: str,
    quantity: float,
    reference_type: str = "MANUAL",
    reference_id: str = "",
    notes: str = "",
    actor: str = "system",
) -> InventoryBalance:
    """
    Apply a validated, non-negative inventory mutation and record an immutable transaction.
    Supports RECEIVE, CONSUME, ADJUST.
    """
    if quantity == 0:
        raise ValueError("Quantity must be non-zero")

    balance = (
        db.query(InventoryBalance)
        .filter(InventoryBalance.material_id == material_id, InventoryBalance.warehouse_id == warehouse_id)
        .first()
    )
    if not balance:
        balance = InventoryBalance(material_id=material_id, warehouse_id=warehouse_id, on_hand_qty=0.0, allocated_qty=0.0)
        db.add(balance)
        db.flush()

    delta = float(quantity)
    if tx_type == "RECEIVE":
        if delta <= 0:
            raise ValueError("RECEIVE quantity must be positive")
        new_on_hand = balance.on_hand_qty + delta
    elif tx_type == "CONSUME":
        if delta <= 0:
            raise ValueError("CONSUME quantity must be positive")
        if balance.on_hand_qty - delta < 0:
            raise ValueError(
                f"Insufficient on-hand stock for consumption: on_hand={balance.on_hand_qty}, requested={delta}"
            )
        new_on_hand = balance.on_hand_qty - delta
        # Ensure allocated never exceeds on_hand after physical consumption
        if balance.allocated_qty > new_on_hand:
            balance.allocated_qty = round(new_on_hand, 2)
    elif tx_type == "ADJUST":
        new_on_hand = balance.on_hand_qty + delta
        if new_on_hand < 0:
            raise ValueError("Adjustment cannot make on-hand inventory negative")
        if new_on_hand < balance.allocated_qty:
            raise ValueError(
                f"Cannot adjust on-hand ({new_on_hand}) below locked/allocated quantity ({balance.allocated_qty})"
            )
    else:
        raise ValueError(f"Unsupported inventory transaction type: {tx_type}")

    balance.on_hand_qty = round(new_on_hand, 2)
    balance.version += 1
    balance.updated_at = utcnow()

    material = db.query(Material).filter(Material.id == material_id).first()
    if material:
        material.last_feed_at = utcnow()
        material.updated_at = utcnow()

    tx = InventoryTransaction(
        material_id=material_id,
        warehouse_id=warehouse_id,
        tx_type=tx_type,
        quantity=delta if tx_type != "CONSUME" else -delta,
        balance_after=balance.on_hand_qty,
        reference_type=reference_type,
        reference_id=reference_id,
        notes=notes,
        created_by=actor,
    )
    db.add(tx)
    db.flush()
    return balance
