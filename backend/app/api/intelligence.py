from datetime import date
from typing import List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import enforce_ai_rate_limit, get_current_user, require_roles
from app.models.models import (
    AIConversation,
    AIRecommendation,
    AmbiguityRecord,
    ClarificationRecord,
    User,
)
from app.schemas.schemas import (
    AmbiguityAnalyzeRequest,
    ClarificationResolveRequest,
    CopilotQueryRequest,
)
from app.services.ai_agent_service import handle_copilot_query, tool_generate_purchase_order_proposal
from app.services.allocation_service import run_allocation
from app.services.ambiguity_service import (
    analyze_instruction,
    evaluate_ambiguity_benchmark,
    resolve_clarification,
    validate_and_resolve_ambiguity,
)
from app.services.audit_service import record_audit_log
from app.services.llm_provider import llm_provider

router = APIRouter(prefix="/api", tags=["intelligence"])


@router.get("/ai/status")
def ai_provider_status(_user: User = Depends(get_current_user)):
    return {
        "active_provider": llm_provider.active_provider_name(),
        "llm_configured": llm_provider.is_llm_configured(),
    }


@router.post("/ambiguity/analyze")
def analyze_ambiguity(
    body: AmbiguityAnalyzeRequest,
    user: User = Depends(enforce_ai_rate_limit),
    db: Session = Depends(get_db),
):
    return analyze_instruction(db, body.text, user=user, context=body.context, persist=True)


@router.post("/ambiguity/detect")
def detect_ambiguity_alias(
    body: AmbiguityAnalyzeRequest,
    user: User = Depends(enforce_ai_rate_limit),
    db: Session = Depends(get_db),
):
    return analyze_instruction(db, body.text, user=user, context=body.context, persist=True)


class AmbiguityResolveValidatedBody(BaseModel):
    ambiguity_record_id: int
    selected_interpretation: str
    parameters: Optional[dict] = None
    is_correction: bool = False
    spawn_agent_task: bool = True


