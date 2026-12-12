# -*- coding: utf-8 -*-
"""Data-Agnostic 3.0 & Scientific Invariants Test Suite.

Verifies the 6 core mathematical, hydrological, and architectural invariants across ANY uploaded dataset:
1. End-to-end unseen city (Cần Thơ) 7-sheet Excel upload -> zero Q7 default leakage.
2. Strict Baseline TEEL invariance across mitigation policies (Standard vs Exclusive vs 0-Budget).
3. SCIP Piecewise-Linear Integer-Pump Drawdown monotonicity & exact residual loss conservation.
4. River-distance exponential tidal attenuation (inland Bình Tân stays dry on 0mm/+1.66m while Q7 floods).
5. Self-delivery (<150m from Depot) guard preventing 0-meter truck loops.
6. MILP & Dashboard auto-sync with cluster EmergencyStations + street-route proxy endpoint.
"""

import io
import json
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.models.schema import (
    Dataset,
    DatasetVersion,
    Scenario,
    FleetVehicle,
    LogisticsOrder,
    Facility,
    RoadSegment,
    EmergencyStation,
)
from app.schemas.optimization import (
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    FullOptimizationRequest,
    SolverStatus,
)
from app.services.dataset_service import DatasetService
from app.services.flood_intelligence.hydrology_utils import (
    calculate_distance_to_river_km,
    calculate_tidal_attenuation,
    calculate_effective_flood_depth_cm,
)
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.milp_resource_allocator import MilpResourceAllocator
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.governance_service import GovernanceService


