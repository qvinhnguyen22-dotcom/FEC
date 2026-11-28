# -*- coding: utf-8 -*-
"""Tests for Gói 2: Dynamic Executive Reports (HTML/SVG/CSV) & Heterogeneous Cluster VRPTW-F."""

import pytest
from fastapi.testclient import TestClient

from app.models.schema import (
    Dataset,
    DatasetVersion,
    Scenario,
    FleetVehicle,
    LogisticsOrder,
    Facility,
)
from app.schemas.optimization import (
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    FullOptimizationRequest,
    DispatchStrategy,
    SolverStatus,
)
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.reporting_service import ReportingService


def _seed_cluster_scenario(db_session, cluster: str = "THUDUC", rain: float = 95.0, tide: float = 1.72):
    """Create an isolated realistic heterogeneous cluster dataset & scenario for testing."""
    if cluster == "THUDUC":
        ds_name = "Cụm 2 Test: Khu Đông TP. Thủ Đức (Linh Trung - Cát Lái)"
        domain = "CLUSTER_2_THUDUC_TEST"
        depot_lat, depot_lng = 10.8664, 106.7712
        facs_spec = [
            ("KCX Linh Trung I (fid=67)", "EPZ_HUB", 10.8664, 106.7712, 12.0, 350000000, 42000000),
            ("Cảng Cát Lái (fid=86)", "PORT_DEPOT", 10.7667, 106.7950, 10.0, 410000000, 35000000),
            ("Nhà máy sữa Trường Thọ (fid=649)", "FACTORY", 10.8430, 106.7608, 8.0, 210000000, 30000000),
        ]
        orders_spec = [
            # Early window -> PRE_DISPATCH (>= 1.5 km from Depot, zero self-delivery)
            ("NODE_TD_02", "CUST_EPZ_LINHXUAN_01", 52000000, "CRITICAL", 6.75, 9.25, 9.0, 950000, 820.0, 10.8780, 106.7580),
            ("NODE_TD_08", "CUST_SHTP_02", 68000000, "CRITICAL", 7.00, 9.50, 9.25, 1100000, 450.0, 10.8552, 106.7855),
            # Peak window -> DYNAMIC_REROUTE
            ("NODE_TD_05", "CUST_ICD_SOTRANS_03", 46000000, "CRITICAL", 8.00, 10.75, 10.50, 800000, 1300.0, 10.8228, 106.7570),
            ("NODE_TD_06", "CUST_CATLAI_PORT_04", 62000000, "CRITICAL", 8.00, 11.00, 10.75, 1000000, 1450.0, 10.7667, 106.7950),
            # Post-peak window -> HOLD_AND_WAIT
            ("NODE_TD_09", "CUST_CHODAU_MOI_05", 31000000, "NORMAL", 10.00, 12.75, 12.50, 500000, 520.0, 10.8695, 106.7310),
            ("NODE_TD_11", "CUST_THAODIEN_06", 29000000, "NORMAL", 10.25, 12.75, 12.50, 550000, 410.0, 10.8045, 106.7365),
        ]
    else:
        ds_name = "Cụm 3 Test: Khu Tây Bình Tân (Tân Tạo - Biti's)"
        domain = "CLUSTER_3_BINHTAN_TEST"
        depot_lat, depot_lng = 10.7375, 106.5917
        facs_spec = [
            ("KCN Tân Tạo (fid=702)", "EPZ_HUB", 10.7375, 106.5917, 10.0, 275000000, 42000000),
            ("Nhà máy Biti's (fid=87)", "FACTORY", 10.7375, 106.6323, 8.0, 195000000, 30000000),
        ]
        orders_spec = [
            ("NODE_BT_02", "CUST_IZ_TANTAO_GATEB_01", 46000000, "CRITICAL", 6.75, 9.25, 9.0, 850000, 750.0, 10.7510, 106.5820),
            ("NODE_BT_04", "CUST_BITIS_02", 34000000, "HIGH", 8.00, 10.75, 10.5, 650000, 1250.0, 10.7375, 106.6323),
            ("NODE_BT_09", "CUST_BINHDIEN_03", 36000000, "NORMAL", 10.25, 12.75, 12.5, 650000, 620.0, 10.7035, 106.6120),
        ]

    ds = Dataset(name=ds_name, domain=domain)
    db_session.add(ds)
    db_session.commit()

    ver = DatasetVersion(
        dataset_id=ds.id,
        version_no=1,
        checksum_sha256=f"chk_{cluster}_{rain}_{tide}",
        provenance_json='{"source": "pytest"}',
    )
    db_session.add(ver)
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name=f"Kịch bản {cluster} ({rain}mm / +{tide}m)",
        rainfall_accum_3h_mm=rain,
        peak_tide_level_m=tide,
        mitigation_budget_cap_vnd=10000000,
    )
    db_session.add(sc)
    db_session.commit()

    # 6 heterogeneous vehicles across 4 wading tiers (ensures active + standby mix)
    veh_specs = [
        ("van_hash_0001", "VAN", 850.0, 20.0, 8.5, 115000),
        ("van_hash_0002", "VAN", 950.0, 22.0, 8.8, 120000),
        ("ltr_hash_0003", "LIGHT_TRUCK", 1500.0, 28.0, 11.2, 148000),
        ("mtr_hash_0004", "MEDIUM_TRUCK", 2600.0, 36.0, 14.0, 190000),
        ("htr_hash_0005", "HEAVY_TRUCK", 4500.0, 45.0, 17.5, 240000),
        ("htr_hash_0006", "HEAVY_TRUCK", 5000.0, 48.0, 18.5, 255000),
    ]
    vehicles = []
    for ph, vt, pay, wad, fuel, hrc in veh_specs:
        v = FleetVehicle(
            dataset_version_id=ver.id,
            plate_no_hash=f"{cluster.lower()}_{ph}",
            vehicle_type=vt,
            max_payload_kg=pay,
            capacity_volume_m3=10.0,
            max_wading_depth_cm=wad,
            fuel_consumption_per_100km=fuel,
            hourly_cost_vnd=hrc,
            operating_cost_per_km_vnd=12000,
            current_status="AVAILABLE",
            current_lat=depot_lat,
            current_lng=depot_lng,
        )
        db_session.add(v)
        vehicles.append(v)

    orders = []
    for dest, cust, val, prio, s_h, e_h, dl_h, sla, w_kg, lat, lng in orders_spec:
        o = LogisticsOrder(
            dataset_version_id=ver.id,
            destination_node=dest,
            customer_node_code=cust,
            order_value_vnd=val,
            deadline_hour=dl_h,
            sla_penalty_rate_vnd_per_hour=sla,
            priority=prio,
            delivery_lat=lat,
            delivery_lng=lng,
            time_window_start_hour=s_h,
            time_window_end_hour=e_h,
            weight_kg=w_kg,
            volume_m3=2.0,
        )
        db_session.add(o)
        orders.append(o)

    facs = []
    for name, ftype, lat, lng, off, inv, dt in facs_spec:
        f = Facility(
            dataset_version_id=ver.id,
            name=name,
            facility_type=ftype,
            lat=lat,
            lng=lng,
            ground_elevation_offset_cm=off,
            inventory_value_vnd=inv,
            hourly_downtime_loss_vnd=dt,
            fixed_pumps=1,
            mobile_pumps_capacity=3,
        )
        db_session.add(f)
        facs.append(f)

    db_session.commit()
    return {"dataset": ds, "version": ver, "scenario": sc, "vehicles": vehicles, "orders": orders, "facilities": facs}


