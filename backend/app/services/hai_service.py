import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    AgentStateTransition,
    AgentTask,
    AuditLog,
    CustomerOrder,
    InteractionBenchmarkRun,
    Material,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderProposal,
    Supplier,
    User,
)
from app.services.audit_service import record_audit_log
from app.services.forecasting_service import forecast_material_and_stockout
from app.services.inventory_service import compute_net_availability, get_material_detail
from app.services.problem_solving_service import calculate_material_shortage, create_verified_purchase_proposal
from app.services.realtime_service import realtime_hub
from app.services.risk_service import evaluate_order_risk, predict_all_suppliers_risk, recalculate_all_order_risks

VALID_AGENT_STATES = {
    "IDLE",
    "MONITORING",
    "ANALYZING",
    "DETECTING_PROBLEM",
    "INVESTIGATING",
    "SIMULATING",
    "RECOMMENDING",
    "NEEDS_CLARIFICATION",
    "AWAITING_APPROVAL",
    "EXECUTING",
    "VERIFYING",
    "COMPLETED",
    "FAILED",
    "PAUSED",
}


def transition_task_state(
    db: Session,
    task: AgentTask,
    to_state: str,
    reason: str,
    triggered_by: str = "system",
    progress_pct: Optional[int] = None,
    current_step: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    if to_state not in VALID_AGENT_STATES:
        raise ValueError(f"Invalid agent state: {to_state}")
    from_state = task.state
    task.state = to_state
    if progress_pct is not None:
        task.progress_pct = progress_pct
    if current_step is not None:
        task.current_step = current_step
    if to_state == "COMPLETED":
        task.completed_at = datetime.now(timezone.utc)

    db.add(
        AgentStateTransition(
            task_id=task.id,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            triggered_by=triggered_by,
            metadata_json=metadata or {},
        )
    )
    db.flush()
    realtime_hub.publish_sync(
        "agent_task_updated",
        {"task_code": task.task_code, "from_state": from_state, "to_state": to_state, "progress_pct": task.progress_pct},
    )


def _serialize_task(t: AgentTask) -> Dict[str, Any]:
    return {
        "id": t.id,
        "task_code": t.task_code,
        "user_id": t.user_id,
        "agent_name": t.agent_name,
        "task_type": t.task_type,
        "title": t.title,
        "input_instruction": t.input_instruction,
        "ambiguity_record_id": t.ambiguity_record_id,
        "material_code": t.material_code,
        "order_code": t.order_code,
        "state": t.state,
        "paused_from_state": t.paused_from_state,
        "progress_pct": t.progress_pct,
        "current_step": t.current_step,
        "evidence_json": t.evidence_json,
        "calculation_breakdown": t.calculation_breakdown,
        "explanation_json": t.explanation_json,
        "proposed_action": t.proposed_action,
        "human_modifications": t.human_modifications,
        "result_json": t.result_json,
        "escalated_to_role": t.escalated_to_role,
        "error_message": t.error_message,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
        "completed_at": t.completed_at,
        "transitions": [
            {
                "id": tr.id,
                "from_state": tr.from_state,
                "to_state": tr.to_state,
                "reason": tr.reason,
                "triggered_by": tr.triggered_by,
                "metadata": tr.metadata_json,
                "created_at": tr.created_at,
            }
            for tr in (t.transitions or [])
        ],
    }


def _populate_task_investigation(db: Session, task: AgentTask, actor: str) -> None:
    """Runs real backend services for the assigned task and records state transitions."""
    transition_task_state(db, task, "MONITORING", "Monitoring inventory & order state", actor, 15, "Collecting operational records")
    transition_task_state(db, task, "ANALYZING", "Analyzing task parameters & entity references", actor, 30, "Validating entities in database")

    mcode = (task.material_code or "RM-102").upper()
    ocode = task.order_code.upper() if task.order_code else None

    if task.task_type in ("SIMULATE_PROCUREMENT", "AMBIGUITY_RESOLVED_WORKFLOW", "INVESTIGATE_STOCKOUT", "EARLIEST_SAFE_PROCUREMENT"):
        mat = db.query(Material).options(joinedload(Material.balance), joinedload(Material.supplier)).filter(Material.material_code == mcode).first()
        if not mat:
            transition_task_state(db, task, "FAILED", f"Material '{mcode}' not found in database.", actor, 100, "Validation failed")
            task.error_message = f"Material '{mcode}' not found."
            return

        transition_task_state(db, task, "DETECTING_PROBLEM", f"Evaluating net availability and unallocated demand for {mcode}", actor, 45, f"Checking {mcode} shortage")
        shortage = calculate_material_shortage(db, mcode, target_order_code=ocode)
        stockout = forecast_material_and_stockout(db, mat, commit=False)
        inv = shortage["inventory"]
        demand = shortage["demand"]
        calc = shortage["calculation"]
        primary_sup = next((s for s in shortage["suppliers"] if s["is_primary"]), shortage["suppliers"][0] if shortage["suppliers"] else None)

        transition_task_state(db, task, "INVESTIGATING", f"Retrieved {demand['affected_orders_count']} active orders and {len(shortage['suppliers'])} suppliers", actor, 65, "Evaluating supplier options & CRD impact")
        # Determine proposed qty: uncovered shortage (or safety-stock replenishment)
        uncovered = max(demand["total_unallocated_demand"] - max(0.0, inv["net_availability"]), 0.0)
        proposed_qty = calc["recommended_purchase_qty"] if calc["recommended_purchase_qty"] > 0 else max(uncovered, mat.safety_stock)
        eta_str = primary_sup["expected_delivery_date"] if primary_sup else (date.today() + timedelta(days=mat.lead_time_days)).isoformat()
        sup_id = primary_sup["supplier_id"] if primary_sup else mat.supplier_id
        sup_name = primary_sup["supplier_name"] if primary_sup else (mat.supplier.name if mat.supplier else "Unassigned")

        transition_task_state(db, task, "SIMULATING", f"Simulating replenishment of {proposed_qty:g} {mat.unit} from {sup_name}", actor, 80, "Calculating projected inventory & order coverage")
        proj_net = round(inv["net_availability"] + proposed_qty, 2)
        est_cost = round(proposed_qty * mat.unit_cost, 2)

        task.evidence_json = {
            "material_code": mcode,
            "material_name": mat.name,
            "unit": mat.unit,
            "on_hand": inv["on_hand"],
            "confirmed_incoming": inv["confirmed_incoming"],
            "allocated": inv["allocated"],
            "unconfirmed_po_qty": inv["unconfirmed_po_qty"],
            "net_availability": inv["net_availability"],
            "unallocated_demand": demand["total_unallocated_demand"],
            "uncovered_shortage": round(uncovered, 2),
            "safety_stock": mat.safety_stock,
            "days_remaining": stockout.get("days_remaining"),
            "latest_safe_procurement_date": stockout.get("latest_safe_procurement_date"),
            "affected_orders": demand["affected_orders"],
            "suppliers": shortage["suppliers"],
        }
        task.calculation_breakdown = {
            "net_availability_formula": f"{inv['on_hand']:g} (On-hand) + {inv['confirmed_incoming']:g} (Confirmed Incoming) - {inv['allocated']:g} (Allocated) = {inv['net_availability']:g} {mat.unit}",
            "shortage_formula": f"MAX(0, {demand['total_unallocated_demand']:g} Unallocated Demand - {max(0.0, inv['net_availability']):g} Net Avail) = {uncovered:g} {mat.unit}",
            "recommended_with_safety_stock": calc["recommended_purchase_qty"],
            "projected_net_after_receipt": proj_net,
            "estimated_cost": est_cost,
        }
        task.proposed_action = {
            "action_type": "CREATE_PURCHASE_ORDER",
            "material_code": mcode,
            "material_id": mat.id,
            "supplier_id": sup_id,
            "supplier_name": sup_name,
            "proposed_qty": proposed_qty,
            "original_proposed_qty": proposed_qty,
            "unit": mat.unit,
            "unit_cost": mat.unit_cost,
            "estimated_total_cost": est_cost,
            "expected_delivery_date": eta_str,
            "projected_net_after_receipt": proj_net,
            "orders_covered_count": len(demand["affected_orders"]),
        }
        task.explanation_json = {
            "what_detected": f"{mcode} ({mat.name}) has Net Availability of {inv['net_availability']:g} {mat.unit} against {demand['total_unallocated_demand']:g} {mat.unit} of unallocated active order demand (uncovered shortage: {uncovered:g} {mat.unit}).",
            "why_detected": f"Forecasted stock-out in {stockout.get('days_remaining')} day(s); latest safe procurement date is {stockout.get('latest_safe_procurement_date')}.",
            "records_considered": [f"Material {mcode}", f"{len(demand['affected_orders'])} CustomerOrder(s)", f"{len(shortage['suppliers'])} Supplier(s)"],
            "calculations_performed": [
                task.calculation_breakdown["net_availability_formula"],
                task.calculation_breakdown["shortage_formula"],
            ],
            "affected_orders": [o["order_code"] for o in demand["affected_orders"]],
            "assumptions": [
                "Cancelled and Shipped orders are excluded.",
                "Unconfirmed draft purchase proposals are excluded from confirmed supply.",
            ],
            "alternatives_considered": [
                f"Order exact uncovered shortage ({uncovered:g} {mat.unit})",
                f"Order shortage + safety stock ({calc['recommended_purchase_qty']:g} {mat.unit})",
                "Compare alternate suppliers by lead time and on-time delivery rate",
            ],
            "if_accepted": f"Creates an approved Purchase Order for {proposed_qty:g} {mat.unit} with {sup_name} (ETA {eta_str}), raising projected Net Availability to {proj_net:g} {mat.unit}.",
            "if_rejected": f"{mcode} remains short by {uncovered:g} {mat.unit}, risking CRD misses on {len(demand['affected_orders'])} active order(s).",
        }
        transition_task_state(
            db,
            task,
            "RECOMMENDING",
            f"Prepared recommendation for {proposed_qty:g} {mat.unit} of {mcode}",
            actor,
            90,
            "Awaiting human review & approval",
        )
        transition_task_state(
            db,
            task,
            "AWAITING_APPROVAL",
            "Human approval required before creating Purchase Order",
            actor,
            90,
            "Ready for human review, modification, or approval",
        )
        return

    if task.task_type == "AT_RISK_ORDERS" or task.task_type == "EXPLAIN_ORDER_RISK":
        transition_task_state(db, task, "INVESTIGATING", "Evaluating active customer orders and CRD timelines", actor, 65, "Evaluating CRD risks")
        if ocode:
            order = db.query(CustomerOrder).options(joinedload(CustomerOrder.requirements).joinedload(Material.balance) if False else joinedload(CustomerOrder.requirements)).filter(CustomerOrder.order_code == ocode).first()
            if not order:
                transition_task_state(db, task, "FAILED", f"Order '{ocode}' not found.", actor, 100, "Order lookup failed")
                task.error_message = f"Order '{ocode}' not found."
                return
            risk = evaluate_order_risk(db, order)
            task.evidence_json = risk
            task.calculation_breakdown = {"assumptions": risk["assumptions"], "timeline": risk["timeline"]}
            task.explanation_json = {
                "what_detected": f"Order {ocode} ({order.customer_name}) is {risk['risk_level']} (Projected ship {risk['projected_ship_date']} vs CRD {risk['crd_date']}).",
                "why_detected": "; ".join(risk["main_risk_factors"]),
                "records_considered": [f"Order {ocode}"] + [m["material_code"] for m in risk["shortage_materials"]],
                "calculations_performed": risk["assumptions"],
                "affected_orders": [ocode],
                "assumptions": risk["assumptions"],
                "alternatives_considered": ["Expedite incoming supplier PO", "Create urgent purchase proposal", "Extend CRD with customer"],
                "if_accepted": risk["recommended_mitigation"],
                "if_rejected": "Order remains at risk of missing Customer Request Date.",
            }
            task.result_json = risk
        else:
            all_risks = recalculate_all_order_risks(db, commit=False)
            at_risk = [r for r in all_risks if r["risk_level"] in ("CRITICAL", "HIGH RISK", "MEDIUM RISK")]
            task.evidence_json = {"at_risk_count": len(at_risk), "orders": at_risk[:10]}
            task.result_json = {"at_risk_orders": at_risk}
            task.explanation_json = {
                "what_detected": f"{len(at_risk)} active order(s) face CRD delivery risk.",
                "why_detected": "Material shortages, delayed POs, or production/shipping lead times exceed remaining CRD buffer.",
                "records_considered": [r["order_code"] for r in at_risk[:10]],
                "calculations_performed": ["Projected Ship Date = Materials Ready + Production + Shipping"],
                "affected_orders": [r["order_code"] for r in at_risk],
                "assumptions": ["Unconfirmed POs excluded from material readiness."],
                "alternatives_considered": ["Run MILP allocation optimization", "Expedite blocking material POs"],
                "if_accepted": "Prioritize blocking materials for highest-risk CRDs.",
                "if_rejected": "At-risk orders may miss committed CRDs.",
            }
        transition_task_state(db, task, "COMPLETED", "Order risk investigation completed", actor, 100, "Completed")
        return

    # COMPARE_SUPPLIERS
    transition_task_state(db, task, "INVESTIGATING", f"Comparing supplier reliability and lead times for {mcode}", actor, 70, "Evaluating supplier ML metrics")
    sup_risk = predict_all_suppliers_risk(db, persist_version=False)
    shortage = calculate_material_shortage(db, mcode)
    task.evidence_json = {"material_code": mcode, "suppliers": shortage["suppliers"], "ml_metadata": sup_risk["model_metadata"]}
    task.result_json = {"suppliers": shortage["suppliers"], "ml_metadata": sup_risk["model_metadata"]}
    task.explanation_json = {
        "what_detected": f"Compared {len(shortage['suppliers'])} suppliers for {mcode}.",
        "why_detected": "Evaluated standard lead time, historical on-time delivery rate, and ML delay probability.",
        "records_considered": [s["supplier_code"] for s in shortage["suppliers"]],
        "calculations_performed": [f"Model: {sup_risk['model_metadata']['model_name']} ({sup_risk['model_metadata']['status']})"],
        "affected_orders": [o["order_code"] for o in shortage["demand"]["affected_orders"]],
        "assumptions": ["Historical SupplierDelivery records used chronologically."],
        "alternatives_considered": [f"{s['supplier_name']} ({s['lead_time_days']}d lead)" for s in shortage["suppliers"][:3]],
        "if_accepted": "Select highest-reliability supplier for procurement.",
        "if_rejected": "Keep default assigned supplier.",
    }
    transition_task_state(db, task, "COMPLETED", "Supplier comparison completed", actor, 100, "Completed")


def create_and_run_agent_task(
    db: Session,
    user: User,
    task_type: str,
    title: str,
    material_code: Optional[str] = None,
    order_code: Optional[str] = None,
    input_instruction: Optional[str] = None,
    ambiguity_record_id: Optional[int] = None,
) -> Dict[str, Any]:
    task = AgentTask(
        task_code=f"TSK-{uuid.uuid4().hex[:6].upper()}",
        user_id=user.id,
        agent_name="ProcurementPlannerAgent" if "PROCURE" in task_type or "AMBIGUITY" in task_type else "InventoryInvestigationAgent",
        task_type=task_type,
        title=title,
        input_instruction=input_instruction,
        ambiguity_record_id=ambiguity_record_id,
        material_code=material_code.upper() if material_code else None,
        order_code=order_code.upper() if order_code else None,
        state="IDLE",
        progress_pct=0,
        current_step="Task queued",
    )
    db.add(task)
    db.flush()
    _populate_task_investigation(db, task, user.email)
    record_audit_log(db, action="AGENT_TASK_CREATED", entity_type="AgentTask", entity_id=task.task_code, details={"task_type": task_type, "state": task.state}, user=user)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def modify_task_proposal(
    db: Session,
    task_id: int,
    user: User,
    proposed_qty: Optional[float] = None,
    supplier_id: Optional[int] = None,
    expected_delivery_date: Optional[date] = None,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Collaborative Decision Panel: recalculates projected inventory, coverage, and cost delta."""
    task = db.query(AgentTask).options(joinedload(AgentTask.transitions)).filter(AgentTask.id == task_id).first()
    if not task:
        raise ValueError("Agent task not found.")
    if task.state in ("COMPLETED", "EXECUTING"):
        raise ValueError(f"Cannot modify task in state '{task.state}'.")

    pa = dict(task.proposed_action or {})
    if not pa:
        raise ValueError("This task does not have a modifiable procurement proposal.")

    mcode = pa["material_code"]
    mat = db.query(Material).options(joinedload(Material.balance), joinedload(Material.supplier)).filter(Material.material_code == mcode).first()
    if not mat:
        raise ValueError(f"Material '{mcode}' not found.")

    old_qty = float(pa.get("proposed_qty", 0))
    new_qty = float(proposed_qty) if proposed_qty is not None else old_qty
    if new_qty <= 0:
        raise ValueError("Proposed quantity must be greater than 0.")

    new_sup_id = supplier_id if supplier_id is not None else pa.get("supplier_id", mat.supplier_id)
    sup = db.query(Supplier).filter(Supplier.id == new_sup_id).first()
    if not sup:
        raise ValueError("Selected supplier not found.")

    new_eta = expected_delivery_date or (date.today() + timedelta(days=sup.standard_lead_time_days))
    bal = mat.balance
    net_avail = compute_net_availability(bal.on_hand_qty, bal.confirmed_incoming_qty, bal.allocated_qty) if bal else 0.0
    proj_net = round(net_avail + new_qty, 2)
    new_cost = round(new_qty * mat.unit_cost, 2)
    qty_delta = round(new_qty - old_qty, 2)

    pa.update({
        "proposed_qty": new_qty,
        "supplier_id": sup.id,
        "supplier_name": sup.name,
        "expected_delivery_date": new_eta.isoformat(),
        "projected_net_after_receipt": proj_net,
        "estimated_total_cost": new_cost,
        "last_modified_by": user.email,
        "modification_delta_summary": f"Quantity adjusted by {qty_delta:+g} {mat.unit} ({old_qty:g} -> {new_qty:g}); projected net availability changes to {proj_net:g} {mat.unit}; supplier: {sup.name} (ETA {new_eta.isoformat()}).",
    })
    task.proposed_action = pa

    mods = list(task.human_modifications or [])
    mods.append({
        "modified_by": user.email,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "old_qty": old_qty,
        "new_qty": new_qty,
        "supplier_name": sup.name,
        "expected_delivery_date": new_eta.isoformat(),
        "reason": reason or "Human collaborative adjustment",
    })
    task.human_modifications = mods

    transition_task_state(
        db,
        task,
        "SIMULATING",
        f"Human modified proposal: {old_qty:g} -> {new_qty:g} {mat.unit} with {sup.name}",
        user.email,
        85,
        "Recalculating projected inventory & order coverage",
    )
    transition_task_state(
        db,
        task,
        "AWAITING_APPROVAL",
        pa["modification_delta_summary"],
        user.email,
        90,
        "Updated proposal ready for approval",
    )
    record_audit_log(db, action="AGENT_PROPOSAL_MODIFIED", entity_type="AgentTask", entity_id=task.task_code, details=mods[-1], user=user)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def approve_task_proposal(
    db: Session,
    task_id: int,
    user: User,
    confirmed: bool = False,
    comment: Optional[str] = None,
) -> Dict[str, Any]:
    if user.role.name not in ("PROCUREMENT_MANAGER", "ADMIN"):
        raise PermissionError("Only Procurement Manager or Admin can approve and create a Purchase Order.")
    if not confirmed:
        raise ValueError("Explicit confirmation (confirmed=true) is required to create an approved Purchase Order.")

    task = db.query(AgentTask).options(joinedload(AgentTask.transitions)).filter(AgentTask.id == task_id).first()
    if not task:
        raise ValueError("Agent task not found.")
    if task.state not in ("AWAITING_APPROVAL", "RECOMMENDING"):
        raise ValueError(f"Task is in state '{task.state}' and cannot be approved.")

    pa = dict(task.proposed_action or {})
    if not pa:
        raise ValueError("Task has no proposed action to approve.")

    transition_task_state(db, task, "EXECUTING", "Human approved proposal; creating Purchase Order", user.email, 95, "Creating confirmed Purchase Order")

    mat = db.query(Material).filter(Material.material_code == pa["material_code"]).first()
    eta = date.fromisoformat(pa["expected_delivery_date"]) if pa.get("expected_delivery_date") else (date.today() + timedelta(days=mat.lead_time_days))
    qty = float(pa["proposed_qty"])
    sup_id = int(pa["supplier_id"])

    prop_obj = PurchaseOrderProposal(
        proposal_code=f"PROP-{uuid.uuid4().hex[:6].upper()}",
        supplier_id=sup_id,
        material_id=mat.id,
        proposed_qty=qty,
        unit=mat.unit,
        estimated_unit_cost=mat.unit_cost,
        expected_delivery_date=eta,
        related_orders=task.explanation_json.get("affected_orders", []) if isinstance(task.explanation_json, dict) else [],
        reason=f"Approved via Agent Workspace ({task.task_code}): {comment or 'Human approved'}",
        supporting_data=task.evidence_json or {},
        status="Approved",
        created_by_id=task.user_id,
        reviewed_by_id=user.id,
        review_comment=comment or "Approved in Agent Workspace",
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(prop_obj)
    db.flush()

    po = PurchaseOrder(
        po_number=f"PO-{date.today().year}-{uuid.uuid4().hex[:4].upper()}",
        supplier_id=sup_id,
        status="CONFIRMED",
        is_confirmed=True,
        expected_delivery_date=eta,
        total_cost=round(qty * mat.unit_cost, 2),
        notes=f"Approved in Agent Workspace {task.task_code}. No automated supplier email sent.",
        created_by=user.email,
        approved_by=user.full_name,
        is_demo=False,
    )
    db.add(po)
    db.flush()
    db.add(PurchaseOrderItem(purchase_order_id=po.id, material_id=mat.id, ordered_qty=qty, unit_cost=mat.unit_cost))
    if mat.balance:
        mat.balance.confirmed_incoming_qty = round(mat.balance.confirmed_incoming_qty + qty, 4)
        mat.balance.last_updated_at = datetime.now(timezone.utc)
    prop_obj.created_po_id = po.id

    transition_task_state(db, task, "VERIFYING", f"Created {po.po_number}; verifying inventory & order risk", user.email, 98, "Verifying post-approval state")
    recalculate_all_order_risks(db, commit=False)

    task.result_json = {
        "proposal_code": prop_obj.proposal_code,
        "po_number": po.po_number,
        "approved_qty": float(pa["proposed_qty"]),
        "supplier_name": pa.get("supplier_name"),
        "expected_delivery_date": eta.isoformat(),
        "verified_confirmed_incoming": mat.balance.confirmed_incoming_qty if mat.balance else 0.0,
    }
    transition_task_state(db, task, "COMPLETED", f"Verified {po.po_number} created and incoming supply updated", user.email, 100, "Completed & verified")
    record_audit_log(db, action="AGENT_TASK_APPROVED_PO_CREATED", entity_type="AgentTask", entity_id=task.task_code, details=task.result_json, user=user)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def reject_task_proposal(db: Session, task_id: int, user: User, reason: Optional[str] = None) -> Dict[str, Any]:
    task = db.query(AgentTask).options(joinedload(AgentTask.transitions)).filter(AgentTask.id == task_id).first()
    if not task:
        raise ValueError("Agent task not found.")
    task.result_json = {"rejected_by": user.email, "reason": reason or "Rejected by human reviewer"}
    transition_task_state(db, task, "COMPLETED", f"Human rejected recommendation: {reason or 'No reason'}", user.email, 100, "Rejected by human")
    record_audit_log(db, action="AGENT_TASK_REJECTED", entity_type="AgentTask", entity_id=task.task_code, details=task.result_json, user=user)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def control_agent_task(db: Session, task_id: int, action: str, user: User, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    task = db.query(AgentTask).options(joinedload(AgentTask.transitions)).filter(AgentTask.id == task_id).first()
    if not task:
        raise ValueError("Agent task not found.")

    if action == "pause":
        if task.state in ("COMPLETED", "FAILED", "PAUSED"):
            raise ValueError(f"Cannot pause task in state '{task.state}'.")
        task.paused_from_state = task.state
        transition_task_state(db, task, "PAUSED", "Paused by human operator", user.email, task.progress_pct, "Paused")
    elif action == "resume":
        if task.state != "PAUSED":
            raise ValueError("Task is not paused.")
        target = task.paused_from_state or "AWAITING_APPROVAL"
        task.paused_from_state = None
        transition_task_state(db, task, target, "Resumed by human operator", user.email, task.progress_pct, f"Resumed to {target}")
    elif action == "cancel":
        if task.state == "COMPLETED":
            raise ValueError("Cannot cancel a completed task.")
        task.error_message = "Cancelled by human operator"
        transition_task_state(db, task, "FAILED", "Task cancelled by human operator", user.email, 100, "Cancelled")
    elif action == "retry":
        if task.state != "FAILED":
            raise ValueError("Only FAILED tasks can be retried.")
        task.error_message = None
        _populate_task_investigation(db, task, user.email)
    elif action == "escalate":
        target_role = (extra or {}).get("target_role", "PROCUREMENT_MANAGER")
        task.escalated_to_role = target_role
        transition_task_state(db, task, task.state, f"Escalated to {target_role} by {user.email}", user.email, task.progress_pct, f"Escalated to {target_role}")
    else:
        raise ValueError(f"Unknown control action '{action}'.")

    record_audit_log(db, action=f"AGENT_TASK_{action.upper()}", entity_type="AgentTask", entity_id=task.task_code, details=extra or {}, user=user)
    db.commit()
    db.refresh(task)
    return _serialize_task(task)


def get_hai_evaluation_metrics(db: Session) -> Dict[str, Any]:
    runs = db.query(InteractionBenchmarkRun).order_by(InteractionBenchmarkRun.created_at.desc()).all()

    def _agg(subset: List[InteractionBenchmarkRun]) -> Dict[str, Any]:
        if not subset:
            return {"count": 0, "completion_rate_pct": None, "avg_time_sec": None, "avg_interactions": None, "accuracy_pct": None, "avg_trust": None, "avg_control": None, "avg_effort": None, "recovery_rate_pct": None}
        n = len(subset)
        return {
            "count": n,
            "completion_rate_pct": round(sum(1 for r in subset if r.task_completed) / n * 100, 1),
            "avg_time_sec": round(sum(r.completion_time_sec for r in subset) / n, 1),
            "avg_interactions": round(sum(r.user_interactions_count for r in subset) / n, 1),
            "accuracy_pct": round(sum(1 for r in subset if r.decision_accurate) / n * 100, 1),
            "avg_trust": round(sum(r.trust_score for r in subset) / n, 2),
            "avg_control": round(sum(r.control_score for r in subset) / n, 2),
            "avg_effort": round(sum(r.effort_score for r in subset) / n, 2),
            "recovery_rate_pct": round(sum(1 for r in subset if r.recovered_from_error) / n * 100, 1),
        }

    baseline = [r for r in runs if r.mode == "BASELINE_CHATBOT"]
    workspace = [r for r in runs if r.mode == "AGENT_WORKSPACE"]
    all_tasks = db.query(AgentTask).all()

    return {
        "baseline_chatbot": _agg(baseline),
        "agent_workspace": _agg(workspace),
        "live_workspace_stats": {
            "total_tasks": len(all_tasks),
            "completed_tasks": sum(1 for t in all_tasks if t.state == "COMPLETED"),
            "awaiting_approval": sum(1 for t in all_tasks if t.state == "AWAITING_APPROVAL"),
            "paused_tasks": sum(1 for t in all_tasks if t.state == "PAUSED"),
            "failed_tasks": sum(1 for t in all_tasks if t.state == "FAILED"),
            "human_modifications_count": sum(len(t.human_modifications or []) for t in all_tasks),
        },
        "recent_runs": [
            {
                "id": r.id,
                "protocol_name": r.protocol_name,
                "mode": r.mode,
                "task_completed": r.task_completed,
                "completion_time_sec": r.completion_time_sec,
                "user_interactions_count": r.user_interactions_count,
                "decision_accurate": r.decision_accurate,
                "trust_score": r.trust_score,
                "control_score": r.control_score,
                "effort_score": r.effort_score,
                "notes": r.notes,
            }
            for r in runs[:12]
        ],
    }
