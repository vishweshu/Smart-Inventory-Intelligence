from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.identity import utcnow


class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    location = Column(String(128), nullable=False)
    capacity_units = Column(Float, default=100000.0, nullable=False)
    feed_status = Column(String(32), default="ONLINE", nullable=False)
    last_feed_at = Column(DateTime, default=utcnow, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    balances = relationship("InventoryBalance", back_populates="warehouse")


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    material_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    sku = Column(String(64), unique=True, nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    description = Column(Text, nullable=True)
    unit = Column(String(24), nullable=False, default="kg")
    primary_warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    primary_supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    safety_stock = Column(Float, nullable=False, default=100.0)
    reorder_point = Column(Float, nullable=False, default=200.0)
    min_order_qty = Column(Float, nullable=False, default=50.0)
    lead_time_days = Column(Integer, nullable=False, default=5)
    unit_cost = Column(Float, nullable=False, default=100.0)
    freshness_threshold_minutes = Column(Integer, nullable=False, default=60)
    last_feed_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    warehouse = relationship("Warehouse")
    primary_supplier = relationship("Supplier", foreign_keys=[primary_supplier_id])
    balances = relationship("InventoryBalance", back_populates="material", cascade="all, delete-orphan")
    transactions = relationship("InventoryTransaction", back_populates="material", cascade="all, delete-orphan")


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (UniqueConstraint("material_id", "warehouse_id", name="uq_material_warehouse"),)

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True)
    on_hand_qty = Column(Float, nullable=False, default=0.0)
    allocated_qty = Column(Float, nullable=False, default=0.0)
    version = Column(Integer, nullable=False, default=1)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    material = relationship("Material", back_populates="balances")
    warehouse = relationship("Warehouse", back_populates="balances")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    tx_type = Column(String(32), nullable=False, index=True)  # RECEIVE, CONSUME, ADJUST, ALLOCATE, RELEASE
    quantity = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    reference_type = Column(String(48), nullable=True)  # ORDER, SHIPMENT, EVENT, MANUAL
    reference_id = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(String(64), default="system", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)

    material = relationship("Material", back_populates="transactions")
    warehouse = relationship("Warehouse")