def test_vrptw_per_vehicle_strategy_and_cluster_corridors_thuduc(db_session):
    """Verify Thủ Đức cluster uses DEPOT_THUDUC, Thủ Đức corridors, and per-vehicle strategy diversity."""
    env = _seed_cluster_scenario(db_session, cluster="THUDUC", rain=95.0, tide=1.72)
    solver = VrptwFloodSolver(db_session)
    res = solver.solve(
        vehicles=env["vehicles"],
        orders=env["orders"],
        scenario=env["scenario"],
        req=RouteOptimizationRequest(scenario_id=env["scenario"].id),
    )

    assert res.solver_status == SolverStatus.OPTIMAL
    assert res.total_orders_serviced == len(env["orders"])
    assert res.total_vehicles_assigned >= 2

    active_routes = [r for r in res.routes if r.orders_serviced]
    standby_routes = [r for r in res.routes if not r.orders_serviced]

    # Cluster-specific depot & corridors (NOT District 7!)
    for r in active_routes:
        assert r.waypoints[0].node_id == "DEPOT_THUDUC"
        assert "Nguyễn Văn Linh" not in (r.bypass_corridor or "")
        assert r.planned_departure_clock != "STANDBY"
        assert any(wp.location_name for wp in r.waypoints if wp.order_id)

    # Idle reserve vehicles cleanly marked STANDBY
    for r in standby_routes:
        assert r.strategy == DispatchStrategy.STANDBY
        assert r.planned_departure_clock == "STANDBY"
        assert r.total_distance_km == 0.0

    # Multiple tactical strategies present across early / peak / late windows
    distinct_active_strategies = {r.strategy for r in active_routes}
    assert len(distinct_active_strategies) >= 2


