from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class InventoryAdjustRequest(BaseModel):
    material_id: int
    tx_type: str = Field(..., pattern="^(RECEIVE|CONSUME|ADJUST)$")
    quantity: float
    notes: str = ""


class CreateOrderRequest(BaseModel):
    customer_id: int
    product_id: int
    quantity: float = Field(..., gt=0)
    crd_days_from_now: int = Field(default=4, ge=1, le=90)
    order_number: Optional[str] = None


class AllocationSimulateRequest(BaseModel):
    policy: str = Field(default="EARLIEST_CRD")
    prioritize_order_number: Optional[str] = None


class ApprovalDecisionRequest(BaseModel):
    approved_qty: Optional[float] = Field(default=None, gt=0)
    supplier_id: Optional[int] = None
    comments: str = ""


class EventIngestRequest(BaseModel):
    event_id: Optional[str] = None
    event_type: str
    entity_id: str
    entity_version: int = 1
    source: str = "manual_simulator"
    timestamp: Optional[str] = None
    payload: Dict[str, Any]


class ReplayDlqRequest(BaseModel):
    corrected_payload: Optional[Dict[str, Any]] = None


class AlertStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(OPEN|ACKNOWLEDGED|RESOLVED)$")


class CopilotQueryRequest(BaseModel):
    question: str = Field(..., min_length=2)


class WhatIfRequest(BaseModel):
    material_id: Optional[int] = None
    supplier_id: Optional[int] = None
    supplier_delay_days: int = Field(default=0, ge=0, le=30)
    demand_increase_pct: float = Field(default=0.0, ge=0.0, le=300.0)
    inventory_reduction_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    production_lead_time_delta_days: int = Field(default=0, ge=-5, le=20)
    additional_incoming_qty: float = Field(default=0.0, ge=0.0)
    additional_incoming_days: int = Field(default=2, ge=0, le=30)
    alternative_supplier_id: Optional[int] = None
    purchase_qty: float = Field(default=0.0, ge=0.0)


class DemoTriggerRequest(BaseModel):
    action: str
    material_code: Optional[str] = "MAT-001"
    shipment_number: Optional[str] = "SHP-9001"
    quantity: Optional[float] = None
    delay_days: Optional[int] = 4
    dlq_id: Optional[int] = None


class UserRoleUpdateRequest(BaseModel):
    role_name: str
    is_active: Optional[bool] = None
