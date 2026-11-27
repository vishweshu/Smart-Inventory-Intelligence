-- STOCKPILOT AI PostgreSQL Initial Migration Schema
-- Covers all 30+ normalized enterprise supply-chain entities

CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(64) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS permissions (
    id SERIAL PRIMARY KEY,
    code VARCHAR(96) UNIQUE NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS role_permissions (
    id SERIAL PRIMARY KEY,
    role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(64) UNIQUE NOT NULL,
    email VARCHAR(128) UNIQUE NOT NULL,
    full_name VARCHAR(128) NOT NULL,
    hashed_password VARCHAR(256) NOT NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS warehouses (
    id SERIAL PRIMARY KEY,
    code VARCHAR(32) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    location VARCHAR(128) NOT NULL,
    capacity_units DOUBLE PRECISION NOT NULL DEFAULT 100000.0,
    feed_status VARCHAR(32) NOT NULL DEFAULT 'ONLINE',
    last_feed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
    id SERIAL PRIMARY KEY,
    supplier_code VARCHAR(32) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    contact_name VARCHAR(128),
    contact_email VARCHAR(128) NOT NULL,
    contact_phone VARCHAR(32),
    city VARCHAR(64),
    avg_lead_time_days DOUBLE PRECISION NOT NULL DEFAULT 5.0,
    on_time_delivery_rate DOUBLE PRECISION NOT NULL DEFAULT 90.0,
    avg_delay_days DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    quality_score DOUBLE PRECISION NOT NULL DEFAULT 92.0,
    reliability_score DOUBLE PRECISION NOT NULL DEFAULT 90.0,
    risk_score DOUBLE PRECISION NOT NULL DEFAULT 15.0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS materials (
    id SERIAL PRIMARY KEY,
    material_code VARCHAR(32) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    sku VARCHAR(64) UNIQUE NOT NULL,
    category VARCHAR(64) NOT NULL,
    description TEXT,
    unit VARCHAR(24) NOT NULL DEFAULT 'kg',
    primary_warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    primary_supplier_id INTEGER REFERENCES suppliers(id),
    safety_stock DOUBLE PRECISION NOT NULL DEFAULT 100.0,
    reorder_point DOUBLE PRECISION NOT NULL DEFAULT 200.0,
    min_order_qty DOUBLE PRECISION NOT NULL DEFAULT 50.0,
    lead_time_days INTEGER NOT NULL DEFAULT 5,
    unit_cost DOUBLE PRECISION NOT NULL DEFAULT 100.0,
    freshness_threshold_minutes INTEGER NOT NULL DEFAULT 60,
    last_feed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS inventory_balances (
    id SERIAL PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id) ON DELETE CASCADE,
    on_hand_qty DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    allocated_qty DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_material_warehouse UNIQUE (material_id, warehouse_id)
);

CREATE TABLE IF NOT EXISTS inventory_transactions (
    id SERIAL PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    tx_type VARCHAR(32) NOT NULL,
    quantity DOUBLE PRECISION NOT NULL,
    balance_after DOUBLE PRECISION NOT NULL,
    reference_type VARCHAR(48),
    reference_id VARCHAR(64),
    notes TEXT,
    created_by VARCHAR(64) NOT NULL DEFAULT 'system',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    customer_code VARCHAR(32) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    industry VARCHAR(64),
    city VARCHAR(64),
    tier VARCHAR(32) NOT NULL DEFAULT 'ENTERPRISE',
    contact_email VARCHAR(128),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    product_code VARCHAR(32) UNIQUE NOT NULL,
    name VARCHAR(128) NOT NULL,
    sku VARCHAR(64) UNIQUE NOT NULL,
    category VARCHAR(64) NOT NULL,
    production_lead_time_days INTEGER NOT NULL DEFAULT 3,
    unit_price DOUBLE PRECISION NOT NULL DEFAULT 5000.0,
    description TEXT
);

CREATE TABLE IF NOT EXISTS bills_of_materials (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    qty_per_unit DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS customer_orders (
    id SERIAL PRIMARY KEY,
    order_number VARCHAR(32) UNIQUE NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    status VARCHAR(32) NOT NULL DEFAULT 'CONFIRMED',
    priority_rank INTEGER NOT NULL DEFAULT 999,
    order_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    crd TIMESTAMP NOT NULL,
    production_lead_time_days INTEGER NOT NULL DEFAULT 3,
    material_readiness_date TIMESTAMP,
    expected_completion_date TIMESTAMP,
    projected_ship_date TIMESTAMP,
    predicted_delay_days INTEGER NOT NULL DEFAULT 0,
    risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    risk_level VARCHAR(16) NOT NULL DEFAULT 'GREEN',
    risk_explanation TEXT,
    recommended_action TEXT,
    allocation_status VARCHAR(32) NOT NULL DEFAULT 'UNALLOCATED',
    total_value DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES customer_orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity DOUBLE PRECISION NOT NULL,
    unit_price DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS order_material_requirements (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES customer_orders(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    required_qty DOUBLE PRECISION NOT NULL,
    allocated_qty DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    shortage_qty DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS material_allocations (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES customer_orders(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    allocated_qty DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    status VARCHAR(32) NOT NULL DEFAULT 'RESERVED',
    is_locked INTEGER NOT NULL DEFAULT 0,
    allocated_by VARCHAR(64) NOT NULL DEFAULT 'allocation_engine',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS supplier_materials (
    id SERIAL PRIMARY KEY,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    unit_cost DOUBLE PRECISION NOT NULL,
    lead_time_days INTEGER NOT NULL DEFAULT 5,
    min_order_qty DOUBLE PRECISION NOT NULL DEFAULT 50.0,
    is_preferred INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS incoming_shipments (
    id SERIAL PRIMARY KEY,
    shipment_number VARCHAR(32) UNIQUE NOT NULL,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    material_id INTEGER NOT NULL REFERENCES materials(id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    quantity DOUBLE PRECISION NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'IN_TRANSIT',
    promised_date TIMESTAMP NOT NULL,
    expected_arrival_date TIMESTAMP NOT NULL,
    actual_arrival_date TIMESTAMP,
    delay_days INTEGER NOT NULL DEFAULT 0,
    delay_reason TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS shipment_events (
    id SERIAL PRIMARY KEY,
    shipment_id INTEGER NOT NULL REFERENCES incoming_shipments(id) ON DELETE CASCADE,
    event_type VARCHAR(32) NOT NULL,
    notes TEXT,
    event_timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_recommendations (
    id SERIAL PRIMARY KEY,
    recommendation_code VARCHAR(32) UNIQUE NOT NULL,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    preferred_supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    alternative_supplier_id INTEGER REFERENCES suppliers(id),
    required_qty DOUBLE PRECISION NOT NULL,
    suggested_qty DOUBLE PRECISION NOT NULL,
    approved_qty DOUBLE PRECISION,
    estimated_unit_cost DOUBLE PRECISION NOT NULL,
    total_estimated_cost DOUBLE PRECISION NOT NULL,
    recommended_order_date TIMESTAMP NOT NULL,
    expected_delivery_date TIMESTAMP NOT NULL,
    reason TEXT NOT NULL,
    related_orders_json TEXT NOT NULL DEFAULT '[]',
    expected_crd_impact TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING_APPROVAL',
    dedupe_key VARCHAR(128) UNIQUE,
    email_draft_preview TEXT,
    created_by_agent VARCHAR(64) NOT NULL DEFAULT 'ProcurementIntelligenceAgent',
    reviewed_by VARCHAR(64),
    reviewed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id SERIAL PRIMARY KEY,
    po_number VARCHAR(32) UNIQUE NOT NULL,
    recommendation_id INTEGER REFERENCES purchase_recommendations(id),
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    status VARCHAR(32) NOT NULL DEFAULT 'APPROVED',
    total_amount DOUBLE PRECISION NOT NULL,
    expected_delivery_date TIMESTAMP NOT NULL,
    approved_by VARCHAR(64) NOT NULL,
    approved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    email_dispatched_by_human INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    id SERIAL PRIMARY KEY,
    purchase_order_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    quantity DOUBLE PRECISION NOT NULL,
    unit_cost DOUBLE PRECISION NOT NULL,
    line_total DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id SERIAL PRIMARY KEY,
    entity_type VARCHAR(48) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    decision VARCHAR(24) NOT NULL,
    approved_by_user_id INTEGER NOT NULL REFERENCES users(id),
    approved_by_username VARCHAR(64) NOT NULL,
    comments TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS operational_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(64) UNIQUE NOT NULL,
    event_type VARCHAR(48) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    entity_version INTEGER NOT NULL DEFAULT 1,
    source VARCHAR(64) NOT NULL,
    payload_json TEXT NOT NULL,
    processing_status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    error_message TEXT,
    event_timestamp TIMESTAMP NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS processed_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(64) UNIQUE NOT NULL,
    event_type VARCHAR(48) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    result_summary TEXT,
    processed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dead_letter_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(64) UNIQUE NOT NULL,
    event_type VARCHAR(48),
    source VARCHAR(64),
    raw_payload TEXT NOT NULL,
    error_reason TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'QUARANTINED',
    failed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    replayed_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS alerts (
    id SERIAL PRIMARY KEY,
    alert_code VARCHAR(32) UNIQUE NOT NULL,
    alert_type VARCHAR(48) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    affected_entity_type VARCHAR(32) NOT NULL,
    affected_entity_id VARCHAR(64) NOT NULL,
    title VARCHAR(160) NOT NULL,
    reason TEXT NOT NULL,
    supporting_data_json TEXT NOT NULL DEFAULT '{}',
    recommended_action TEXT NOT NULL,
    assigned_role VARCHAR(64) NOT NULL,
    resolution_status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
    resolved_by VARCHAR(64),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'IDLE',
    issues_detected INTEGER NOT NULL DEFAULT 0,
    recommendations_generated INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL,
    confidence VARCHAR(16) NOT NULL DEFAULT 'HIGH',
    executed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_recommendations (
    id SERIAL PRIMARY KEY,
    agent_name VARCHAR(64) NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    recommendation_text TEXT NOT NULL,
    supporting_facts_json TEXT NOT NULL DEFAULT '{}',
    confidence VARCHAR(16) NOT NULL DEFAULT 'HIGH',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    actor_username VARCHAR(64) NOT NULL,
    actor_role VARCHAR(64) NOT NULL,
    action VARCHAR(64) NOT NULL,
    entity_type VARCHAR(48) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS production_calendars (
    id SERIAL PRIMARY KEY,
    calendar_date TIMESTAMP UNIQUE NOT NULL,
    is_working_day INTEGER NOT NULL DEFAULT 1,
    shift_capacity_hours DOUBLE PRECISION NOT NULL DEFAULT 16.0,
    notes VARCHAR(128)
);
