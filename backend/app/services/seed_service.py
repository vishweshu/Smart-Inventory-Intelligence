from datetime import timedelta
import json
import random
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_all_agents
from app.engines.alert_engine import evaluate_alerts
from app.engines.allocation_engine import recalculate_allocations
from app.engines.order_risk_engine import evaluate_all_order_risks
from app.engines.procurement_engine import generate_purchase_recommendations
from app.models.identity import Permission, Role, RolePermission, User, utcnow
from app.models.inventory import InventoryBalance, InventoryTransaction, Material, Warehouse
from app.models.operations import DeadLetterEvent, OperationalEvent, ProcessedEvent
from app.models.orders import (
    BillOfMaterial,
    Customer,
    CustomerOrder,
    OrderItem,
    OrderMaterialRequirement,
    Product,
    ProductionCalendar,
)
from app.models.procurement import IncomingShipment, ShipmentEvent, Supplier, SupplierMaterial
from app.security.auth import hash_password


def seed_database(db: Session, force: bool = False) -> bool:
    """Seed realistic Indian manufacturing enterprise dataset if empty (or when forced)."""
    if not force and db.query(Material).count() > 0:
        return False

    if force:
        # Clean reset in reverse dependency order
        from app.models.operations import AgentRecommendation, AgentRun, Alert, AuditLog
        from app.models.procurement import Approval, PurchaseOrder, PurchaseOrderItem, PurchaseRecommendation
        from app.models.orders import MaterialAllocation

        for model in [
            AgentRecommendation, AgentRun, Alert, AuditLog,
            DeadLetterEvent, ProcessedEvent, OperationalEvent,
            Approval, PurchaseOrderItem, PurchaseOrder, PurchaseRecommendation,
            ShipmentEvent, IncomingShipment,
            MaterialAllocation, OrderMaterialRequirement, OrderItem, CustomerOrder,
            BillOfMaterial, Product, Customer, ProductionCalendar,
            InventoryTransaction, InventoryBalance, SupplierMaterial, Material, Supplier, Warehouse,
        ]:
            db.query(model).delete(synchronize_session=False)
        db.flush()

    now = utcnow()
    rng = random.Random(42)

    # 1. Roles, Permissions & Users
    if db.query(Role).count() == 0:
        perms_spec = [
            ("inventory:read", "View inventory balances and metrics"),
            ("inventory:adjust", "Adjust or receive inventory"),
            ("orders:read", "View customer orders and risks"),
            ("orders:write", "Create or update customer orders"),
            ("allocation:manage", "Lock or simulate material allocations"),
            ("procurement:read", "View purchase recommendations and POs"),
            ("procurement:approve", "Approve or reject purchase recommendations"),
            ("suppliers:read", "View supplier analytics"),
            ("events:manage", "View and replay streaming events"),
            ("admin:all", "Full system administration"),
        ]
        perm_map = {}
        for code, desc in perms_spec:
            p = Permission(code=code, description=desc)
            db.add(p)
            db.flush()
            perm_map[code] = p

        role_matrix = {
            "ADMINISTRATOR": list(perm_map.keys()),
            "INVENTORY_PLANNER": ["inventory:read", "inventory:adjust", "orders:read", "allocation:manage", "suppliers:read"],
            "PROCUREMENT_MANAGER": ["inventory:read", "orders:read", "procurement:read", "procurement:approve", "suppliers:read"],
            "OPERATIONS_MANAGER": ["inventory:read", "orders:read", "orders:write", "suppliers:read", "procurement:read"],
        }
        role_map = {}
        for rname, pcodes in role_matrix.items():
            r = Role(name=rname, description=f"{rname.replace('_', ' ').title()} Role")
            db.add(r)
            db.flush()
            role_map[rname] = r
            for pc in pcodes:
                db.add(RolePermission(role_id=r.id, permission_id=perm_map[pc].id))

        users_spec = [
            ("admin", "admin@stockpilot.in", "Aarav Mehta (Admin)", "ADMINISTRATOR"),
            ("planner", "planner@stockpilot.in", "Priya Nair (Inventory Planner)", "INVENTORY_PLANNER"),
            ("procurement", "procurement@stockpilot.in", "Rohan Kulkarni (Procurement Mgr)", "PROCUREMENT_MANAGER"),
            ("operations", "operations@stockpilot.in", "Vikram Desai (Operations Mgr)", "OPERATIONS_MANAGER"),
        ]
        pw_hash = hash_password("StockPilot@2026")
        for uname, email, fname, rname in users_spec:
            db.add(
                User(
                    username=uname,
                    email=email,
                    full_name=fname,
                    hashed_password=pw_hash,
                    role_id=role_map[rname].id,
                    is_active=True,
                )
            )
        db.flush()

    # 2. Warehouses (3 regional manufacturing hubs)
    wh_specs = [
        ("WH-PNQ-01", "Pune Chakan Hub", "Chakan MIDC, Pune, MH", 180000.0),
        ("WH-BLR-02", "Bengaluru Peenya Depot", "Peenya Industrial Area, BLR, KA", 120000.0),
        ("WH-CHE-03", "Chennai Sriperumbudur Plant", "Sriperumbudur SIPCOT, CHE, TN", 140000.0),
    ]
    whs = []
    for code, name, loc, cap in wh_specs:
        w = Warehouse(code=code, name=name, location=loc, capacity_units=cap, feed_status="ONLINE", last_feed_at=now - timedelta(minutes=6))
        db.add(w)
        whs.append(w)
    db.flush()

    # 3. Suppliers (10 realistic Indian suppliers)
    sup_specs = [
        ("SUP-001", "Tata Steel Downstream Ltd", "Suresh Iyer", "dispatch@tatasteel-downstream.in", "+91-20-6612-4100", "Jamshedpur", 4.5, 94.5, 0.3, 96.0, 95.0, 12.0),
        ("SUP-002", "Hindalco Precision Extrusions", "Ananya Sharma", "orders@hindalco-ext.in", "+91-22-6691-7000", "Renukoot", 5.0, 91.0, 0.6, 94.0, 92.0, 16.0),
        ("SUP-003", "Precision Copper Conductors", "Rajesh Patil", "supply@pcc-pune.in", "+91-20-2745-8812", "Pune", 3.5, 76.0, 2.4, 89.0, 74.0, 48.0),
        ("SUP-004", "Bharat Precision Fasteners", "Kiran Joshi", "sales@bharatfasteners.in", "+91-80-2839-4410", "Bengaluru", 3.0, 96.0, 0.2, 97.0, 96.0, 10.0),
        ("SUP-005", "Supreme Industrial Polymers", "Neha Gupta", "dispatch@supremepoly.in", "+91-22-4043-0000", "Mumbai", 4.0, 88.5, 0.9, 91.0, 88.0, 22.0),
        ("SUP-006", "Kalyani Specialty Alloys", "Deepak Rao", "logistics@kalyanialloys.in", "+91-20-6704-2200", "Pune", 6.0, 72.5, 3.1, 90.0, 71.0, 56.0),
        ("SUP-007", "SKF India Bearings", "Meera Krishnan", "industrial@skfindia-supply.in", "+91-44-2715-5500", "Chennai", 4.0, 95.0, 0.2, 98.0, 96.5, 9.0),
        ("SUP-008", "Havells Control & Wiring", "Arjun Verma", "oem@havells-oem.in", "+91-120-333-1000", "Noida", 3.5, 90.0, 0.5, 93.0, 91.0, 18.0),
        ("SUP-009", "Jindal Stainless Strips", "Siddharth Sen", "supply@jindalstrips.in", "+91-11-4146-2000", "Hisar", 5.5, 84.0, 1.4, 92.0, 84.0, 28.0),
        ("SUP-010", "Deccan Circuit & Sensors", "Kavita Reddy", "fulfillment@deccancircuits.in", "+91-40-2311-9090", "Hyderabad", 4.5, 78.0, 2.1, 88.0, 77.0, 44.0),
    ]
    sups = []
    for s_code, s_name, cname, email, phone, city, lt, otd, avg_d, qual, rel, risk in sup_specs:
        sup = Supplier(
            supplier_code=s_code, name=s_name, contact_name=cname, contact_email=email,
            contact_phone=phone, city=city, avg_lead_time_days=lt, on_time_delivery_rate=otd,
            avg_delay_days=avg_d, quality_score=qual, reliability_score=rel, risk_score=risk,
        )
        db.add(sup)
        sups.append(sup)
    db.flush()

    # 4. Raw Materials (22 realistic industrial SKUs)
    # (code, name, sku, category, unit, wh_idx, sup_idx, alt_sup_idx, on_hand, safety, reorder, moq, lt, cost, daily_avg)
    mat_specs = [
        ("MAT-001", "Cold-Rolled Steel Sheet 2mm", "SKU-CRSS-200", "Metals", "kg", 0, 0, 8, 360.0, 200.0, 420.0, 100.0, 4, 92.0, 42.0),
        ("MAT-002", "Electrolytic Copper Winding Wire", "SKU-ECWW-110", "Electrical", "kg", 0, 2, 7, 175.0, 150.0, 260.0, 80.0, 5, 780.0, 28.0),
        ("MAT-003", "6061-T6 Aluminum Extrusion Bar", "SKU-AL61-305", "Metals", "kg", 1, 1, 5, 620.0, 180.0, 300.0, 100.0, 5, 310.0, 32.0),
        ("MAT-004", "SKF Deep Groove Bearing 6205", "SKU-BRG-6205", "Mechanical", "pcs", 2, 6, 3, 180.0, 120.0, 220.0, 100.0, 4, 245.0, 22.0),
        ("MAT-005", "High-Tensile Hex Bolt M12", "SKU-BLT-M12", "Fasteners", "pcs", 1, 3, 0, 4200.0, 1000.0, 1800.0, 500.0, 3, 14.0, 190.0),
        ("MAT-006", "FR-Grade ABS Housing Resin", "SKU-ABS-FR90", "Polymers", "kg", 0, 4, 1, 780.0, 220.0, 400.0, 150.0, 4, 185.0, 45.0),
        ("MAT-007", "PLC Control PCB Module v4", "SKU-PCB-V400", "Electronics", "pcs", 1, 9, 7, 78.0, 75.0, 140.0, 50.0, 6, 1850.0, 12.0),
        ("MAT-008", "Stainless Steel Shaft Rod 25mm", "SKU-SS25-410", "Metals", "pcs", 2, 8, 0, 240.0, 100.0, 180.0, 60.0, 5, 540.0, 18.0),
        ("MAT-009", "Industrial Silicone Gasket Seal", "SKU-GSK-SIL8", "Polymers", "pcs", 0, 4, 3, 950.0, 300.0, 500.0, 200.0, 3, 38.0, 55.0),
        ("MAT-010", "NEMA-23 Stator Core Lamination", "SKU-STL-N23", "Electrical", "pcs", 0, 5, 0, 190.0, 160.0, 280.0, 100.0, 6, 420.0, 26.0),
        ("MAT-011", "Flame-Retardant XLPE Cable 4C", "SKU-CBL-4C16", "Electrical", "m", 2, 7, 2, 1600.0, 450.0, 800.0, 300.0, 3, 115.0, 95.0),
        ("MAT-012", "Powder Coat Epoxy Paint Slate", "SKU-PNT-EP70", "Consumables", "ltr", 0, 4, 8, 340.0, 100.0, 180.0, 50.0, 3, 290.0, 18.0),
        ("MAT-013", "Hall-Effect Current Sensor IC", "SKU-SNS-HE50", "Electronics", "pcs", 1, 9, 7, 220.0, 120.0, 220.0, 100.0, 5, 320.0, 16.0),
        ("MAT-014", "Forged Alloy Gear Blank 42CrMo4", "SKU-GER-42CM", "Metals", "pcs", 2, 5, 0, 145.0, 90.0, 170.0, 50.0, 6, 890.0, 14.0),
        ("MAT-015", "Thermal Interface Silicone Pad", "SKU-TIP-12W", "Consumables", "pcs", 1, 4, 9, 720.0, 200.0, 380.0, 150.0, 3, 62.0, 35.0),
        ("MAT-016", "DIN Rail Terminal Block 35A", "SKU-TRM-35A", "Electrical", "pcs", 0, 7, 2, 1450.0, 400.0, 750.0, 250.0, 3, 48.0, 72.0),
        ("MAT-017", "Die-Cast Aluminum Endbell", "SKU-ALU-END2", "Metals", "pcs", 2, 1, 5, 290.0, 120.0, 220.0, 80.0, 5, 460.0, 20.0),
        ("MAT-018", "Viton High-Temp O-Ring Kit", "SKU-ORG-VT12", "Polymers", "pcs", 0, 4, 6, 880.0, 250.0, 450.0, 200.0, 3, 55.0, 40.0),
        ("MAT-019", "IGBT Power Inverter Module", "SKU-IGBT-120", "Electronics", "pcs", 1, 9, 7, 130.0, 80.0, 150.0, 40.0, 6, 2450.0, 11.0),
        ("MAT-020", "Galvanized Mounting Bracket", "SKU-BRK-GLV4", "Fasteners", "pcs", 0, 0, 3, 1250.0, 350.0, 650.0, 200.0, 3, 85.0, 60.0),
        ("MAT-021", "Hydraulic Valve Manifold Block", "SKU-HYD-MNF1", "Mechanical", "pcs", 2, 5, 1, 88.0, 60.0, 120.0, 40.0, 5, 1650.0, 9.0),
        ("MAT-022", "Industrial Axial Cooling Fan 24V", "SKU-FAN-24V", "Mechanical", "pcs", 1, 7, 9, 310.0, 100.0, 190.0, 60.0, 4, 490.0, 17.0),
    ]

    mats = []
    for idx, spec in enumerate(mat_specs):
        m_code, m_name, sku, cat, unit, wh_i, sup_i, alt_i, on_hand, safety, reorder, moq, lt, cost, daily_avg = spec
        m = Material(
            material_code=m_code, name=m_name, sku=sku, category=cat,
            description=f"Industrial grade {m_name} stocked at {whs[wh_i].name}.",
            unit=unit, primary_warehouse_id=whs[wh_i].id, primary_supplier_id=sups[sup_i].id,
            safety_stock=safety, reorder_point=reorder, min_order_qty=moq, lead_time_days=lt,
            unit_cost=cost, freshness_threshold_minutes=60,
            last_feed_at=now - timedelta(minutes=(5 + idx % 15)),
        )
        db.add(m)
        db.flush()
        mats.append(m)

        db.add(InventoryBalance(material_id=m.id, warehouse_id=whs[wh_i].id, on_hand_qty=on_hand, allocated_qty=0.0))
        # SupplierMaterial links (primary + alternative)
        db.add(
            SupplierMaterial(
                supplier_id=sups[sup_i].id, material_id=m.id,
                unit_cost=cost, lead_time_days=lt, min_order_qty=moq, is_preferred=1,
            )
        )
        db.add(
            SupplierMaterial(
                supplier_id=sups[alt_i].id, material_id=m.id,
                unit_cost=round(cost * 1.07, 2), lead_time_days=max(2, lt - 1), min_order_qty=max(20.0, moq * 0.75), is_preferred=0,
            )
        )

        # 30 days of historical consumption records for forecasting
        running_bal = on_hand + (daily_avg * 20)
        for day_offset in range(29, 0, -1):
            qty_used = round(max(1.0, daily_avg * rng.uniform(0.75, 1.28)), 1)
            running_bal = max(on_hand, running_bal - qty_used)
            db.add(
                InventoryTransaction(
                    material_id=m.id,
                    warehouse_id=whs[wh_i].id,
                    tx_type="CONSUME",
                    quantity=-qty_used,
                    balance_after=round(running_bal, 2),
                    reference_type="PRODUCTION",
                    reference_id=f"BATCH-{30 - day_offset:02d}",
                    notes="Daily production line consumption",
                    created_by="erp_sync",
                    created_at=now - timedelta(days=day_offset, hours=rng.randint(1, 8)),
                )
            )

    db.flush()

    # 5. Products (6 finished goods) & Bills of Materials
    prod_specs = [
        ("PRD-001", "Heavy-Duty Industrial Servo Drive 5kW", "FG-SRV-5KW", "Automation", 2, 48500.0,
         [(0, 5.0), (1, 2.0), (6, 1.0), (18, 1.0), (15, 4.0), (21, 1.0)]),
        ("PRD-002", "Three-Phase Induction Motor 15HP", "FG-MTR-15HP", "Drives", 3, 62000.0,
         [(0, 8.0), (1, 4.0), (3, 2.0), (7, 2.0), (9, 4.0), (16, 2.0)]),
        ("PRD-003", "CNC Precision Spindle Assembly", "FG-SPN-CNC8", "Machinery", 3, 84000.0,
         [(2, 6.0), (3, 3.0), (7, 2.0), (13, 2.0), (17, 4.0)]),
        ("PRD-004", "Smart Factory PLC Control Cabinet", "FG-PLC-CAB9", "Controls", 2, 71000.0,
         [(0, 4.0), (5, 3.0), (6, 2.0), (10, 15.0), (12, 2.0), (15, 8.0), (19, 4.0)]),
        ("PRD-005", "Hydraulic Power Pack Unit 200Bar", "FG-HYD-200B", "Hydraulics", 4, 95000.0,
         [(0, 10.0), (4, 24.0), (8, 6.0), (11, 2.0), (20, 2.0), (17, 6.0)]),
        ("PRD-006", "High-Efficiency Solar Inverter Chassis", "FG-INV-SOL3", "Power", 2, 54000.0,
         [(2, 4.0), (5, 4.0), (14, 4.0), (18, 2.0), (19, 3.0), (21, 2.0)]),
    ]
    prods = []
    for p_code, p_name, sku, cat, lt, price, bom_list in prod_specs:
        p = Product(
            product_code=p_code, name=p_name, sku=sku, category=cat,
            production_lead_time_days=lt, unit_price=price, description=f"Manufactured {p_name}",
        )
        db.add(p)
        db.flush()
        prods.append(p)
        for mat_idx, qty_per in bom_list:
            db.add(BillOfMaterial(product_id=p.id, material_id=mats[mat_idx].id, qty_per_unit=qty_per))
    db.flush()

    # 6. Customers (6 industrial OEM customers)
    cust_specs = [
        ("CUST-01", "Bharat Forge Automation", "Automotive", "Pune", "STRATEGIC", "supplychain@bharatforge-auto.in"),
        ("CUST-02", "Larsen & Toubro Heavy Engg", "Infrastructure", "Mumbai", "STRATEGIC", "procurement@lnt-heavy.in"),
        ("CUST-03", "Mahindra Electric Mobility", "EV & Drives", "Bengaluru", "ENTERPRISE", "parts@mahindraev.in"),
        ("CUST-04", "Ashok Leyland Powertrain", "Commercial Vehicles", "Chennai", "STRATEGIC", "vendor@ashokleyland-pt.in"),
        ("CUST-05", "Kirloskar Pneumatic Systems", "Industrial", "Pune", "ENTERPRISE", "ops@kirloskar-pneu.in"),
        ("CUST-06", "Thermax Clean Energy", "Energy", "Vadodara", "ENTERPRISE", "sourcing@thermax-energy.in"),
    ]
    custs = []
    for c_code, c_name, ind, city, tier, email in cust_specs:
        c = Customer(customer_code=c_code, name=c_name, industry=ind, city=city, tier=tier, contact_email=email)
        db.add(c)
        custs.append(c)
    db.flush()

    # 7. Incoming Shipments (including delayed shipments & confirmed arrivals)
    ship_specs = [
        ("SHP-9001", 0, 0, 120.0, "DELAYED", 2, 4, 2, "Steel coil dispatch delayed at Jamshedpur rail yard"),
        ("SHP-9002", 2, 1, 90.0, "DELAYED", 1, 5, 4, "Copper rod annealing line maintenance delay"),
        ("SHP-9003", 6, 3, 140.0, "IN_TRANSIT", 3, 3, 0, None),
        ("SHP-9004", 9, 6, 60.0, "DELAYED", 2, 6, 4, "PCB SMT inspection backlog at Hyderabad vendor"),
        ("SHP-9005", 5, 9, 100.0, "CONFIRMED", 4, 4, 0, None),
        ("SHP-9006", 5, 13, 70.0, "IN_TRANSIT", 3, 3, 0, None),
        ("SHP-9007", 9, 18, 50.0, "DELAYED", 1, 4, 3, "Semiconductor customs clearance hold"),
        ("SHP-9008", 1, 2, 180.0, "CONFIRMED", 5, 5, 0, None),
    ]
    for sh_num, sup_i, mat_i, qty, status, prom_d, exp_d, delay_d, reason in ship_specs:
        sh = IncomingShipment(
            shipment_number=sh_num,
            supplier_id=sups[sup_i].id,
            material_id=mats[mat_i].id,
            warehouse_id=mats[mat_i].primary_warehouse_id,
            quantity=qty,
            status=status,
            promised_date=now + timedelta(days=prom_d),
            expected_arrival_date=now + timedelta(days=exp_d),
            delay_days=delay_d,
            delay_reason=reason,
        )
        db.add(sh)
        db.flush()
        db.add(ShipmentEvent(shipment_id=sh.id, event_type=status, notes=reason or "On schedule"))
    db.flush()

    # 8. Customer Orders (16 orders including ORD-1024 critical risk & varied CRDs)
    order_specs = [
        ("ORD-1018", 0, 2, 6, 3, 2),     # Earliest CRD, PRD-003 (FULL GREEN)
        ("ORD-1019", 1, 5, 5, 4, 2),     # Urgent CRD, PRD-006 (FULL GREEN)
        ("ORD-1020", 2, 4, 4, 6, 4),     # PRD-005 (FULL GREEN)
        ("ORD-1021", 3, 2, 7, 7, 3),     # PRD-003 (FULL GREEN)
        ("ORD-1022", 4, 5, 8, 8, 2),     # PRD-006 (FULL GREEN)
        ("ORD-1023", 5, 0, 10, 5, 2),    # Takes 50 Steel, 20 Copper, 10 PCB (FULL GREEN)
        ("ORD-1024", 0, 0, 50, 4, 2),    # Showcase critical 250kg Steel & 50 PCB shortage vs urgent 4-day CRD (RED)
        ("ORD-1025", 1, 1, 18, 5, 3),    # Critical Bearing/Copper/Stator shortage (RED)
        ("ORD-1026", 2, 3, 20, 4, 2),    # Critical PCB/Steel shortage (RED)
        ("ORD-1027", 3, 1, 14, 6, 3),    # High risk incoming dependency (ORANGE/RED)
        ("ORD-1028", 4, 5, 16, 9, 2),    # IGBT shortage risk
        ("ORD-1029", 5, 2, 10, 11, 3),
        ("ORD-1030", 0, 3, 12, 13, 2),
        ("ORD-1031", 1, 0, 10, 15, 2),
        ("ORD-1032", 2, 4, 8, 16, 4),
        ("ORD-1033", 3, 5, 10, 18, 2),
    ]
    for idx, (ord_num, cust_i, prod_i, qty, crd_days, prod_lt) in enumerate(order_specs):
        p = prods[prod_i]
        o = CustomerOrder(
            order_number=ord_num,
            customer_id=custs[cust_i].id,
            status="CONFIRMED",
            order_date=now - timedelta(days=1 if ord_num == "ORD-1024" else max(1, 10 - (idx % 8))),
            crd=now + timedelta(days=crd_days),
            production_lead_time_days=prod_lt,
            total_value=round(float(qty) * p.unit_price, 2),
        )
        db.add(o)
        db.flush()
        db.add(OrderItem(order_id=o.id, product_id=p.id, quantity=float(qty), unit_price=p.unit_price))
        for bom in p.bom_items:
            db.add(
                OrderMaterialRequirement(
                    order_id=o.id,
                    material_id=bom.material_id,
                    required_qty=round(bom.qty_per_unit * float(qty), 2),
                )
            )
    db.flush()

    # 9. Production Calendar (21 days)
    for d in range(21):
        dt = (now + timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0)
        is_work = 0 if dt.weekday() == 6 else 1  # Sunday maintenance day
        db.add(
            ProductionCalendar(
                calendar_date=dt,
                is_working_day=is_work,
                shift_capacity_hours=16.0 if is_work else 0.0,
                notes="Standard 2-shift plant operation" if is_work else "Sunday scheduled maintenance",
            )
        )

    # 10. Initial Operational Events & 1 Quarantined DLQ Sample for Data Quality Guardian
    seed_ev_id = "EVT-SEED-1001"
    db.add(
        OperationalEvent(
            event_id=seed_ev_id,
            event_type="InventoryReceived",
            entity_id="MAT-005",
            entity_version=1,
            source="wms_chakan",
            payload_json=json.dumps({"quantity": 500, "warehouse_code": "WH-BLR-02", "notes": "Scheduled fastener restock"}),
            processing_status="PROCESSED",
            event_timestamp=now - timedelta(minutes=25),
        )
    )
    db.add(
        ProcessedEvent(
            event_id=seed_ev_id,
            event_type="InventoryReceived",
            entity_id="MAT-005",
            result_summary="Initial WMS receipt verified",
        )
    )
    db.add(
        DeadLetterEvent(
            event_id="EVT-DLQ-9001",
            event_type="InventoryConsumed",
            source="legacy_scanner_04",
            raw_payload=json.dumps({
                "event_id": "EVT-DLQ-9001",
                "event_type": "InventoryConsumed",
                "entity_id": "MAT-003",
                "source": "legacy_scanner_04",
                "timestamp": now.isoformat(),
                "payload": {"quantity": -25, "notes": "Corrupted negative scan packet"},
            }),
            error_reason="InventoryConsumed requires positive quantity (received -25)",
            status="QUARANTINED",
            failed_at=now - timedelta(minutes=18),
        )
    )
    db.flush()

    # 11. Run full deterministic pipeline & all 6 AI agents
    recalculate_allocations(db, actor_username="seed_engine", actor_role="SYSTEM")
    evaluate_all_order_risks(db, now=now)
    generate_purchase_recommendations(db)
    evaluate_alerts(db)
    run_all_agents(db)
    db.commit()
    return True
