from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    CustomerOrder,
    MLModelVersion,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierDelivery,
)
from app.services.inventory_service import compute_net_availability


def _extract_supplier_features(
    d: SupplierDelivery,
    hist_delay_rate: float,
    hist_avg_delay: float,
    hist_std_delay: float,
) -> List[float]:
    lead = float(d.supplier.standard_lead_time_days if d.supplier else 7)
    qty_ratio = min(5.0, float(d.quantity) / 100.0)
    month_sin = float(np.sin(2 * np.pi * d.expected_date.month / 12.0))
    return [lead, qty_ratio, hist_delay_rate, hist_avg_delay, hist_std_delay, month_sin]


def _fit_delay_model(db: Session, persist_version: bool = False) -> Dict[str, Any]:
    """Trains an explainable LogisticRegression on historical SupplierDelivery records
    using chronological validation (never leaking future deliveries into training).
    Returns status='FALLBACK' when < 12 records or single-class data.
    """
    deliveries = (
        db.query(SupplierDelivery)
        .options(joinedload(SupplierDelivery.supplier))
        .filter(SupplierDelivery.status.in_(["DELIVERED", "DELAYED"]))
        .order_by(SupplierDelivery.expected_date.asc(), SupplierDelivery.id.asc())
        .all()
    )
    if len(deliveries) < 12:
        info = {
            "model": None,
            "status": "FALLBACK",
            "model_name": "supplier-delay-rule-estimate",
            "version": "v2.0-fallback",
            "training_size": len(deliveries),
            "fallback_reason": f"Insufficient labeled deliveries ({len(deliveries)} < 12 minimum required).",
            "metrics": {},
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }
        if persist_version:
            db.query(MLModelVersion).filter(MLModelVersion.model_name == "supplier-delay-classifier").update({"is_active": False})
            db.add(
                MLModelVersion(
                    model_name="supplier-delay-classifier",
                    version=info["version"],
                    model_type="Rule-Based Transparent Estimate",
                    training_size=len(deliveries),
                    is_active=True,
                    status="FALLBACK",
                    fallback_reason=info["fallback_reason"],
                    metrics={},
                    feature_names=[],
                )
            )
        return info

    # Build chronological running supplier statistics (strictly past-only at each row)
    sup_history: Dict[int, List[int]] = {}
    X_all: List[List[float]] = []
    y_all: List[int] = []
    for d in deliveries:
        past = sup_history.get(d.supplier_id, [])
        h_rate = (sum(1 for p in past if p > 0) / len(past)) if past else 0.2
        h_avg = (sum(past) / len(past)) if past else 0.5
        h_std = float(np.std(past)) if len(past) >= 2 else 0.5
        X_all.append(_extract_supplier_features(d, h_rate, h_avg, h_std))
        is_delayed = 1 if (d.delay_days > 0 or d.status == "DELAYED") else 0
        y_all.append(is_delayed)
        sup_history.setdefault(d.supplier_id, []).append(int(d.delay_days or 0))

    if len(set(y_all)) < 2:
        info = {
            "model": None,
            "status": "FALLBACK",
            "model_name": "supplier-delay-rule-estimate",
            "version": "v2.0-fallback",
            "training_size": len(deliveries),
            "fallback_reason": "Single-class historical delivery labels; binary classifier requires both DELIVERED and DELAYED examples.",
            "metrics": {},
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }
        if persist_version:
            db.query(MLModelVersion).filter(MLModelVersion.model_name == "supplier-delay-classifier").update({"is_active": False})
            db.add(
                MLModelVersion(
                    model_name="supplier-delay-classifier",
                    version=info["version"],
                    model_type="Rule-Based Transparent Estimate",
                    training_size=len(deliveries),
                    is_active=True,
                    status="FALLBACK",
                    fallback_reason=info["fallback_reason"],
                    metrics={},
                    feature_names=[],
                )
            )
        return info

    # Chronological holdout evaluation (first 75% train, last 25% test)
    split_idx = max(8, int(len(X_all) * 0.75))
    metrics: Dict[str, Any] = {}
    if split_idx < len(X_all) and len(set(y_all[:split_idx])) == 2:
        eval_model = LogisticRegression(max_iter=400, random_state=42)
        eval_model.fit(np.array(X_all[:split_idx], dtype=float), np.array(y_all[:split_idx], dtype=int))
        preds = eval_model.predict(np.array(X_all[split_idx:], dtype=float))
        probs = eval_model.predict_proba(np.array(X_all[split_idx:], dtype=float))[:, 1]
        y_test = y_all[split_idx:]
        metrics = {
            "precision": round(float(precision_score(y_test, preds, zero_division=0)), 3),
            "recall": round(float(recall_score(y_test, preds, zero_division=0)), 3),
            "f1": round(float(f1_score(y_test, preds, zero_division=0)), 3),
            "holdout_size": len(y_test),
        }
        if len(set(y_test)) == 2:
            metrics["roc_auc"] = round(float(roc_auc_score(y_test, probs)), 3)

    # Fit final operational model on all labeled records up to today
    model = LogisticRegression(max_iter=400, random_state=42)
    model.fit(np.array(X_all, dtype=float), np.array(y_all, dtype=int))
    trained_at = datetime.now(timezone.utc)

    if persist_version:
        db.query(MLModelVersion).filter(MLModelVersion.model_name == "supplier-delay-classifier").update({"is_active": False})
        db.add(
            MLModelVersion(
                model_name="supplier-delay-classifier",
                version="v2.0",
                model_type="Scikit-Learn LogisticRegression",
                training_size=len(deliveries),
                trained_at=trained_at,
                is_active=True,
                status="ACTIVE",
                fallback_reason=None,
                metrics=metrics,
                feature_names=[
                    "standard_lead_time_days",
                    "order_qty_ratio",
                    "historical_delay_rate",
                    "historical_avg_delay_days",
                    "delivery_variability_std",
                    "seasonal_month_sin",
                ],
            )
        )

    return {
        "model": model,
        "status": "ACTIVE",
        "model_name": "supplier-delay-logreg",
        "version": "v2.0",
        "training_size": len(deliveries),
        "fallback_reason": None,
        "metrics": metrics,
        "trained_at": trained_at.isoformat(),
    }


