from fastapi.testclient import TestClient
from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_end_to_end_ambiguity_to_hai_workspace_collaboration():
    with TestClient(app) as client:
        planner_hdr = _login(client, "planner@claritystock.ai", "Planner123!")
        proc_hdr = _login(client, "procurement@claritystock.ai", "Procure123!")

        # STEP 1-2: Detect quantitative ambiguity on "Order enough RM-102."
        r_det = client.post(
            "/api/ambiguity/detect",
            json={"text": "Order enough RM-102.", "context": {"allow_prior_clarification": False}},
            headers=planner_hdr,
        )
        assert r_det.status_code == 200
        det = r_det.json()
        assert det["detected_ambiguity"] is True
        assert det["ambiguity_category"] == "QUANTITATIVE"
        rec_id = det["id"]

        # STEP 3-8: User selects interpretation -> DB validation + AgentTask spawned
        r_res = client.post(
            "/api/ambiguity/resolve",
            json={
                "ambiguity_record_id": rec_id,
                "selected_interpretation": "Calculate the exact shortage for active customer orders.",
                "spawn_agent_task": True,
            },
            headers=planner_hdr,
        )
        assert r_res.status_code == 200
        res = r_res.json()
        assert res["validation_status"] == "VALIDATED"
        assert res["evidence_breakdown"]["material_code"] == "RM-102"
        assert res["agent_task"] is not None
        task = res["agent_task"]
        task_id = task["id"]
        assert task["state"] == "AWAITING_APPROVAL"
        assert len(task["transitions"]) >= 6

        # Human-in-the-Loop controls: Pause & Resume
        r_pause = client.post(f"/api/agents/tasks/{task_id}/pause", headers=planner_hdr)
        assert r_pause.status_code == 200
        assert r_pause.json()["state"] == "PAUSED"

        r_resume = client.post(f"/api/agents/tasks/{task_id}/resume", headers=planner_hdr)
        assert r_resume.status_code == 200
        assert r_resume.json()["state"] == "AWAITING_APPROVAL"

        # STEP 11-12: Collaborative modification (change qty to 60) -> backend recalculates
        r_mod = client.post(
            f"/api/agents/recommendations/{task_id}/modify",
            json={"proposed_qty": 60, "reason": "Buffer for extra demand"},
            headers=planner_hdr,
        )
        assert r_mod.status_code == 200
        mod = r_mod.json()
        assert mod["proposed_action"]["proposed_qty"] == 60.0
        assert "modification_delta_summary" in mod["proposed_action"]

        # STEP 13: RBAC check — Planner cannot approve PO creation
        r_unauth = client.post(
            f"/api/agents/recommendations/{task_id}/approve",
            json={"confirmed": True},
            headers=planner_hdr,
        )
        assert r_unauth.status_code == 403

        # Procurement Manager approves -> PO created & verified -> COMPLETED
        r_appr = client.post(
            f"/api/agents/recommendations/{task_id}/approve",
            json={"confirmed": True, "comment": "Approved revised 60 units"},
            headers=proc_hdr,
        )
        assert r_appr.status_code == 200
        appr = r_appr.json()
        assert appr["state"] == "COMPLETED"
        assert appr["result_json"]["po_number"].startswith("PO-")
        assert appr["result_json"]["approved_qty"] == 60.0

        # Check HAI metrics & audit trail
        r_metrics = client.get("/api/agents/metrics", headers=planner_hdr)
        assert r_metrics.status_code == 200
        assert r_metrics.json()["baseline_chatbot"]["count"] >= 1
        assert r_metrics.json()["agent_workspace"]["count"] >= 1