def _build_cantho_excel_bytes() -> bytes:
    """Create a realistic 7-sheet Excel workbook for a brand-new unseen city (Cần Thơ)."""
    nodes_df = pd.DataFrame([
        {"node_id": "NODE_CT_01", "name": "Cảng Cái Cui Cần Thơ", "lat": 10.0055, "lng": 105.8210, "elevation_m": 0.90},
        {"node_id": "NODE_CT_02", "name": "KCN Trà Nóc 1", "lat": 10.0890, "lng": 105.7025, "elevation_m": 1.15},
        {"node_id": "NODE_CT_03", "name": "Bến Ninh Kiều", "lat": 10.0342, "lng": 105.7876, "elevation_m": 0.85},
        {"node_id": "NODE_CT_04", "name": "Chợ Nổi Cái Răng Hub", "lat": 10.0018, "lng": 105.7450, "elevation_m": 0.95},
    ])
    facilities_df = pd.DataFrame([
        {
            "facility_id": "FAC_CT_01",
            "ten_kho": "Trung Tâm Logistics Cảng Cái Cui (Cần Thơ)",
            "vi_do": 10.0055,
            "kinh_do": 105.8210,
            "gia_tri_kho": 320000000,
            "may_bom_co_dinh": 1,
            "suc_chua_may_bom": 4,
            "loai_co_so": "PORT_DEPOT",
            "chi_phi_ngung_chuyen": 35000000,
            "cot_nen_cm": 5.0,
        },
        {
            "facility_id": "FAC_CT_02",
            "ten_kho": "Nhà Máy Chế Biến Thủy Sản Trà Nóc",
            "vi_do": 10.0890,
            "kinh_do": 105.7025,
            "gia_tri_kho": 210000000,
            "may_bom_co_dinh": 0,
            "suc_chua_may_bom": 3,
            "loai_co_so": "FACTORY",
            "chi_phi_ngung_chuyen": 25000000,
            "cot_nen_cm": 8.0,
        },
    ])
    fleet_df = pd.DataFrame([
        {
            "vehicle_id": "V_CT_01",
            "bien_so_xe": "65C-111.01",
            "loai_xe": "MEDIUM_TRUCK",
            "tai_trong_kg": 2500,
            "tieu_hao_xang": 13.5,
            "chi_phi_gio": 180000,
            "nguong_ngap_cm": 38,
        },
        {
            "vehicle_id": "V_CT_02",
            "bien_so_xe": "65C-222.02",
            "loai_xe": "HEAVY_TRUCK",
            "tai_trong_kg": 4500,
            "tieu_hao_xang": 17.0,
            "chi_phi_gio": 240000,
            "nguong_ngap_cm": 48,
        },
    ])
    # Deliberately omit delivery_lat/delivery_lng to prove automatic node-coordinate linking!
    orders_df = pd.DataFrame([
        {
            "order_id": "ORD_CT_01",
            "diem_giao": "NODE_CT_02",
            "ten_khach_hang": "CUST_TRANOC_SEAFOOD",
            "gia_tri_don": 45000000,
            "gio_bat_dau": 7.5,
            "gio_giao_hen": 10.5,
            "don_gia_phat": 750000,
            "uu_tien": "CRITICAL",
            "khoi_luong_kg": 900,
        },
        {
            "order_id": "ORD_CT_02",
            "diem_giao": "NODE_CT_03",
            "ten_khach_hang": "CUST_NINHKIEU_MARKET",
            "gia_tri_don": 32000000,
            "gio_bat_dau": 8.0,
            "gio_giao_hen": 11.5,
            "don_gia_phat": 600000,
            "uu_tien": "HIGH",
            "khoi_luong_kg": 650,
        },
        {
            "order_id": "ORD_CT_03",
            "diem_giao": "NODE_CT_04",
            "ten_khach_hang": "CUST_CAIRANG_AGRI",
            "gia_tri_don": 28000000,
            "gio_bat_dau": 9.5,
            "gio_giao_hen": 12.5,
            "don_gia_phat": 500000,
            "uu_tien": "NORMAL",
            "khoi_luong_kg": 520,
        },
    ])
    edges_df = pd.DataFrame([
        {"from_node": "NODE_CT_01", "to_node": "NODE_CT_03", "chieu_dai_km": 4.9, "cao_do": 0.90, "toc_do_toi_da": 45},
        {"from_node": "NODE_CT_03", "to_node": "NODE_CT_02", "chieu_dai_km": 11.2, "cao_do": 1.10, "toc_do_toi_da": 50},
        {"from_node": "NODE_CT_01", "to_node": "NODE_CT_04", "chieu_dai_km": 8.4, "cao_do": 0.95, "toc_do_toi_da": 45},
    ])
    emergency_df = pd.DataFrame([
        {
            "name": "Trạm Ứng Cứu Khẩn Cấp Cái Cui Cần Thơ",
            "lat": 10.0120,
            "lng": 105.8100,
            "tow_trucks_count": 2,
            "mobile_pumps_count": 5,
            "response_teams_count": 3,
        }
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        nodes_df.to_excel(writer, sheet_name="nodes", index=False)
        facilities_df.to_excel(writer, sheet_name="facilities", index=False)
        fleet_df.to_excel(writer, sheet_name="fleet", index=False)
        orders_df.to_excel(writer, sheet_name="orders", index=False)
        edges_df.to_excel(writer, sheet_name="edges", index=False)
        emergency_df.to_excel(writer, sheet_name="emergency_resources", index=False)
    return buf.getvalue()


def test_new_city_excel_upload_end_to_end_data_agnostic(auth_client: TestClient, db_session):
    """Uploading a brand-new unseen city (Cần Thơ) via Data Center API keeps 100% Cần Thơ coords, edges, stations, and routing."""
    client = auth_client
    excel_bytes = _build_cantho_excel_bytes()

    up_resp = client.post(
        "/api/v1/data/imports",
        files={"file": ("cantho_logistics_2026.xlsx", io.BytesIO(excel_bytes), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.json()["data"]["batch_id"]
    assert up_resp.json()["data"]["total_sheets"] == 6

    val_resp = client.post(f"/api/v1/data/imports/{batch_id}/validate")
    assert val_resp.status_code == 200
    assert val_resp.json()["data"]["overall_status"] in ("VALID", "WARNING")

    com_resp = client.post(
        "/api/v1/data/datasets",
        json={
            "batch_id": batch_id,
            "dataset_name": "Cụm ĐBSCL — Cần Thơ Test",
            "domain": "CANTHO_MEKONG_TEST",
            "provenance_tag": "[OBSERVED]",
        },
    )
    assert com_resp.status_code == 201
    ver_id = com_resp.json()["data"]["version_id"]

    # 1. Uploaded orders linked cleanly to Cần Thơ node coordinates (NOT District 7!)
    orders = db_session.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == ver_id).all()
    assert len(orders) == 3
    for o in orders:
        assert 9.9 <= o.delivery_lat <= 10.2
        assert 105.6 <= o.delivery_lng <= 105.9

    # 2. Uploaded vehicles anchored to Cần Thơ primary facility (NOT District 7!)
    vehicles = db_session.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == ver_id).all()
    assert len(vehicles) == 2
    for v in vehicles:
        assert abs(v.current_lat - 10.0055) < 0.01
        assert abs(v.current_lng - 105.8210) < 0.01

    # 3. Uploaded RoadSegments tagged with dataset_version_id & populated with valid GeoJSON LineString geom
    segs = db_session.query(RoadSegment).filter(RoadSegment.dataset_version_id == ver_id).all()
    assert len(segs) == 3
    for s in segs:
        assert s.geom is not None
        g = json.loads(s.geom)
        assert g["type"] == "LineString"
        assert len(g["coordinates"]) == 2

    # 4. Uploaded EmergencyStation tagged with dataset_version_id
    stations = db_session.query(EmergencyStation).filter(EmergencyStation.dataset_version_id == ver_id).all()
    assert len(stations) == 1
    assert stations[0].mobile_pumps_count == 5

    # 5. End-to-end Optimization runs cleanly on Cần Thơ with DEPOT_MAIN & auto-synced 5 pumps!
    sc = Scenario(
        dataset_version_id=ver_id,
        name="Mưa lớn Cần Thơ (120mm / +1.85m)",
        rainfall_accum_3h_mm=120.0,
        peak_tide_level_m=1.85,
        mitigation_budget_cap_vnd=12000000,
    )
    db_session.add(sc)
    db_session.commit()

    orch = OptimizationOrchestrator(db_session)
    opt_res = orch.run_full_optimization(FullOptimizationRequest(scenario_id=sc.id), persist_to_db=True)
    assert opt_res.routing.solver_status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)
    assert opt_res.routing.total_orders_serviced == 3
    active_routes = [r for r in opt_res.routing.routes if r.orders_serviced]
    assert len(active_routes) >= 1
    for r in active_routes:
        assert r.waypoints[0].node_id == "DEPOT_MAIN"
        assert "Cái Cui" in (r.depot_label or "")
    assert opt_res.resources.available_pumps_pool == 5
    assert opt_res.financial_ledger.baseline_teel_vnd > 0
    assert opt_res.financial_ledger.net_economic_benefit_vnd > 0


def test_baseline_teel_strict_invariance_across_policies(db_session):
    """Baseline TEEL MUST be mathematically identical for a fixed scenario regardless of optimization policy."""
    ds = Dataset(name="Invariance Test DS", domain="INVARIANCE_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_inv", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name="Kịch bản kiểm định bất biến Baseline",
        rainfall_accum_3h_mm=130.0,
        peak_tide_level_m=1.80,
        mitigation_budget_cap_vnd=10000000,
    )
    db_session.add(sc)

    f1 = Facility(
        dataset_version_id=ver.id,
        name="KCX Trọng Điểm A",
        facility_type="EPZ_HUB",
        lat=10.7580,
        lng=106.7300,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=400000000,
        hourly_downtime_loss_vnd=40000000,
        mobile_pumps_capacity=4,
    )
    f2 = Facility(
        dataset_version_id=ver.id,
        name="Kho Logistics B",
        facility_type="WAREHOUSE",
        lat=10.7450,
        lng=106.7310,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=300000000,
        hourly_downtime_loss_vnd=25000000,
        mobile_pumps_capacity=4,
    )
    v1 = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="inv_veh_1",
        vehicle_type="MEDIUM_TRUCK",
        max_payload_kg=2500.0,
        max_wading_depth_cm=35.0,
        current_lat=10.7325,
        current_lng=106.7215,
    )
    o1 = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_Q7_01",
        customer_node_code="CUST_INV_01",
        order_value_vnd=40000000,
        deadline_hour=10.5,
        sla_penalty_rate_vnd_per_hour=600000,
        priority="CRITICAL",
        delivery_lat=10.7480,
        delivery_lng=106.7290,
        time_window_start_hour=8.0,
        time_window_end_hour=10.5,
        weight_kg=600.0,
    )
    st = EmergencyStation(
        dataset_version_id=ver.id,
        name="Trạm Cứu Hộ Invariance",
        lat=10.7500,
        lng=106.7250,
        mobile_pumps_count=4,
        response_teams_count=4,
    )
    db_session.add_all([f1, f2, v1, o1, st])
    db_session.commit()

    orch = OptimizationOrchestrator(db_session)

    # Policy A: Standard optimal MILP
    res_std = orch.run_full_optimization(
        FullOptimizationRequest(scenario_id=sc.id),
        persist_to_db=False,
    )
    # Policy B: Exclusive priority pump concentration onto f2
    res_excl = orch.run_full_optimization(
        FullOptimizationRequest(
            scenario_id=sc.id,
            resource_params=ResourceAllocationRequest(
                scenario_id=sc.id,
                priority_facility_ids=[f2.id],
                allocate_all_to_priority=True,
                mitigation_budget_cap_vnd=10000000,
            ),
        ),
        persist_to_db=False,
    )
    # Policy C: Zero mitigation budget cap
    res_zero = orch.run_full_optimization(
        FullOptimizationRequest(
            scenario_id=sc.id,
            resource_params=ResourceAllocationRequest(
                scenario_id=sc.id,
                mitigation_budget_cap_vnd=0,
            ),
        ),
        persist_to_db=False,
    )

    assert res_std.financial_ledger.baseline_teel_vnd > 0
    assert res_std.financial_ledger.baseline_teel_vnd == res_excl.financial_ledger.baseline_teel_vnd
    assert res_std.financial_ledger.baseline_teel_vnd == res_zero.financial_ledger.baseline_teel_vnd
    assert res_zero.resources.total_pumps_deployed == 0
    assert res_zero.resources.total_avoided_inventory_loss_vnd == 0


