import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    Alert,
    CustomerOrder,
    DemandAnomaly,
    Material,
    MaterialRequirement,
)
from app.services.forecasting_service import get_daily_consumption_series


def detect_demand_anomalies(
    db: Session,
    material_code: Optional[str] = None,
    z_threshold: float = 2.0,
    min_deviation_pct: float = 35.0,
    commit: bool = True,
) -> List[Dict[str, Any]]:
    """Detects unexpected demand spikes using rolling baseline Z-score + optional IsolationForest,
    plus abnormal short-term order concentration.
    """
    query = db.query(Material).options(joinedload(Material.balance))
    if material_code:
        query = query.filter(Material.material_code == material_code.upper())
    materials = query.order_by(Material.material_code.asc()).all()

    detected: List[Dict[str, Any]] = []
    today = date.today()

    for mat in materials:
        series = get_daily_consumption_series(db, mat.id, lookback_days=45)
        if len(series) < 7:
            continue

        # Baseline strictly excludes the latest 2 days so spikes don't pollute their own baseline
        baseline_vals = [v for _, v in series[:-2]] if len(series) >= 9 else [v for _, v in series[:-1]]
        recent_vals = [v for _, v in series[-2:]]
        observed_daily = round(max(recent_vals), 2)
        baseline_mean = float(np.mean(baseline_vals))
        baseline_std = max(1.0, float(np.std(baseline_vals)))

        z_score = round((observed_daily - baseline_mean) / baseline_std, 2)
        deviation_pct = round(((observed_daily - baseline_mean) / max(1.0, baseline_mean)) * 100.0, 1)

        # Optional IsolationForest corroboration when >= 20 daily points exist
        iso_anomaly = False
        if len(series) >= 20:
            X = np.array([[v, float(d.weekday())] for d, v in series], dtype=float)
            iso = IsolationForest(contamination=0.08, random_state=42)
            preds = iso.fit_predict(X)
            iso_anomaly = bool(preds[-1] == -1 or preds[-2] == -1)

        # Check active order concentration in next 5 days
        open_reqs = (
            db.query(MaterialRequirement)
            .join(CustomerOrder, CustomerOrder.id == MaterialRequirement.order_id)
            .filter(
                MaterialRequirement.material_id == mat.id,
                CustomerOrder.status.notin_(["Cancelled", "Shipped"]),
            )
            .all()
        )
        near_term_orders = [
            r.order.order_code
            for r in open_reqs
            if r.order.crd_date <= today + timedelta(days=7)
        ]
        near_term_qty = sum(
            max(0.0, float(r.required_qty) - float(r.allocated_qty))
            for r in open_reqs
            if r.order.crd_date <= today + timedelta(days=7)
        )
        order_spike = near_term_qty > max(20.0, baseline_mean * 3.0)

        is_spike = (z_score >= z_threshold and deviation_pct >= min_deviation_pct) or (iso_anomaly and deviation_pct >= 25.0)
        if not is_spike and not order_spike:
            # Auto-resolve any open anomaly for this material if condition normalized
            open_anoms = (
                db.query(DemandAnomaly)
                .filter(DemandAnomaly.material_id == mat.id, DemandAnomaly.status == "OPEN")
                .all()
            )
            for oa in open_anoms:
                oa.status = "RESOLVED"
                oa.resolved_at = datetime.now(timezone.utc)
            continue

        method = "ISOLATION_FOREST+ZSCORE" if iso_anomaly else ("ROLLING_ZSCORE" if is_spike else "ORDER_CONCENTRATION")
        severity = "CRITICAL" if (deviation_pct >= 100.0 or z_score >= 3.5) else ("HIGH" if deviation_pct >= 50.0 else "MEDIUM")
        affected_orders = sorted({r.order.order_code for r in open_reqs})
        desc = (
            f"Demand spike on {mat.material_code} ({mat.name}): observed {observed_daily:g} {mat.unit}/day "
            f"vs {baseline_mean:g} baseline (+{deviation_pct:g}%, z={z_score}). "
            f"{len(near_term_orders)} order(s) due within 7 days."
        )

        # Avoid duplicate OPEN anomaly for same material
        existing = (
            db.query(DemandAnomaly)
            .filter(DemandAnomaly.material_id == mat.id, DemandAnomaly.status == "OPEN")
            .first()
        )
        if existing:
            existing.observed_daily_demand = observed_daily
            existing.baseline_daily_demand = round(baseline_mean, 2)
            existing.deviation_pct = deviation_pct
            existing.z_score = z_score
            existing.severity = severity
            existing.detection_method = method
            existing.affected_orders = affected_orders
            existing.description = desc
            anom = existing
        else:
            anom = DemandAnomaly(
                anomaly_code=f"ANM-{uuid.uuid4().hex[:6].upper()}",
                material_id=mat.id,
                detection_method=method,
                severity=severity,
                baseline_daily_demand=round(baseline_mean, 2),
                observed_daily_demand=observed_daily,
                deviation_pct=deviation_pct,
                z_score=z_score,
                affected_orders=affected_orders,
                status="OPEN",
                description=desc,
            )
            db.add(anom)

        # Create deduplicated proactive alert
        existing_alert = (
            db.query(Alert)
            .filter(
                Alert.alert_type == "Demand Spike",
                Alert.related_entity_id == mat.material_code,
                Alert.status != "RESOLVED",
            )
            .first()
        )
        if not existing_alert:
            db.add(
                Alert(
                    alert_code=f"ALT-{uuid.uuid4().hex[:6].upper()}",
                    alert_type="Demand Spike",
                    severity=severity,
                    title=f"Demand spike detected on {mat.material_code} (+{deviation_pct:g}%)",
                    description=desc,
                    related_entity_type="MATERIAL",
                    related_entity_id=mat.material_code,
                    root_cause=f"Observed {observed_daily:g}/day vs {baseline_mean:g}/day rolling baseline (method: {method}).",
                    recommended_response=f"Review stock-out forecast for {mat.material_code} and prepare replenishment proposal.",
                    target_roles=["INVENTORY_PLANNER", "OPERATIONS_MANAGER"],
                    source="anomaly-engine",
                    status="OPEN",
                )
            )

        detected.append(
            {
                "anomaly_code": anom.anomaly_code,
                "material_code": mat.material_code,
                "material_name": mat.name,
                "unit": mat.unit,
                "detection_method": method,
                "severity": severity,
                "baseline_daily_demand": round(baseline_mean, 2),
                "observed_daily_demand": observed_daily,
                "deviation_pct": deviation_pct,
                "z_score": z_score,
                "affected_orders": affected_orders,
                "status": anom.status,
                "description": desc,
            }
        )

    if commit:
        db.commit()
    return detected
