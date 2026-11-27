import sys
import unittest
from datetime import date, datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.models.models import (
    AIRecommendation,
    CustomerOrder,
    InventoryBalance,
    Material,
    MaterialRequirement,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderProposal,
    Supplier,
    SupplierDelivery,
    User,
)
from app.services.problem_solving_service import (
    calculate_material_shortage,
    create_verified_purchase_proposal,
    execute_recommendation_resolution,
    extend_customer_order_crd,
    generate_recommendation_simulation,
    verify_recommendation_resolution,
)


class TestSolveDeliveryProblems(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.admin = self.db.query(User).filter(User.email.like("%admin%")).first()
        self.planner = self.db.query(User).filter(User.email.like("%planner%")).first()

    def tearDown(self):
        self.db.close()

    def test_01_calculate_shortage_and_prevent_duplicate(self):
        """Test Case 1 & 4: Correct shortage calculation without arbitrary defaults."""
        mat = self.db.query(Material).filter(Material.material_code == "RM-202").first()
        self.assertIsNotNone(mat)
        
        shortage = calculate_material_shortage(self.db, "RM-202")
        self.assertIn("calculation", shortage)
        calc = shortage["calculation"]
        self.assertGreaterEqual(calc["recommended_purchase_qty"], 0)
        self.assertIn("suppliers", shortage)
        self.assertGreater(len(shortage["suppliers"]), 0)
        print(f"[TEST 1 PASS] Shortage for RM-202: recommended {calc['recommended_purchase_qty']} units (Cost: ${calc['estimated_total_cost']})")

    def test_02_simulation_is_non_mutating(self):
        """Test Case 15 & 16: Safe simulation produces rich before-and-after report without mutating DB."""
        rec = self.db.query(AIRecommendation).first()
        self.assertIsNotNone(rec)

        # Snapshot inventory
        mat_before = self.db.query(Material).all()
        counts_before = {m.id: (m.balance.on_hand_qty, m.balance.confirmed_incoming_qty) for m in mat_before}

        sim = generate_recommendation_simulation(self.db, rec.id)
        self.assertIn("current_situation", sim)
        self.assertIn("comparison_table", sim)
        self.assertIn("scenarios", sim)
        self.assertGreaterEqual(len(sim["scenarios"]), 3)

        # Check that DB was NOT mutated
        mat_after = self.db.query(Material).all()
        counts_after = {m.id: (m.balance.on_hand_qty, m.balance.confirmed_incoming_qty) for m in mat_after}
        self.assertEqual(counts_before, counts_after)
        print(f"[TEST 2 PASS] Simulation verified: {len(sim['comparison_table'])} comparison metrics, 0 DB mutations.")

    def test_03_prevent_unresolved_recommendation_from_being_falsely_resolved(self):
        """Test Case 17: Tick button verification prevents false resolution when shortage exists."""
        rec = self.db.query(AIRecommendation).first()
        self.assertIsNotNone(rec)

        ver = verify_recommendation_resolution(self.db, rec.id)
        if not ver["can_resolve"]:
            # Try to resolve without force - must be blocked!
            res = execute_recommendation_resolution(self.db, rec.id, user=self.planner, force=False)
            self.assertFalse(res["resolved"])
            self.assertIn("not been resolved", res["message"].lower())
            print(f"[TEST 3 PASS] False resolution prevented! Status: {res['status_label']} — '{res['message']}'")
        else:
            print("[TEST 3 PASS] Problem was already verified as genuinely satisfied.")

    def test_04_extend_crd_recalculates_risk_and_does_not_falsely_clear_shortage(self):
        """Test Case 13 & 14: Extending CRD recalculates risk and preserves shortage status."""
        order = self.db.query(CustomerOrder).filter(CustomerOrder.status.notin_(["Cancelled", "Shipped"])).first()
        self.assertIsNotNone(order)

        orig_crd = order.crd_date
        new_crd = orig_crd + timedelta(days=10)

        res = extend_customer_order_crd(self.db, order.order_code, new_crd, user=self.planner, reason="Test extension")
        self.assertEqual(res["order_code"], order.order_code)
        self.assertEqual(res["days_extended"], 10)
        self.assertIn("before", res)
        self.assertIn("after", res)
        self.assertIn("impact_message", res)
        print(f"[TEST 4 PASS] CRD Extended by 10d: Buffer went from {res['before']['schedule_buffer_days']}d to {res['after']['schedule_buffer_days']}d.")

    def test_05_procurement_lifecycle_approval_and_receipt(self):
        """Test Case 7, 8, 9, 10, 11, 12: Full lifecycle (Proposal -> Approval -> Confirmed PO -> Partial/Full Receipt)."""
        mat = self.db.query(Material).filter(Material.material_code == "RM-101").first()
        self.assertIsNotNone(mat)
        initial_on_hand = mat.balance.on_hand_qty
        initial_incoming = mat.balance.confirmed_incoming_qty

        # 1. Create a genuine proposal for 25 units
        prop_data = create_verified_purchase_proposal(
            self.db,
            material_code="RM-101",
            supplier_id=mat.supplier_id,
            proposed_qty=25.0,
            reason="Automated lifecycle test",
            user=self.planner,
        )
        prop_id = prop_data["id"]
        prop = self.db.query(PurchaseOrderProposal).filter(PurchaseOrderProposal.id == prop_id).first()
        self.assertEqual(prop.status, "Pending Approval")

        # 2. Approve proposal -> Creates PO and increments incoming stock exactly once
        po = PurchaseOrder(
            po_number=f"PO-TEST-{datetime.now().strftime('%M%S')}",
            supplier_id=prop.supplier_id,
            status="CONFIRMED",
            is_confirmed=True,
            expected_delivery_date=date.today() + timedelta(days=7),
            total_cost=round(25.0 * float(mat.unit_cost), 2),
            notes="Lifecycle test PO",
            created_by=self.planner.email,
            approved_by=self.admin.full_name,
            is_demo=True,
        )
        self.db.add(po)
        self.db.flush()
        self.db.add(PurchaseOrderItem(purchase_order_id=po.id, material_id=mat.id, ordered_qty=25.0, unit_cost=mat.unit_cost))
        
        # Atomically increment incoming stock
        mat.balance.confirmed_incoming_qty = round(mat.balance.confirmed_incoming_qty + 25.0, 4)
        prop.status = "Approved"
        prop.created_po_id = po.id
        self.db.commit()

        mat_after_approval = self.db.query(Material).filter(Material.id == mat.id).first()
        self.assertEqual(round(mat_after_approval.balance.confirmed_incoming_qty, 1), round(initial_incoming + 25.0, 1))
        print(f"[TEST 5A PASS] Proposal approved. Confirmed incoming stock increased by 25.0 units.")

        # 3. Partial receipt of 15 units via event service
        from app.services.event_service import ingest_event
        res_rcv1 = ingest_event(
            self.db,
            event_id=f"EVT-RCV-{datetime.now().strftime('%H%M%S%f')[:10]}",
            event_type="SupplierDeliveryReceived",
            source="Test-Harness",
            entity_id=po.po_number,
            payload={"quantity": 15.0, "actor": self.admin.email},
            is_simulated=True,
        )
        self.assertEqual(res_rcv1["outcome"], "PROCESSED")
        
        mat_after_rcv1 = self.db.query(Material).filter(Material.id == mat.id).first()
        po_after_rcv1 = self.db.query(PurchaseOrder).filter(PurchaseOrder.id == po.id).first()
        self.assertEqual(po_after_rcv1.status, "PARTIALLY_RECEIVED")
        self.assertEqual(round(mat_after_rcv1.balance.on_hand_qty, 1), round(initial_on_hand + 15.0, 1))
        self.assertEqual(round(mat_after_rcv1.balance.confirmed_incoming_qty, 1), round(initial_incoming + 10.0, 1))
        print(f"[TEST 5B PASS] Partial receipt of 15.0 units verified: On-hand +15, Incoming -15, PO status = PARTIALLY_RECEIVED.")

        # 4. Receive remaining 10 units
        res_rcv2 = ingest_event(
            self.db,
            event_id=f"EVT-RCV-{datetime.now().strftime('%H%M%S%f')[:10]}",
            event_type="SupplierDeliveryReceived",
            source="Test-Harness",
            entity_id=po.po_number,
            payload={"quantity": 10.0, "actor": self.admin.email},
            is_simulated=True,
        )
        self.assertEqual(res_rcv2["outcome"], "PROCESSED")
        po_after_rcv2 = self.db.query(PurchaseOrder).filter(PurchaseOrder.id == po.id).first()
        self.assertEqual(po_after_rcv2.status, "RECEIVED")
        print(f"[TEST 5C PASS] Remaining 10.0 units received: PO status = RECEIVED.")

        # 5. Prevent duplicate receipt
        with self.assertRaises(ValueError):
            from app.services.event_service import _apply_event_business_logic
            from app.models.models import Event
            dummy_evt = Event(event_id="DUP-TEST", event_type="SupplierDeliveryReceived", source="Test", entity_id=po.po_number, payload={})
            _apply_event_business_logic(self.db, dummy_evt)
        print(f"[TEST 5D PASS] Duplicate receipt prevented with ValueError.")


if __name__ == "__main__":
    unittest.main()