def test_integer_pump_drawdown_monotonic_diminishing_returns(db_session):
    """SCIP piecewise-linear integer pump drawdown reduces residual depth monotonically & conserves loss."""
    ds = Dataset(name="Drawdown Test DS", domain="DRAWDOWN_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_dd", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name="Mưa triều lớn kiểm định hạ mực nước",
        rainfall_accum_3h_mm=95.0,
        peak_tide_level_m=1.72,
        mitigation_budget_cap_vnd=20000000,
    )
    fac = Facility(
        dataset_version_id=ver.id,
        name="KCX Ngập Sâu Test",
        facility_type="EPZ_HUB",
        lat=10.7580,
        lng=106.7320,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=500000000,
        hourly_downtime_loss_vnd=50000000,
        mobile_pumps_capacity=4,
    )
    db_session.add_all([sc, fac])
    db_session.commit()

    allocator = MilpResourceAllocator(db_session)
    results = {}
    for k in (1, 2, 3):
        results[k] = allocator.solve(
            facilities=[fac],
            scenario=sc,
            req=ResourceAllocationRequest(
                scenario_id=sc.id,
                available_mobile_pumps=k,
                available_workers=12,
                mitigation_budget_cap_vnd=20000000,
            ),
        ).allocations[0]

    assert results[1].water_depth_cm >= 45.0
    assert results[1].residual_water_depth_cm > 15.0
    assert results[1].is_fully_protected is False
    assert results[1].residual_loss_vnd > 0

    assert results[3].residual_water_depth_cm < results[2].residual_water_depth_cm < results[1].residual_water_depth_cm
    assert results[3].avoided_inventory_loss_vnd > results[2].avoided_inventory_loss_vnd > results[1].avoided_inventory_loss_vnd

    # Exact accounting identity on every tier: unmitigated == avoided + residual
    for k in (1, 2, 3):
        item = results[k]
        assert item.unmitigated_loss_vnd == item.avoided_inventory_loss_vnd + item.residual_loss_vnd


