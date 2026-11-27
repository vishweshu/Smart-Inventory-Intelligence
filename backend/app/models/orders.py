from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.identity import utcnow


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    customer_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    industry = Column(String(64), nullable=True)
    city = Column(String(64), nullable=True)
    tier = Column(String(32), default="ENTERPRISE", nullable=False)
    contact_email = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    orders = relationship("CustomerOrder", back_populates="customer")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    product_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    sku = Column(String(64), unique=True, nullable=False)
    category = Column(String(64), nullable=False)
    production_lead_time_days = Column(Integer, nullable=False, default=3)
    unit_price = Column(Float, nullable=False, default=5000.0)
    description = Column(Text, nullable=True)

    bom_items = relationship("BillOfMaterial", back_populates="product", cascade="all, delete-orphan")


class BillOfMaterial(Base):
    __tablename__ = "bills_of_materials"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    qty_per_unit = Column(Float, nullable=False)

    product = relationship("Product", back_populates="bom_items")
    material = relationship("Material")


class CustomerOrder(Base):
    __tablename__ = "customer_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(32), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    status = Column(String(32), default="CONFIRMED", nullable=False, index=True)
    priority_rank = Column(Integer, default=999, nullable=False)
    order_date = Column(DateTime, default=utcnow, nullable=False)
    crd = Column(DateTime, nullable=False, index=True)
    production_lead_time_days = Column(Integer, nullable=False, default=3)
    material_readiness_date = Column(DateTime, nullable=True)
    expected_completion_date = Column(DateTime, nullable=True)
    projected_ship_date = Column(DateTime, nullable=True)
    predicted_delay_days = Column(Integer, default=0, nullable=False)
    risk_score = Column(Float, default=0.0, nullable=False)
    risk_level = Column(String(16), default="GREEN", nullable=False, index=True)  # GREEN, YELLOW, ORANGE, RED
    risk_explanation = Column(Text, nullable=True)
    recommended_action = Column(Text, nullable=True)
    allocation_status = Column(String(32), default="UNALLOCATED", nullable=False)  # FULL, PARTIAL, SHORTAGE, UNALLOCATED
    total_value = Column(Float, default=0.0, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    requirements = relationship("OrderMaterialRequirement", back_populates="order", cascade="all, delete-orphan")
    allocations = relationship("MaterialAllocation", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    unit_price = Column(Float, nullable=False)

    order = relationship("CustomerOrder", back_populates="items")
    product = relationship("Product")


class OrderMaterialRequirement(Base):
    __tablename__ = "order_material_requirements"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    required_qty = Column(Float, nullable=False)
    allocated_qty = Column(Float, default=0.0, nullable=False)
    shortage_qty = Column(Float, default=0.0, nullable=False)

    order = relationship("CustomerOrder", back_populates="requirements")
    material = relationship("Material")


class MaterialAllocation(Base):
    __tablename__ = "material_allocations"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("customer_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    allocated_qty = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), default="RESERVED", nullable=False)  # RESERVED, PARTIAL, SHORTAGE, CONFIRMED_LOCKED
    is_locked = Column(Integer, default=0, nullable=False)
    allocated_by = Column(String(64), default="allocation_engine", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    order = relationship("CustomerOrder", back_populates="allocations")
    material = relationship("Material")
    warehouse = relationship("Warehouse")


class ProductionCalendar(Base):
    __tablename__ = "production_calendars"

    id = Column(Integer, primary_key=True, index=True)
    calendar_date = Column(DateTime, unique=True, nullable=False)
    is_working_day = Column(Integer, default=1, nullable=False)
    shift_capacity_hours = Column(Float, default=16.0, nullable=False)
    notes = Column(String(128), nullable=True)
