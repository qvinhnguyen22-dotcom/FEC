# -*- coding: utf-8 -*-
"""Comprehensive Tests for Optimization Engine (F04 VRPTW-F, F05 MILP EROE, and Hold & Protect)."""

import pytest
from app.models.schema import (
    Dataset,
    DatasetVersion,
    Scenario,
    FleetVehicle,
    LogisticsOrder,
    Facility,
    RoadSegment,
    OptimizationRun,
    DispatchPlan,
    EconomicLedger,
)
from app.schemas.optimization import (
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    FullOptimizationRequest,
    SolverStatus,
    DispatchStrategy,
)
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.milp_resource_allocator import MilpResourceAllocator
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator


@pytest.fixture
def opt_test_env(db_session):
    """Set up complete relational scenario environment with vehicles, orders, and facilities."""
    ds = Dataset(name="Optimization Test DS", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()

    ver = DatasetVersion(
        dataset_id=ds.id,
        version_no=1,
        checksum_sha256="checksum_opt_test",
        provenance_json='{"source": "test"}'
    )
    db_session.add(ver)
    db_session.commit()

    scenario = Scenario(
        dataset_version_id=ver.id,
        name="Kịch Bản Thử Nghiệm Tối Ưu Hóa Q7",
        rainfall_accum_3h_mm=85.0,
        peak_tide_level_m=1.68,
        mitigation_budget_cap_vnd=10000000
    )
    db_session.add(scenario)
    db_session.commit()

    # Vehicles (1 Light truck, 1 Van)
    v1 = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="opt_v1_hash",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        capacity_volume_m3=8.0,
        max_wading_depth_cm=35.0,
        fuel_consumption_per_100km=11.5,
        hourly_cost_vnd=150000,
        operating_cost_per_km_vnd=12000,
        current_status="AVAILABLE",
        current_lat=10.7325,
        current_lng=106.7215
    )
    v2 = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="opt_v2_hash",
        vehicle_type="VAN",
        max_payload_kg=800.0,
        capacity_volume_m3=5.0,
        max_wading_depth_cm=25.0,
        fuel_consumption_per_100km=8.5,
        hourly_cost_vnd=110000,
        operating_cost_per_km_vnd=9000,
        current_status="AVAILABLE",
        current_lat=10.7325,
        current_lng=106.7215
    )

    # Orders (3 delivery points)
    o1 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_LOTTE",
        customer_node_code="CUST_LOTTE",
        order_value_vnd=20000000,
        deadline_hour=11.0,
        sla_penalty_rate_vnd_per_hour=500000,
        priority="CRITICAL",
        delivery_lat=10.7530,
        delivery_lng=106.7050,
        time_window_start_hour=8.0,
        time_window_end_hour=11.0,
        weight_kg=150.0,
        volume_m3=1.0
    )
    o2 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_PHUMY",
        customer_node_code="CUST_PHUMY",
        order_value_vnd=15000000,
        deadline_hour=11.5,
        sla_penalty_rate_vnd_per_hour=500000,
        priority="HIGH",
        delivery_lat=10.7350,
        delivery_lng=106.7200,
        time_window_start_hour=8.0,
        time_window_end_hour=11.5,
        weight_kg=120.0,
        volume_m3=0.8
    )
    o3 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_CRISENT",
        customer_node_code="CUST_CRISENT",
        order_value_vnd=10000000,
        deadline_hour=12.0,
        sla_penalty_rate_vnd_per_hour=300000,
        priority="NORMAL",
        delivery_lat=10.7280,
        delivery_lng=106.7180,
        time_window_start_hour=8.5,
        time_window_end_hour=12.0,
        weight_kg=80.0,
        volume_m3=0.5
    )

    # Facility
    fac = Facility(
        dataset_version_id=ver.id,
        name="Kho Tổng Q7 Test",
        lat=10.7325,
        lng=106.7215,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=182000000,
        fixed_pumps=1,
        mobile_pumps_capacity=2
    )

    db_session.add_all([v1, v2, o1, o2, o3, fac])
    db_session.commit()

    return {
        "dataset": ds,
        "version": ver,
        "scenario": scenario,
        "vehicles": [v1, v2],
        "orders": [o1, o2, o3],
        "facility": fac,
    }


# ==============================================================================
# 1. VRPTW-F ROUTING SOLVER UNIT TESTS
# ==============================================================================