def test_river_distance_tidal_attenuation_protects_inland_on_dry_day():
    """Inland Bình Tân (~11km from Saigon River) stays safe on a 0mm/+1.66m dry day while riverfront Q7 floods."""
    q7_lat, q7_lng = 10.7580, 106.7320
    bt_lat, bt_lng = 10.7375, 106.5917

    d_q7 = calculate_distance_to_river_km(q7_lat, q7_lng)
    d_bt = calculate_distance_to_river_km(bt_lat, bt_lng)
    assert d_q7 < 1.5
    assert d_bt > 9.0

    att_q7 = calculate_tidal_attenuation(q7_lat, q7_lng)
    att_bt = calculate_tidal_attenuation(bt_lat, bt_lng)
    assert att_q7 > 0.85
    assert att_bt < 0.35

    depth_q7 = calculate_effective_flood_depth_cm(0.0, 1.66, q7_lat, q7_lng, ground_offset_cm=0.0)
    depth_bt = calculate_effective_flood_depth_cm(0.0, 1.66, bt_lat, bt_lng, ground_offset_cm=10.0)
    assert depth_q7 >= 25.0
    assert depth_bt < 15.0


def test_self_delivery_order_guard_eliminates_zero_meter_truck_loops(db_session):
    """Orders situated <150m from Depot must be handled internally without dispatching a 0-meter truck route."""
    ds = Dataset(name="Self Delivery Guard DS", domain="SELF_DELIVERY_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_sd", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()
    sc = Scenario(dataset_version_id=ver.id, name="Self-Delivery Guard", rainfall_accum_3h_mm=0.0, peak_tide_level_m=1.10)
    v = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="sd_veh_1",
        vehicle_type="LIGHT_TRUCK",
        max_payload_kg=1500.0,
        max_wading_depth_cm=30.0,
        current_lat=10.7325,
        current_lng=106.7215,
    )
    o_internal = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_SELF",
        customer_node_code="CUST_SAME_DEPOT",
        order_value_vnd=15000000,
        deadline_hour=10.0,
        sla_penalty_rate_vnd_per_hour=500000,
        priority="HIGH",
        delivery_lat=10.7325,
        delivery_lng=106.7215,
        time_window_start_hour=8.0,
        time_window_end_hour=10.0,
        weight_kg=200.0,
    )
    o_real = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_FAR",
        customer_node_code="CUST_FAR_3KM",
        order_value_vnd=25000000,
        deadline_hour=11.0,
        sla_penalty_rate_vnd_per_hour=500000,
        priority="CRITICAL",
        delivery_lat=10.7580,
        delivery_lng=106.7050,
        time_window_start_hour=8.0,
        time_window_end_hour=11.0,
        weight_kg=400.0,
    )
    db_session.add_all([sc, v, o_internal, o_real])
    db_session.commit()

    res = VrptwFloodSolver(db_session).solve([v], [o_internal, o_real], sc, RouteOptimizationRequest(scenario_id=sc.id))
    assert res.total_orders_serviced == 2
    truck_order_ids = [oid for r in res.routes for oid in r.orders_serviced]
    assert o_internal.id not in truck_order_ids
    assert o_real.id in truck_order_ids
    assert res.total_detour_km > 3.0


