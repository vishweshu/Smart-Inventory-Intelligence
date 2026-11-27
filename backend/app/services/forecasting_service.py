from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import math
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    CustomerOrder,
    DemandForecast,
    ForecastEvaluation,
    InventoryMovement,
    MLModelVersion,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderItem,
    StockoutPrediction,
)
from app.services.inventory_service import compute_net_availability


def get_daily_consumption_series(
    db: Session,
    material_id: int,
    lookback_days: int = 45,
) -> List[Tuple[date, float]]:
    """Returns chronological daily consumption quantities (positive floats) for a material."""
    today = date.today()
    start_dt = datetime.combine(today - timedelta(days=lookback_days), datetime.min.time(), tzinfo=timezone.utc)
    movements = (
        db.query(InventoryMovement)
        .filter(
            InventoryMovement.material_id == material_id,
            InventoryMovement.movement_type.in_(["CONSUMPTION", "SHIPMENT"]),
            InventoryMovement.created_at >= start_dt,
        )
        .order_by(InventoryMovement.created_at.asc())
        .all()
    )
    by_day: Dict[date, float] = {}
    for m in movements:
        d = m.created_at.date()
        by_day[d] = by_day.get(d, 0.0) + abs(float(m.quantity_delta))
    return sorted(by_day.items(), key=lambda x: x[0])


def _exponential_smoothing_forecast(values: List[float], alpha: float = 0.35) -> float:
    if not values:
        return 0.0
    level = values[0]
    for v in values[1:]:
        level = alpha * v + (1.0 - alpha) * level
    return max(0.1, round(level, 2))


def _moving_average_forecast(values: List[float], window: int = 7) -> float:
    if not values:
        return 0.0
    sub = values[-window:]
    return max(0.1, round(sum(sub) / len(sub), 2))


def _build_rf_features(series: List[Tuple[date, float]], idx: int) -> List[float]:
    d, _ = series[idx]
    vals = [v for _, v in series[:idx]]
    lag1 = vals[-1]
    lag7 = vals[-7] if len(vals) >= 7 else lag1
    roll7 = sum(vals[-7:]) / min(len(vals), 7)
    roll14 = sum(vals[-14:]) / min(len(vals), 14)
    return [float(d.weekday()), float(lag1), float(lag7), float(roll7), float(roll14)]