def test_vrptw_solver_generates_valid_routes(db_session, opt_test_env):
    """Verify OR-Tools VRPTW-F solver routes vehicles, respects capacity, and returns to depot."""
    solver = VrptwFloodSolver(db_session)
    req = RouteOptimizationRequest(
        scenario_id=opt_test_env["scenario"].id,
        strategy_preference=DispatchStrategy.DYNAMIC_REROUTE,
    )
    result = solver.solve(
        vehicles=opt_test_env["vehicles"],
        orders=opt_test_env["orders"],
        scenario=opt_test_env["scenario"],
        req=req,
    )
    assert result.solver_status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]
    assert result.total_orders_serviced == len(opt_test_env["orders"])
    assert result.total_detour_km > 0.0
    assert result.total_fuel_cost_vnd > 0
    assert len(result.routes) == len(opt_test_env["vehicles"])

    # Check route integrity
    for r in result.routes:
        assert len(r.waypoints) >= 2  # At least depot start and depot end
        assert r.waypoints[0].node_id == "DEPOT_Q7"
        assert r.waypoints[-1].node_id == "DEPOT_Q7"
        assert r.total_payload_kg <= 1500.0  # Under capacity limit


def test_vrptw_solver_infeasible_triggers_contingency_hold_and_protect(db_session, opt_test_env):
    """Verify that extreme flooding (>55cm) or force_contingency triggers Hold & Protect."""
    solver = VrptwFloodSolver(db_session)
    req = RouteOptimizationRequest(
        scenario_id=opt_test_env["scenario"].id,
        force_contingency=True,
    )
    result = solver.solve(
        vehicles=opt_test_env["vehicles"],
        orders=opt_test_env["orders"],
        scenario=opt_test_env["scenario"],
        req=req,
    )
    assert result.solver_status == SolverStatus.INFEASIBLE
    assert result.is_contingency_triggered is True
    assert result.strategy == DispatchStrategy.HOLD_AND_PROTECT
    assert result.total_vehicles_assigned == 0
    assert result.total_fuel_cost_vnd == 0
    for r in result.routes:
        assert r.strategy == DispatchStrategy.HOLD_AND_PROTECT
        assert r.planned_departure_clock == "LOCKED_DEPOT"


# ==============================================================================
# 2. MILP EROE RESOURCE ALLOCATION UNIT TESTS
# ==============================================================================

def test_milp_resource_allocator_scip_optimal_solution(db_session, opt_test_env):
    """Verify SCIP MILP allocation satisfies pump, worker, and budget constraints."""
    allocator = MilpResourceAllocator(db_session)
    req = ResourceAllocationRequest(
        scenario_id=opt_test_env["scenario"].id,
        available_mobile_pumps=2,
        available_workers=4,
        unit_pump_cost_vnd=675000,
        unit_worker_cost_vnd=260000,
        mitigation_budget_cap_vnd=5000000,
    )
    result = allocator.solve(
        facilities=[opt_test_env["facility"]],
        scenario=opt_test_env["scenario"],
        req=req,
    )
    assert result.solver_status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]
    assert result.total_pumps_deployed <= 2
    assert result.total_workers_deployed <= 4
    assert result.total_mitigation_cost_vnd <= 5000000
    assert result.total_avoided_inventory_loss_vnd > 0
    assert result.total_net_economic_benefit_vnd > 0

    item = result.allocations[0]
    assert item.facility_id == opt_test_env["facility"].id
    assert item.is_fully_protected is True
    assert item.benefit_cost_ratio > 1.0


def test_milp_resource_allocator_tight_budget_cap_enforcement(db_session, opt_test_env):
    """Verify that a budget cap of 0 VND prevents any deployment."""
    allocator = MilpResourceAllocator(db_session)
    req = ResourceAllocationRequest(
        scenario_id=opt_test_env["scenario"].id,
        available_mobile_pumps=2,
        available_workers=4,
        unit_pump_cost_vnd=675000,
        unit_worker_cost_vnd=260000,
        mitigation_budget_cap_vnd=100000,  # Insufficient budget even for 1 pump
    )
    result = allocator.solve(
        facilities=[opt_test_env["facility"]],
        scenario=opt_test_env["scenario"],
        req=req,
    )
    assert result.total_pumps_deployed == 0
    assert result.total_workers_deployed == 0
    assert result.total_mitigation_cost_vnd == 0


# ==============================================================================
# 3. END-TO-END ORCHESTRATION & ECONOMIC INTEGRATION
# ==============================================================================