def test_milp_auto_syncs_cluster_emergency_stations_and_street_route_endpoint(client: TestClient, db_session):
    """MILP and Dashboard auto-sync pump/worker supply from cluster EmergencyStation, and street-route endpoint works."""
    ds = Dataset(name="Station Sync Test DS", domain="STATION_SYNC_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_sync", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name="Station Auto-Sync Scenario",
        rainfall_accum_3h_mm=95.0,
        peak_tide_level_m=1.74,
        mitigation_budget_cap_vnd=15000000,
    )
    fac = Facility(
        dataset_version_id=ver.id,
        name="Kho Sync Test",
        facility_type="WAREHOUSE",
        lat=10.7480,
        lng=106.7290,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=250000000,
        mobile_pumps_capacity=4,
    )
    st = EmergencyStation(
        dataset_version_id=ver.id,
        name="Trạm Cứu Hộ Đồng Bộ 7 Bơm",
        lat=10.7500,
        lng=106.7250,
        mobile_pumps_count=7,
        response_teams_count=4,
    )
    db_session.add_all([sc, fac, st])
    db_session.commit()

    milp_res = MilpResourceAllocator(db_session).solve(
        facilities=[fac],
        scenario=sc,
        req=ResourceAllocationRequest(scenario_id=sc.id),
    )
    assert milp_res.available_pumps_pool == 7
    assert milp_res.available_workers_pool == 16

    dash = GovernanceService(db_session).get_dashboard_summary(scenario_id=sc.id)
    assert dash.operational_details["total_pumps_available"] == 7
    assert dash.operational_details["total_workers_available"] == 16

    # Verify /api/v1/optimize/street-route batch endpoint cleanly returns geometry in offline test mode
    sr_resp = client.post(
        "/api/v1/optimize/street-route",
        json={
            "routes": [
                {
                    "vehicle_id": "v_sync_1",
                    "points": [[10.7325, 106.7215], [10.7530, 106.7050], [10.7325, 106.7215]],
                }
            ]
        },
    )
    assert sr_resp.status_code == 200
    sr_data = sr_resp.json()["data"]["v_sync_1"]
    assert sr_data["source"] == "WAYPOINT_FALLBACK"
    assert len(sr_data["coords"]) == 3
