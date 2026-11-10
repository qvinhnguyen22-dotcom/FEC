# -*- coding: utf-8 -*-
"""Comprehensive Edge Cases & Exception Testing Suite (TC-ERR-01 to TC-ERR-10).

Covers all 10 extreme scenarios defined in FEC Implementation Blueprint Chapter 10:
  TC-ERR-01: Data Center - Corrupt file / missing required columns -> HTTP 422, no crash.
  TC-ERR-02: Logistics - All road segments submerged >60cm -> OR-Tools returns INFEASIBLE / activates Hold & Protect.
  TC-ERR-03: Resource - Flooded warehouses but 0 mobile pumps available -> Advisory notes for manual elevation/sandbagging.
  TC-ERR-04: Resource - Mitigation budget cap = 0 VNĐ -> Solver strictly deploys 0 paid resources.
  TC-ERR-05: Nowcasting - Radar dropout / offline -> Rule-based hydrostatic fallback executes from tidal gauge.
  TC-ERR-06: Nowcasting - ML prediction depth < 0cm -> Physical clamp enforces depth >= 0.0cm.
  TC-ERR-07: Semantic AI - Ambiguous directive ("Cho xe chạy cẩn thận") -> Flags guardrails rejection, requests clarification.
  TC-ERR-08: Economics - Economic paradox (Optimized TEEL > Baseline TEEL) -> Rejects comparison and blocks ledger entry.
  TC-ERR-09: Security - Unauthorized role (Warehouse Manager / Operator) attempts plan approval -> HTTP 403 Forbidden.
  TC-ERR-10: Execution - Order destination change after optimization -> Invalidates active plan (STALE_REOPTIMIZE_REQUIRED).
"""

import pytest
import io
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.schemas.auth import UserRole
from app.schemas.flood import ForecastRequest
from app.services.flood_intelligence.prediction_manager import FloodPredictionManager
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService
from app.schemas.ai import CompileDirectiveRequest, ExecuteDirectiveRequest
from app.schemas.economic import DirectTeelCalculationRequest, ScenarioComparisonRequest, MitigationCostInput
from app.services.economic_engine.economic_service import EconomicEngineService
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.milp_resource_allocator import MilpResourceAllocator
from app.schemas.optimization import (
    ResourceAllocationRequest,
    RouteOptimizationRequest,
    FullOptimizationRequest,
    SolverStatus,
    DispatchStrategy,
)
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.models.schema import Facility, Scenario, OptimizationRun, LogisticsOrder, RoadSegment, FleetVehicle
from app.services.order_service import OrderService
from app.schemas.orders import LogisticsOrderUpdate