@router.post("/ambiguity/resolve")
def resolve_ambiguity_validated(
    body: AmbiguityResolveValidatedBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = validate_and_resolve_ambiguity(
            db,
            ambiguity_record_id=body.ambiguity_record_id,
            selected_interpretation=body.selected_interpretation,
            user=user,
            parameters=body.parameters,
            is_correction=body.is_correction,
            spawn_agent_task=body.spawn_agent_task,
        )
        record_audit_log(
            db,
            action="AMBIGUITY_VALIDATED_AND_RESOLVED",
            entity_type="AmbiguityRecord",
            entity_id=str(body.ambiguity_record_id),
            details={"validation_status": res["validation_status"], "selected": body.selected_interpretation},
            user=user,
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/ambiguity/clarify")
def clarify_ambiguity(
    body: ClarificationResolveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = resolve_clarification(
            db,
            ambiguity_record_id=body.ambiguity_record_id,
            selected_interpretation=body.selected_interpretation,
            user=user,
            parameters=body.parameters,
            is_correction=body.is_correction,
        )
        record_audit_log(
            db,
            action="AMBIGUITY_CLARIFIED" if not body.is_correction else "AMBIGUITY_CORRECTED",
            entity_type="AmbiguityRecord",
            entity_id=str(body.ambiguity_record_id),
            details={"selected": body.selected_interpretation},
            user=user,
        )
        db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/ambiguity/history")
def ambiguity_history(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    records = (
        db.query(AmbiguityRecord)
        .options(joinedload(AmbiguityRecord.clarifications))
        .order_by(AmbiguityRecord.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "original_input": r.original_input,
            "detected_ambiguity": r.is_ambiguous,
            "ambiguity_category": r.ambiguity_category,
            "unclear_phrase": r.unclear_phrase,
            "possible_interpretations": r.possible_interpretations,
            "confidence_score": r.confidence_score,
            "uncertainty_score": r.uncertainty_score,
            "uncertainty_band": r.uncertainty_band,
            "clarification_question": r.clarification_question,
            "resolution_status": r.resolution_status,
            "analysis_mode": r.analysis_mode,
            "created_at": r.created_at,
            "clarifications": [
                {
                    "id": c.id,
                    "selected_interpretation": c.selected_interpretation,
                    "resolved_instruction": c.resolved_instruction,
                    "is_correction": c.is_correction,
                    "created_at": c.created_at,
                }
                for c in r.clarifications
            ],
        }
        for r in records
    ]


@router.get("/ambiguity/benchmark")
def ambiguity_benchmark(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return evaluate_ambiguity_benchmark(db)


@router.get("/ambiguity/{record_id}")
def get_ambiguity_record(
    record_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(AmbiguityRecord)
        .options(joinedload(AmbiguityRecord.clarifications))
        .filter(AmbiguityRecord.id == record_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Ambiguity record not found.")
    return {
        "id": rec.id,
        "original_input": rec.original_input,
        "detected_ambiguity": rec.is_ambiguous,
        "ambiguity_category": rec.ambiguity_category,
        "unclear_phrase": rec.unclear_phrase,
        "possible_interpretations": rec.possible_interpretations,
        "confidence_score": rec.confidence_score,
        "uncertainty_score": rec.uncertainty_score,
        "uncertainty_band": rec.uncertainty_band,
        "clarification_question": rec.clarification_question,
        "resolution_status": rec.resolution_status,
        "created_at": rec.created_at,
        "clarifications": [
            {
                "id": c.id,
                "selected_interpretation": c.selected_interpretation,
                "resolved_instruction": c.resolved_instruction,
                "is_correction": c.is_correction,
                "created_at": c.created_at,
            }
            for c in rec.clarifications
        ],
    }


@router.post("/copilot/query")
def copilot_query(
    body: CopilotQueryRequest,
    user: User = Depends(enforce_ai_rate_limit),
    db: Session = Depends(get_db),
):
    return handle_copilot_query(
        db,
        user=user,
        message=body.message,
        session_id=body.session_id,
        resolved_instruction=body.resolved_instruction,
        ambiguity_record_id=body.ambiguity_record_id,
    )


@router.get("/copilot/history")
def copilot_history(
    session_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(AIConversation).filter(AIConversation.user_id == user.id)
    if session_id:
        query = query.filter(AIConversation.session_id == session_id)
    rows = query.order_by(AIConversation.created_at.asc()).limit(100).all()
    return [
        {
            "id": r.id,
            "session_id": r.session_id,
            "role": r.role,
            "message": r.message,
            "provider_used": r.provider_used,
            "structured_response": r.structured_response,
            "tool_calls": r.tool_calls,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/recommendations")
def list_recommendations(
    status: Optional[str] = None,
    category: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        from app.services.problem_solving_service import sync_recommendation_statuses
        sync_recommendation_statuses(db)
    except Exception:
        pass

    query = db.query(AIRecommendation)
    if status and status != "ALL":
        query = query.filter(AIRecommendation.status == status)
    if category and category != "ALL":
        query = query.filter(AIRecommendation.category == category)
    recs = query.order_by(AIRecommendation.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "recommendation_code": r.recommendation_code,
            "category": r.category,
            "priority": r.priority,
            "title": r.title,
            "problem_description": r.problem_description,
            "supporting_evidence": r.supporting_evidence,
            "suggested_action": r.suggested_action,
            "expected_impact": r.expected_impact,
            "uncertainty_score": r.uncertainty_score,
            "related_records": r.related_records,
            "action_payload": r.action_payload,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in recs
    ]


from app.services.problem_solving_service import (
    calculate_material_shortage,
    create_verified_purchase_proposal,
    execute_recommendation_resolution,
    extract_material_from_recommendation,
    extract_order_from_recommendation,
    generate_recommendation_simulation,
    verify_recommendation_resolution,
)


@router.get("/recommendations/{rec_id}/shortage")
def get_recommendation_shortage(
    rec_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Calculates true shortage and supplier options for the recommendation's target material."""
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")

    mcode = extract_material_from_recommendation(rec)
    if not mcode:
        # Fallback to first material in database if none specified
        first_mat = db.query(Material).first()
        mcode = first_mat.material_code if first_mat else "RM-101"

    ocode = extract_order_from_recommendation(rec)
    try:
        shortage = calculate_material_shortage(db, mcode, target_order_code=ocode)
        return {
            "recommendation_id": rec.id,
            "recommendation_code": rec.recommendation_code,
            "title": rec.title,
            **shortage,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/recommendations/{rec_id}/simulation")
def get_recommendation_simulation(
    rec_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates a non-mutating multi-scenario simulation specific to this recommendation."""
    try:
        return generate_recommendation_simulation(db, rec_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/recommendations/{rec_id}/verify")
def verify_recommendation_status(
    rec_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verifies whether the underlying operational problem is genuinely resolved."""
    try:
        return verify_recommendation_resolution(db, rec_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


class CreateProposalBody(BaseModel):
    supplier_id: int
    proposed_qty: float
    reason: Optional[str] = None
    expected_delivery_date: Optional[date] = None
    related_orders: Optional[List[str]] = None


@router.post("/recommendations/{rec_id}/create-proposal")
def create_proposal_for_rec(
    rec_id: int,
    body: CreateProposalBody,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Creates a verified PurchaseOrderProposal matching actual shortage and supplier parameters."""
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")

    mcode = extract_material_from_recommendation(rec)
    if not mcode:
        raise HTTPException(status_code=400, detail="Recommendation does not specify a target material.")

    try:
        return create_verified_purchase_proposal(
            db,
            material_code=mcode,
            supplier_id=body.supplier_id,
            proposed_qty=body.proposed_qty,
            reason=body.reason or f"Generated to solve {rec.title}",
            user=user,
            expected_delivery_date=body.expected_delivery_date,
            related_orders=body.related_orders,
            recommendation_id=rec.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ResolveRecommendationBody(BaseModel):
    force: bool = False
    reason: Optional[str] = None
    evidence: Optional[str] = None


@router.post("/recommendations/{rec_id}/resolve")
def resolve_recommendation_endpoint(
    rec_id: int,
    body: ResolveRecommendationBody,
    user: User = Depends(require_roles("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "OPERATIONS_MANAGER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Marks recommendation resolved only if problem is genuinely solved, or via documented manual override."""
    try:
        res = execute_recommendation_resolution(
            db,
            recommendation_id=rec_id,
            user=user,
            force=body.force,
            reason=body.reason,
            evidence=body.evidence,
        )
        if not res["resolved"]:
            raise HTTPException(status_code=400, detail=res["message"])
        return res
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{rec_id}/action")
def act_on_recommendation(
    rec_id: int,
    action: str,  # simulate | create_proposal | resolve | dismiss
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(AIRecommendation).filter(AIRecommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")

    if action == "simulate":
        report = generate_recommendation_simulation(db, rec_id)
        rec.status = "SIMULATED"
        db.commit()
        return {"status": "SIMULATED", "simulation": report}

    if action == "create_proposal":
        if user.role.name not in ("INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "ADMIN"):
            raise HTTPException(status_code=403, detail="Your role cannot create purchase proposals.")
        mcode = extract_material_from_recommendation(rec)
        if not mcode:
            raise HTTPException(status_code=400, detail="Recommendation does not specify a target material.")
        shortage = calculate_material_shortage(db, mcode)
        target_qty = shortage["calculation"]["recommended_purchase_qty"]
        primary_sup = next((s for s in shortage["suppliers"] if s["is_primary"]), shortage["suppliers"][0] if shortage["suppliers"] else None)
        if not primary_sup:
            raise HTTPException(status_code=400, detail="No supplier configured for this material. Manual supplier selection required.")

        proposal = create_verified_purchase_proposal(
            db,
            material_code=mcode,
            supplier_id=primary_sup["supplier_id"],
            proposed_qty=target_qty,
            reason=f"From recommendation {rec.recommendation_code}: {rec.suggested_action}",
            user=user,
            recommendation_id=rec.id,
        )
        return {"status": "PROPOSAL_CREATED", "proposal": proposal}

    if action == "resolve":
        verification = verify_recommendation_resolution(db, rec_id)
        if not verification["can_resolve"]:
            raise HTTPException(
                status_code=400,
                detail=verification["message"],
            )
        rec.status = "RESOLVED"
        record_audit_log(db, action="RECOMMENDATION_RESOLVED", entity_type="AIRecommendation", entity_id=rec.recommendation_code, user=user)
        db.commit()
        return {"status": "RESOLVED", "message": "Recommendation verified and marked as resolved."}

    if action == "dismiss":
        rec.status = "DISMISSED"
        record_audit_log(db, action="RECOMMENDATION_DISMISSED", entity_type="AIRecommendation", entity_id=rec.recommendation_code, user=user)
        db.commit()
        return {"status": "DISMISSED"}

    raise HTTPException(status_code=400, detail=f"Unknown action '{action}'.")
