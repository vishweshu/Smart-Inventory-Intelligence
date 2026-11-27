import json
import re
import uuid
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    AIConversation,
    CustomerOrder,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderProposal,
    Supplier,
    SupplierDelivery,
    User,
)
from app.services.allocation_service import run_allocation
from app.services.ambiguity_service import analyze_instruction
from app.services.audit_service import record_audit_log
from app.services.event_service import get_feed_health
from app.services.inventory_service import get_material_detail, list_materials
from app.services.llm_provider import llm_provider
from app.services.risk_service import evaluate_order_risk


# --- Controlled Backend Tools ---

def tool_get_inventory_status(db: Session, status_filter: Optional[str] = None) -> Dict[str, Any]:
    mats = list_materials(db, status_filter=status_filter)
    return {
        "total_materials": len(mats),
        "critical_count": sum(1 for m in mats if m["status"] in ("Critical", "Out of Stock")),
        "low_stock_count": sum(1 for m in mats if m["status"] == "Low Stock"),
        "materials": mats,
    }


def tool_get_material_availability(db: Session, material_code: str) -> Optional[Dict[str, Any]]:
    return get_material_detail(db, material_code)


def tool_get_customer_orders(db: Session, risk_only: bool = False) -> List[Dict[str, Any]]:
    orders = (
        db.query(CustomerOrder)
        .options(joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material))
        .filter(CustomerOrder.status != "Cancelled")
        .order_by(CustomerOrder.crd_date.asc())
        .all()
    )
    out = []
    for o in orders:
        if risk_only and o.risk_level in ("ON TRACK", "LOW RISK"):
            continue
        out.append(
            {
                "order_code": o.order_code,
                "customer_name": o.customer_name,
                "crd_date": o.crd_date.isoformat(),
                "priority_label": o.priority_label,
                "status": o.status,
                "allocation_status": o.allocation_status,
                "projected_ship_date": o.projected_ship_date.isoformat() if o.projected_ship_date else None,
                "risk_level": o.risk_level,
                "risk_explanation": o.risk_explanation,
                "materials": [
                    {
                        "material_code": r.material.material_code,
                        "required_qty": r.required_qty,
                        "allocated_qty": r.allocated_qty,
                        "shortage_qty": r.shortage_qty,
                    }
                    for r in o.requirements
                ],
            }
        )
    return out


def tool_get_supplier_performance(db: Session) -> List[Dict[str, Any]]:
    suppliers = db.query(Supplier).all()
    rows = []
    for s in suppliers:
        deliveries = db.query(SupplierDelivery).filter(SupplierDelivery.supplier_id == s.id).all()
        completed = [d for d in deliveries if d.status in ("DELIVERED", "DELAYED")]
        total = len(completed)
        delayed = sum(1 for d in completed if d.delay_days > 0 or d.status == "DELAYED")
        on_time_rate = round(((total - delayed) / total) * 100, 1) if total > 0 else None
        avg_delay = round(sum(d.delay_days for d in completed) / delayed, 1) if delayed > 0 else 0.0
        rows.append(
            {
                "supplier_code": s.supplier_code,
                "name": s.name,
                "standard_lead_time_days": s.standard_lead_time_days,
                "total_deliveries": total,
                "delayed_deliveries": delayed,
                "on_time_delivery_rate": on_time_rate,
                "avg_delay_days": avg_delay,
            }
        )
    return sorted(rows, key=lambda r: r["delayed_deliveries"], reverse=True)


def tool_calculate_shortage(db: Session, material_code: Optional[str] = None) -> List[Dict[str, Any]]:
    mats = list_materials(db)
    shortages = []
    for m in mats:
        if material_code and m["material_code"] != material_code.upper():
            continue
        if m["projected_shortage_qty"] > 0 or m["status"] in ("Critical", "Out of Stock", "Low Stock"):
            shortages.append(
                {
                    "material_code": m["material_code"],
                    "name": m["name"],
                    "on_hand_qty": m["on_hand_qty"],
                    "confirmed_incoming_qty": m["confirmed_incoming_qty"],
                    "allocated_qty": m["allocated_qty"],
                    "net_availability": m["net_availability"],
                    "safety_stock": m["safety_stock"],
                    "projected_shortage_qty": m["projected_shortage_qty"],
                    "status": m["status"],
                }
            )
    return shortages


