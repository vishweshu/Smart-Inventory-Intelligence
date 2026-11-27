from fastapi.testclient import TestClient
from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_procurement_rbac_and_human_approval_workflow():
    with TestClient(app) as client:
        planner_headers = _login(client, "planner@claritystock.ai", "Planner123!")
        proc_headers = _login(client, "procurement@claritystock.ai", "Procure123!")

        # Planner can create a proposal (Pending Approval), NOT approve it
        mat_resp = client.get("/api/inventory/RM-102", headers=planner_headers)
        assert mat_resp.status_code == 200
        mat_id = mat_resp.json()["id"]

        prop_resp = client.post(
            "/api/proposals",
            headers=planner_headers,
            json={"material_id": mat_id, "proposed_qty": 70, "reason": "Test shortage replenishment"},
        )
        assert prop_resp.status_code == 201
        prop_code = prop_resp.json()["proposal_code"]
        assert prop_resp.json()["status"] == "Pending Approval"

        # Find proposal id
        props = client.get("/api/proposals", headers=proc_headers).json()
        prop_id = next(p["id"] for p in props if p["proposal_code"] == prop_code)

        # Planner attempting approval must be blocked by backend RBAC (403)
        forbidden = client.post(
            f"/api/proposals/{prop_id}/decision",
            headers=planner_headers,
            json={"decision": "Approved", "confirmed": True},
        )
        assert forbidden.status_code == 403

        # Procurement Manager attempting approval without confirmed=True must fail (400)
        unconfirmed = client.post(
            f"/api/proposals/{prop_id}/decision",
            headers=proc_headers,
            json={"decision": "Approved", "confirmed": False},
        )
        assert unconfirmed.status_code == 400

        # Procurement Manager explicit confirmation creates Confirmed PO
        approved = client.post(
            f"/api/proposals/{prop_id}/decision",
            headers=proc_headers,
            json={"decision": "Approved", "confirmed": True, "comment": "Approved by buyer"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "Approved"
        assert approved.json()["created_po_id"] is not None

        # Verify Copilot clear & ambiguous endpoints work end-to-end
        clear_cop = client.post(
            "/api/copilot/query",
            headers=planner_headers,
            json={"message": "How much RM-102 is available right now?"},
        )
        assert clear_cop.status_code == 200
        assert clear_cop.json()["needs_clarification"] is False

        amb_cop = client.post(
            "/api/copilot/query",
            headers=planner_headers,
            json={"message": "Prioritize the urgent orders."},
        )
        assert amb_cop.status_code == 200
        assert amb_cop.json()["needs_clarification"] is True
        assert amb_cop.json()["ambiguity"]["ambiguity_category"] == "LEXICAL"

        # Interactive Customer Order creation + cancellation
        ord_create = client.post(
            "/api/orders",
            headers=planner_headers,
            json={
                "customer_name": "Interactive Test Corp",
                "customer_tier": "ENTERPRISE",
                "priority_label": "HIGH",
                "crd_date": "2026-12-12",
                "requirements": [{"material_code": "RM-101", "required_qty": 15}],
            },
        )
        assert ord_create.status_code == 201
        created_code = ord_create.json()["order_code"]

        ord_cancel = client.patch(
            f"/api/orders/{created_code}",
            headers=planner_headers,
            json={"action": "cancel"},
        )
        assert ord_cancel.status_code == 200

        # Interactive PO lifecycle (dispatch -> receive)
        pos = client.get("/api/purchase-orders", headers=proc_headers).json()
        approved_po = next(p for p in pos if p["id"] == approved.json()["created_po_id"])
        dsp = client.post(
            f"/api/purchase-orders/{approved_po['po_number']}/action",
            headers=proc_headers,
            json={"action": "dispatch"},
        )
        assert dsp.status_code == 200
        rcv = client.post(
            f"/api/purchase-orders/{approved_po['po_number']}/action",
            headers=proc_headers,
            json={"action": "receive"},
        )
        assert rcv.status_code == 200