def test_vrptw_cluster_binhtan_uses_binhtan_depot_and_dry_weather_normal_route(db_session):
    """Verify Bình Tân dry weather uses DEPOT_BINHTAN, NORMAL_ROUTE, 0cm depth, and 0 stall risk."""
    env = _seed_cluster_scenario(db_session, cluster="BINHTAN", rain=0.0, tide=1.15)
    solver = VrptwFloodSolver(db_session)
    res = solver.solve(
        vehicles=env["vehicles"],
        orders=env["orders"],
        scenario=env["scenario"],
        req=RouteOptimizationRequest(scenario_id=env["scenario"].id),
    )

    assert res.solver_status == SolverStatus.OPTIMAL
    assert res.strategy == DispatchStrategy.NORMAL_ROUTE
    assert res.total_stall_risk_cost_vnd == 0

    active_routes = [r for r in res.routes if r.orders_serviced]
    assert len(active_routes) >= 1
    for r in active_routes:
        assert r.waypoints[0].node_id == "DEPOT_BINHTAN"
        assert r.strategy == DispatchStrategy.NORMAL_ROUTE
        assert r.max_water_depth_cm == 0.0
        assert "Bình Tân" in (r.depot_label or "")


def test_executive_html_report_is_100_percent_dynamic_zero_hardcoded_q7(db_session):
    """Verify Executive HTML report renders real Thủ Đức data + Trade-off warning and zero old hardcoded Q7 strings."""
    env = _seed_cluster_scenario(db_session, cluster="THUDUC", rain=105.0, tide=1.74)
    orch = OptimizationOrchestrator(db_session)
    priority_fac = env["facilities"][0]

    opt_res = orch.run_full_optimization(
        FullOptimizationRequest(
            scenario_id=env["scenario"].id,
            resource_params=ResourceAllocationRequest(
                scenario_id=env["scenario"].id,
                available_mobile_pumps=3,
                available_workers=8,
                priority_facility_ids=[priority_fac.id],
                allocate_all_to_priority=True,
            ),
        ),
        persist_to_db=True,
    )

    rep_svc = ReportingService(db_session)
    html_out = rep_svc.export_executive_summary_html(run_id=opt_res.run_id)

    # Required institutional & print headers still present
    assert "BÁO CÁO TÀI CHÍNH KIỂM TOÁN" in html_out
    assert "TRƯỞNG CA ĐIỀU PHỐI (DISPATCHER)" in html_out
    assert "GIÁM ĐỐC TÀI CHÍNH / VẬN HÀNH (CFO)" in html_out

    # Real Thủ Đức dataset, facilities, and trade-off warning rendered
    assert "Cụm 2 Test: Khu Đông TP. Thủ Đức" in html_out
    assert "KCX Linh Trung I (fid=67)" in html_out
    assert "Cảng Cát Lái (fid=86)" in html_out
    assert "CẢNH BÁO ĐÁNH ĐỔI KINH TẾ" in html_out
    assert f"{opt_res.financial_ledger.baseline_teel_vnd:,} đ" in html_out
    assert f"{opt_res.financial_ledger.net_economic_benefit_vnd:,} đ" in html_out

    # Zero old hardcoded Q7 benchmark strings!
    assert "Depot Tân Thuận -> Nguyễn Thị Thập -> Đại lộ Nguyễn Văn Linh" not in html_out
    assert "≤ 12.0 cm" not in html_out
    assert "186,200,000 đ" not in html_out
    assert "Trần Văn Long" not in html_out


