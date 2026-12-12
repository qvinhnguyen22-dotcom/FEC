# -*- coding: utf-8 -*-
"""Tests for Real OSM Flood-Aware Road Graph, Per-Vehicle Dijkstra Detouring & Persistence.

Proves mathematically and visually that:
1. Under dry weather, Flood-Aware Dijkstra selects the shortest direct street.
2. Under flood conditions, vehicles whose wading limit is exceeded PHYSICALLY DETOUR
   around red flooded segments onto parallel dry/elevated streets on the same graph.
3. OR-Tools VRPTW-F optimizes on FloodAwareRoadGraph, persists exact multi-vertex
   `route_geometry_json` to `dispatch_plans`, and exposes it on `/api/v1/dashboard/metrics`.
4. Degree-2 chain contraction reduces node fragmentation while preserving 100% of bypass cycles.
"""

import json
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
    DispatchPlan,
)
from app.schemas.optimization import FullOptimizationRequest, SolverStatus
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.road_network.flood_aware_router import FloodAwareRoadGraph
from app.services.road_network.osm_network_service import OsmRoadNetworkService


def _make_diamond_segments(version_id: str):
    """Build a 2-corridor cyclic OSM road graph:
    - Low-lying direct corridor (Huỳnh Tấn Phát, 2.0 km, elev=0.80m): A -> B -> D
    - Elevated parallel bypass (Đại lộ Nguyễn Văn Linh, 3.4 km, elev=1.95m): A -> C -> D
    """
    return [
        RoadSegment(
            id="seg_htp_1",
            dataset_version_id=version_id,
            from_node="N_A",
            to_node="N_B",
            distance_km=1.0,
            elevation_m=0.80,
            speed_limit_kmh=45,
            road_name="Huỳnh Tấn Phát",
            highway_type="secondary",
            oneway=False,
            source="OSM_REAL",
            geom=json.dumps({
                "type": "LineString",
                "coordinates": [[106.7215, 10.7325], [106.7260, 10.7390], [106.7295, 10.7450]],
            }),
        ),
        RoadSegment(
            id="seg_htp_2",
            dataset_version_id=version_id,
            from_node="N_B",
            to_node="N_D",
            distance_km=1.0,
            elevation_m=0.80,
            speed_limit_kmh=45,
            road_name="Huỳnh Tấn Phát",
            highway_type="secondary",
            oneway=False,
            source="OSM_REAL",
            geom=json.dumps({
                "type": "LineString",
                "coordinates": [[106.7295, 10.7450], [106.7285, 10.7520], [106.7250, 10.7580]],
            }),
        ),
        RoadSegment(
            id="seg_nvl_1",
            dataset_version_id=version_id,
            from_node="N_A",
            to_node="N_C",
            distance_km=1.7,
            elevation_m=1.95,
            speed_limit_kmh=60,
            road_name="Đại lộ Nguyễn Văn Linh",
            highway_type="trunk",
            oneway=False,
            source="OSM_REAL",
            geom=json.dumps({
                "type": "LineString",
                "coordinates": [[106.7215, 10.7325], [106.7120, 10.7360], [106.7060, 10.7450]],
            }),
        ),
        RoadSegment(
            id="seg_nvl_2",
            dataset_version_id=version_id,
            from_node="N_C",
            to_node="N_D",
            distance_km=1.7,
            elevation_m=1.95,
            speed_limit_kmh=60,
            road_name="Nguyễn Hữu Thọ",
            highway_type="trunk",
            oneway=False,
            source="OSM_REAL",
            geom=json.dumps({
                "type": "LineString",
                "coordinates": [[106.7060, 10.7450], [106.7140, 10.7530], [106.7250, 10.7580]],
            }),
        ),
    ]


def test_flood_aware_dijkstra_physically_detours_around_red_flooded_corridor():
    """Dry mode picks short Huỳnh Tấn Phát (2.0km); Flooded mode forces VAN onto elevated Nguyễn Văn Linh (3.4km)."""
    segs = _make_diamond_segments("ver_diamond")
    flood_depths = {
        "seg_htp_1": 52.0,  # RED_CRITICAL
        "seg_htp_2": 48.0,  # RED_CRITICAL
        "seg_nvl_1": 4.0,   # GREEN_SAFE
        "seg_nvl_2": 6.0,   # GREEN_SAFE
    }
    graph = FloodAwareRoadGraph(segments=segs, segment_depths=flood_depths)
    assert graph.source_type == "OSM_FLOOD_AWARE_DIJKSTRA"

    # 1. Dry weather -> takes short direct Huỳnh Tấn Phát (2.0 km)
    dry_leg = graph.shortest_flood_aware_path(
        src_lat=10.7325, src_lng=106.7215,
        dst_lat=10.7580, dst_lng=106.7250,
        vehicle_wading_cm=22.0,
        dry_mode=True,
    )
    assert dry_leg.reachable is True
    assert dry_leg.distance_km == pytest.approx(2.0, abs=0.15)
    assert dry_leg.max_depth_cm == 0.0
    assert "Huỳnh Tấn Phát" in dry_leg.street_names
    assert "Đại lộ Nguyễn Văn Linh" not in dry_leg.street_names

    # 2. Flooded weather -> VAN (22cm wading) MUST detour onto Nguyễn Văn Linh -> Nguyễn Hữu Thọ (3.4km, max 6.0cm)!
    flood_leg = graph.shortest_flood_aware_path(
        src_lat=10.7325, src_lng=106.7215,
        dst_lat=10.7580, dst_lng=106.7250,
        vehicle_wading_cm=22.0,
        dry_mode=False,
    )
    assert flood_leg.reachable is True
    assert flood_leg.distance_km == pytest.approx(3.4, abs=0.15)
    assert flood_leg.max_depth_cm == pytest.approx(6.0, abs=0.1)
    assert "Đại lộ Nguyễn Văn Linh" in flood_leg.street_names
    assert "Nguyễn Hữu Thọ" in flood_leg.street_names
    assert "Huỳnh Tấn Phát" not in flood_leg.street_names
    assert len(flood_leg.polyline_latlng) >= 5  # Multi-vertex curved path