def predict_all_suppliers_risk(db: Session, persist_version: bool = False) -> Dict[str, Any]:
    """Supplier-level delay intelligence engine (separate from customer order risk)."""
    ml_info = _fit_delay_model(db, persist_version=persist_version)
    model = ml_info["model"]
    today = date.today()
    month_sin = float(np.sin(2 * np.pi * today.month / 12.0))

    suppliers = db.query(Supplier).order_by(Supplier.supplier_code.asc()).all()
    rows: List[Dict[str, Any]] = []
    for s in suppliers:
        deliveries = (
            db.query(SupplierDelivery)
            .filter(SupplierDelivery.supplier_id == s.id, SupplierDelivery.status.in_(["DELIVERED", "DELAYED"]))
            .all()
        )
        total = len(deliveries)
        delays = [int(d.delay_days or 0) for d in deliveries]
        delayed_count = sum(1 for d in deliveries if d.delay_days > 0 or d.status == "DELAYED")
        delay_rate = (delayed_count / total) if total > 0 else 0.25
        avg_delay = (sum(delays) / total) if total > 0 else 0.0
        std_delay = float(np.std(delays)) if total >= 2 else 0.5
        on_time_rate = round((1.0 - delay_rate) * 100.0, 1) if total > 0 else None

        if model is not None:
            feat = np.array([[float(s.standard_lead_time_days), 1.0, delay_rate, avg_delay, std_delay, month_sin]], dtype=float)
            delay_prob = round(float(model.predict_proba(feat)[0][1]), 3)
            pred_mode = "ML Prediction (LogisticRegression v2.0)"
        else:
            # Transparent rule-based estimate when ML fallback is active
            delay_prob = round(min(0.95, max(0.05, delay_rate)), 3) if total > 0 else None
            pred_mode = f"Rule-Based Estimate ({ml_info['fallback_reason']})"

        expected_delay_days = round(max(0.0, avg_delay * (delay_prob or 0.2)), 1)
        expected_delivery_date = today + timedelta(days=int(round(s.standard_lead_time_days + expected_delay_days)))
        reliability_score = round((on_time_rate if on_time_rate is not None else 75.0) - min(20.0, avg_delay * 3.0), 1)
        reliability_score = max(0.0, min(100.0, reliability_score))

        rows.append(
            {
                "supplier_id": s.id,
                "supplier_code": s.supplier_code,
                "supplier_name": s.name,
                "country": s.country,
                "standard_lead_time_days": s.standard_lead_time_days,
                "total_deliveries": total,
                "delayed_deliveries": delayed_count,
                "on_time_delivery_rate": on_time_rate,
                "historical_avg_delay_days": round(avg_delay, 2),
                "delivery_variability_std": round(std_delay, 2),
                "delay_probability": delay_prob,
                "expected_delay_days": expected_delay_days,
                "expected_delivery_date": expected_delivery_date.isoformat(),
                "reliability_score": reliability_score,
                "prediction_mode": pred_mode,
            }
        )

    return {
        "model_metadata": {
            "model_name": ml_info["model_name"],
            "version": ml_info["version"],
            "status": ml_info["status"],
            "training_size": ml_info["training_size"],
            "trained_at": ml_info["trained_at"],
            "fallback_reason": ml_info["fallback_reason"],
            "metrics": ml_info["metrics"],
        },
        "suppliers": sorted(rows, key=lambda r: r["reliability_score"]),
    }