def _evaluate_models_chronologically(
    series: List[Tuple[date, float]],
    holdout_days: int = 7,
) -> Dict[str, Any]:
    """Evaluates Exponential Smoothing, Moving Average, and RandomForestRegressor
    on a strict chronological holdout (never leaking future data into training).
    """
    n = len(series)
    if n < 14:
        vals = [v for _, v in series]
        fallback_val = _moving_average_forecast(vals) if vals else 0.0
        return {
            "best_model": "moving-average-fallback",
            "model_version": "v2.0-fallback",
            "is_fallback": True,
            "fallback_reason": f"Insufficient historical consumption days ({n} < 14 required for ML holdout).",
            "forecast_daily_demand": fallback_val,
            "mae": None,
            "rmse": None,
            "mape": None,
            "evaluations": [],
            "rf_model": None,
        }

    split_idx = max(7, n - holdout_days)
    train_series = series[:split_idx]
    test_series = series[split_idx:]

    # 1. Baseline 1: Exponential Smoothing (rolling 1-step ahead on holdout)
    es_preds, ma_preds, actuals = [], [], []
    for i in range(split_idx, n):
        hist_vals = [v for _, v in series[:i]]
        es_preds.append(_exponential_smoothing_forecast(hist_vals))
        ma_preds.append(_moving_average_forecast(hist_vals, 7))
        actuals.append(series[i][1])

    def _metrics(preds: List[float], trues: List[float]) -> Tuple[float, float, float]:
        errs = [abs(p - t) for p, t in zip(preds, trues)]
        sq_errs = [(p - t) ** 2 for p, t in zip(preds, trues)]
        pct_errs = [abs(p - t) / max(1.0, t) * 100.0 for p, t in zip(preds, trues)]
        mae = round(sum(errs) / len(errs), 3)
        rmse = round(math.sqrt(sum(sq_errs) / len(sq_errs)), 3)
        mape = round(sum(pct_errs) / len(pct_errs), 2)
        return mae, rmse, mape

    es_mae, es_rmse, es_mape = _metrics(es_preds, actuals)
    ma_mae, ma_rmse, ma_mape = _metrics(ma_preds, actuals)

    candidates = [
        {"model_name": "exponential-smoothing", "mae": es_mae, "rmse": es_rmse, "mape": es_mape},
        {"model_name": "moving-average-7d", "mae": ma_mae, "rmse": ma_rmse, "mape": ma_mape},
    ]

    # 2. Random Forest Regressor (strictly trained on indices < split_idx)
    rf_model = None
    rf_preds: List[float] = []
    if split_idx >= 10:
        X_train, y_train = [], []
        for i in range(1, split_idx):
            X_train.append(_build_rf_features(series, i))
            y_train.append(series[i][1])
        rf_model = RandomForestRegressor(n_estimators=60, max_depth=5, random_state=42)
        rf_model.fit(np.array(X_train, dtype=float), np.array(y_train, dtype=float))
        for i in range(split_idx, n):
            feat = _build_rf_features(series, i)
            rf_preds.append(max(0.1, float(rf_model.predict(np.array([feat], dtype=float))[0])))
        rf_mae, rf_rmse, rf_mape = _metrics(rf_preds, actuals)
        candidates.append({"model_name": "random-forest-regressor", "mae": rf_mae, "rmse": rf_rmse, "mape": rf_mape})

    best = min(candidates, key=lambda c: c["rmse"])

    # Refit winning model on full series up to today for operational forward forecast
    full_vals = [v for _, v in series]
    if best["model_name"] == "random-forest-regressor" and len(series) >= 10:
        X_all = [_build_rf_features(series, i) for i in range(1, n)]
        y_all = [series[i][1] for i in range(1, n)]
        rf_full = RandomForestRegressor(n_estimators=60, max_depth=5, random_state=42)
        rf_full.fit(np.array(X_all, dtype=float), np.array(y_all, dtype=float))
        next_date = date.today() + timedelta(days=1)
        lag1 = full_vals[-1]
        lag7 = full_vals[-7] if len(full_vals) >= 7 else lag1
        roll7 = sum(full_vals[-7:]) / min(len(full_vals), 7)
        roll14 = sum(full_vals[-14:]) / min(len(full_vals), 14)
        pred_val = max(0.1, float(rf_full.predict(np.array([[next_date.weekday(), lag1, lag7, roll7, roll14]]))[0]))
        forecast_daily = round(pred_val, 2)
    elif best["model_name"] == "exponential-smoothing":
        forecast_daily = _exponential_smoothing_forecast(full_vals)
    else:
        forecast_daily = _moving_average_forecast(full_vals, 7)

    return {
        "best_model": best["model_name"],
        "model_version": "v2.0",
        "is_fallback": False,
        "fallback_reason": None,
        "forecast_daily_demand": forecast_daily,
        "mae": best["mae"],
        "rmse": best["rmse"],
        "mape": best["mape"],
        "sample_count": n,
        "holdout_days": len(test_series),
        "evaluations": candidates,
    }