def test_vrptw_uses_flood_aware_road_graph_and_persists_exact_polyline(client: TestClient, db_session):
    """End-to-end OR-Tools + FloodAwareRoadGraph routes off flooded road & persists polyline to Dashboard API."""
    ds = Dataset(name="OSM Graph E2E Test", domain="OSM_GRAPH_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_osm_e2e", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()

    segs = _make_diamond_segments(ver.id)
    fac = Facility(
        dataset_version_id=ver.id,
        name="Kho Trung Tâm Q7 Graph Test",
        facility_type="WAREHOUSE",
        lat=10.7325,
        lng=106.7215,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=200000000,
    )
    veh = FleetVehicle(
        dataset_version_id=ver.id,
        plate_no_hash="osm_van_hash_01",
        vehicle_type="VAN",
        max_payload_kg=1000.0,
        max_wading_depth_cm=22.0,
        current_lat=10.7325,
        current_lng=106.7215,
    )
    order = LogisticsOrder(
        dataset_version_id=ver.id,
        destination_node="NODE_Q7_09",
        customer_node_code="CUST_TANTHUAN_GRAPH",
        order_value_vnd=35000000,
        deadline_hour=11.0,
        sla_penalty_rate_vnd_per_hour=600000,
        priority="CRITICAL",
        delivery_lat=10.7580,
        delivery_lng=106.7250,
        time_window_start_hour=8.0,
        time_window_end_hour=11.0,
        weight_kg=400.0,
    )
    sc = Scenario(
        dataset_version_id=ver.id,
        name="Mưa lớn kiểm định né ngập đồ thị OSM",
        rainfall_accum_3h_mm=95.0,
        peak_tide_level_m=1.74,
        mitigation_budget_cap_vnd=10000000,
    )
    db_session.add_all(segs + [fac, veh, order, sc])
    db_session.commit()

    orch = OptimizationOrchestrator(db_session)
    opt_res = orch.run_full_optimization(FullOptimizationRequest(scenario_id=sc.id), persist_to_db=True)
    assert opt_res.routing.solver_status == SolverStatus.OPTIMAL

    active = [r for r in opt_res.routing.routes if r.orders_serviced]
    assert len(active) == 1
    route = active[0]
    assert route.routing_engine_source == "OSM_FLOOD_AWARE_DIJKSTRA"
    assert route.route_geometry is not None and len(route.route_geometry) >= 6
    assert "Nguyễn Văn Linh" in (route.bypass_corridor or "")
    assert "Huỳnh Tấn Phát" not in (route.bypass_corridor or "")
    assert route.max_water_depth_cm <= veh.max_wading_depth_cm

    # Persisted on DispatchPlan & served directly by /api/v1/dashboard/metrics!
    dp_row = db_session.query(DispatchPlan).filter(DispatchPlan.run_id == opt_res.run_id).first()
    assert dp_row is not None and dp_row.route_geometry_json is not None

    resp = client.get(f"/api/v1/dashboard/metrics?scenario_id={sc.id}")
    assert resp.status_code == 200
    ops = resp.json()["data"]["operational_details"]
    assert ops["osm_network_active"] is True
    assert ops["road_segments_count"] == 4
    plan_api = ops["dispatch_plans"][0]
    assert plan_api["routing_engine_source"] == "OSM_FLOOD_AWARE_DIJKSTRA"
    assert isinstance(plan_api["route_geometry"], list) and len(plan_api["route_geometry"]) >= 6


def test_osm_degree2_chain_contraction_preserves_cycles_and_sync_endpoint_offline(auth_client: TestClient, db_session):
    """Degree-2 contraction merges linear chains along same street while keeping parallel bypass loops intact."""
    client = auth_client
    edges = [
        {"from_node": "A", "to_node": "B1", "coords": [[106.70, 10.70], [106.71, 10.70]], "distance_km": 0.4, "name": "Nguyễn Văn Linh", "speed_kmh": 50},
        {"from_node": "B1", "to_node": "B2", "coords": [[106.71, 10.70], [106.72, 10.70]], "distance_km": 0.4, "name": "Nguyễn Văn Linh", "speed_kmh": 50},
        {"from_node": "B2", "to_node": "C", "coords": [[106.72, 10.70], [106.73, 10.70]], "distance_km": 0.4, "name": "Nguyễn Văn Linh", "speed_kmh": 50},
        # Parallel bypass cycle A -> D -> C
        {"from_node": "A", "to_node": "D", "coords": [[106.70, 10.70], [106.715, 10.71]], "distance_km": 0.7, "name": "Huỳnh Tấn Phát", "speed_kmh": 40},
        {"from_node": "D", "to_node": "C", "coords": [[106.715, 10.71], [106.73, 10.70]], "distance_km": 0.7, "name": "Trần Xuân Soạn", "speed_kmh": 40},
    ]
    contracted = OsmRoadNetworkService._contract_degree2_chains(edges, max_merged_km=2.0)
    # B1 and B2 collapse -> 3 edges remain: merged A-C (1.2km, 4 vertices) + A-D + D-C (cycle preserved!)
    assert len(contracted) == 3
    nvl = next(e for e in contracted if e["name"] == "Nguyễn Văn Linh")
    assert nvl["distance_km"] == pytest.approx(1.2, abs=0.01)
    assert len(nvl["coords"]) == 4

    # Verify POST /api/v1/data/datasets/{ver_id}/sync-osm-network cleanly returns SKIPPED_OFFLINE in pytest
    sync_resp = client.post("/api/v1/data/datasets/test_ver_offline/sync-osm-network")
    assert sync_resp.status_code == 200
    assert sync_resp.json()["data"]["status"] == "SKIPPED_OFFLINE"


def test_dataset_version_id_direct_switching_and_35km_gauge_isolation_danang(client: TestClient, db_session):
    """Switching dropdown to a Đà Nẵng dataset without any scenario flies map to Đà Nẵng & isolates HCMC gauges."""
    ds = Dataset(name="Cụm Đà Nẵng Test Switch", domain="DANANG_SWITCH_TEST")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="chk_dn_sw", provenance_json="{}")
    db_session.add(ver)
    db_session.commit()

    fac = Facility(
        dataset_version_id=ver.id,
        name="Cảng Tiên Sa Đà Nẵng Test",
        facility_type="PORT_DEPOT",
        lat=16.1180,
        lng=108.2195,
        ground_elevation_offset_cm=6.0,
        inventory_value_vnd=500_000_000,
    )
    seg = RoadSegment(
        dataset_version_id=ver.id,
        from_node="DN_A",
        to_node="DN_B",
        distance_km=2.4,
        elevation_m=1.6,
        speed_limit_kmh=50,
        road_name="Ngô Quyền",
        highway_type="trunk",
        source="OSM_REAL",
        geom=json.dumps({"type": "LineString", "coordinates": [[108.2195, 16.1180], [108.2340, 16.0735]]}),
    )
    db_session.add_all([fac, seg])
    db_session.commit()

    # 1. Dashboard metrics scoped cleanly by dataset_version_id even with 0 scenarios
    dm_resp = client.get(f"/api/v1/dashboard/metrics?dataset_version_id={ver.id}")
    assert dm_resp.status_code == 200
    dm = dm_resp.json()["data"]
    assert dm["scenario_info"]["dataset_version_id"] == ver.id
    assert "Đà Nẵng" in dm["flood_risk_kpi"]["tide_station_name"]
    assert "Phú An" not in dm["flood_risk_kpi"]["tide_station_name"]
    assert dm["economics_kpi"]["baseline_teel_vnd"] == 0
    assert abs(dm["operational_details"]["facilities"][0]["lat"] - 16.1180) < 0.01

    # 2. Realtime map scoped by dataset_version_id flies to Đà Nẵng & excludes HCMC (>35km) flood gauges!
    map_resp = client.get(f"/api/v1/flood/realtime-map?dataset_version_id={ver.id}&horizon_min=90&provider=lightgbm")
    assert map_resp.status_code == 200
    mp = map_resp.json()["data"]
    center_lng, center_lat = mp["metadata"]["center"]
    assert 15.9 <= center_lat <= 16.3
    assert 108.0 <= center_lng <= 108.4

    point_feats = [f for f in mp["features"] if f["geometry"]["type"] == "Point"]
    assert len(point_feats) == 0  # All HCMC gauges (>600km away) cleanly filtered out!
    line_feats = [f for f in mp["features"] if f["geometry"]["type"] == "LineString"]
    assert len(line_feats) == 1
    assert line_feats[0]["properties"]["name"] == "Ngô Quyền"

    # 3. Verify /api/v1/weather/live-now accepts Central/North Vietnam lat/lng bounds (no 422)
    openapi_params = client.get("/openapi.json").json()["paths"]["/api/v1/weather/live-now"]["get"]["parameters"]
    lat_p = next(p for p in openapi_params if p["name"] == "lat")
    lng_p = next(p for p in openapi_params if p["name"] == "lng")
    assert lat_p["schema"]["anyOf"][0]["maximum"] >= 23.0
    assert lng_p["schema"]["anyOf"][0]["maximum"] >= 109.5

