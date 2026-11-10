# -*- coding: utf-8 -*-
"""Unit and integration tests for Governance, Approvals, Audit Logs, and Dashboard Metrics (Phase 8)."""

import pytest
from fastapi.testclient import TestClient


def ensure_optimization_run(client: TestClient, token: str) -> str:
    """Helper to ensure an optimization run exists in test database."""
    headers = {"Authorization": f"Bearer {token}"}
    dash = client.get("/api/v1/dashboard/metrics")
    latest = dash.json()["data"].get("latest_optimization")
    if latest and latest.get("run_id"):
        return latest["run_id"]

    sc_id = dash.json()["data"]["scenario_info"]["id"]
    opt_resp = client.post(
        "/api/v1/optimize/full-run",
        json={"scenario_id": sc_id},
        headers=headers,
    )
    return opt_resp.json()["data"]["run_id"]


def test_dashboard_metrics_aggregation(client: TestClient, dispatcher_token: str):
    """Test GET /api/v1/dashboard/metrics aggregates all operational and financial indicators."""
    ensure_optimization_run(client, dispatcher_token)

    resp = client.get("/api/v1/dashboard/metrics")
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"].lower() == "success"
    kpis = data["data"]

    assert "flood_risk_kpi" in kpis
    assert "economics_kpi" in kpis
    assert "fleet_kpi" in kpis
    assert "orders_kpi" in kpis
    assert "scenario_info" in kpis
    assert kpis["latest_optimization"] is not None

    # Check key figures
    assert kpis["flood_risk_kpi"]["peak_depth_cm"] > 0
    assert kpis["economics_kpi"]["baseline_teel_vnd"] > 0
    assert kpis["economics_kpi"]["gross_avoided_loss_vnd"] > 0
    assert kpis["economics_kpi"]["net_economic_benefit_vnd"] > 0


def test_plan_approval_workflow(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/optimize/approve updates run status and creates immutable audit log."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    run_id = ensure_optimization_run(client, dispatcher_token)

    approve_payload = {
        "run_id": run_id,
        "action": "APPROVE",
        "notes": "Trưởng ca Q7 xác nhận kế hoạch điều vận an toàn qua cung đường Nguyễn Văn Linh.",
    }
    resp = client.post("/api/v1/optimize/approve", json=approve_payload, headers=headers)
    assert resp.status_code == 200
    res_data = resp.json()["data"]

    assert res_data["run_id"] == run_id
    assert res_data["approval_status"] == "APPROVED"
    assert res_data["approved_by"] == "dispatcher_q7"
    assert res_data["audit_log_id"] is not None


def test_plan_rejection_workflow(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/optimize/reject updates status to REJECTED."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    run_id = ensure_optimization_run(client, dispatcher_token)

    reject_payload = {
        "run_id": run_id,
        "action": "REJECT",
        "notes": "Triều cường dâng cao đột ngột, yêu cầu tăng thời gian dừng chờ.",
    }
    resp = client.post("/api/v1/optimize/reject", json=reject_payload, headers=headers)
    assert resp.status_code == 200
    res_data = resp.json()["data"]

    assert res_data["approval_status"] == "REJECTED"
    assert "từ chối" in res_data["message"].lower()


def test_plan_execution_workflow(client: TestClient, admin_token: str):
    """Test POST /api/v1/optimize/execute-plan updates status to EXECUTED."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    run_id = ensure_optimization_run(client, admin_token)

    exec_payload = {
        "run_id": run_id,
        "action": "EXECUTE",
        "notes": "Đã phát lệnh điều phối xe tải và vận hành máy bơm tại các kho bãi.",
    }
    resp = client.post("/api/v1/optimize/execute-plan", json=exec_payload, headers=headers)
    assert resp.status_code == 200
    res_data = resp.json()["data"]

    assert res_data["approval_status"] == "EXECUTED"
    assert "triển khai" in res_data["message"].lower()


def test_audit_logs_retrieval(client: TestClient, admin_token: str):
    """Test GET /api/v1/audit/logs returns chronological entries with action details."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    run_id = ensure_optimization_run(client, admin_token)

    # Perform an approval action to guarantee at least one audit record exists
    client.post(
        "/api/v1/optimize/approve",
        json={"run_id": run_id, "action": "APPROVE", "notes": "Audit test approval"},
        headers=headers,
    )

    resp = client.get("/api/v1/audit/logs?page=1&page_size=10", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]

    assert "items" in data
    assert "total_items" in data
    assert len(data["items"]) >= 1

    actions = [item["action_type"] for item in data["items"]]
    assert any("OPTIMIZATION_PLAN" in a for a in actions)


def test_export_dispatch_routes_csv(client: TestClient, dispatcher_token: str):
    """Test GET /api/v1/reports/export/routes-csv returns text/csv stream."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    ensure_optimization_run(client, dispatcher_token)

    resp = client.get("/api/v1/reports/export/routes-csv", headers=headers)
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    text = resp.text
    assert "run_id,vehicle_id,dispatch_strategy" in text


def test_export_economic_ledger_csv(client: TestClient, cfo_token: str):
    """Test GET /api/v1/reports/export/economics-csv returns valid CSV financial ledger."""
    headers = {"Authorization": f"Bearer {cfo_token}"}
    ensure_optimization_run(client, cfo_token)

    resp = client.get("/api/v1/reports/export/economics-csv", headers=headers)
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    text = resp.text
    assert "baseline_teel_vnd,optimized_teel_vnd,gross_avoided_loss_vnd" in text


def test_export_executive_summary_html(client: TestClient, admin_token: str):
    """Test GET /api/v1/reports/export/executive-html returns printable report markup."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    ensure_optimization_run(client, admin_token)

    resp = client.get("/api/v1/reports/export/executive-html", headers=headers)
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    text = resp.text
    assert "BÁO CÁO TÀI CHÍNH KIỂM TOÁN" in text
    assert "TRƯỞNG CA ĐIỀU PHỐI (DISPATCHER)" in text
    assert "GIÁM ĐỐC TÀI CHÍNH / VẬN HÀNH (CFO)" in text


def test_dashboard_ui_html_endpoint(client: TestClient):
    """Test GET /dashboard serves the unified interactive command center web page."""
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    text = resp.text
    assert "FLOOD ECONOMIC COMMANDER" in text
    assert "Bảng Chỉ Huy" in text
    assert "tactical-map" in text
    assert "lossChart" in text
