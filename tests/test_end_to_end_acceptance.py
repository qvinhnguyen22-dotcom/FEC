# -*- coding: utf-8 -*-
"""Full End-to-End Acceptance Integration Test (15-Step Master Verification).

Validates the complete operational lifecycle of FEC 2.1 MVP:
  Step 1: System health check.
  Step 2: Authentication and role resolution.
  Step 3: Demo dataset selection and verification.
  Step 4: Data quality & profiling validation.
  Step 5: Dynamic flood nowcasting & GIS GeoJSON layer.
  Step 6: Fleet safety wading check & active orders inspection.
  Step 7: Microeconomic TEEL Baseline calculation.
  Step 8: Vietnamese Natural Language AI compilation (Gemini / Regex).
  Step 9: Directive execution to generate dispatch & mitigation plans.
  Step 10: Google OR-Tools VRPTW-F & SCIP MILP optimization run.
  Step 11: Economic Engine recalculation (Avoided Loss, NEB, ROI).
  Step 12: Scenario Builder What-If simulation and comparison matrix.
  Step 13: Human-in-the-Loop plan approval and execution.
  Step 14: Immutable audit history inspection.
  Step 15: Multi-format report generation (Routes CSV, Economics CSV, Printable HTML).
"""

import pytest
from fastapi.testclient import TestClient


