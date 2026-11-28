# Database Architecture & Schema Documentation
## Smart Inventory Intelligence (ClarityStock AI)

> **Database Engine:** SQLite 3 (Write-Ahead Logging / WAL Mode)  
> **ORM Layer:** SQLAlchemy 2.0 (Declarative Base)  
> **Database File:** `backend/claritystock.db`

---

## 1. Database Overview & Design Principles

The database follows strict third normal form (3NF) principles while maintaining referential integrity:
1. **Physical Conservation of Stock:** Stock balances (`inventory_balances`) are strictly isolated from master material records (`materials`).
2. **Bill of Materials (BOM) Pegging:** Customer orders relate to materials through explicit `material_requirements` junction records.
3. **Audit Immutability:** Every physical inventory movement, allocation commit, and date change creates an append-only row in `inventory_movements` or `audit_logs`.
4. **Referential Constraints:** Foreign key enforcement is turned on explicitly on every connection:
   ```sql
   PRAGMA foreign_keys = ON;
   PRAGMA journal_mode = WAL;
   ```

---

## 2. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    USERS ||--o{ AUDIT_LOGS : performs
    SUPPLIERS ||--o{ MATERIALS : supplies
    SUPPLIERS ||--o{ PURCHASE_ORDERS : fulfills
    SUPPLIERS ||--o{ SUPPLIER_DELIVERIES : logs

    MATERIALS ||--|| INVENTORY_BALANCES : tracks
    MATERIALS ||--o{ INVENTORY_MOVEMENTS : records
    MATERIALS ||--o{ MATERIAL_REQUIREMENTS : defines
    MATERIALS ||--o{ PURCHASE_ORDER_ITEMS : contains
    MATERIALS ||--o{ ALLOCATIONS : reserves

    CUSTOMER_ORDERS ||--o{ MATERIAL_REQUIREMENTS : requires
    CUSTOMER_ORDERS ||--o{ ALLOCATIONS : receives
    CUSTOMER_ORDERS ||--o{ RECOMMENDATIONS : triggers

    PURCHASE_ORDERS ||--o{ PURCHASE_ORDER_ITEMS : includes
    PURCHASE_ORDERS ||--o{ PURCHASE_PROPOSALS : originates_from

    USERS {
        int id PK
        string email
        string hashed_password
        string role_name
    }

    MATERIALS {
        int id PK
        string material_code UK
        string name
        string category
        string unit
        float safety_stock_qty
        float unit_cost
        int lead_time_days
        int supplier_id FK
    }

    INVENTORY_BALANCES {
        int id PK
        int material_id FK,UK
        float on_hand_qty
        float confirmed_incoming_qty
        float allocated_qty
        datetime last_updated_at
    }

    CUSTOMER_ORDERS {
        int id PK
        string order_code UK
        string customer_name
        string customer_tier
        date crd_date
        string status
        int priority_rank
        int production_duration_days
        int shipping_lead_days
    }

    MATERIAL_REQUIREMENTS {
        int id PK
        int order_id FK
        int material_id FK
        float required_qty
        float allocated_qty
        float shortage_qty
    }

    PURCHASE_ORDERS {
        int id PK
        string po_number UK
        int supplier_id FK
        date order_date
        date expected_delivery_date
        string status
        boolean is_confirmed
        string shipping_corridor
        float transit_progress_pct
    }
```

---

## 3. Detailed Table Dictionary

### 1. `materials`
Master catalog of raw parts and manufacturing components.
* `id` (INTEGER, Primary Key, Autoincrement)
* `material_code` (VARCHAR(32), Unique, Not Null) — e.g., `RM-102`
* `name` (VARCHAR(128), Not Null) — e.g., `Aerospace Aluminum 7075-T6 Plate`
* `category` (VARCHAR(64), Not Null) — e.g., `Metals`, `Electronics`, `Fasteners`
* `unit` (VARCHAR(16), Not Null) — e.g., `pcs`, `kg`, `meters`
* `safety_stock_qty` (FLOAT, Default 0.0) — Minimum buffer threshold before alarm
* `unit_cost` (FLOAT, Not Null) — Price per unit in USD ($)
* `lead_time_days` (INTEGER, Default 7) — Standard vendor manufacturing & dispatch time
* `supplier_id` (INTEGER, Foreign Key $\to$ `suppliers.id`, Nullable)

### 2. `inventory_balances`
Real-time physical and allocated stock state for each SKU.
* `id` (INTEGER, Primary Key)
* `material_id` (INTEGER, Unique, Foreign Key $\to$ `materials.id`, On Delete Cascade)
* `on_hand_qty` (FLOAT, Default 0.0) — Physical pieces in warehouse racks
* `confirmed_incoming_qty` (FLOAT, Default 0.0) — Pieces on confirmed inbound POs
* `allocated_qty` (FLOAT, Default 0.0) — Pieces locked for open customer orders
* `last_updated_at` (TIMESTAMP, Not Null) — Timestamp of last balance modification

$$\text{Net Availability} = \text{on\_hand\_qty} + \text{confirmed\_incoming\_qty} - \text{allocated\_qty}$$

### 3. `customer_orders`
Sales orders placed by clients requiring finished goods assembly.
* `id` (INTEGER, Primary Key)
* `order_code` (VARCHAR(32), Unique, Not Null) — e.g., `ORD-1005`
* `customer_name` (VARCHAR(128), Not Null) — e.g., `Meridian Automation`
* `customer_tier` (VARCHAR(32), Default 'STANDARD') — `STRATEGIC`, `ENTERPRISE`, `STANDARD`
* `crd_date` (DATE, Not Null) — Customer Requested Date (Promised delivery date)
* `status` (VARCHAR(32), Default 'New') — `New`, `Pending Allocation`, `Allocated`, `In Production`, `Delayed`, `Shipped`, `Cancelled`
* `priority_rank` (INTEGER, Default 3) — 1 (Highest / VIP) to 5 (Standard)
* `production_duration_days` (INTEGER, Default 2) — Days required on factory floor
* `shipping_lead_days` (INTEGER, Default 1) — Outbound carrier transit time

### 4. `material_requirements`
The Bill of Materials (BOM) junction table between customer orders and raw parts.
* `id` (INTEGER, Primary Key)
* `order_id` (INTEGER, Foreign Key $\to$ `customer_orders.id`, On Delete Cascade)
* `material_id` (INTEGER, Foreign Key $\to$ `materials.id`)
* `required_qty` (FLOAT, Not Null) — Total units needed for this order
* `allocated_qty` (FLOAT, Default 0.0) — Units physically or digitally reserved
* `shortage_qty` (FLOAT, Default 0.0) — $\max(0, \text{required\_qty} - \text{allocated\_qty})$

### 5. `suppliers`
Vendor master registry and dispatch origin configuration.
* `id` (INTEGER, Primary Key)
* `supplier_code` (VARCHAR(32), Unique, Not Null) — e.g., `SUP-001`
* `name` (VARCHAR(128), Not Null) — e.g., `Apex Dynamics`
* `country` (VARCHAR(64), Not Null) — **GPS Dispatch Origin** (e.g., `India (Pune)`)
* `standard_lead_time_days` (INTEGER, Default 7)
* `quality_rating` (FLOAT, Default 5.0)

### 6. `purchase_orders` & `purchase_proposals`
* `purchase_proposals`: Generated by AI recommendation engine in `PENDING_APPROVAL` status. Prevents accidental duplicate ordering.
* `purchase_orders`: Confirmed purchasing documents with supplier tracking:
  * `shipping_corridor`: e.g., `NH48 (Pune to Bengaluru)`
  * `transit_progress_pct`: $0.0\%$ to $100.0\%$
  * `status`: `PENDING`, `CONFIRMED`, `IN_TRANSIT`, `PARTIALLY_RECEIVED`, `RECEIVED`

---

## 4. Database Initialization & Seeding

The database auto-initializes on backend startup:
1. `backend/app/main.py` calls `init_db()` from `backend/app/core/database.py`.
2. Tables are generated via `Base.metadata.create_all(bind=engine)`.
3. If the database is empty, `backend/app/seed.py` populates:
   * 4 default users (`planner@claritystock.ai`, `procurement@...`, `warehouse@...`, `admin@...`).
   * 8 realistic raw materials (Aluminum, Titanium, Motors, Fasteners, Carbon Fiber).
   * 5 verified industrial suppliers across Indian hubs (Jamshedpur, Pune, Dahej, Chennai).
   * Active customer orders including the flagship **`ORD-1005`** 30-unit shortage scenario.