def test_full_optimization_orchestrator_and_ledger_persistence(db_session, opt_test_env):
    """Verify full end-to-end run: VRPTW + MILP + Economic Ledger comparison + DB persistence."""
    orchestrator = OptimizationOrchestrator(db_session)
    req = FullOptimizationRequest(
        scenario_id=opt_test_env["scenario"].id,
        route_params=RouteOptimizationRequest(
            scenario_id=opt_test_env["scenario"].id,
            strategy_preference=DispatchStrategy.PRE_DISPATCH,
        ),
        resource_params=ResourceAllocationRequest(
            scenario_id=opt_test_env["scenario"].id,
            available_mobile_pumps=2,
            available_workers=4,
        ),
    )
    full_resp = orchestrator.run_full_optimization(req, persist_to_db=True)

    assert full_resp.run_id is not None
    assert full_resp.solver_status == SolverStatus.OPTIMAL
    assert full_resp.routing.total_orders_serviced == len(opt_test_env["orders"])
    assert full_resp.resources.total_pumps_deployed > 0

    # Financial Ledger assertions
    ledger = full_resp.financial_ledger
    assert ledger.baseline_teel_vnd > ledger.optimized_teel_vnd
    assert ledger.gross_avoided_loss_vnd == (ledger.baseline_teel_vnd - ledger.optimized_teel_vnd)
    assert ledger.net_economic_benefit_vnd == (ledger.gross_avoided_loss_vnd - ledger.total_mitigation_cost_vnd)
    assert ledger.gross_savings_rate_percent > 0.0
    assert "x" in ledger.roi_multiplier

    # Verify Database Persistence
    db_run = db_session.get(OptimizationRun, full_resp.run_id)
    assert db_run is not None
    assert db_run.solver_status == "OPTIMAL"

    plans = db_session.query(DispatchPlan).filter(DispatchPlan.run_id == full_resp.run_id).all()
    assert len(plans) == len(opt_test_env["vehicles"])

    econ_ledger = db_session.query(EconomicLedger).filter(EconomicLedger.run_id == full_resp.run_id).first()
    assert econ_ledger is not None
    assert econ_ledger.baseline_teel_vnd == ledger.baseline_teel_vnd
    assert econ_ledger.net_economic_benefit_vnd == ledger.net_economic_benefit_vnd


# ==============================================================================
# 4. RESTFUL API ENDPOINT TESTS
# ==============================================================================

def test_api_optimize_dispatch_endpoint(client, dispatcher_token, opt_test_env):
    """Test POST /api/v1/optimize/dispatch."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    payload = {
        "scenario_id": opt_test_env["scenario"].id,
        "strategy_preference": "DYNAMIC_REROUTE"
    }
    resp = client.post("/api/v1/optimize/dispatch", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["solver_status"] in ["OPTIMAL", "FEASIBLE"]
    assert len(data["routes"]) > 0


def test_api_optimize_resources_endpoint(client, cfo_token, opt_test_env):
    """Test POST /api/v1/optimize/resources."""
    headers = {"Authorization": f"Bearer {cfo_token}"}
    payload = {
        "scenario_id": opt_test_env["scenario"].id,
        "available_mobile_pumps": 3,
        "available_workers": 6
    }
    resp = client.post("/api/v1/optimize/resources", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total_pumps_deployed"] > 0
    assert data["total_net_economic_benefit_vnd"] > 0


def test_api_full_optimization_endpoint(client, dispatcher_token, opt_test_env):
    """Test POST /api/v1/optimize/full-run."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    payload = {
        "scenario_id": opt_test_env["scenario"].id
    }
    resp = client.post("/api/v1/optimize/full-run", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["run_id"] is not None
    assert data["financial_ledger"]["net_economic_benefit_vnd"] > 0


def test_api_emergency_hold_and_protect_endpoint(client, dispatcher_token, opt_test_env):
    """Test POST /api/v1/emergency/hold-and-protect."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        f"/api/v1/emergency/hold-and-protect?scenario_id={opt_test_env['scenario'].id}",
        headers=headers
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["routing"]["is_contingency_triggered"] is True
    assert data["routing"]["strategy"] == "HOLD_AND_PROTECT"


def test_api_get_dispatch_plans_and_list_runs(client, dispatcher_token, opt_test_env):
    """Test GET /api/v1/dispatch/plans/{run_id} and GET /api/v1/optimize/runs."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}

    # First run optimization to generate a run_id
    run_resp = client.post(
        "/api/v1/optimize/full-run",
        json={"scenario_id": opt_test_env["scenario"].id},
        headers=headers
    )
    run_id = run_resp.json()["data"]["run_id"]

    # Query dispatch plans for this run
    plans_resp = client.get(f"/api/v1/dispatch/plans/{run_id}")
    assert plans_resp.status_code == 200
    plans = plans_resp.json()["data"]
    assert len(plans) > 0

    # Query list of historical runs
    runs_list_resp = client.get(f"/api/v1/optimize/runs?scenario_id={opt_test_env['scenario'].id}")
    assert runs_list_resp.status_code == 200
    runs_items = runs_list_resp.json()["data"]["items"]
    assert len(runs_items) >= 1
    assert any(r["id"] == run_id for r in runs_items)