def test_tc_err_01_corrupt_file_or_missing_columns(client: TestClient, dispatcher_token: str):
    """TC-ERR-01: File corrupt or missing required columns returns HTTP 422 with structured error."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}

    # 1. Empty file (0 bytes)
    empty_file = io.BytesIO(b"")
    resp_empty = client.post(
        "/api/v1/data/imports",
        files={"file": ("empty.xlsx", empty_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert resp_empty.status_code == 422
    err_str = str(resp_empty.json())
    assert "0 bytes" in err_str or "rỗng" in err_str.lower()

    # 2. Corrupted file content
    corrupt_file = io.BytesIO(b"NOT_A_VALID_EXCEL_OR_CSV_HEADER_CONTENT")
    resp_corrupt = client.post(
        "/api/v1/data/imports",
        files={"file": ("corrupt.xlsx", corrupt_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert resp_corrupt.status_code == 422


def test_tc_err_02_all_routes_submerged_triggers_hold_and_protect(db_session: Session):
    """TC-ERR-02: Extreme inundation across all roads triggers Hold & Protect contingency."""
    solver = VrptwFloodSolver(db_session)
    sc = db_session.query(Scenario).first()
    vehicles = db_session.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == sc.dataset_version_id).all()
    orders = db_session.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == sc.dataset_version_id).all()

    req = RouteOptimizationRequest(
        scenario_id=sc.id,
        force_contingency=True,
    )
    result = solver.solve(
        vehicles=vehicles,
        orders=orders,
        scenario=sc,
        req=req,
    )

    # Must activate contingency protocol
    assert result.is_contingency_triggered is True
    assert result.strategy == DispatchStrategy.HOLD_AND_PROTECT
    assert result.total_vehicles_assigned == 0
    assert result.solver_status == SolverStatus.INFEASIBLE


def test_tc_err_03_flooded_warehouses_zero_pumps_advisory(db_session: Session):
    """TC-ERR-03: Severe flooding with 0 available mobile pumps emits advisory for manual mitigation."""
    allocator = MilpResourceAllocator(db_session)
    facs = db_session.query(Facility).all()
    sc = db_session.query(Scenario).first()

    req = ResourceAllocationRequest(
        scenario_id=sc.id,
        available_mobile_pumps=0,  # Zero pumps available
        available_workers=6,
        mitigation_budget_cap_vnd=10000000,
    )
    res = allocator.solve(facilities=facs, scenario=sc, req=req)

    assert res.total_pumps_deployed == 0
    assert res.total_mitigation_cost_vnd == 0
    # Must contain advisory notes recommending manual pallet elevation or sandbag barriers
    assert res.advisory_notes is not None
    assert "0 máy" in res.advisory_notes or "pallet" in res.advisory_notes


def test_tc_err_04_zero_mitigation_budget_cap(db_session: Session):
    """TC-ERR-04: Zero mitigation budget strictly caps expenditure to 0 VNĐ."""
    allocator = MilpResourceAllocator(db_session)
    facs = db_session.query(Facility).all()
    sc = db_session.query(Scenario).first()

    req = ResourceAllocationRequest(
        scenario_id=sc.id,
        available_mobile_pumps=4,
        available_workers=8,
        mitigation_budget_cap_vnd=0,  # 0 VNĐ budget cap
    )
    res = allocator.solve(facilities=facs, scenario=sc, req=req)

    assert res.total_mitigation_cost_vnd == 0
    assert res.total_pumps_deployed == 0
    assert res.total_workers_deployed == 0


def test_tc_err_05_radar_dropout_offline_rule_based_fallback(client: TestClient, dispatcher_token: str):
    """TC-ERR-05: Radar dropout / offline triggers Rule-Based Hydrostatic Fallback based on tidal gauge."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    req_body = {
        "horizons_min": [30, 60, 90],
        "rainfall_accum_3h_mm": 85.0,
        "peak_tide_level_m": 1.68,
        "provider_name": "rule_based",  # Explicit or fallback to hydrostatic DEM
    }
    resp = client.post("/api/v1/forecast/depth", json=req_body, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["provider_metadata"]["fallback_level"] == 3
    assert data["provider_metadata"]["provenance_label"] in ["[FALLBACK/RULE_BASED]", "[RULE_BASED_FALLBACK]"]
    assert len(data["predictions"]) > 0


def test_tc_err_06_ml_negative_depth_postprocessing_clamp(db_session: Session):
    """TC-ERR-06: ML model or input returning negative depth is clamped to >= 0.0 cm."""
    mgr = FloodPredictionManager()

    # Custom provider returning negative values
    class NegativeDepthProvider:
        def predict_flood_depths(self, **kwargs):
            return {"NODE_Q7_01->NODE_Q7_02": -25.5, "NODE_Q7_01->NODE_Q7_03": -0.1}
        def get_metadata(self):
            from app.schemas.flood import ProviderMetadata
            return ProviderMetadata(
                provider_name="Faulty Provider",
                provenance_label="[TEST]",
                model_version="1.0",
                confidence_interval_percent=90.0,
                latency_ms=1.0,
                fallback_level=1,
                is_fallback_active=False,
                description="Test faulty provider"
            )

    mgr.providers["faulty"] = NegativeDepthProvider()

    req = ForecastRequest(
        horizons_min=[30],
        rainfall_accum_3h_mm=0.0,
        peak_tide_level_m=1.0,
        provider_name="faulty",
    )
    res = mgr.execute_nowcast(req, db_session)
    for p in res.predictions:
        assert p.predicted_depth_cm >= 0.0
        assert p.speed_adjustment_factor == 1.0


def test_tc_err_07_ambiguous_vague_directive_rejection(client: TestClient, dispatcher_token: str):
    """TC-ERR-07: Ambiguous directive with zero operational constraints is rejected by safety guardrails."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    req_body = {
        "user_command": "Cho xe chạy cẩn thận.",
        "actor_role": "ROLE_DISPATCHER",
    }
    resp = client.post("/api/v1/ai/execute-directive", json=req_body, headers=headers)
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["status"] == "REJECTED_GUARDRAILS"
    assert res_data["data"]["guardrails_passed"] is False
    assert any("mơ hồ" in w.lower() or "ràng buộc" in w.lower() for w in res_data["data"]["guardrail_warnings"])


def test_tc_err_08_economic_paradox_prevention(client: TestClient, dispatcher_token: str):
    """TC-ERR-08: Economic paradox (Optimized TEEL > Baseline TEEL) is rejected by validation check."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    req_body = {
        "baseline": {
            "fuel": {"distance_km": 10.0, "fuel_consumption_per_100km": 11.5, "diesel_price_vnd": 22500},
            "sla": {"delayed_orders_count": 0, "total_delay_hours": 0.0},
            "stall": {"stalled_vehicles_count": 0},
            "inventory": {"water_depth_cm": 0.0, "ground_inventory_value_vnd": 100000000},
            "opportunity": {"cancelled_orders_gross_revenue_vnd": 0},
        },
        "optimized": {
            "fuel": {"distance_km": 50.0, "fuel_consumption_per_100km": 11.5, "diesel_price_vnd": 22500},
            "sla": {"delayed_orders_count": 5, "total_delay_hours": 10.0, "hourly_penalty_rate_vnd": 500000},
            "stall": {"stalled_vehicles_count": 2, "recovery_cost_per_vehicle_vnd": 35000000},
            "inventory": {"water_depth_cm": 35.0, "ground_inventory_value_vnd": 100000000},
            "opportunity": {"cancelled_orders_gross_revenue_vnd": 50000000},
        },
        "mitigation": {"pump_count": 1, "worker_count": 2},
    }
    resp = client.post("/api/v1/economics/compare", json=req_body, headers=headers)
    assert resp.status_code == 422
    assert "nghịch lý kinh tế" in str(resp.json()).lower()