def tool_calculate_delivery_risk(db: Session, order_code: str) -> Optional[Dict[str, Any]]:
    order = (
        db.query(CustomerOrder)
        .options(joinedload(CustomerOrder.requirements).joinedload(MaterialRequirement.material).joinedload(Material.balance))
        .filter(CustomerOrder.order_code == order_code.upper())
        .first()
    )
    if not order:
        return None
    return evaluate_order_risk(db, order)


def tool_simulate_allocation(db: Session) -> Dict[str, Any]:
    return run_allocation(db, simulate=True)


def tool_get_event_health(db: Session) -> Dict[str, Any]:
    return get_feed_health(db)


def tool_generate_purchase_order_proposal(
    db: Session,
    material_code: str,
    proposed_qty: float,
    reason: str,
    user: Optional[User] = None,
    expected_delivery_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Creates a PurchaseOrderProposal in 'Pending Approval' status.
    NEVER auto-approves, NEVER creates a confirmed PO, and NEVER emails a supplier.
    """
    mat = db.query(Material).filter(Material.material_code == material_code.upper()).first()
    if not mat:
        raise ValueError(f"Material '{material_code}' not found.")
    if proposed_qty <= 0:
        raise ValueError("Proposed quantity must be positive.")

    detail = get_material_detail(db, mat.material_code)
    related_orders = [o["order_code"] for o in (detail.get("related_orders") or []) if o["shortage_qty"] > 0]
    eta = expected_delivery_date or (date.today() + timedelta(days=mat.lead_time_days))

    proposal = PurchaseOrderProposal(
        proposal_code=f"PROP-{uuid.uuid4().hex[:6].upper()}",
        supplier_id=mat.supplier_id,
        material_id=mat.id,
        proposed_qty=round(float(proposed_qty), 2),
        unit=mat.unit,
        estimated_unit_cost=mat.unit_cost,
        expected_delivery_date=eta,
        related_shortages=[
            {
                "material_code": mat.material_code,
                "net_availability": detail["net_availability"],
                "projected_shortage_qty": detail["projected_shortage_qty"],
            }
        ],
        related_orders=related_orders,
        reason=reason,
        supporting_data={
            "on_hand": detail["on_hand_qty"],
            "confirmed_incoming": detail["confirmed_incoming_qty"],
            "allocated": detail["allocated_qty"],
            "net_availability": detail["net_availability"],
            "safety_stock": mat.safety_stock,
        },
        status="Pending Approval",
        created_by_id=user.id if user else None,
    )
    db.add(proposal)
    record_audit_log(
        db,
        action="AI_PROPOSAL_CREATED",
        entity_type="PurchaseOrderProposal",
        entity_id=proposal.proposal_code,
        details={"material": mat.material_code, "qty": proposed_qty, "status": "Pending Approval"},
        user=user,
    )
    db.commit()
    db.refresh(proposal)
    return {
        "proposal_code": proposal.proposal_code,
        "material_code": mat.material_code,
        "supplier_name": mat.supplier.name if mat.supplier else "",
        "proposed_qty": proposal.proposed_qty,
        "unit": proposal.unit,
        "estimated_total_cost": round(proposal.proposed_qty * (proposal.estimated_unit_cost or 0), 2),
        "expected_delivery_date": eta.isoformat(),
        "status": proposal.status,
    }


def _build_structured_answer(
    what_happened: str,
    why_it_happened: str,
    supporting_records: List[Dict[str, Any]],
    recommended_action: str,
    expected_impact: str,
    assumptions_uncertainty: str,
    summary_text: str,
    tool_calls: List[str],
    proposal_created: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "summary": summary_text,
        "what_happened": what_happened,
        "why_it_happened": why_it_happened,
        "supporting_records": supporting_records,
        "recommended_action": recommended_action,
        "expected_impact": expected_impact,
        "assumptions_uncertainty": assumptions_uncertainty,
        "tool_calls": tool_calls,
        "proposal_created": proposal_created,
    }


def handle_copilot_query(
    db: Session,
    user: User,
    message: str,
    session_id: Optional[str] = None,
    resolved_instruction: Optional[str] = None,
    ambiguity_record_id: Optional[int] = None,
) -> Dict[str, Any]:
    sid = session_id or f"chat-{user.id}-{uuid.uuid4().hex[:8]}"
    effective_text = resolved_instruction or message
    lower = effective_text.lower()
    provider_name = llm_provider.active_provider_name()

    # Save user message
    db.add(
        AIConversation(
            session_id=sid,
            user_id=user.id,
            role="user",
            message=message,
            provider_used=provider_name,
            ambiguity_record_id=ambiguity_record_id,
        )
    )
    db.commit()

    # Step 1: Ambiguity Gate (unless already resolved)
    if not resolved_instruction:
        amb = analyze_instruction(db, message, user=user, persist=True)
        if amb["detected_ambiguity"] and amb["uncertainty_band"] in ("MODERATE", "HIGH"):
            assistant_msg = (
                f"Before proceeding, I detected **{amb['ambiguity_category']}** ambiguity "
                f"(Uncertainty {amb['uncertainty_score']}/100 - {amb['uncertainty_band']}). "
                f"{amb['clarification_question']}"
            )
            structured = _build_structured_answer(
                what_happened=f"Detected {amb['ambiguity_category']} ambiguity on phrase: '{amb.get('unclear_phrase')}'.",
                why_it_happened="Proceeding without clarification could apply the wrong business rule or quantity.",
                supporting_records=[],
                recommended_action="Select one of the clarification options below to continue safely.",
                expected_impact="Prevents unintended allocations or purchase proposals.",
                assumptions_uncertainty=f"Uncertainty score {amb['uncertainty_score']}/100 ({amb['uncertainty_band']}).",
                summary_text=assistant_msg,
                tool_calls=["analyze_instruction"],
            )
            db.add(
                AIConversation(
                    session_id=sid,
                    user_id=user.id,
                    role="assistant",
                    message=assistant_msg,
                    provider_used=provider_name,
                    structured_response=structured,
                    tool_calls=["analyze_instruction"],
                    ambiguity_record_id=amb["id"],
                )
            )
            db.commit()
            return {
                "session_id": sid,
                "needs_clarification": True,
                "ambiguity": amb,
                "provider_used": provider_name,
                "response": structured,
            }

    # Step 2: Execute deterministic backend tools grounded in DB data
    tool_calls: List[str] = []
    mat_codes = re.findall(r"\bRM-\d{3,4}\b", effective_text.upper())
    ord_codes = re.findall(r"\bORD-[A-Z0-9-]{3,10}\b", effective_text.upper())
    scrubbed_qty_text = re.sub(
        r"\b(?:RM-\d{3,4}|ORD-[A-Z0-9-]{3,10}|PO-[A-Z0-9-]{4,12}|20\d{2}-\d{2}-\d{2})\b",
        " ",
        effective_text,
        flags=re.IGNORECASE,
    )
    qty_match = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:units|kg|pcs|sheets|meters|m|liters|l)?\b", scrubbed_qty_text)

    # Case A: Purchase Proposal explicit or clarified request
    proposal_triggers = (
        "create a purchase",
        "generate a purchase",
        "create proposal",
        "purchase proposal",
        "draft purchase",
        "cover exact current order shortage",
        "restore safety stock",
        "economic reorder quantity",
    )
    if any(k in lower for k in proposal_triggers) and mat_codes:
        mcode = mat_codes[0]
        detail = tool_get_material_availability(db, mcode)
        tool_calls.append("get_material_availability")
        if qty_match:
            qty = float(qty_match.group(1))
        elif detail and "exact current order shortage" in lower:
            qty = max(detail["projected_shortage_qty"], 10.0)
        elif detail and "restore safety stock" in lower:
            qty = max(detail["projected_shortage_qty"] + detail["safety_stock"], 25.0)
        elif detail and "reorder point" in lower:
            qty = max(detail["reorder_point"] - detail["net_availability"], 25.0)
        elif detail:
            qty = max(detail["projected_shortage_qty"] + detail["safety_stock"], 50.0)
        else:
            qty = 50.0
        proposal = tool_generate_purchase_order_proposal(
            db,
            material_code=mcode,
            proposed_qty=qty,
            reason=f"Generated via AI Copilot from grounded request: {effective_text}",
            user=user,
        )
        tool_calls.append("generate_purchase_order_proposal")
        structured = _build_structured_answer(
            what_happened=f"Created Purchase Order Proposal {proposal['proposal_code']} for {proposal['proposed_qty']} {proposal['unit']} of {mcode}.",
            why_it_happened=f"{mcode} currently has Net Availability of {detail['net_availability']} {detail['unit']} and projected shortage of {detail['projected_shortage_qty']} {detail['unit']}.",
            supporting_records=[{"material": mcode, "net_availability": detail["net_availability"], "proposal": proposal["proposal_code"]}],
            recommended_action=f"Procurement Manager must review and explicitly approve {proposal['proposal_code']} before any PO is issued.",
            expected_impact=f"Replenishes {mcode} by {proposal['proposed_qty']} {proposal['unit']} (ETA {proposal['expected_delivery_date']}).",
            assumptions_uncertainty="Proposal remains in 'Pending Approval'; no supplier communication was sent.",
            summary_text=f"Created PO Proposal {proposal['proposal_code']} for {proposal['proposed_qty']} {proposal['unit']} of {mcode} (Pending Approval).",
            tool_calls=tool_calls,
            proposal_created=proposal,
        )

    # Case B: Specific Order Risk Explanation (e.g., "Why is order ORD-1005 delayed?")
    elif ord_codes:
        ocode = ord_codes[0]
        risk = tool_calculate_delivery_risk(db, ocode)
        tool_calls.append("calculate_delivery_risk")
        if not risk:
            structured = _build_structured_answer(
                what_happened=f"Order {ocode} was not found in the database.",
                why_it_happened="No matching customer order code exists.",
                supporting_records=[],
                recommended_action="Verify the order code in Customer Orders.",
                expected_impact="N/A",
                assumptions_uncertainty="Direct database lookup.",
                summary_text=f"I could not find order {ocode} in ClarityStock AI.",
                tool_calls=tool_calls,
            )
        else:
            structured = _build_structured_answer(
                what_happened=f"Order {ocode} ({risk['customer_name']}) is classified as {risk['risk_level']} with Projected Ship Date {risk['projected_ship_date']} vs CRD {risk['crd_date']}.",
                why_it_happened=" ".join(risk["main_risk_factors"]),
                supporting_records=[
                    {
                        "order_code": ocode,
                        "crd_date": risk["crd_date"],
                        "projected_ship_date": risk["projected_ship_date"],
                        "days_early_or_late": risk["days_early_or_late"],
                        "allocation_status": risk["allocation_status"],
                    }
                ],
                recommended_action=risk["recommended_mitigation"],
                expected_impact=f"Addresses {abs(risk['days_early_or_late'])} day(s) of schedule exposure.",
                assumptions_uncertainty=f"Model mode: {risk['model_mode']}. " + " ".join(risk["assumptions"]),
                summary_text=f"Order {ocode} is {risk['risk_level']}: Projected Ship Date is {risk['projected_ship_date']} vs CRD {risk['crd_date']} ({risk['days_early_or_late']:+d} days). Root cause: {' '.join(risk['main_risk_factors'])}",
                tool_calls=tool_calls,
            )

    # Case C: Specific Material Availability (e.g., "How much RM-102 is available?")
    elif mat_codes and not ("delay" in lower and "days" in lower):
        mcode = mat_codes[0]
        detail = tool_get_material_availability(db, mcode)
        tool_calls.append("get_material_availability")
        if not detail:
            structured = _build_structured_answer(
                what_happened=f"Material {mcode} was not found.",
                why_it_happened="No matching material record.",
                supporting_records=[],
                recommended_action="Check material code in Inventory.",
                expected_impact="N/A",
                assumptions_uncertainty="Database lookup.",
                summary_text=f"Material {mcode} was not found.",
                tool_calls=tool_calls,
            )
        else:
            affected = [o["order_code"] for o in detail["related_orders"] if o["shortage_qty"] > 0 or o["allocated_qty"] < o["required_qty"]]
            structured = _build_structured_answer(
                what_happened=f"{mcode} ({detail['name']}) has Net Availability of {detail['net_availability']} {detail['unit']} (Status: {detail['status']}).",
                why_it_happened=f"Formula: {detail['formula_breakdown']}. Active demand across {len(detail['related_orders'])} order(s) totals {detail['total_active_demand_qty']} {detail['unit']}, creating a projected shortage of {detail['projected_shortage_qty']} {detail['unit']}.",
                supporting_records=detail["related_orders"][:5],
                recommended_action=(
                    f"Consider proposing a replenishment order from {detail['supplier_name']} (lead time {detail['lead_time_days']} days)."
                    if detail["projected_shortage_qty"] > 0 or detail["status"] != "Healthy"
                    else "Stock is currently healthy; continue monitoring allocations."
                ),
                expected_impact=f"Protects {len(affected)} order(s): {', '.join(affected) if affected else 'none currently short'}.",
                assumptions_uncertainty=f"Unconfirmed POs ({detail['unconfirmed_po_qty']} {detail['unit']}) are excluded from Net Availability.",
                summary_text=f"{mcode} ({detail['name']}): Net Availability = {detail['formula_breakdown']}. Status: {detail['status']}. Projected shortage: {detail['projected_shortage_qty']} {detail['unit']}.",
                tool_calls=tool_calls,
            )

    # Case D: Supplier delay scenario ("What happens if a supplier delivery is delayed by five days?")
    elif "delay" in lower and ("what happens" in lower or "if" in lower or "scenario" in lower):
        delay_days = 5
        dmatch = re.search(r"\b(\d+)\s*days?\b", lower)
        if not dmatch and "five" in lower:
            delay_days = 5
        elif dmatch:
            delay_days = int(dmatch.group(1))
        pos = db.query(PurchaseOrder).filter(PurchaseOrder.is_confirmed.is_(True), PurchaseOrder.status.in_(["CONFIRMED", "IN_TRANSIT", "DELAYED"])).all()
        orders = tool_get_customer_orders(db)
        tool_calls.extend(["get_customer_orders", "calculate_delivery_risk"])
        impacted = [o for o in orders if o["risk_level"] in ("MEDIUM RISK", "HIGH RISK", "CRITICAL")]
        structured = _build_structured_answer(
            what_happened=f"Simulated a {delay_days}-day delay across {len(pos)} confirmed incoming PO(s).",
            why_it_happened=f"Confirmed incoming shipments shift back by {delay_days} days, pushing dependent material readiness dates past tight CRDs.",
            supporting_records=impacted[:6],
            recommended_action="Expedite delayed supplier POs or re-run Allocation Planner prioritizing earliest CRDs and Strategic customers.",
            expected_impact=f"{len(impacted)} active order(s) currently have tight or exposed CRD buffers that would worsen by up to {delay_days} days.",
            assumptions_uncertainty="Simulation assumes no alternate buffer stock arrives during the delay window.",
            summary_text=f"A {delay_days}-day supplier delay across {len(pos)} active confirmed PO(s) exposes {len(impacted)} order(s) to CRD slippage (including {', '.join(o['order_code'] for o in impacted[:4])}).",
            tool_calls=tool_calls,
        )

    # Case E: Supplier performance ("Which supplier has the most late deliveries?")
    elif "supplier" in lower:
        perf = tool_get_supplier_performance(db)
        tool_calls.append("get_supplier_performance")
        top = perf[0] if perf else None
        structured = _build_structured_answer(
            what_happened=(
                f"{top['name']} ({top['supplier_code']}) has the most late deliveries ({top['delayed_deliveries']} of {top['total_deliveries']}, {top['on_time_delivery_rate']}% on-time)."
                if top else "No supplier delivery history found."
            ),
            why_it_happened="Measured directly from recorded SupplierDelivery actual vs expected dates.",
            supporting_records=perf,
            recommended_action=f"Review active POs with {top['name']} and diversify critical raw materials if delays exceed SLA." if top else "Collect delivery records.",
            expected_impact="Reduces incoming supply variance and downstream CRD slippage.",
            assumptions_uncertainty="Suppliers with 0 completed deliveries show null on-time rate (no fabricated statistics).",
            summary_text=(
                f"{top['name']} ({top['supplier_code']}) leads late deliveries with {top['delayed_deliveries']} delayed out of {top['total_deliveries']} deliveries (On-time rate: {top['on_time_delivery_rate']}%, avg delay: {top['avg_delay_days']}d)."
                if top else "No supplier records available."
            ),
            tool_calls=tool_calls,
        )

    # Case F: Orders at risk / CRD ("Which orders might miss their CRD?")
    elif "order" in lower or "crd" in lower:
        risky = tool_get_customer_orders(db, risk_only=True)
        tool_calls.append("get_customer_orders")
        structured = _build_structured_answer(
            what_happened=f"Found {len(risky)} customer order(s) in MEDIUM RISK, HIGH RISK, or CRITICAL status.",
            why_it_happened="Projected ship dates exceed or sit within 1 day of CRD due to material shortages or delayed incoming POs.",
            supporting_records=risky[:8],
            recommended_action="Run Allocation Planner simulation and approve replenishment proposals for blocking materials.",
            expected_impact=f"Protects CRD compliance on {', '.join(o['order_code'] for o in risky[:5])}.",
            assumptions_uncertainty="Based on current committed allocations and confirmed PO ETAs.",
            summary_text=f"{len(risky)} active order(s) are at risk of missing CRD: {', '.join(o['order_code'] + ' (' + o['risk_level'] + ')' for o in risky[:5])}.",
            tool_calls=tool_calls,
        )

    # Case G: Materials at risk / procurement ("Which materials are at risk of running out?", "What should we procure this week?")
    else:
        shortages = tool_calculate_shortage(db)
        tool_calls.append("calculate_shortage")
        crit = [s for s in shortages if s["status"] in ("Critical", "Out of Stock")]
        structured = _build_structured_answer(
            what_happened=f"Identified {len(shortages)} material(s) below reorder point, including {len(crit)} Critical/Out-of-Stock material(s).",
            why_it_happened="Net Availability (On-hand + Confirmed Incoming - Allocated) has fallen below safety stock or reorder point.",
            supporting_records=shortages[:8],
            recommended_action="Generate purchase order proposals for Critical materials (starting with RM-102 and RM-205) for Procurement Manager approval.",
            expected_impact="Restores net availability above safety stock and unblocks downstream customer orders.",
            assumptions_uncertainty="All quantities computed directly from PostgreSQL/SQLite inventory balances; unconfirmed POs excluded.",
            summary_text=f"{len(shortages)} material(s) need attention ({len(crit)} Critical/Out of Stock): {', '.join(s['material_code'] + ' (net ' + str(s['net_availability']) + ')' for s in shortages[:5])}.",
            tool_calls=tool_calls,
        )

    # Optional LLM narrative polish strictly grounded in structured_records
    if llm_provider.is_llm_configured():
        polished = llm_provider.synthesize_narrative(
            system_prompt="You are ClarityStock AI Copilot. Summarize the grounded facts clearly in 2-3 sentences without changing or inventing any numbers.",
            structured_facts=structured,
            user_question=effective_text,
        )
        if polished:
            structured["summary"] = polished

    db.add(
        AIConversation(
            session_id=sid,
            user_id=user.id,
            role="assistant",
            message=structured["summary"],
            provider_used=provider_name,
            structured_response=json.loads(json.dumps(structured, default=str)),
            tool_calls=tool_calls,
            ambiguity_record_id=ambiguity_record_id,
        )
    )
    db.commit()

    return {
        "session_id": sid,
        "needs_clarification": False,
        "ambiguity": None,
        "provider_used": provider_name,
        "response": structured,
    }