def forecast_material_and_stockout(
    db: Session,
    material: Material,
    horizon_days: int = 14,
    commit: bool = True,
) -> Dict[str, Any]:
    """Runs demand forecasting + stock-out prediction for a single material."""
    today = date.today()
    series = get_daily_consumption_series(db, material.id)
    eval_res = _evaluate_models_chronologically(series, holdout_days=7)

    bal = material.balance
    on_hand = float(bal.on_hand_qty) if bal else 0.0
    confirmed_incoming = float(bal.confirmed_incoming_qty) if bal else 0.0
    allocated = float(bal.allocated_qty) if bal else 0.0
    net_avail = compute_net_availability(on_hand, confirmed_incoming, allocated)

    # Also factor open active order unallocated demand over lead time
    open_reqs = (
        db.query(MaterialRequirement)
        .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
        .filter(
            MaterialRequirement.material_id == material.id,
            CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
        )
        .all()
    )
    unallocated_demand = sum(max(0.0, float(r.required_qty) - float(r.allocated_qty)) for r in open_reqs)

    forecast_daily = eval_res["forecast_daily_demand"]
    if forecast_daily <= 0 and unallocated_demand > 0:
        forecast_daily = round(max(1.0, unallocated_demand / max(1, material.lead_time_days)), 2)

    usable_net = max(0.0, net_avail)
    lead_time = max(1, int(material.lead_time_days))

    if forecast_daily > 0:
        days_remaining = round(usable_net / forecast_daily, 1)
        expected_stockout_date = today + timedelta(days=max(0, int(math.floor(days_remaining))))
        latest_safe_procurement_date = expected_stockout_date - timedelta(days=lead_time)
    else:
        days_remaining = None
        expected_stockout_date = None
        latest_safe_procurement_date = None

    # Expected shortage over supplier lead time + safety stock
    lead_time_demand = round(forecast_daily * lead_time, 2)
    expected_shortage_qty = round(
        max(0.0, max(lead_time_demand, unallocated_demand) + float(material.safety_stock) - usable_net),
        2,
    )

    procurement_urgent = bool(
        (days_remaining is not None and days_remaining <= lead_time)
        or net_avail < float(material.safety_stock)
        or unallocated_demand > usable_net
    )

    if net_avail <= 0 or (days_remaining is not None and days_remaining <= max(2, lead_time * 0.5)):
        risk_level = "CRITICAL"
    elif procurement_urgent or (days_remaining is not None and days_remaining <= lead_time + 3):
        risk_level = "HIGH"
    elif days_remaining is not None and days_remaining <= lead_time + 7:
        risk_level = "MEDIUM"
    elif net_avail < float(material.reorder_point):
        risk_level = "LOW"
    else:
        risk_level = "HEALTHY"

    confidence_label = (
        f"Fallback ({eval_res['fallback_reason']})"
        if eval_res["is_fallback"]
        else f"Validated {eval_res['best_model']} (RMSE {eval_res['rmse']})"
    )

    assumptions = [
        f"Net Availability = {on_hand:g} (On-hand) + {confirmed_incoming:g} (Confirmed Incoming) - {allocated:g} (Allocated) = {net_avail:g} {material.unit}.",
        f"Unconfirmed draft POs ({bal.unconfirmed_po_qty if bal else 0:g} {material.unit}) are excluded.",
        f"Forecast daily demand = {forecast_daily:g} {material.unit}/day via {eval_res['best_model']}.",
        f"Supplier lead time = {lead_time} day(s); Safety stock = {material.safety_stock:g} {material.unit}.",
    ]
    if unallocated_demand > 0:
        assumptions.append(f"Active unallocated order demand = {unallocated_demand:g} {material.unit}.")

    # Persist evaluation, 14-day forecasts, and stockout prediction
    db.query(DemandForecast).filter(DemandForecast.material_id == material.id).delete()
    vals = [v for _, v in series]
    std_dev = float(np.std(vals[-14:])) if len(vals) >= 3 else forecast_daily * 0.2
    for offset in range(1, horizon_days + 1):
        f_date = today + timedelta(days=offset)
        weekday_mult = 0.7 if f_date.weekday() >= 5 else 1.08
        f_qty = round(max(0.1, forecast_daily * weekday_mult), 2)
        db.add(
            DemandForecast(
                material_id=material.id,
                forecast_date=f_date,
                horizon_days=horizon_days,
                forecast_daily_demand=f_qty,
                model_name=eval_res["best_model"],
                model_version=eval_res["model_version"],
                confidence_lower=round(max(0.0, f_qty - 1.28 * std_dev), 2),
                confidence_upper=round(f_qty + 1.28 * std_dev, 2),
                assumptions=assumptions,
                is_fallback=eval_res["is_fallback"],
            )
        )

    for ev in eval_res.get("evaluations", []):
        db.add(
            ForecastEvaluation(
                material_id=material.id,
                model_name=ev["model_name"],
                model_version=eval_res["model_version"],
                evaluation_date=today,
                holdout_days=eval_res.get("holdout_days", 7),
                mae=ev["mae"],
                rmse=ev["rmse"],
                mape=ev["mape"],
                sample_count=eval_res.get("sample_count", 0),
                is_best_model=(ev["model_name"] == eval_res["best_model"]),
            )
        )

    existing_pred = db.query(StockoutPrediction).filter(StockoutPrediction.material_id == material.id).first()
    if not existing_pred:
        existing_pred = StockoutPrediction(material_id=material.id)
        db.add(existing_pred)
    existing_pred.current_net_availability = round(net_avail, 2)
    existing_pred.forecast_daily_demand = round(forecast_daily, 2)
    existing_pred.days_remaining = days_remaining
    existing_pred.expected_stockout_date = expected_stockout_date
    existing_pred.supplier_lead_time_days = lead_time
    existing_pred.latest_safe_procurement_date = latest_safe_procurement_date
    existing_pred.expected_shortage_qty = expected_shortage_qty
    existing_pred.safety_stock = float(material.safety_stock)
    existing_pred.risk_level = risk_level
    existing_pred.procurement_urgent = procurement_urgent
    existing_pred.confidence_label = confidence_label
    existing_pred.assumptions = assumptions

    if commit:
        db.commit()

    return {
        "material_id": material.id,
        "material_code": material.material_code,
        "material_name": material.name,
        "category": material.category,
        "unit": material.unit,
        "current_net_availability": round(net_avail, 2),
        "on_hand_qty": round(on_hand, 2),
        "confirmed_incoming_qty": round(confirmed_incoming, 2),
        "allocated_qty": round(allocated, 2),
        "forecast_daily_demand": round(forecast_daily, 2),
        "days_remaining": days_remaining,
        "expected_stockout_date": expected_stockout_date.isoformat() if expected_stockout_date else None,
        "supplier_lead_time_days": lead_time,
        "latest_safe_procurement_date": latest_safe_procurement_date.isoformat() if latest_safe_procurement_date else None,
        "expected_shortage_qty": expected_shortage_qty,
        "safety_stock": float(material.safety_stock),
        "risk_level": risk_level,
        "procurement_urgent": procurement_urgent,
        "model_name": eval_res["best_model"],
        "model_version": eval_res["model_version"],
        "mae": eval_res["mae"],
        "rmse": eval_res["rmse"],
        "mape": eval_res["mape"],
        "is_fallback": eval_res["is_fallback"],
        "confidence_label": confidence_label,
        "assumptions": assumptions,
    }