def test_executive_html_dry_weather_normal_operations_and_csv_filtering(db_session):
    """Verify dry-weather HTML shows NORMAL_OPERATIONS (0 pumps) and CSV filters strictly by run_id."""
    env = _seed_cluster_scenario(db_session, cluster="BINHTAN", rain=0.0, tide=1.15)
    orch = OptimizationOrchestrator(db_session)
    opt_res = orch.run_full_optimization(
        FullOptimizationRequest(scenario_id=env["scenario"].id),
        persist_to_db=True,
    )

    rep_svc = ReportingService(db_session)
    html_dry = rep_svc.export_executive_summary_html(run_id=opt_res.run_id)
    assert "NORMAL_OPERATIONS" in html_dry
    assert "TRỜI KHÔ — KHÔNG CẦN BƠM" in html_dry
    assert "TRẠNG THÁI AN TOÀN" in html_dry
    assert "Cụm 3 Test: Khu Tây Bình Tân" in html_dry

    routes_csv = rep_svc.export_dispatch_routes_csv(run_id=opt_res.run_id)
    assert "run_id,vehicle_id,dispatch_strategy" in routes_csv
    assert opt_res.run_id in routes_csv
    assert "NORMAL_ROUTE" in routes_csv
    assert "Bình Tân" in routes_csv

    econ_csv = rep_svc.export_economic_ledger_csv(run_id=opt_res.run_id)
    assert "baseline_teel_vnd,optimized_teel_vnd,gross_avoided_loss_vnd" in econ_csv
    assert opt_res.run_id in econ_csv
    assert "NORMAL_OPERATIONS" in econ_csv


def test_dashboard_metrics_exposes_tactical_map_v2_route_points_orders_and_stations(client: TestClient, db_session):
    """Verify /api/v1/dashboard/metrics and /dashboard provide Tactical Map 2.0 route coordinates, order-vehicle links, and layer toggles."""
    env = _seed_cluster_scenario(db_session, cluster="THUDUC", rain=95.0, tide=1.72)
    orch = OptimizationOrchestrator(db_session)
    orch.run_full_optimization(
        FullOptimizationRequest(scenario_id=env["scenario"].id),
        persist_to_db=True,
    )

    resp = client.get(f"/api/v1/dashboard/metrics?scenario_id={env['scenario'].id}")
    assert resp.status_code == 200
    ops = resp.json()["data"]["operational_details"]

    active_plans = [p for p in ops["dispatch_plans"] if p["orders_count"] > 0]
    assert len(active_plans) >= 2
    for plan in active_plans:
        pts = plan["route_points"]
        assert len(pts) >= 3  # Depot -> >=1 Order -> Depot
        assert all(pt["lat"] is not None and pt["lng"] is not None for pt in pts)
        assert plan["depot_coords"] is not None and len(plan["depot_coords"]) == 2

    assigned_orders = [o for o in ops["orders"] if o.get("assigned_vehicle_label")]
    assert len(assigned_orders) == len(env["orders"])
    for o in assigned_orders:
        assert o["delivery_lat"] is not None and o["delivery_lng"] is not None
        assert o["planned_arrival_clock"]
        assert o["location_name"]

    assert isinstance(ops["emergency_stations"], list)

    dash_html = client.get("/dashboard").text
    for marker in (
        "layer-btn-dispatch",
        "layer-btn-vehicles",
        "layer-btn-orders",
        "layer-btn-emergency",
        "renderDispatchMapOverlays",
        "selectVehicleOnMap",
        "dispatch-route-core",
    ):
        assert marker in dash_html