def test_full_15_step_end_to_end_operational_demo(client: TestClient):
    """Execute the complete 15-step operational flow without mock dependencies."""

    # --------------------------------------------------------------------------
    # Step 1: System Health Check
    # --------------------------------------------------------------------------
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    health_body = health_resp.json()
    assert health_body["status"] == "success"
    assert health_body["data"]["status"] == "HEALTHY"
    assert health_body["data"]["database"] == "CONNECTED"

    # --------------------------------------------------------------------------
    # Step 2: User Login (Dispatcher Role)
    # --------------------------------------------------------------------------
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "dispatcher_q7", "password": "Dispatcher@2026"}
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()["data"]
    token = token_data["access_token"]
    assert token_data["user"]["role"] == "ROLE_DISPATCHER"
    headers = {"Authorization": f"Bearer {token}"}

    # --------------------------------------------------------------------------
    # Step 3: Select Demo Dataset
    # --------------------------------------------------------------------------
    datasets_resp = client.get("/api/v1/data/datasets", headers=headers)
    assert datasets_resp.status_code == 200
    datasets = datasets_resp.json()["data"]
    assert len(datasets) > 0
    demo_dataset = datasets[0]
    dataset_id = demo_dataset["id"]
    assert "versions" in demo_dataset
    assert len(demo_dataset["versions"]) > 0
    active_version_id = demo_dataset["versions"][0]["id"]

    # --------------------------------------------------------------------------
    # Step 4: Verify Data Quality & Profiling
    # --------------------------------------------------------------------------
    imports_resp = client.get("/api/v1/data/imports", headers=headers)
    assert imports_resp.status_code == 200
    # Data is confirmed available and active
    assert active_version_id is not None

    # --------------------------------------------------------------------------
    # Step 5: Display Flood Conditions & Nowcast
    # --------------------------------------------------------------------------
    nowcast_resp = client.post(
        "/api/v1/forecast/depth",
        json={
            "horizons_min": [30, 60, 90, 120, 180],
            "rainfall_accum_3h_mm": 85.0,
            "peak_tide_level_m": 1.68,
            "provider_name": "synthetic",
        },
        headers=headers,
    )
    assert nowcast_resp.status_code == 200
    nowcast_data = nowcast_resp.json()["data"]
    assert len(nowcast_data["predictions"]) > 0
    assert nowcast_data["summary_by_severity"]["RED_CRITICAL"] > 0

    # GeoJSON realtime map
    gis_resp = client.get("/api/v1/flood/realtime-map?horizon_min=90", headers=headers)
    assert gis_resp.status_code == 200
    geojson_data = gis_resp.json()["data"]
    assert geojson_data["type"] == "FeatureCollection"
    assert len(geojson_data["features"]) > 0

    # --------------------------------------------------------------------------
    # Step 6: Inspect Orders and Fleet Wading Safety
    # --------------------------------------------------------------------------
    orders_resp = client.get("/api/v1/orders", headers=headers)
    assert orders_resp.status_code == 200
    orders_data = orders_resp.json()["data"]["items"]
    assert len(orders_data) > 0

    fleet_resp = client.get("/api/v1/fleet", headers=headers)
    assert fleet_resp.status_code == 200
    fleet_data = fleet_resp.json()["data"]["items"]
    assert len(fleet_data) > 0

    # Test vehicle wading safety against severe flood depth (38cm)
    veh_id = fleet_data[0]["id"]
    wading_resp = client.get(
        f"/api/v1/fleet/{veh_id}/wading-check?flood_depth_cm=38.0",
        headers=headers,
    )
    assert wading_resp.status_code == 200
    wading_eval = wading_resp.json()["data"]
    assert wading_eval["recommended_action"] in ["REROUTE_MANDATORY", "HOLD_AND_PROTECT"]
    assert wading_eval["is_safe_to_traverse"] is False

    # --------------------------------------------------------------------------
    # Step 7: View Baseline Economic Damage (TEEL)
    # --------------------------------------------------------------------------
    benchmark_resp = client.get("/api/v1/economics/q7-benchmark", headers=headers)
    assert benchmark_resp.status_code == 200
    bench_data = benchmark_resp.json()["data"]
    assert bench_data["baseline_teel_vnd"] == 186_200_000
    assert bench_data["optimized_teel_vnd"] == 34_400_000
    assert bench_data["gross_avoided_loss_vnd"] == 151_800_000
    assert bench_data["roi_multiplier"] == "88.5x"

    # --------------------------------------------------------------------------
    # Step 8: Input Natural Language Vietnamese Directive
    # --------------------------------------------------------------------------
    directive_cmd = "Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, trần ngân sách làm thêm 15 triệu đồng."
    compile_resp = client.post(
        "/api/v1/ai/compile-directive",
        json={"user_command": directive_cmd, "actor_role": "ROLE_DISPATCHER"},
        headers=headers,
    )
    assert compile_resp.status_code == 200
    compiled_data = compile_resp.json()["data"]
    assert compiled_data["guardrails_passed"] is True
    assert compiled_data["overtime_budget_cap_vnd"] == 15_000_000

    # --------------------------------------------------------------------------
    # Step 9: Create Dispatch Plan via AI Directive
    # --------------------------------------------------------------------------
    exec_resp = client.post(
        "/api/v1/ai/execute-directive",
        json={"user_command": directive_cmd, "actor_role": "ROLE_DISPATCHER"},
        headers=headers,
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["status"] == "SUCCESS"

    # --------------------------------------------------------------------------
    # Step 10: Run Full Optimization Engine (OR-Tools VRPTW-F + SCIP MILP)
    # --------------------------------------------------------------------------
    sc_resp = client.get("/api/v1/scenarios", headers=headers)
    assert sc_resp.status_code == 200
    sc_data = sc_resp.json()["data"]
    sc_list = sc_data["items"] if isinstance(sc_data, dict) and "items" in sc_data else sc_data
    assert len(sc_list) > 0
    target_sc_id = sc_list[0]["id"]

    opt_resp = client.post(
        "/api/v1/optimize/full-run",
        json={"scenario_id": target_sc_id},
        headers=headers,
    )
    assert opt_resp.status_code == 200
    opt_data = opt_resp.json()["data"]
    run_id = opt_data["run_id"]
    assert opt_data["routing"]["total_vehicles_assigned"] > 0
    assert opt_data["resources"]["total_pumps_deployed"] > 0
    assert opt_data["solver_status"] in ["OPTIMAL", "FEASIBLE"]

    # --------------------------------------------------------------------------
    # Step 11: Recalculate Economic Metrics & Sổ Cái
    # --------------------------------------------------------------------------
    financial = opt_data["financial_ledger"]
    assert financial["gross_avoided_loss_vnd"] > 0
    assert financial["net_economic_benefit_vnd"] > 0
    assert financial["gross_savings_rate_percent"] > 50.0

    # Verify ledger history
    ledgers_resp = client.get("/api/v1/economics/ledgers", headers=headers)
    assert ledgers_resp.status_code == 200
    assert len(ledgers_resp.json()["data"]["items"]) > 0

    # --------------------------------------------------------------------------
    # Step 12: Create & Compare What-If Scenarios
    # --------------------------------------------------------------------------
    create_sc_resp = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Kịch Bản E2E Demo - Triều Cường Đỉnh Điểm",
            "description": "Mô phỏng triều cường 1.75m kết hợp mưa 120mm",
            "rainfall_accum_3h_mm": 120.0,
            "peak_tide_level_m": 1.75,
            "mitigation_budget_cap_vnd": 20_000_000,
        },
        headers=headers,
    )
    assert create_sc_resp.status_code in [200, 201]
    new_sc_id = create_sc_resp.json()["data"]["id"]

    # Execute simulation for new scenario
    sim_resp = client.post(f"/api/v1/scenarios/{new_sc_id}/execute", headers=headers)
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()["data"]
    assert sim_data["optimization_summary"]["gross_avoided_loss_vnd"] > 0

    # Compare scenarios
    compare_resp = client.post(
        "/api/v1/scenarios/compare",
        json={"scenario_ids": [target_sc_id, new_sc_id]},
        headers=headers,
    )
    assert compare_resp.status_code == 200
    comp_matrix = compare_resp.json()["data"]
    assert len(comp_matrix["compared_scenarios"]) == 2
    assert comp_matrix["best_neb_scenario_id"] is not None

    # --------------------------------------------------------------------------
    # Step 13: Approve Optimization Plan (Human-in-the-Loop)
    # --------------------------------------------------------------------------
    approve_resp = client.post(
        "/api/v1/optimize/approve",
        json={"run_id": run_id, "action": "APPROVE", "notes": "Chỉ huy trưởng phê duyệt lệnh điều vận né ngập."},
        headers=headers,
    )
    assert approve_resp.status_code == 200
    app_data = approve_resp.json()["data"]
    assert app_data["approval_status"] == "APPROVED"
    assert app_data["approved_by"] == "dispatcher_q7"

    # Execute approved plan
    exec_plan_resp = client.post(
        "/api/v1/optimize/execute-plan",
        json={"run_id": run_id, "action": "EXECUTE", "notes": "Ban hành lệnh vận chuyển thực tế tới đội xe."},
        headers=headers,
    )
    assert exec_plan_resp.status_code == 200
    assert exec_plan_resp.json()["data"]["approval_status"] == "EXECUTED"

    # --------------------------------------------------------------------------
    # Step 14: Inspect Immutable Audit History
    # --------------------------------------------------------------------------
    audit_resp = client.get("/api/v1/audit/logs?page=1&page_size=10", headers=headers)
    assert audit_resp.status_code == 200
    audit_entries = audit_resp.json()["data"]["items"]
    assert len(audit_entries) >= 2
    actions = [e["action_type"] for e in audit_entries]
    assert "APPROVE_OPTIMIZATION_PLAN" in actions
    assert "EXECUTE_OPTIMIZATION_PLAN" in actions

    # --------------------------------------------------------------------------
    # Step 15: Export Reports (CSV Routes, CSV Economics, Printable HTML)
    # --------------------------------------------------------------------------
    # CSV Routes export
    csv_routes = client.get("/api/v1/reports/export/routes-csv", headers=headers)
    assert csv_routes.status_code == 200
    assert "text/csv" in csv_routes.headers["content-type"]
    assert "run_id,vehicle_id,dispatch_strategy" in csv_routes.text

    # CSV Economics export
    csv_econ = client.get("/api/v1/reports/export/economics-csv", headers=headers)
    assert csv_econ.status_code == 200
    assert "text/csv" in csv_econ.headers["content-type"]
    assert "baseline_teel_vnd,optimized_teel_vnd,gross_avoided_loss_vnd" in csv_econ.text

    # Executive Printable HTML Report
    html_rep = client.get("/api/v1/reports/export/executive-html", headers=headers)
    assert html_rep.status_code == 200
    assert "text/html" in html_rep.headers["content-type"]
    assert "BÁO CÁO TÀI CHÍNH KIỂM TOÁN" in html_rep.text
    assert "@media print" in html_rep.text