def run_all_stockout_forecasts(db: Session, commit: bool = True) -> List[Dict[str, Any]]:
    """Refreshes demand forecasts and stock-out predictions across all materials."""
    # Clear old evaluations for today to avoid duplicates
    db.query(ForecastEvaluation).filter(ForecastEvaluation.evaluation_date == date.today()).delete()
    materials = db.query(Material).options(joinedload(Material.balance)).order_by(Material.material_code.asc()).all()
    results = [forecast_material_and_stockout(db, m, commit=False) for m in materials]

    # Record aggregate MLModelVersion metadata for demand forecasting
    validated = [r for r in results if not r["is_fallback"] and r["rmse"] is not None]
    avg_mae = round(sum(r["mae"] for r in validated) / len(validated), 3) if validated else None
    avg_rmse = round(sum(r["rmse"] for r in validated) / len(validated), 3) if validated else None
    db.query(MLModelVersion).filter(MLModelVersion.model_name == "demand-forecaster").update({"is_active": False})
    db.add(
        MLModelVersion(
            model_name="demand-forecaster",
            version="v2.0",
            model_type="RandomForestRegressor + ExponentialSmoothing Holdout Selector",
            training_size=len(materials),
            is_active=True,
            status="ACTIVE" if validated else "FALLBACK",
            fallback_reason=None if validated else "Insufficient historical consumption records.",
            metrics={"avg_mae": avg_mae, "avg_rmse": avg_rmse, "materials_validated": len(validated)},
            feature_names=["weekday", "lag_1d", "lag_7d", "rolling_mean_7d", "rolling_mean_14d"],
        )
    )
    if commit:
        db.commit()
    return results
