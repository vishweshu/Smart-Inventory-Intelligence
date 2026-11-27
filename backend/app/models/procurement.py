from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.identity import utcnow


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    supplier_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    contact_name = Column(String(128), nullable=True)
    contact_email = Column(String(128), nullable=False)
    contact_phone = Column(String(32), nullable=True)
    city = Column(String(64), nullable=True)
    avg_lead_time_days = Column(Float, default=5.0, nullable=False)
    on_time_delivery_rate = Column(Float, default=90.0, nullable=False)
    avg_delay_days = Column(Float, default=0.5, nullable=False)
    quality_score = Column(Float, default=92.0, nullable=False)
    reliability_score = Column(Float, default=90.0, nullable=False)
    risk_score = Column(Float, default=15.0, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    supplier_materials = relationship("SupplierMaterial", back_populates="supplier", cascade="all, delete-orphan")
    shipments = relationship("IncomingShipment", back_populates="supplier")


class SupplierMaterial(Base):
    __tablename__ = "supplier_materials"

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    unit_cost = Column(Float, nullable=False)
    lead_time_days = Column(Integer, nullable=False, default=5)
    min_order_qty = Column(Float, nullable=False, default=50.0)
    is_preferred = Column(Integer, default=0, nullable=False)

    supplier = relationship("Supplier", back_populates="supplier_materials")
    material = relationship("Material")


class IncomingShipment(Base):
    __tablename__ = "incoming_shipments"

    id = Column(Integer, primary_key=True, index=True)
    shipment_number = Column(String(32), unique=True, nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    status = Column(String(32), default="IN_TRANSIT", nullable=False, index=True)  # CONFIRMED, IN_TRANSIT, DELAYED, RECEIVED, CANCELLED
    promised_date = Column(DateTime, nullable=False)
    expected_arrival_date = Column(DateTime, nullable=False)
    actual_arrival_date = Column(DateTime, nullable=True)
    delay_days = Column(Integer, default=0, nullable=False)
    delay_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="shipments")
    material = relationship("Material")
    warehouse = relationship("Warehouse")
    events = relationship("ShipmentEvent", back_populates="shipment", cascade="all, delete-orphan")


class ShipmentEvent(Base):
    __tablename__ = "shipment_events"

    id = Column(Integer, primary_key=True, index=True)
    shipment_id = Column(Integer, ForeignKey("incoming_shipments.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String(32), nullable=False)
    notes = Column(Text, nullable=True)
    event_timestamp = Column(DateTime, default=utcnow, nullable=False)

    shipment = relationship("IncomingShipment", back_populates="events")


class PurchaseRecommendation(Base):
    __tablename__ = "purchase_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    recommendation_code = Column(String(32), unique=True, nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    preferred_supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    alternative_supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    required_qty = Column(Float, nullable=False)
    suggested_qty = Column(Float, nullable=False)
    approved_qty = Column(Float, nullable=True)
    estimated_unit_cost = Column(Float, nullable=False)
    total_estimated_cost = Column(Float, nullable=False)
    recommended_order_date = Column(DateTime, nullable=False)
    expected_delivery_date = Column(DateTime, nullable=False)
    reason = Column(Text, nullable=False)
    related_orders_json = Column(Text, nullable=False, default="[]")
    expected_crd_impact = Column(Text, nullable=False)
    status = Column(String(32), default="PENDING_APPROVAL", nullable=False, index=True)  # PENDING_APPROVAL, APPROVED, REJECTED, CONVERTED
    dedupe_key = Column(String(128), unique=True, nullable=True, index=True)
    email_draft_preview = Column(Text, nullable=True)
    created_by_agent = Column(String(64), default="ProcurementIntelligenceAgent", nullable=False)
    reviewed_by = Column(String(64), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    material = relationship("Material")
    preferred_supplier = relationship("Supplier", foreign_keys=[preferred_supplier_id])
    alternative_supplier = relationship("Supplier", foreign_keys=[alternative_supplier_id])


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, index=True)
    po_number = Column(String(32), unique=True, nullable=False, index=True)
    recommendation_id = Column(Integer, ForeignKey("purchase_recommendations.id"), nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    status = Column(String(32), default="APPROVED", nullable=False)  # APPROVED, SENT_MANUAL, RECEIVED
    total_amount = Column(Float, nullable=False)
    expected_delivery_date = Column(DateTime, nullable=False)
    approved_by = Column(String(64), nullable=False)
    approved_at = Column(DateTime, default=utcnow, nullable=False)
    email_dispatched_by_human = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    supplier = relationship("Supplier")
    items = relationship("PurchaseOrderItem", back_populates="purchase_order", cascade="all, delete-orphan")


class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"

    id = Column(Integer, primary_key=True, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False)
    line_total = Column(Float, nullable=False)

    purchase_order = relationship("PurchaseOrder", back_populates="items")
    material = relationship("Material")


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(48), nullable=False)
    entity_id = Column(String(64), nullable=False)
    decision = Column(String(24), nullable=False)  # APPROVED, REJECTED, MODIFIED
    approved_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by_username = Column(String(64), nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
