# -*- coding: utf-8 -*-
"""Unit and integration tests for Scenario Builder (F07)."""

import pytest
from fastapi.testclient import TestClient


def test_get_scenario_presets(client: TestClient, admin_token: str):
    """Test GET /api/v1/scenarios/presets returns predefined 3 demo presets."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/api/v1/scenarios/presets", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]

    assert len(data) == 3
    preset_ids = [p["preset_id"] for p in data]
    assert "PRESET_Q7_HISTORIC_TIDE" in preset_ids
    assert "PRESET_Q7_EXTREME_COMBO" in preset_ids
    assert "PRESET_Q7_BUDGET_AUSTERITY" in preset_ids


def test_create_and_get_scenario(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/scenarios and GET /api/v1/scenarios/{id}."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    payload = {
        "name": "Kịch Bản Triều Cường Tháng 11 Thử Nghiệm",
        "rainfall_accum_3h_mm": 110.0,
        "peak_tide_level_m": 1.72,
        "mitigation_budget_cap_vnd": 15000000,
    }
    create_resp = client.post("/api/v1/scenarios", json=payload, headers=headers)
    assert create_resp.status_code == 201
    sc = create_resp.json()["data"]
    sc_id = sc["id"]

    assert sc["name"] == "Kịch Bản Triều Cường Tháng 11 Thử Nghiệm"
    assert sc["rainfall_accum_3h_mm"] == 110.0
    assert sc["peak_tide_level_m"] == 1.72
    assert sc["mitigation_budget_cap_vnd"] == 15000000

    # Get by ID
    get_resp = client.get(f"/api/v1/scenarios/{sc_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["id"] == sc_id


def test_update_scenario_parameters(client: TestClient, dispatcher_token: str):
    """Test PUT /api/v1/scenarios/{id} updates parameters correctly."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    # Create scenario first
    create_resp = client.post(
        "/api/v1/scenarios",
        json={"name": "Kịch Bản Cần Hiệu Chỉnh", "rainfall_accum_3h_mm": 50.0, "peak_tide_level_m": 1.50},
        headers=headers,
    )
    sc_id = create_resp.json()["data"]["id"]

    update_payload = {
        "rainfall_accum_3h_mm": 95.0,
        "peak_tide_level_m": 1.75,
        "mitigation_budget_cap_vnd": 18000000,
    }
    put_resp = client.put(f"/api/v1/scenarios/{sc_id}", json=update_payload, headers=headers)
    assert put_resp.status_code == 200
    updated = put_resp.json()["data"]
    assert updated["rainfall_accum_3h_mm"] == 95.0
    assert updated["peak_tide_level_m"] == 1.75
    assert updated["mitigation_budget_cap_vnd"] == 18000000


def test_list_scenarios_pagination(client: TestClient, admin_token: str):
    """Test GET /api/v1/scenarios returns paginated list."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = client.get("/api/v1/scenarios?page=1&page_size=10", headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data
    assert "total_items" in data
    assert len(data["items"]) >= 1


def test_execute_scenario_end_to_end(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/scenarios/{id}/execute runs nowcasting, OR-tools, and persists ledger."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    # Create scenario
    create_resp = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Kịch Bản Chạy Toàn Trình Test",
            "rainfall_accum_3h_mm": 85.0,
            "peak_tide_level_m": 1.68,
            "mitigation_budget_cap_vnd": 10000000,
        },
        headers=headers,
    )
    sc_id = create_resp.json()["data"]["id"]

    # Execute
    exec_resp = client.post(f"/api/v1/scenarios/{sc_id}/execute?preferred_provider=synthetic", headers=headers)
    assert exec_resp.status_code == 200
    res_data = exec_resp.json()["data"]

    assert res_data["run_id"] is not None
    assert res_data["ledger_id"] is not None
    assert "forecast_summary" in res_data
    assert "optimization_summary" in res_data
    opt = res_data["optimization_summary"]
    assert opt["baseline_teel_vnd"] > 0
    assert opt["gross_avoided_loss_vnd"] > 0
    assert opt["net_economic_benefit_vnd"] > 0


def test_compare_scenarios_side_by_side(client: TestClient, cfo_token: str):
    """Test POST /api/v1/scenarios/compare generates multi-scenario comparison matrix."""
    headers = {"Authorization": f"Bearer {cfo_token}"}
    # Create 2 contrasting scenarios
    sc1_resp = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Kịch Bản Mưa Vừa (So Sánh A)",
            "rainfall_accum_3h_mm": 50.0,
            "peak_tide_level_m": 1.55,
            "mitigation_budget_cap_vnd": 5000000,
        },
        headers=headers,
    )
    sc2_resp = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Kịch Bản Siêu Ngập (So Sánh B)",
            "rainfall_accum_3h_mm": 130.0,
            "peak_tide_level_m": 1.78,
            "mitigation_budget_cap_vnd": 20000000,
        },
        headers=headers,
    )
    sc1_id = sc1_resp.json()["data"]["id"]
    sc2_id = sc2_resp.json()["data"]["id"]

    # Compare them
    cmp_payload = {"scenario_ids": [sc1_id, sc2_id]}
    cmp_resp = client.post("/api/v1/scenarios/compare", json=cmp_payload, headers=headers)
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()["data"]

    assert len(cmp_data["compared_scenarios"]) == 2
    assert cmp_data["best_neb_scenario_id"] in [sc1_id, sc2_id]
    assert cmp_data["highest_roi_scenario_id"] in [sc1_id, sc2_id]
    assert "BÁO CÁO PHÂN TÍCH SO SÁNH HIỆU QUẢ KINH TẾ" in cmp_data["comparative_analysis"]


def test_delete_scenario(client: TestClient, admin_token: str):
    """Test DELETE /api/v1/scenarios/{id} removes scenario."""
    headers = {"Authorization": f"Bearer {admin_token}"}
    create_resp = client.post(
        "/api/v1/scenarios",
        json={"name": "Kịch Bản Xóa Thử Nghiệm", "rainfall_accum_3h_mm": 40.0, "peak_tide_level_m": 1.40},
        headers=headers,
    )
    sc_id = create_resp.json()["data"]["id"]

    del_resp = client.delete(f"/api/v1/scenarios/{sc_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["deleted"] is True

    # Confirm 404
    get_resp = client.get(f"/api/v1/scenarios/{sc_id}", headers=headers)
    assert get_resp.status_code == 404
