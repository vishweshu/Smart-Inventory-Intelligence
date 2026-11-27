from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", Integer, ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="role")
    permissions = relationship("Permission", secondary=role_permissions, back_populates="roles")


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    roles = relationship("Role", secondary=role_permissions, back_populates="permissions")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    department = Column(String(100), default="Operations")
    is_active = Column(Boolean, default=True, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    onboarding_completed = Column(Boolean, default=False, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    supplier_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    contact_name = Column(String(150), nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(50), nullable=True)
    country = Column(String(100), default="USA")
    standard_lead_time_days = Column(Integer, nullable=False, default=7)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    materials = relationship("Material", back_populates="supplier")
    deliveries = relationship("SupplierDelivery", back_populates="supplier")
    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    material_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    category = Column(String(100), nullable=False, index=True)
    unit = Column(String(32), nullable=False, default="units")
    unit_cost = Column(Float, nullable=False, default=10.0)
    safety_stock = Column(Float, nullable=False, default=20.0)
    reorder_point = Column(Float, nullable=False, default=50.0)
    lead_time_days = Column(Integer, nullable=False, default=7)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="materials")
    balance = relationship("InventoryBalance", back_populates="material", uselist=False, cascade="all, delete-orphan")
    movements = relationship("InventoryMovement", back_populates="material", cascade="all, delete-orphan")
    requirements = relationship("MaterialRequirement", back_populates="material")


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (
        CheckConstraint("on_hand_qty >= 0", name="ck_on_hand_nonneg"),
        CheckConstraint("confirmed_incoming_qty >= 0", name="ck_incoming_nonneg"),
        CheckConstraint("allocated_qty >= 0", name="ck_allocated_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    on_hand_qty = Column(Float, nullable=False, default=0.0)
    confirmed_incoming_qty = Column(Float, nullable=False, default=0.0)
    unconfirmed_po_qty = Column(Float, nullable=False, default=0.0)
    allocated_qty = Column(Float, nullable=False, default=0.0)
    last_updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    material = relationship("Material", back_populates="balance")


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_inv_mov_material_created", "material_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    movement_type = Column(String(64), nullable=False)  # RECEIPT, ADJUSTMENT, ALLOCATION, RELEASE, SHIPMENT
    quantity_delta = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    reference_type = Column(String(64), nullable=True)  # EVENT, PO, ORDER, ALLOCATION
    reference_id = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(String(120), default="system")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    material = relationship("Material", back_populates="movements")


class SupplierDelivery(Base):
    __tablename__ = "supplier_deliveries"

    id = Column(Integer, primary_key=True, index=True)
    delivery_code = Column(String(64), unique=True, nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=True, index=True)
    quantity = Column(Float, nullable=False)
    expected_date = Column(Date, nullable=False)
    actual_date = Column(Date, nullable=True)
    status = Column(String(32), nullable=False, default="SCHEDULED")  # SCHEDULED, DISPATCHED, DELIVERED, DELAYED
    delay_days = Column(Integer, nullable=False, default=0)
    delay_reason = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="deliveries")
    material = relationship("Material")
    purchase_order = relationship("PurchaseOrder")


class CustomerOrder(Base):
    __tablename__ = "customer_orders"
    __table_args__ = (
        Index("ix_orders_crd_priority", "crd_date", "priority_rank"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(32), unique=True, nullable=False, index=True)
    customer_name = Column(String(200), nullable=False, index=True)
    customer_tier = Column(String(32), default="STANDARD", nullable=False)  # STRATEGIC, ENTERPRISE, STANDARD
    priority_label = Column(String(32), default="MEDIUM", nullable=False)  # CRITICAL, HIGH, MEDIUM, LOW
    priority_rank = Column(Integer, default=3, nullable=False)  # 1=highest
    order_created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    crd_date = Column(Date, nullable=False, index=True)
    production_duration_days = Column(Integer, default=3, nullable=False)
    shipping_lead_days = Column(Integer, default=1, nullable=False)
    status = Column(String(32), default="Pending Allocation", nullable=False, index=True)
    allocation_status = Column(String(32), default="Unallocated", nullable=False)  # Unallocated, Partial, Fully Allocated
    projected_ship_date = Column(Date, nullable=True)
    latest_safe_procurement_date = Column(Date, nullable=True)
    risk_level = Column(String(32), default="ON TRACK", nullable=False, index=True)
    risk_probability = Column(Float, nullable=True)
    risk_explanation = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    requirements = relationship("MaterialRequirement", back_populates="order", cascade="all, delete-orphan")
    allocations = relationship("Allocation", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    sku_code = Column(String(64), nullable=False)
    product_name = Column(String(200), nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String(32), default="units", nullable=False)

    order = relationship("CustomerOrder", back_populates="items")


class MaterialRequirement(Base):
    __tablename__ = "material_requirements"
    __table_args__ = (
        UniqueConstraint("order_id", "material_id", name="uq_order_material_req"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    required_qty = Column(Float, nullable=False)
    allocated_qty = Column(Float, nullable=False, default=0.0)
    shortage_qty = Column(Float, nullable=False, default=0.0)

    order = relationship("CustomerOrder", back_populates="requirements")
    material = relationship("Material", back_populates="requirements")


class Allocation(Base):
    __tablename__ = "allocations"
    __table_args__ = (
        Index("ix_alloc_order_material", "order_id", "material_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    allocated_qty = Column(Float, nullable=False, default=0.0)
    unfulfilled_qty = Column(Float, nullable=False, default=0.0)
    sequence_rank = Column(Integer, nullable=False, default=1)
    allocation_reason = Column(Text, nullable=False)
    policy_version = Column(String(64), default="default-crd-priority-ts", nullable=False)
    allocated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    order = relationship("CustomerOrder", back_populates="allocations")
    material = relationship("Material")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, index=True)
    po_number = Column(String(32), unique=True, nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="CONFIRMED")  # DRAFT, CONFIRMED, IN_TRANSIT, RECEIVED, DELAYED, CANCELLED
    is_confirmed = Column(Boolean, default=True, nullable=False)
    expected_delivery_date = Column(Date, nullable=False)
    actual_delivery_date = Column(Date, nullable=True)
    total_cost = Column(Float, default=0.0, nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(String(120), default="system")
    approved_by = Column(String(120), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="purchase_orders")
    items = relationship("PurchaseOrderItem", back_populates="purchase_order", cascade="all, delete-orphan")


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id = Column(Integer, primary_key=True, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    ordered_qty = Column(Float, nullable=False)
    received_qty = Column(Float, default=0.0, nullable=False)
    unit_cost = Column(Float, default=0.0, nullable=False)

    purchase_order = relationship("PurchaseOrder", back_populates="items")
    material = relationship("Material")


class PurchaseOrderProposal(Base):
    __tablename__ = "purchase_order_proposals"

    id = Column(Integer, primary_key=True, index=True)
    proposal_code = Column(String(32), unique=True, nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    proposed_qty = Column(Float, nullable=False)
    unit = Column(String(32), nullable=False)
    estimated_unit_cost = Column(Float, nullable=True)
    expected_delivery_date = Column(Date, nullable=True)
    related_shortages = Column(JSON, default=list, nullable=False)
    related_orders = Column(JSON, default=list, nullable=False)
    reason = Column(Text, nullable=False)
    supporting_data = Column(JSON, default=dict, nullable=False)
    status = Column(String(32), default="Pending Approval", nullable=False, index=True)  # Draft, Pending Approval, Approved, Rejected, Cancelled
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    review_comment = Column(Text, nullable=True)
    created_po_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    supplier = relationship("Supplier")
    material = relationship("Material")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_type_status", "event_type", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(128), unique=True, nullable=False, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    source = Column(String(100), nullable=False, index=True)
    entity_id = Column(String(100), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    payload_hash = Column(String(64), nullable=False, index=True)
    schema_version = Column(String(16), default="1.0", nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)  # PROCESSED, DUPLICATE, FAILED, DEAD_LETTER, REPLAYED
    is_simulated = Column(Boolean, default=False, nullable=False)
    retry_count = Column(Integer, default=0, nullable=False)
    processing_latency_ms = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class EventProcessingLog(Base):
    __tablename__ = "event_processing_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(128), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    source = Column(String(100), nullable=False)
    outcome = Column(String(32), nullable=False)  # PROCESSED, DUPLICATE, FAILED, DEAD_LETTER, REPLAYED
    latency_ms = Column(Float, nullable=True)
    detail = Column(Text, nullable=True)
    is_simulated = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_code = Column(String(32), unique=True, nullable=False, index=True)
    alert_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(24), nullable=False, index=True)  # CRITICAL, HIGH, MEDIUM, LOW
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    related_entity_type = Column(String(64), nullable=True)  # MATERIAL, ORDER, SUPPLIER, EVENT_FEED, PROPOSAL
    related_entity_id = Column(String(100), nullable=True)
    root_cause = Column(Text, nullable=True)
    recommended_response = Column(Text, nullable=True)
    target_roles = Column(JSON, default=list, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    is_acknowledged = Column(Boolean, default=False, nullable=False)
    status = Column(String(32), default="OPEN", nullable=False, index=True)  # OPEN, ACKNOWLEDGED, RESOLVED
    source = Column(String(100), default="system", nullable=False)
    acknowledged_by = Column(String(150), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    recommendation_code = Column(String(32), unique=True, nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    priority = Column(String(24), nullable=False, index=True)  # CRITICAL, HIGH, MEDIUM, LOW
    title = Column(String(255), nullable=False)
    problem_description = Column(Text, nullable=False)
    supporting_evidence = Column(JSON, default=dict, nullable=False)
    suggested_action = Column(Text, nullable=False)
    expected_impact = Column(Text, nullable=False)
    uncertainty_score = Column(Integer, default=15, nullable=False)
    related_records = Column(JSON, default=list, nullable=False)
    action_payload = Column(JSON, default=dict, nullable=False)
    status = Column(String(32), default="OPEN", nullable=False, index=True)  # OPEN, SIMULATED, PROPOSAL_CREATED, RESOLVED, DISMISSED
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(24), nullable=False)  # user | assistant
    message = Column(Text, nullable=False)
    provider_used = Column(String(64), default="local-deterministic", nullable=False)
    structured_response = Column(JSON, nullable=True)
    tool_calls = Column(JSON, default=list, nullable=False)
    ambiguity_record_id = Column(Integer, ForeignKey("ambiguity_records.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AmbiguityRecord(Base):
    __tablename__ = "ambiguity_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    original_input = Column(Text, nullable=False)
    is_ambiguous = Column(Boolean, nullable=False)
    ambiguity_category = Column(String(32), nullable=False, index=True)  # LEXICAL, REFERENTIAL, QUANTITATIVE, TEMPORAL, CONTEXTUAL, SCOPE, INTENT, NO_AMBIGUITY
    unclear_phrase = Column(String(255), nullable=True)
    possible_interpretations = Column(JSON, default=list, nullable=False)
    confidence_score = Column(Float, nullable=False)
    uncertainty_score = Column(Integer, nullable=False)
    uncertainty_band = Column(String(24), nullable=False)  # LOW, MODERATE, HIGH
    context_used = Column(JSON, default=dict, nullable=False)
    clarification_question = Column(Text, nullable=True)
    resolution_status = Column(String(32), default="PENDING", nullable=False, index=True)  # NOT_REQUIRED, PENDING, RESOLVED, CORRECTED
    analysis_mode = Column(String(64), default="local-nlp", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    clarifications = relationship("ClarificationRecord", back_populates="ambiguity_record", cascade="all, delete-orphan")


class ClarificationRecord(Base):
    __tablename__ = "clarification_records"

    id = Column(Integer, primary_key=True, index=True)
    ambiguity_record_id = Column(Integer, ForeignKey("ambiguity_records.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    original_instruction = Column(Text, nullable=False)
    selected_interpretation = Column(Text, nullable=False)
    resolved_instruction = Column(Text, nullable=False)
    parameters_json = Column(JSON, default=dict, nullable=False)
    is_correction = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ambiguity_record = relationship("AmbiguityRecord", back_populates="clarifications")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    user_email = Column(String(255), nullable=True)
    user_role = Column(String(64), nullable=True)
    action = Column(String(120), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(100), nullable=True)
    details = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(120), unique=True, nullable=False, index=True)
    value = Column(JSON, nullable=False)
    category = Column(String(64), default="general", nullable=False)
    description = Column(Text, nullable=True)
    updated_by = Column(String(150), default="system")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# --- ClarityStock AI 2.0 Predictive & Decision Intelligence Models ---

class DemandForecast(Base):
    __tablename__ = "demand_forecasts"
    __table_args__ = (
        Index("ix_demand_forecast_mat_date", "material_id", "forecast_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    forecast_date = Column(Date, nullable=False, index=True)
    horizon_days = Column(Integer, default=14, nullable=False)
    forecast_daily_demand = Column(Float, nullable=False)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(32), default="v2.0", nullable=False)
    confidence_lower = Column(Float, nullable=True)
    confidence_upper = Column(Float, nullable=True)
    assumptions = Column(JSON, default=list, nullable=False)
    is_fallback = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    material = relationship("Material")


class StockoutPrediction(Base):
    __tablename__ = "stockout_predictions"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    current_net_availability = Column(Float, nullable=False)
    forecast_daily_demand = Column(Float, nullable=False)
    days_remaining = Column(Float, nullable=True)
    expected_stockout_date = Column(Date, nullable=True)
    supplier_lead_time_days = Column(Integer, nullable=False)
    latest_safe_procurement_date = Column(Date, nullable=True)
    expected_shortage_qty = Column(Float, default=0.0, nullable=False)
    safety_stock = Column(Float, default=0.0, nullable=False)
    risk_level = Column(String(32), nullable=False, index=True)  # CRITICAL, HIGH, MEDIUM, LOW, HEALTHY
    procurement_urgent = Column(Boolean, default=False, nullable=False)
    confidence_label = Column(String(64), default="Validated ML", nullable=False)
    assumptions = Column(JSON, default=list, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    material = relationship("Material")


class DemandAnomaly(Base):
    __tablename__ = "demand_anomalies"

    id = Column(Integer, primary_key=True, index=True)
    anomaly_code = Column(String(32), unique=True, nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    detection_method = Column(String(64), nullable=False)  # ROLLING_ZSCORE, ISOLATION_FOREST, ORDER_CONCENTRATION
    severity = Column(String(24), nullable=False, index=True)  # CRITICAL, HIGH, MEDIUM, LOW
    baseline_daily_demand = Column(Float, nullable=False)
    observed_daily_demand = Column(Float, nullable=False)
    deviation_pct = Column(Float, nullable=False)
    z_score = Column(Float, nullable=True)
    affected_orders = Column(JSON, default=list, nullable=False)
    status = Column(String(24), default="OPEN", nullable=False, index=True)  # OPEN, ACKNOWLEDGED, RESOLVED
    description = Column(Text, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    material = relationship("Material")


class MLModelVersion(Base):
    __tablename__ = "ml_model_versions"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(64), nullable=False, index=True)
    version = Column(String(32), nullable=False)
    model_type = Column(String(64), nullable=False)
    training_size = Column(Integer, default=0, nullable=False)
    trained_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    status = Column(String(32), default="ACTIVE", nullable=False)  # ACTIVE, FALLBACK
    fallback_reason = Column(Text, nullable=True)
    metrics = Column(JSON, default=dict, nullable=False)
    feature_names = Column(JSON, default=list, nullable=False)


class AgentDecision(Base):
    __tablename__ = "agent_decisions"

    id = Column(Integer, primary_key=True, index=True)
    decision_code = Column(String(32), unique=True, nullable=False, index=True)
    cycle_id = Column(String(64), nullable=False, index=True)
    trigger_event_id = Column(String(128), nullable=True, index=True)
    decision_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(24), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id"), nullable=True, index=True)
    summary = Column(Text, nullable=False)
    evidence = Column(JSON, default=dict, nullable=False)
    simulated_impact = Column(JSON, default=dict, nullable=False)
    status = Column(String(32), default="EVALUATED", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    material = relationship("Material")
    order = relationship("CustomerOrder")


class RecommendationEvidence(Base):
    __tablename__ = "recommendation_evidence"

    id = Column(Integer, primary_key=True, index=True)
    recommendation_id = Column(Integer, ForeignKey("ai_recommendations.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    triggering_event = Column(String(128), nullable=True)
    affected_material = Column(String(32), nullable=True)
    affected_orders = Column(JSON, default=list, nullable=False)
    current_stock = Column(Float, default=0.0, nullable=False)
    net_availability = Column(Float, default=0.0, nullable=False)
    shortage_qty = Column(Float, default=0.0, nullable=False)
    forecasted_stockout_date = Column(Date, nullable=True)
    supplier_lead_time = Column(Integer, nullable=True)
    expected_delivery_date = Column(Date, nullable=True)
    latest_safe_procurement_date = Column(Date, nullable=True)
    risk_factors = Column(JSON, default=list, nullable=False)
    supporting_calculations = Column(JSON, default=dict, nullable=False)
    approval_required = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    recommendation = relationship("AIRecommendation")


class FeedHeartbeat(Base):
    __tablename__ = "feed_heartbeats"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(100), unique=True, nullable=False, index=True)
    last_event_received_at = Column(DateTime(timezone=True), nullable=True)
    last_successful_event_at = Column(DateTime(timezone=True), nullable=True)
    expected_interval_minutes = Column(Integer, default=15, nullable=False)
    status = Column(String(24), default="HEALTHY", nullable=False, index=True)
    consecutive_failures = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ForecastEvaluation(Base):
    __tablename__ = "forecast_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(32), default="v2.0", nullable=False)
    evaluation_date = Column(Date, nullable=False)
    holdout_days = Column(Integer, default=7, nullable=False)
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    mape = Column(Float, nullable=True)
    sample_count = Column(Integer, default=0, nullable=False)
    is_best_model = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    material = relationship("Material")


# --- Human-Agent Interaction (HAI) & Ambiguity-Integrated Workspace Models ---

class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(Integer, primary_key=True, index=True)
    task_code = Column(String(32), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, default="InventoryDecisionAgent")
    task_type = Column(String(64), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    input_instruction = Column(Text, nullable=True)
    ambiguity_record_id = Column(Integer, ForeignKey("ambiguity_records.id"), nullable=True, index=True)
    material_code = Column(String(32), nullable=True, index=True)
    order_code = Column(String(32), nullable=True, index=True)
    state = Column(String(32), nullable=False, default="IDLE", index=True)
    paused_from_state = Column(String(32), nullable=True)
    progress_pct = Column(Integer, nullable=False, default=0)
    current_step = Column(String(255), nullable=True)
    evidence_json = Column(JSON, default=dict, nullable=False)
    calculation_breakdown = Column(JSON, default=dict, nullable=False)
    explanation_json = Column(JSON, default=dict, nullable=False)
    proposed_action = Column(JSON, default=dict, nullable=False)
    human_modifications = Column(JSON, default=list, nullable=False)
    result_json = Column(JSON, default=dict, nullable=False)
    escalated_to_role = Column(String(64), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    transitions = relationship("AgentStateTransition", back_populates="task", cascade="all, delete-orphan", order_by="AgentStateTransition.created_at.asc()")


class AgentStateTransition(Base):
    __tablename__ = "agent_state_transitions"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    from_state = Column(String(32), nullable=False)
    to_state = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False)
    triggered_by = Column(String(150), nullable=False, default="system")
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("AgentTask", back_populates="transitions")


class InteractionBenchmarkRun(Base):
    __tablename__ = "interaction_benchmark_runs"

    id = Column(Integer, primary_key=True, index=True)
    protocol_name = Column(String(100), nullable=False)
    mode = Column(String(32), nullable=False, index=True)  # BASELINE_CHATBOT | AGENT_WORKSPACE
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    task_completed = Column(Boolean, default=True, nullable=False)
    completion_time_sec = Column(Float, nullable=False)
    user_interactions_count = Column(Integer, nullable=False)
    decision_accurate = Column(Boolean, default=True, nullable=False)
    trust_score = Column(Integer, nullable=False, default=4)  # 1..5
    control_score = Column(Integer, nullable=False, default=4)  # 1..5
    effort_score = Column(Integer, nullable=False, default=3)  # 1..5 (lower = less effort)
    recovered_from_error = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