def evaluate_order_risk(
    db: Session,
    order: CustomerOrder,
    today: Optional[date] = None,
    ml_bundle: Optional[Any] = None,
) -> Dict[str, Any]:
    today = today or date.today()
    days_remaining = (order.crd_date - today).days

    if order.status in ("Cancelled", "Shipped"):
        return {
            "order_id": order.id,
            "order_code": order.order_code,
            "customer_name": order.customer_name,
            "crd_date": order.crd_date.isoformat(),
            "status": order.status,
            "days_remaining_until_crd": days_remaining,
            "projected_ship_date": order.crd_date.isoformat(),
            "latest_safe_procurement_date": None,
            "procurement_deadline_countdown_days": None,
            "days_early_or_late": 0,
            "risk_level": "ON TRACK",
            "risk_probability": None,
            "model_mode": "terminal-status",
            "main_risk_factors": [],
            "shortage_materials": [],
            "supplier_dependencies": [],
            "recommended_mitigation": "No action needed.",
            "assumptions": ["Order is already Shipped or Cancelled."],
            "timeline": [],
        }

    material_ready_dates: List[date] = [today]
    risk_factors: List[str] = []
    shortage_materials: List[Dict[str, Any]] = []
    supplier_dependencies: List[Dict[str, Any]] = []
    max_supplier_lead = 0
    total_required = 0.0
    total_unfulfilled = 0.0
    has_unallocated_shortage = False
    has_delayed_po = False

    for req in order.requirements:
        mat = req.material
        bal = mat.balance if mat else None
        on_hand = bal.on_hand_qty if bal else 0.0
        confirmed_incoming = bal.confirmed_incoming_qty if bal else 0.0
        allocated_total = bal.allocated_qty if bal else 0.0
        net_avail = compute_net_availability(on_hand, confirmed_incoming, allocated_total)
        total_required += float(req.required_qty)

        lead = mat.lead_time_days if mat else 7
        max_supplier_lead = max(max_supplier_lead, lead)

        unfulfilled = max(0.0, req.required_qty - req.allocated_qty)
        if unfulfilled > 0:
            has_unallocated_shortage = True
            total_unfulfilled += unfulfilled
            shortage_materials.append(
                {
                    "material_code": mat.material_code,
                    "material_name": mat.name,
                    "shortage_qty": round(unfulfilled, 2),
                    "unit": mat.unit,
                    "net_availability": round(net_avail, 2),
                    "lead_time_days": lead,
                }
            )
            incoming_pos = (
                db.query(PurchaseOrder)
                .join(PurchaseOrderItem, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
                .filter(
                    PurchaseOrderItem.material_id == mat.id,
                    PurchaseOrder.is_confirmed.is_(True),
                    PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT", "DELAYED"]),
                )
                .order_by(PurchaseOrder.expected_delivery_date.asc())
                .all()
            )
            if incoming_pos and net_avail >= 0:
                earliest_po = incoming_pos[0]
                mat_ready = max(today, earliest_po.expected_delivery_date)
                material_ready_dates.append(mat_ready)
                supplier_dependencies.append(
                    {
                        "po_number": earliest_po.po_number,
                        "supplier_name": earliest_po.supplier.name if earliest_po.supplier else "",
                        "material_code": mat.material_code,
                        "expected_delivery_date": earliest_po.expected_delivery_date.isoformat(),
                        "status": earliest_po.status,
                    }
                )
                if earliest_po.status == "DELAYED":
                    has_delayed_po = True
                    risk_factors.append(
                        f"Material {mat.material_code} relies on delayed PO {earliest_po.po_number} (ETA {earliest_po.expected_delivery_date})."
                    )
                else:
                    risk_factors.append(
                        f"Material {mat.material_code} awaits confirmed PO {earliest_po.po_number} arriving {earliest_po.expected_delivery_date} (need {unfulfilled:g} {mat.unit})."
                    )
            else:
                mat_ready = today + timedelta(days=lead)
                material_ready_dates.append(mat_ready)
                supplier_dependencies.append(
                    {
                        "po_number": None,
                        "supplier_name": mat.supplier.name if mat.supplier else "Unassigned",
                        "material_code": mat.material_code,
                        "expected_delivery_date": mat_ready.isoformat(),
                        "status": "NEEDS_PROCUREMENT",
                    }
                )
                risk_factors.append(
                    f"Shortage of {unfulfilled:g} {mat.unit} on {mat.material_code} (net avail {net_avail:g}); new procurement requires ~{lead}-day supplier lead time."
                )

    materials_ready_date = max(material_ready_dates)
    production_days = max(1, order.production_duration_days)
    shipping_days = max(0, order.shipping_lead_days)
    projected_ship_date = materials_ready_date + timedelta(days=production_days + shipping_days)
    days_early_or_late = (order.crd_date - projected_ship_date).days  # negative = late

    # Latest Safe Procurement Date = CRD - Production Duration - Shipping Duration - Max Supplier Lead Time
    latest_safe_procurement_date = order.crd_date - timedelta(days=production_days + shipping_days + max_supplier_lead)
    procurement_countdown_days = (latest_safe_procurement_date - today).days

    if days_early_or_late < -2 or (order.status == "Delayed" and days_early_or_late < 0):
        risk_level = "CRITICAL"
    elif days_early_or_late < 0:
        risk_level = "HIGH RISK"
    elif days_early_or_late <= 1 or has_delayed_po:
        risk_level = "MEDIUM RISK"
    elif has_unallocated_shortage or days_remaining <= 4:
        risk_level = "LOW RISK"
    else:
        risk_level = "ON TRACK"

    if not risk_factors and days_early_or_late < 0:
        risk_factors.append(
            f"Production ({production_days}d) + shipping ({shipping_days}d) pushes ship date past CRD by {abs(days_early_or_late)} day(s)."
        )
    elif not risk_factors:
        risk_factors.append("All required materials are available or allocated within CRD buffer.")

    # Separate Order-Level CRD Miss Probability (only when ML bundle is active, otherwise None + rule-based label)
    risk_prob: Optional[float] = None
    model_mode = "rule-based-order-assessment"
    if isinstance(ml_bundle, dict) and ml_bundle.get("model") is not None:
        shortage_ratio = total_unfulfilled / max(1.0, total_required)
        slack_score = max(0.0, min(1.0, (2.0 - days_early_or_late) / 8.0))
        delayed_factor = 0.25 if has_delayed_po else 0.0
        order_prob = min(0.98, max(0.03, 0.55 * slack_score + 0.35 * shortage_ratio + delayed_factor))
        risk_prob = round(order_prob, 3)
        model_mode = f"order-risk-composite+ml (n={ml_bundle.get('training_size', 0)})"

    if risk_level in ("CRITICAL", "HIGH RISK"):
        mitigation = (
            "Expedite incoming PO or create an urgent purchase proposal; "
            "re-run allocation simulation prioritizing affected CRDs."
        )
    elif risk_level == "MEDIUM RISK":
        mitigation = "Monitor supplier shipment milestones closely and prepare safety-stock buffer."
    else:
        mitigation = "Maintain current allocation schedule."

    assumptions = [
        f"Materials ready date: {materials_ready_date.isoformat()} (max of today, confirmed PO ETA, or supplier lead time).",
        f"Production duration: {production_days} day(s); shipping lead time: {shipping_days} day(s).",
        f"Projected Ship Date = {materials_ready_date.isoformat()} + {production_days}d + {shipping_days}d = {projected_ship_date.isoformat()}.",
        f"Latest Safe Procurement Date = CRD ({order.crd_date.isoformat()}) - {production_days}d - {shipping_days}d - {max_supplier_lead}d = {latest_safe_procurement_date.isoformat()}.",
        "Unconfirmed purchase orders are excluded from material readiness.",
    ]

    timeline = [
        {"stage": "Order Created", "date": order.order_created_at.date().isoformat(), "status": "completed"},
        {"stage": "Materials Ready", "date": materials_ready_date.isoformat(), "status": "at_risk" if has_unallocated_shortage else "ready"},
        {"stage": "Production Complete", "date": (materials_ready_date + timedelta(days=production_days)).isoformat(), "status": "projected"},
        {"stage": "Projected Ship Date", "date": projected_ship_date.isoformat(), "status": "late" if days_early_or_late < 0 else "on_time"},
        {"stage": "Customer Request Date (CRD)", "date": order.crd_date.isoformat(), "status": "target"},
    ]

    return {
        "order_id": order.id,
        "order_code": order.order_code,
        "customer_name": order.customer_name,
        "priority_label": order.priority_label,
        "allocation_status": order.allocation_status,
        "status": order.status,
        "crd_date": order.crd_date.isoformat(),
        "days_remaining_until_crd": days_remaining,
        "projected_ship_date": projected_ship_date.isoformat(),
        "latest_safe_procurement_date": latest_safe_procurement_date.isoformat(),
        "procurement_deadline_countdown_days": procurement_countdown_days,
        "days_early_or_late": days_early_or_late,
        "risk_level": risk_level,
        "risk_probability": risk_prob,
        "model_mode": model_mode,
        "main_risk_factors": risk_factors,
        "shortage_materials": shortage_materials,
        "supplier_dependencies": supplier_dependencies,
        "recommended_mitigation": mitigation,
        "assumptions": assumptions,
        "timeline": timeline,
    }


def recalculate_all_order_risks(db: Session, commit: bool = True) -> List[Dict[str, Any]]:
    orders = (
        db.query(CustomerOrder)
        .options(
            joinedload(CustomerOrder.requirements)
            .joinedload(MaterialRequirement.material)
            .joinedload(Material.balance),
            joinedload(CustomerOrder.requirements)
            .joinedload(MaterialRequirement.material)
            .joinedload(Material.supplier),
        )
        .order_by(CustomerOrder.crd_date.asc())
        .all()
    )
    ml_bundle = _fit_delay_model(db, persist_version=False)
    results = []
    for order in orders:
        res = evaluate_order_risk(db, order, ml_bundle=ml_bundle)
        order.projected_ship_date = date.fromisoformat(res["projected_ship_date"])
        if res.get("latest_safe_procurement_date"):
            order.latest_safe_procurement_date = date.fromisoformat(res["latest_safe_procurement_date"])
        order.risk_level = res["risk_level"]
        order.risk_probability = res["risk_probability"]
        order.risk_explanation = " ".join(res["main_risk_factors"])
        if order.status not in ("Cancelled", "Shipped"):
            if res["days_early_or_late"] < -2:
                if order.status not in ("In Production", "Ready to Ship"):
                    order.status = "Delayed"
            elif order.status == "Delayed" and res["days_early_or_late"] >= 0:
                order.status = "Allocated" if order.allocation_status == "Fully Allocated" else "Scheduled"
        results.append(res)
    if commit:
        db.commit()
    return results