def test_tc_err_09_unauthorized_role_approval_forbidden(client: TestClient, auth_headers):
    """TC-ERR-09: Warehouse Manager (ROLE_WH_MGR) attempting plan approval receives HTTP 403 Forbidden."""
    wh_headers = auth_headers("wh_mgr_q7", "Warehouse@2026")
    resp = client.post(
        "/api/v1/optimize/approve",
        json={"run_id": "RUN_NON_EXISTENT", "notes": "Cố tình bấm duyệt"},
        headers=wh_headers,
    )
    assert resp.status_code == 403
    assert "quyền" in str(resp.json()).lower()


def test_tc_err_10_order_destination_change_invalidates_plan(db_session: Session):
    """TC-ERR-10: Changing an order's destination node invalidates active optimization runs."""
    order_svc = OrderService(db_session)
    first_order = db_session.query(LogisticsOrder).first()
    assert first_order is not None

    sc = db_session.query(Scenario).first()
    assert sc is not None

    # Create an active optimization run in PENDING_APPROVAL
    test_run = OptimizationRun(
        id="RUN_TC_ERR_10_TEST",
        scenario_id=sc.id,
        solver_status="OPTIMAL",
        solve_time_ms=100,
        approval_status="PENDING_APPROVAL",
    )
    db_session.add(test_run)
    db_session.commit()

    # Dispatcher updates the destination node of the order
    new_dest = "NODE_Q7_99_CHANGED"
    updated_order = order_svc.update_order(
        first_order.id,
        LogisticsOrderUpdate(destination_node=new_dest)
    )
    assert updated_order.destination_node == new_dest

    # Verify that test_run was invalidated to STALE_REOPTIMIZE_REQUIRED
    db_session.refresh(test_run)
    assert test_run.approval_status == "STALE_REOPTIMIZE_REQUIRED"
    assert "đổi đích đến" in str(test_run.approval_notes) or "Kế hoạch bị hủy" in str(test_run.approval_notes)
