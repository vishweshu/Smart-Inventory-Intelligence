from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.models import (
    AIRecommendation,
    Alert,
    AmbiguityRecord,
    ClarificationRecord,
    CustomerOrder,
    Event,
    EventProcessingLog,
    FeedHeartbeat,
    InteractionBenchmarkRun,
    InventoryBalance,
    InventoryMovement,
    Material,
    MaterialRequirement,
    OrderItem,
    Permission,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderProposal,
    Role,
    Supplier,
    SupplierDelivery,
    SystemSetting,
    User,
)
from app.services.allocation_service import DEFAULT_ALLOCATION_POLICY, run_allocation
from app.services.risk_service import recalculate_all_order_risks


def seed_database(db: Session) -> None:
    if db.query(Role).first() is not None:
        return

    today = date.today()
    now = datetime.now(timezone.utc)

    # 1. Roles & Permissions
    perm_defs = [
        ("inventory:read", "View inventory balances and movements"),
        ("allocation:run", "Simulate and commit material allocations"),
        ("proposal:create", "Create purchase order proposals"),
        ("proposal:approve", "Approve or reject purchase order proposals"),
        ("orders:read", "View customer orders and delivery risk"),
        ("suppliers:read", "View supplier performance and POs"),
        ("admin:manage", "Manage users, settings, policies, and audit logs"),
        ("ai:use", "Use AI Copilot and Ambiguity Resolution"),
    ]
    perms = {}
    for code, desc in perm_defs:
        p = Permission(code=code, description=desc)
        db.add(p)
        perms[code] = p
    db.flush()

    role_defs = [
        ("INVENTORY_PLANNER", "Inventory Planner", "Monitors inventory, allocations, delivery risk, and creates PO proposals", ["inventory:read", "allocation:run", "proposal:create", "orders:read", "ai:use"]),
        ("PROCUREMENT_MANAGER", "Procurement Manager", "Reviews suppliers and approves/rejects purchase order proposals", ["inventory:read", "suppliers:read", "proposal:create", "proposal:approve", "orders:read", "ai:use"]),
        ("OPERATIONS_MANAGER", "Operations Manager", "Monitors fulfillment, CRD risk, production bottlenecks, and reports", ["inventory:read", "orders:read", "suppliers:read", "ai:use"]),
        ("ADMIN", "System Administrator", "Full platform administration, data feeds, allocation policies, and audit logs", list(perms.keys())),
    ]
    roles = {}
    for name, disp, desc, p_codes in role_defs:
        r = Role(name=name, display_name=disp, description=desc)
        r.permissions = [perms[c] for c in p_codes]
        db.add(r)
        roles[name] = r
    db.flush()

    # 2. Demo Users (clearly labeled is_demo=True)
    demo_users = [
        ("planner@claritystock.ai", "Elena Rostova", "Planner123!", "INVENTORY_PLANNER", "Production Planning"),
        ("procurement@claritystock.ai", "Marcus Vance", "Procure123!", "PROCUREMENT_MANAGER", "Strategic Sourcing"),
        ("operations@claritystock.ai", "Priya Nair", "Ops123!", "OPERATIONS_MANAGER", "Manufacturing Operations"),
        ("admin@claritystock.ai", "David Chen", "Admin123!", "ADMIN", "Platform Engineering"),
    ]
    users_by_role = {}
    for email, full_name, pwd, role_name, dept in demo_users:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(pwd),
            role_id=roles[role_name].id,
            department=dept,
            is_active=True,
            is_demo=True,
            onboarding_completed=False,
        )
        db.add(u)
        users_by_role[role_name] = u
    db.flush()

    # 3. System Settings
    settings_data = [
        ("allocation_policy", DEFAULT_ALLOCATION_POLICY, "allocation", "Deterministic material allocation sequence policy"),
        ("uncertainty_thresholds", {"low_max": 30, "moderate_max": 60, "high_max": 100}, "ai", "0-100 uncertainty score thresholds for clarification gating"),
        ("event_feed_thresholds", {"delayed_minutes": 15, "degraded_minutes": 45, "offline_minutes": 120}, "events", "Heartbeat thresholds per event source"),
        ("alert_thresholds", {"critical_stock_ratio": 1.0, "crd_risk_days": 3, "duplicate_spike_pct": 15}, "alerts", "Proactive operational alert thresholds"),
    ]
    for k, v, cat, desc in settings_data:
        db.add(SystemSetting(key=k, value=v, category=cat, description=desc, updated_by="seed"))

    # 4. Suppliers (6 suppliers with realistic lead times)
    supplier_defs = [
        ("SUP-001", "Apex Steel & Alloys", "Sarah Jenkins", "sarah@apexsteel.example", "+1-312-555-0142", "USA", 5),
        ("SUP-002", "NovaMicro Electronics", "Kenji Takahashi", "kenji@novamicro.example", "+1-408-555-0198", "Japan", 8),
        ("SUP-003", "PolyCore Resins Ltd", "Lucas Meyer", "lucas@polycore.example", "+49-89-555-0120", "Germany", 6),
        ("SUP-004", "Precision Fasteners Co", "Hannah Brooks", "hannah@precisionfast.example", "+1-216-555-0177", "USA", 4),
        ("SUP-005", "VoltDrive Motors Inc", "Carlos Mendez", "carlos@voltdrive.example", "+1-512-555-0164", "Mexico", 9),
        ("SUP-006", "ThermoSeal Composites", "Claire Moreau", "claire@thermoseal.example", "+33-1-555-0133", "France", 7),
    ]
    suppliers = {}
    for code, name, cname, cemail, cphone, country, lt in supplier_defs:
        s = Supplier(
            supplier_code=code, name=name, contact_name=cname, contact_email=cemail,
            contact_phone=cphone, country=country, standard_lead_time_days=lt, is_demo=True
        )
        db.add(s)
        suppliers[code] = s
    db.flush()

    # 5. Materials (16 raw materials including exact RM-102 scenario & RM-205 shortage scenario)
    # RM-102: On-hand 100, Confirmed Incoming 50, Allocated 120 -> Net Availability = 30. New order needs 60 -> 30 shortage!
    mat_defs = [
        ("RM-101", "Cold-Rolled Steel Sheet 2mm", "Metals", "kg", 4.5, 120, 220, 5, "SUP-001", 420, 100, 0),
        ("RM-102", "Aerospace Aluminum Plate 6061", "Metals", "units", 38.0, 40, 80, 5, "SUP-001", 100, 50, 25),
        ("RM-103", "Copper Busbar Strip 10mm", "Metals", "meters", 14.2, 60, 120, 5, "SUP-001", 260, 0, 0),
        ("RM-201", "ARM Cortex Control MCU", "Electronics", "pcs", 22.5, 80, 150, 8, "SUP-002", 310, 60, 0),
        ("RM-202", "Industrial Optical Sensor", "Electronics", "pcs", 45.0, 35, 70, 8, "SUP-002", 85, 0, 40),
        ("RM-205", "High-Temp MOSFET Array", "Electronics", "pcs", 19.0, 50, 100, 8, "SUP-002", 40, 40, 0),
        ("RM-208", "CAN-Bus Transceiver Module", "Electronics", "pcs", 12.8, 75, 140, 8, "SUP-002", 240, 0, 0),
        ("RM-301", "Glass-Filled Nylon Resin", "Polymers", "kg", 6.2, 150, 300, 6, "SUP-003", 540, 100, 0),
        ("RM-304", "UV-Stabilized ABS Granules", "Polymers", "kg", 5.1, 100, 200, 6, "SUP-003", 190, 0, 0),
        ("RM-307", "Silicone Gasket Extrusion", "Polymers", "meters", 3.4, 90, 180, 6, "SUP-003", 380, 0, 0),
        ("RM-401", "M8 Titanium Hex Bolts", "Fasteners", "pcs", 1.8, 300, 600, 4, "SUP-004", 1250, 0, 0),
        ("RM-405", "Vibration-Lock Washers", "Fasteners", "pcs", 0.6, 400, 800, 4, "SUP-004", 1600, 200, 0),
        ("RM-501", "24V Brushless Servo Motor", "Drives", "units", 115.0, 25, 50, 9, "SUP-005", 38, 20, 0),
        ("RM-504", "Planetary Gearbox 10:1", "Drives", "units", 140.0, 20, 40, 9, "SUP-005", 62, 0, 0),
        ("RM-601", "Ceramic Thermal Barrier Pad", "Composites", "sheets", 16.5, 45, 90, 7, "SUP-006", 175, 0, 0),
        ("RM-605", "Carbon Fiber Housing Shell", "Composites", "units", 88.0, 30, 60, 7, "SUP-006", 20, 30, 0),
    ]
    materials = {}
    for code, name, cat, unit, cost, ss, rp, lt, sup_code, on_hand, conf_inc, unconf in mat_defs:
        m = Material(
            material_code=code, name=name, category=cat, unit=unit, unit_cost=cost,
            safety_stock=ss, reorder_point=rp, lead_time_days=lt, supplier_id=suppliers[sup_code].id,
            description=f"Manufacturing raw material ({cat}) sourced from {suppliers[sup_code].name}.",
            is_demo=True,
        )
        db.add(m)
        db.flush()
        db.add(
            InventoryBalance(
                material_id=m.id,
                on_hand_qty=on_hand,
                confirmed_incoming_qty=conf_inc,
                unconfirmed_po_qty=unconf,
                allocated_qty=0.0,
            )
        )
        db.add(
            InventoryMovement(
                material_id=m.id,
                movement_type="RECEIPT",
                quantity_delta=on_hand,
                balance_after=on_hand,
                reference_type="SEED",
                reference_id="INIT-BALANCE",
                notes="Initial opening demonstration warehouse stock",
                created_by="seed",
            )
        )
        materials[code] = m
    db.flush()

    # 6. Purchase Orders & Historical Supplier Deliveries (for supplier metrics + scikit-learn training)
    po_defs = [
        ("PO-2026-101", "SUP-001", "CONFIRMED", True, today + timedelta(days=3), "RM-102", 50, "Confirmed incoming aluminum plate shipment"),
        ("PO-2026-102", "SUP-002", "DELAYED", True, today + timedelta(days=6), "RM-205", 40, "Delayed MOSFET shipment due to fab capacity"),
        ("PO-2026-103", "SUP-002", "DRAFT", False, today + timedelta(days=10), "RM-202", 40, "Unconfirmed draft PO (excluded from Net Availability)"),
        ("PO-2026-104", "SUP-005", "IN_TRANSIT", True, today + timedelta(days=4), "RM-501", 20, "In-transit servo motors"),
        ("PO-2026-105", "SUP-006", "DELAYED", True, today + timedelta(days=5), "RM-605", 30, "Delayed composite shells in customs"),
        ("PO-2026-106", "SUP-003", "CONFIRMED", True, today + timedelta(days=2), "RM-301", 100, "Confirmed resin delivery"),
        ("PO-2026-107", "SUP-001", "CONFIRMED", True, today + timedelta(days=2), "RM-101", 100, "Confirmed steel replenishment"),
        ("PO-2026-108", "SUP-002", "CONFIRMED", True, today + timedelta(days=3), "RM-201", 60, "Confirmed MCU shipment"),
    ]
    for po_num, sup_code, st, is_conf, eta, mcode, qty, note in po_defs:
        m = materials[mcode]
        po = PurchaseOrder(
            po_number=po_num,
            supplier_id=suppliers[sup_code].id,
            status=st,
            is_confirmed=is_conf,
            expected_delivery_date=eta,
            total_cost=round(qty * m.unit_cost, 2),
            notes=note,
            created_by="seed",
            approved_by="Marcus Vance" if is_conf else None,
            is_demo=True,
        )
        db.add(po)
        db.flush()
        db.add(PurchaseOrderItem(purchase_order_id=po.id, material_id=m.id, ordered_qty=qty, unit_cost=m.unit_cost))

    # 16 historical supplier deliveries across the 6 suppliers (enables Scikit-learn model + real OTD rates)
    hist_deliveries = [
        ("DEL-H01", "SUP-001", "RM-101", 150, -30, 0, "DELIVERED", None),
        ("DEL-H02", "SUP-001", "RM-102", 80, -20, 0, "DELIVERED", None),
        ("DEL-H03", "SUP-001", "RM-103", 100, -10, 1, "DELAYED", "Winter freight slowdown"),
        ("DEL-H04", "SUP-002", "RM-201", 120, -28, 3, "DELAYED", "Wafer allocation bottleneck"),
        ("DEL-H05", "SUP-002", "RM-205", 90, -18, 4, "DELAYED", "Customs inspection hold"),
        ("DEL-H06", "SUP-002", "RM-202", 60, -12, 2, "DELAYED", "Air freight reroute"),
        ("DEL-H07", "SUP-002", "RM-208", 110, -6, 0, "DELIVERED", None),
        ("DEL-H08", "SUP-003", "RM-301", 200, -25, 0, "DELIVERED", None),
        ("DEL-H09", "SUP-003", "RM-304", 150, -14, 0, "DELIVERED", None),
        ("DEL-H10", "SUP-004", "RM-401", 500, -22, 0, "DELIVERED", None),
        ("DEL-H11", "SUP-004", "RM-405", 600, -9, 0, "DELIVERED", None),
        ("DEL-H12", "SUP-005", "RM-501", 30, -24, 3, "DELAYED", "Border clearance delay"),
        ("DEL-H13", "SUP-005", "RM-504", 25, -15, 0, "DELIVERED", None),
        ("DEL-H14", "SUP-006", "RM-601", 80, -19, 2, "DELAYED", "Autoclave maintenance"),
        ("DEL-H15", "SUP-006", "RM-605", 40, -8, 4, "DELAYED", "Composite cure retest"),
        ("DEL-H16", "SUP-003", "RM-307", 140, -5, 0, "DELIVERED", None),
    ]
    for dcode, scode, mcode, qty, exp_off, delay_d, st, reason in hist_deliveries:
        exp = today + timedelta(days=exp_off)
        act = exp + timedelta(days=delay_d)
        db.add(
            SupplierDelivery(
                delivery_code=dcode,
                supplier_id=suppliers[scode].id,
                material_id=materials[mcode].id,
                quantity=qty,
                expected_date=exp,
                actual_date=act,
                status=st,
                delay_days=delay_d,
                delay_reason=reason,
                is_demo=True,
            )
        )

    # 7. Customer Orders (22 realistic manufacturing orders)
    # ORD-1001..1003 consume 120 units of RM-102 (100 on-hand + 50 confirmed incoming - 120 allocated = 30 net available).
    # Then ORD-1005 arrives requiring 60 units of RM-102 -> exact 30-unit shortage scenario!
    order_defs = [
        ("ORD-1001", "Titan Aerospace", "STRATEGIC", "CRITICAL", 1, 5, 2, 1, "In Production", [("RM-102", 40), ("RM-401", 120)]),
        ("ORD-1002", "Orion MedTech", "STRATEGIC", "HIGH", 2, 5, 2, 1, "Pending Allocation", [("RM-102", 40), ("RM-201", 40)]),
        ("ORD-1003", "Vanguard Robotics", "ENTERPRISE", "HIGH", 2, 6, 2, 1, "Pending Allocation", [("RM-102", 40), ("RM-501", 15)]),
        ("ORD-1004", "Helios Energy Systems", "ENTERPRISE", "HIGH", 2, 4, 3, 1, "Pending Allocation", [("RM-205", 55), ("RM-103", 60)]),
        ("ORD-1006", "Kestrel Defense", "STRATEGIC", "HIGH", 2, 5, 3, 1, "Pending Allocation", [("RM-605", 45), ("RM-401", 100)]),
        ("ORD-1007", "Stratos Industrial", "STANDARD", "MEDIUM", 3, 9, 3, 1, "Pending Allocation", [("RM-101", 90), ("RM-301", 80)]),
        ("ORD-1008", "Boreal Turbines", "ENTERPRISE", "MEDIUM", 3, 10, 3, 1, "Pending Allocation", [("RM-501", 25), ("RM-504", 12)]),
        ("ORD-1009", "Cascade Precision", "STANDARD", "LOW", 4, 14, 2, 1, "Pending Allocation", [("RM-101", 60), ("RM-405", 150)]),
        ("ORD-1010", "Solstice Mobility", "ENTERPRISE", "HIGH", 2, 6, 3, 1, "Pending Allocation", [("RM-202", 50), ("RM-208", 40)]),
        ("ORD-1011", "Aegis Marine", "STANDARD", "MEDIUM", 3, 11, 2, 1, "Pending Allocation", [("RM-103", 50), ("RM-307", 70)]),
        ("ORD-1012", "Zenith Photonics", "STRATEGIC", "HIGH", 2, 8, 2, 1, "Pending Allocation", [("RM-201", 50), ("RM-202", 45)]),
        ("ORD-1013", "Atlas Heavy Works", "STANDARD", "MEDIUM", 3, 12, 3, 1, "Pending Allocation", [("RM-101", 110), ("RM-401", 200)]),
        ("ORD-1014", "Pulse Medical Devices", "ENTERPRISE", "HIGH", 2, 5, 2, 1, "Pending Allocation", [("RM-304", 75), ("RM-601", 30)]),
        ("ORD-1015", "Summit Logistics Tech", "STANDARD", "LOW", 4, 15, 2, 1, "Pending Allocation", [("RM-301", 120), ("RM-405", 200)]),
        ("ORD-1016", "Hyperion CNC", "ENTERPRISE", "MEDIUM", 3, 9, 2, 1, "Pending Allocation", [("RM-504", 15), ("RM-101", 70)]),
        ("ORD-1017", "Beacon CleanTech", "STANDARD", "LOW", 4, 16, 2, 1, "Pending Allocation", [("RM-601", 35), ("RM-307", 60)]),
        ("ORD-1018", "Northstar Rail", "ENTERPRISE", "HIGH", 2, 6, 3, 1, "Pending Allocation", [("RM-501", 20), ("RM-605", 20)]),
        ("ORD-1019", "Cobalt Dynamics", "STANDARD", "MEDIUM", 3, 13, 2, 1, "Pending Allocation", [("RM-208", 55), ("RM-304", 40)]),
        ("ORD-1020", "Vector Robotics", "STRATEGIC", "HIGH", 2, 8, 2, 1, "Ready to Ship", [("RM-401", 80), ("RM-405", 100)]),
        ("ORD-1021", "Pacific Marine Corp", "STANDARD", "LOW", 4, -2, 2, 1, "Shipped", [("RM-103", 20)]),
        ("ORD-1022", "Legacy Test Account", "STANDARD", "LOW", 4, 18, 2, 1, "Cancelled", [("RM-102", 50)]),
    ]
    for idx, (ocode, cname, tier, prio, prank, crd_off, prod_d, ship_d, st, reqs) in enumerate(order_defs):
        o = CustomerOrder(
            order_code=ocode,
            customer_name=cname,
            customer_tier=tier,
            priority_label=prio,
            priority_rank=prank,
            order_created_at=now - timedelta(days=10 - min(9, idx // 2)),
            crd_date=today + timedelta(days=crd_off),
            production_duration_days=prod_d,
            shipping_lead_days=ship_d,
            status=st,
            is_demo=True,
        )
        db.add(o)
        db.flush()
        db.add(OrderItem(order_id=o.id, sku_code=f"FG-{ocode[-4:]}", product_name=f"{cname} Control Module", quantity=10, unit="units"))
        for mcode, rqty in reqs:
            db.add(MaterialRequirement(order_id=o.id, material_id=materials[mcode].id, required_qty=rqty))
    db.flush()

    # Run deterministic allocation on existing orders -> RM-102 allocated = 120, net available = 30
    run_allocation(db, simulate=False, actor="seed")

    # Now add newly arrived ORD-1005 requiring 60 units of RM-102 (creating exact 30-unit shortage before safety stock)
    ord_1005 = CustomerOrder(
        order_code="ORD-1005",
        customer_name="Meridian Automation",
        customer_tier="STRATEGIC",
        priority_label="CRITICAL",
        priority_rank=1,
        order_created_at=now - timedelta(hours=2),
        crd_date=today + timedelta(days=7),
        production_duration_days=3,
        shipping_lead_days=1,
        status="Pending Allocation",
        allocation_status="Unallocated",
        is_demo=True,
    )
    db.add(ord_1005)
    db.flush()
    db.add(OrderItem(order_id=ord_1005.id, sku_code="FG-1005", product_name="Meridian Automation Control Module", quantity=15, unit="units"))
    db.add(MaterialRequirement(order_id=ord_1005.id, material_id=materials["RM-102"].id, required_qty=60, allocated_qty=0, shortage_qty=30))
    db.add(MaterialRequirement(order_id=ord_1005.id, material_id=materials["RM-205"].id, required_qty=35, allocated_qty=0, shortage_qty=35))
    db.flush()

    recalculate_all_order_risks(db, commit=True)

    # 8. Initial Events & Feed History
    seed_events = [
        ("EVT-2026-0001", "InventoryReceived", "WMS-Scanner", "RM-101", {"quantity": 120}, "PROCESSED", False, 12.4, 2),
        ("EVT-2026-0002", "CustomerOrderCreated", "ERP-Orders", "ORD-1005", {"customer_name": "Meridian Automation"}, "PROCESSED", False, 18.1, 4),
        ("EVT-2026-0003", "SupplierDeliveryDelayed", "Supplier-EDI", "PO-2026-102", {"delay_days": 4}, "PROCESSED", False, 15.7, 6),
        ("EVT-2026-0004", "InventoryReceived", "WMS-Scanner", "RM-102", {"quantity": 25}, "DUPLICATE", False, 2.1, 8),
        ("EVT-2026-0005", "InventoryAdjusted", "Supplier-EDI", "RM-205", {"delta": "bad-value"}, "DEAD_LETTER", False, 4.3, 55),
    ]
    for eid, etype, src, ent, payload, st, sim, lat, mins_ago in seed_events:
        ts = now - timedelta(minutes=mins_ago)
        db.add(
            Event(
                event_id=eid, event_type=etype, timestamp=ts, source=src, entity_id=ent,
                payload=payload, payload_hash=f"seed-{eid}", status=st, is_simulated=sim,
                processing_latency_ms=lat, processed_at=ts if st == "PROCESSED" else None,
                error_message="Schema validation failed: delta must be numeric." if st == "DEAD_LETTER" else None,
            )
        )
        db.add(
            EventProcessingLog(
                event_id=eid, event_type=etype, source=src, outcome=st, latency_ms=lat,
                detail="Initial seed event record" if st != "DEAD_LETTER" else "Malformed payload sent to Dead-Letter Queue",
                is_simulated=sim, created_at=ts,
            )
        )

    # 9. Initial Alerts
    seed_alerts = [
        ("ALT-1001", "Critical Stock Shortage", "CRITICAL", "RM-102 net availability critically low (30 units left vs 60 needed for ORD-1005)", "MATERIAL", "RM-102", "Allocated 120 units across ORD-1001..1003; ORD-1005 requires 60 units.", "Create PO proposal for RM-102 or re-evaluate order priorities.", ["INVENTORY_PLANNER", "PROCUREMENT_MANAGER", "OPERATIONS_MANAGER"]),
        ("ALT-1002", "Supplier Delivery Delay", "HIGH", "PO-2026-102 (RM-205) from NovaMicro Electronics delayed", "SUPPLIER", "SUP-002", "Fab capacity bottleneck delayed 40 pcs of RM-205.", "Expedite PO-2026-102 and notify Helios Energy & Meridian Automation.", ["PROCUREMENT_MANAGER", "OPERATIONS_MANAGER", "INVENTORY_PLANNER"]),
        ("ALT-1003", "Order CRD at Risk", "CRITICAL", "ORD-1005 (Meridian Automation) projected to miss CRD", "ORDER", "ORD-1005", "Blocked by shortages on RM-102 (30 units short) and RM-205.", "Approve emergency procurement or split shipment.", ["OPERATIONS_MANAGER", "INVENTORY_PLANNER"]),
        ("ALT-1004", "Malformed Event", "MEDIUM", "Malformed payload quarantined in Dead-Letter Queue from Supplier-EDI", "EVENT_FEED", "Supplier-EDI", "Invalid non-numeric delta on EVT-2026-0005.", "Inspect payload in Event Monitor and replay after correction.", ["ADMIN"]),
    ]
    for acode, atype, sev, title, etype, eid, rc, resp, troles in seed_alerts:
        db.add(
            Alert(
                alert_code=acode, alert_type=atype, severity=sev, title=title, description=rc,
                related_entity_type=etype, related_entity_id=eid, root_cause=rc,
                recommended_response=resp, target_roles=troles,
            )
        )

    # 10. Initial AI Recommendations
    seed_recs = [
        ("REC-1001", "Reorder Material", "CRITICAL", "Replenish RM-102 (Aerospace Aluminum Plate) to resolve 30-unit shortage",
         "RM-102 has 100 On-hand + 50 Confirmed Incoming - 120 Allocated = 30 Net Available, leaving ORD-1005 short by 30 units before safety stock (40).",
         {"material": "RM-102", "on_hand": 100, "confirmed_incoming": 50, "allocated": 120, "net_available": 30, "shortage": 30},
         "Create a Purchase Order Proposal for 70 units of RM-102 from Apex Steel & Alloys (covers 30-unit shortage + restores 40-unit safety stock).",
         "Prevents CRD miss on ORD-1005 and restores safety stock buffer.", 12, ["RM-102", "ORD-1005"],
         {"material_code": "RM-102", "proposed_qty": 70}),
        ("REC-1002", "Expedite Supplier Delivery", "HIGH", "Expedite PO-2026-102 for RM-205 with NovaMicro Electronics",
         "RM-205 (High-Temp MOSFET Array) is delayed, threatening ORD-1004 and ORD-1005.",
         {"po_number": "PO-2026-102", "supplier": "SUP-002", "affected_orders": ["ORD-1004", "ORD-1005"]},
         "Request air-freight expedite on PO-2026-102 to pull ETA in by 3 days.",
         "Recovers 3 days on projected ship dates for ORD-1004 and ORD-1005.", 18, ["PO-2026-102", "RM-205", "ORD-1004"],
         {"po_number": "PO-2026-102"}),
        ("REC-1003", "Increase Safety Stock", "MEDIUM", "Raise safety stock on RM-605 (Carbon Fiber Housing Shell)",
         "ThermoSeal Composites has experienced 2 delayed deliveries averaging 3 days late; current on-hand is 20 units.",
         {"material": "RM-605", "on_hand": 20, "safety_stock": 30, "supplier_delays": 2},
         "Create replenishment proposal for 50 units of RM-605 and review safety stock target.",
         "Eliminates stock-out exposure for Kestrel Defense (ORD-1006) and Northstar Rail (ORD-1018).", 20, ["RM-605", "ORD-1006"],
         {"material_code": "RM-605", "proposed_qty": 50}),
        ("REC-1004", "Investigate Data Feed", "MEDIUM", "Inspect Supplier-EDI Dead-Letter Event EVT-2026-0005",
         "Supplier-EDI feed has 1 quarantined malformed payload and >45m since last healthy batch.",
         {"source": "Supplier-EDI", "event_id": "EVT-2026-0005"},
         "Review payload schema in Event Monitor and replay once corrected.",
         "Restores real-time supplier ASN visibility.", 10, ["Supplier-EDI", "EVT-2026-0005"],
         {"source": "Supplier-EDI"}),
    ]
    for rcode, cat, prio, title, prob, evid, act, imp, unc, rel, apay in seed_recs:
        db.add(
            AIRecommendation(
                recommendation_code=rcode, category=cat, priority=prio, title=title,
                problem_description=prob, supporting_evidence=evid, suggested_action=act,
                expected_impact=imp, uncertainty_score=unc, related_records=rel, action_payload=apay,
            )
        )

    # 11. Pending Purchase Order Proposal awaiting Procurement Manager approval
    db.add(
        PurchaseOrderProposal(
            proposal_code="PROP-2026-01",
            supplier_id=suppliers["SUP-001"].id,
            material_id=materials["RM-102"].id,
            proposed_qty=70,
            unit="units",
            estimated_unit_cost=38.0,
            expected_delivery_date=today + timedelta(days=5),
            related_shortages=[{"material_code": "RM-102", "shortage_qty": 30, "safety_stock": 40}],
            related_orders=["ORD-1005"],
            reason="Covers 30-unit shortage for ORD-1005 (Meridian Automation) and restores 40-unit safety stock.",
            supporting_data={"on_hand": 100, "confirmed_incoming": 50, "allocated": 120, "net_availability": 30},
            status="Pending Approval",
            created_by_id=users_by_role["INVENTORY_PLANNER"].id,
        )
    )

    # 12. Sample Ambiguity & Clarification Records
    amb1 = AmbiguityRecord(
        user_id=users_by_role["INVENTORY_PLANNER"].id,
        original_input="Prioritize the customer backlog.",
        is_ambiguous=True,
        ambiguity_category="LEXICAL",
        unclear_phrase="prioritize",
        possible_interpretations=[
            "Orders with the earliest Customer Request Date (CRD).",
            "Orders with the highest customer priority tier (STRATEGIC / CRITICAL).",
            "Orders already flagged HIGH RISK or CRITICAL of missing their CRD.",
        ],
        confidence_score=0.9,
        uncertainty_score=72,
        uncertainty_band="HIGH",
        context_used={"entities_detected": {}},
        clarification_question="I found that 'prioritize' can have multiple operational meanings here. Which criterion should I apply?",
        resolution_status="RESOLVED",
        analysis_mode="spacy+linguistic-rules",
    )
    db.add(amb1)
    db.flush()
    db.add(
        ClarificationRecord(
            ambiguity_record_id=amb1.id,
            user_id=users_by_role["INVENTORY_PLANNER"].id,
            original_instruction="Prioritize the customer backlog.",
            selected_interpretation="Orders with the earliest Customer Request Date (CRD).",
            resolved_instruction="Prioritize the customer backlog. -> Resolved interpretation: Orders with the earliest Customer Request Date (CRD).",
            parameters_json={"sort_key": "crd_date"},
            is_correction=False,
        )
    )
    db.add(
        AmbiguityRecord(
            user_id=users_by_role["INVENTORY_PLANNER"].id,
            original_input="How much RM-102 is available right now?",
            is_ambiguous=False,
            ambiguity_category="NO_AMBIGUITY",
            unclear_phrase=None,
            possible_interpretations=[],
            confidence_score=0.95,
            uncertainty_score=10,
            uncertainty_band="LOW",
            context_used={"entities_detected": {"materials": ["RM-102"]}},
            clarification_question=None,
            resolution_status="NOT_REQUIRED",
            analysis_mode="spacy+linguistic-rules",
        )
    )

    db.commit()
    ensure_v2_seed_data(db)


def ensure_v2_seed_data(db: Session) -> None:
    """Seeds historical daily consumption movements and feed heartbeats for ClarityStock AI 2.0
    without altering existing on-hand/allocated/incoming balances.
    """
    import math
    now = datetime.now(timezone.utc)

    # 1. Seed 35 days of historical CONSUMPTION movements if none exist yet
    has_consumption = db.query(InventoryMovement).filter(InventoryMovement.movement_type == "CONSUMPTION").first()
    if not has_consumption:
        materials = db.query(Material).all()
        base_rates = {
            "RM-101": 18.0, "RM-102": 14.0, "RM-103": 10.0,
            "RM-201": 11.0, "RM-202": 9.0, "RM-205": 12.0, "RM-208": 8.0,
            "RM-301": 22.0, "RM-304": 15.0, "RM-307": 12.0,
            "RM-401": 45.0, "RM-405": 55.0,
            "RM-501": 6.0, "RM-504": 5.0,
            "RM-601": 9.0, "RM-605": 7.0,
        }
        for mat in materials:
            base = base_rates.get(mat.material_code, 10.0)
            bal_now = mat.balance.on_hand_qty if mat.balance else 100.0
            for day_offset in range(35, 0, -1):
                day_dt = now - timedelta(days=day_offset)
                weekday = day_dt.weekday()
                # Mild weekday/weekend seasonality + deterministic pseudo-noise
                season_factor = 0.55 if weekday >= 5 else 1.12
                wave = 1.0 + 0.15 * math.sin(day_offset * 0.6 + mat.id)
                qty = round(max(1.0, base * season_factor * wave), 1)
                # Intentional recent demand spike on RM-102 and RM-205 in last 2 days
                if mat.material_code in ("RM-102", "RM-205") and day_offset <= 2:
                    qty = round(base * 2.6, 1)
                db.add(
                    InventoryMovement(
                        material_id=mat.id,
                        movement_type="CONSUMPTION",
                        quantity_delta=-qty,
                        balance_after=max(0.0, bal_now),
                        reference_type="PRODUCTION",
                        reference_id=f"PROD-{day_dt.strftime('%Y%m%d')}",
                        notes=f"Historical production consumption ({mat.material_code})",
                        created_by="seed-history",
                        created_at=day_dt,
                    )
                )
        db.commit()

    # 3. Seed controlled HAI benchmark protocol runs if empty
    if db.query(InteractionBenchmarkRun).first() is None:
        runs = [
            ("RM-102 Shortage Resolution", "BASELINE_CHATBOT", True, 142.0, 7, True, 3, 2, 4, True, "Required manual follow-ups to verify net availability and PO qty"),
            ("RM-102 Shortage Resolution", "BASELINE_CHATBOT", False, 185.0, 9, False, 2, 2, 5, False, "User misinterpreted draft PO as confirmed supply"),
            ("ORD-1005 CRD Risk Investigation", "BASELINE_CHATBOT", True, 118.0, 6, True, 3, 3, 4, True, "Manual cross-check across orders and suppliers"),
            ("RM-102 Shortage Resolution", "AGENT_WORKSPACE", True, 46.0, 3, True, 5, 5, 2, True, "Ambiguity resolved -> agent investigated -> human modified 50->60 -> approved"),
            ("RM-102 Shortage Resolution", "AGENT_WORKSPACE", True, 52.0, 3, True, 5, 5, 2, True, "Full evidence breakdown & zero-guess clarification"),
            ("ORD-1005 CRD Risk Investigation", "AGENT_WORKSPACE", True, 38.0, 2, True, 5, 5, 1, True, "Proactive explanation + direct simulation"),
        ]
        for pname, mode, comp, tsec, inter, acc, trust, ctrl, eff, recov, note in runs:
            db.add(
                InteractionBenchmarkRun(
                    protocol_name=pname,
                    mode=mode,
                    task_completed=comp,
                    completion_time_sec=tsec,
                    user_interactions_count=inter,
                    decision_accurate=acc,
                    trust_score=trust,
                    control_score=ctrl,
                    effort_score=eff,
                    recovered_from_error=recov,
                    notes=note,
                )
            )
        db.commit()

    # 2. Seed FeedHeartbeats if empty
    if db.query(FeedHeartbeat).first() is None:
        sources = [
            ("WMS-Scanner", now - timedelta(minutes=2), now - timedelta(minutes=2), 15, "HEALTHY", 0),
            ("ERP-Orders", now - timedelta(minutes=4), now - timedelta(minutes=4), 15, "HEALTHY", 0),
            ("Supplier-EDI", now - timedelta(minutes=6), now - timedelta(minutes=6), 15, "DEGRADED", 1),
        ]
        for src, recv, succ, interval, st, fails in sources:
            db.add(
                FeedHeartbeat(
                    source=src,
                    last_event_received_at=recv,
                    last_successful_event_at=succ,
                    expected_interval_minutes=interval,
                    status=st,
                    consecutive_failures=fails,
                )
            )
        db.commit()

    # 3. Seed controlled HAI benchmark protocol runs if empty
    if db.query(InteractionBenchmarkRun).first() is None:
        runs = [
            ("RM-102 Shortage Resolution", "BASELINE_CHATBOT", True, 142.0, 7, True, 3, 2, 4, True, "Required manual follow-ups to verify net availability and PO qty"),
            ("RM-102 Shortage Resolution", "BASELINE_CHATBOT", False, 185.0, 9, False, 2, 2, 5, False, "User misinterpreted draft PO as confirmed supply"),
            ("ORD-1005 CRD Risk Investigation", "BASELINE_CHATBOT", True, 118.0, 6, True, 3, 3, 4, True, "Manual cross-check across orders and suppliers"),
            ("RM-102 Shortage Resolution", "AGENT_WORKSPACE", True, 46.0, 3, True, 5, 5, 2, True, "Ambiguity resolved -> agent investigated -> human modified 50->60 -> approved"),
            ("RM-102 Shortage Resolution", "AGENT_WORKSPACE", True, 52.0, 3, True, 5, 5, 2, True, "Full evidence breakdown & zero-guess clarification"),
            ("ORD-1005 CRD Risk Investigation", "AGENT_WORKSPACE", True, 38.0, 2, True, 5, 5, 1, True, "Proactive explanation + direct simulation"),
        ]
        for pname, mode, comp, tsec, inter, acc, trust, ctrl, eff, recov, note in runs:
            db.add(
                InteractionBenchmarkRun(
                    protocol_name=pname,
                    mode=mode,
                    task_completed=comp,
                    completion_time_sec=tsec,
                    user_interactions_count=inter,
                    decision_accurate=acc,
                    trust_score=trust,
                    control_score=ctrl,
                    effort_score=eff,
                    recovered_from_error=recov,
                    notes=note,
                )
            )
        db.commit()
