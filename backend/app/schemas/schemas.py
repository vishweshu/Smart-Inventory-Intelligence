from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class LoginRequest(BaseModel):
    email: str
    password: str


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(min_length=6)
    role_name: str
    department: str = "Operations"


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role_name: Optional[str] = None
    department: Optional[str] = None
    is_active: Optional[bool] = None
    onboarding_completed: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role_name: str
    role_display: str
    department: str
    is_active: bool
    is_demo: bool
    onboarding_completed: bool
    last_login_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MaterialOut(BaseModel):
    id: int
    material_code: str
    name: str
    category: str
    unit: str
    unit_cost: float
    on_hand_qty: float
    confirmed_incoming_qty: float
    unconfirmed_po_qty: float
    allocated_qty: float
    net_availability: float
    safety_stock: float
    reorder_point: float
    lead_time_days: int
    status: str
    formula_breakdown: str
    supplier_id: int
    supplier_name: str
    supplier_code: str
    projected_shortage_qty: float
    is_demo: bool
    last_updated_at: datetime


class EventIngestRequest(BaseModel):
    event_id: str
    event_type: str
    timestamp: Optional[datetime] = None
    source: str
    entity_id: str
    payload: Dict[str, Any]
    schema_version: str = "1.0"
    is_simulated: bool = False


class AllocationRunRequest(BaseModel):
    simulate: bool = True
    policy: Optional[Dict[str, Any]] = None


class AmbiguityAnalyzeRequest(BaseModel):
    text: str
    context: Optional[Dict[str, Any]] = None


class ClarificationResolveRequest(BaseModel):
    ambiguity_record_id: int
    selected_interpretation: str
    parameters: Optional[Dict[str, Any]] = None
    is_correction: bool = False


class CopilotQueryRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    resolved_instruction: Optional[str] = None
    ambiguity_record_id: Optional[int] = None


class ProposalCreateRequest(BaseModel):
    material_id: int
    supplier_id: Optional[int] = None
    proposed_qty: float = Field(gt=0)
    expected_delivery_date: Optional[date] = None
    reason: str
    related_orders: List[str] = []
    related_shortages: List[Dict[str, Any]] = []


class ProposalDecisionRequest(BaseModel):
    decision: str  # Approved | Rejected | Cancelled
    comment: Optional[str] = None
    confirmed: bool = False


class SettingUpdateRequest(BaseModel):
    value: Any
