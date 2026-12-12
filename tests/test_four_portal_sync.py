# -*- coding: utf-8 -*-
"""
Full 4-Portal Synchronization End-to-End Integration Tests (FEC 3.0 Unified Mesh).

Verifies 100% closed-loop accuracy across:
  1. /dashboard  (Central Command Center & SCIP MILP)
  2. /enterprise (Enterprise ULTRA/PRO/PLUS Portal)
  3. /rescue     (Rescue Partner Tactical GIS & Station Resource Manager)
  4. /sos        (Citizen Mobile SOS App)
  + /api/v1/events/stream & /api/v1/events/recent (Cross-device SSE Event Bus)
"""

import io
from fastapi.testclient import TestClient


def test_four_portal_html_pages_include_sse_and_new_controls(client: TestClient):
    """All 4 portals render cleanly, subscribe to the unified SSE stream, and expose synchronized controls."""
    r_dash = client.get("/dashboard")
    assert r_dash.status_code == 200
    assert "/api/v1/events/stream" in r_dash.text
    assert "link-open-rescue-partner" in r_dash.text

    r_ent = client.get("/enterprise")
    assert r_ent.status_code == 200
    assert "/api/v1/events/stream" in r_ent.text
    assert "ent-live-rescue-tracker" in r_ent.text
    assert "triggerEnterprisePumpDispatch" in r_ent.text

    r_rescue = client.get("/rescue")
    assert r_rescue.status_code == 200
    assert "/api/v1/events/stream" in r_rescue.text
    assert "lyr-btn-flood" in r_rescue.text
    assert "rp-stations-list" in r_rescue.text
    assert "/api/v1/rescue/tactical-feed" in r_rescue.text

    r_sos = client.get("/sos")
    assert r_sos.status_code == 200
    assert "/api/v1/events/stream" in r_sos.text


def test_rescue_station_crud_and_csv_upload_syncs_to_dashboard_milp_and_sse(auth_client: TestClient, auth_headers):
    client = auth_client
    """Adding/updating/uploading Rescue Stations on /rescue immediately updates Central Command MILP pools & SSE log."""
    # Seed ecosystem
    assert client.get("/api/v1/marketplace/messages", params={"limit": 1}).status_code == 200

    # Verify RBAC: Enterprise user cannot mutate Rescue Station inventory
    ent_hdrs = auth_headers("nidec@fec-enterprise.vn", "Nidec@2026")
    forb = client.post(
        "/api/v1/rescue/stations",
        json={"name": "Unauthorized Station", "lat": 10.75, "lng": 106.73, "mobile_pumps_count": 5},
        headers=ent_hdrs,
    )
    assert forb.status_code == 403

    # Verify 4-layer tactical feed on /rescue
    feed_before = client.get("/api/v1/rescue/tactical-feed").json()
    assert feed_before["status"] == "SUCCESS"
    assert len(feed_before["flood_segments"]) >= 1
    assert len(feed_before["facilities"]) >= 1
    assert len(feed_before["stations"]) >= 1
    ver_id = feed_before["active_scenario"]["dataset_version_id"]
    sc_id = feed_before["active_scenario"]["id"]

    # Measure baseline cluster pump pool & MILP pool before adding station
    st_before = client.get("/api/v1/rescue/stations", params={"dataset_version_id": ver_id}).json()
    pumps_before = st_before["pool_summary"]["mobile_pumps_total"]
    teams_before = st_before["pool_summary"]["response_teams_total"]

    rescue_hdrs = auth_headers("cuuho.namsg@fec-rescue.vn", "Rescue1@2026")
    admin_hdrs = auth_headers("admin", "Admin@2026")

    # 1. Create a new Rescue Station with +6 pumps, +3 response teams (+12 workers), +2 tow trucks
    create_res = client.post(
        "/api/v1/rescue/stations",
        json={
            "name": "Trạm Máy Bơm Cơ Động Kiểm Chứng Q7",
            "lat": 10.7518,
            "lng": 106.7355,
            "dataset_version_id": ver_id,
            "mobile_pumps_count": 6,
            "response_teams_count": 3,
            "tow_trucks_count": 2,
        },
        headers=rescue_hdrs,
    )
    assert create_res.status_code == 201, create_res.text
    created_st = create_res.json()["station"]
    st_id = created_st["station_id"]

    st_after_create = client.get("/api/v1/rescue/stations", params={"dataset_version_id": ver_id}).json()
    assert st_after_create["pool_summary"]["mobile_pumps_total"] == pumps_before + 6
    assert st_after_create["pool_summary"]["response_teams_total"] == teams_before + 3

    # Central Command MILP (available_mobile_pumps=None) must immediately see exact updated pool!
    milp_res = client.post(
        "/api/v1/optimize/resources",
        json={"scenario_id": sc_id, "mitigation_budget_cap_vnd": 30000000},
        headers=admin_hdrs,
    )
    assert milp_res.status_code == 200, milp_res.text
    milp_data = milp_res.json()["data"]
    assert milp_data["available_pumps_pool"] == pumps_before + 6
    assert milp_data["available_workers_pool"] == (teams_before + 3) * 4

    # 2. Patch station inventory (+3 more pumps -> 9 total)
    patch_res = client.patch(
        f"/api/v1/rescue/stations/{st_id}",
        json={"mobile_pumps_count": 9},
        headers=rescue_hdrs,
    )
    assert patch_res.status_code == 200, patch_res.text
    milp_res2 = client.post(
        "/api/v1/optimize/resources",
        json={"scenario_id": sc_id, "mitigation_budget_cap_vnd": 30000000},
        headers=admin_hdrs,
    ).json()["data"]
    assert milp_res2["available_pumps_pool"] == pumps_before + 9

    # 3. Upload CSV station file from /rescue
    csv_bytes = (
        "name,lat,lng,mobile_pumps_count,tow_trucks_count,response_teams_count\n"
        "Trạm Máy Bơm Cơ Động Kiểm Chứng Q7,10.7518,106.7355,10,3,4\n"
    ).encode("utf-8")
    up_res = client.post(
        "/api/v1/rescue/stations/upload",
        params={"dataset_version_id": ver_id},
        files={"file": ("stations_sync.csv", io.BytesIO(csv_bytes), "text/csv")},
        headers=rescue_hdrs,
    )
    assert up_res.status_code == 200, up_res.text
    assert up_res.json()["updated_count"] == 1

    # 4. Verify SSE event log recorded STATION_INVENTORY_UPDATED
    evts = client.get("/api/v1/events/recent", params={"limit": 30}).json()["events"]
    assert any(e["type"] == "STATION_INVENTORY_UPDATED" for e in evts)

    # 5. Clean delete test station -> restores original pool
    del_res = client.delete(f"/api/v1/rescue/stations/{st_id}", headers=rescue_hdrs)
    assert del_res.status_code == 200, del_res.text
    st_final = client.get("/api/v1/rescue/stations", params={"dataset_version_id": ver_id}).json()
    assert st_final["pool_summary"]["mobile_pumps_total"] == pumps_before


def test_ultra_enterprise_pump_dispatch_and_command_exception_flow_to_rescue_and_back(auth_client: TestClient, auth_headers):
    client = auth_client
    """
    End-to-end Gói 1 closed loop:
      - Enterprise ULTRA self-dispatches Mobile Pumps -> appears on /rescue with flood-avoiding OSM route
      - Rescue Partner dispatches -> Enterprise /enterprise workspace immediately tracks live route & ETA
      - Command Center resolves Enterprise Exception (+2 pumps) -> auto-creates linked MOBILE_PUMP mission on /rescue
      - Enterprise PLUS is blocked from self-dispatch (422 tier guard)
    """
    assert client.get("/api/v1/marketplace/messages", params={"limit": 1}).status_code == 200

    # 1. Login as Nidec (ENT_ULTRA) and PhuThuan (ENT_PLUS)
    nidec_hdrs = auth_headers("nidec@fec-enterprise.vn", "Nidec@2026")
    nidec_tenants = client.get("/api/v1/enterprise/tenants", headers=nidec_hdrs).json()["enterprises"]
    nidec_id = nidec_tenants[0]["id"]
    nidec_ws = client.get(f"/api/v1/enterprise/tenants/{nidec_id}/workspace", headers=nidec_hdrs).json()
    fac0 = nidec_ws["facilities"][0]

    plus_hdrs = auth_headers("phuthuan@fec-enterprise.vn", "PhuThuan@2026")
    plus_id = client.get("/api/v1/enterprise/tenants", headers=plus_hdrs).json()["enterprises"][0]["id"]
    blocked_plus = client.post(
        f"/api/v1/enterprise/tenants/{plus_id}/dispatch-pump-mission",
        json={"pumps_requested": 2},
        headers=plus_hdrs,
    )
    assert blocked_plus.status_code == 422

    # 2. ULTRA factory triggers physical mobile pump dispatch directly to /rescue
    pump_res = client.post(
        f"/api/v1/enterprise/tenants/{nidec_id}/dispatch-pump-mission",
        json={
            "facility_id": fac0["id"],
            "pumps_requested": 2,
            "reported_depth_cm": 48.0,
            "note": "Ngập cổng xuất hàng KCX Tân Thuận, cần 2 máy bơm 150m3/h gấp!",
        },
        headers=nidec_hdrs,
    )
    assert pump_res.status_code == 201, pump_res.text
    mission = pump_res.json()["incident"]
    assert mission["assigned_unit_type"] == "MOBILE_PUMP"
    assert mission["tenant_id"] == nidec_id
    assert len(mission["route_polyline"]) >= 2

    # 3. Verify mission immediately appears in /rescue tactical feed with source ULTRA_PUMP_DISPATCH
    tactical = client.get("/api/v1/rescue/tactical-feed").json()
    matched = next((x for x in tactical["incidents"] if x["id"] == mission["id"]), None)
    assert matched is not None
    assert matched["mission_source"] == "ULTRA_PUMP_DISPATCH"
    assert len(matched["route_polyline"]) >= 2

    # 4. Rescue Partner accepts & dispatches mobile pump crew on /rescue
    rescue_hdrs = auth_headers("cuuho.namsg@fec-rescue.vn", "Rescue1@2026")
    disp_res = client.post(
        f"/api/v1/sos/{mission['id']}/dispatch",
        json={"dispatch_note": "Đội máy bơm lưu động Nam Sài Gòn đang tới cổng KCX Tân Thuận!"},
        headers=rescue_hdrs,
    )
    assert disp_res.status_code == 200, disp_res.text

    # 5. Verify /enterprise immediately sees DISPATCHED mission with live flood-avoiding route & ETA
    ws_after = client.get(f"/api/v1/enterprise/tenants/{nidec_id}/workspace", headers=nidec_hdrs).json()
    ent_mission = next((m for m in ws_after["active_rescue_missions"] if m["id"] == mission["id"]), None)
    assert ent_mission is not None
    assert ent_mission["status"] == "DISPATCHED"
    assert ent_mission["assigned_station_name"] is not None
    assert ent_mission["eta_minutes"] > 0
    assert len(ent_mission["route_polyline"]) >= 2

    # 6. Command Center resolves an Enterprise Exception with GRANT_EXTRA_PUMPS (+2) -> auto-creates /rescue mission!
    exc_res = client.post(
        f"/api/v1/enterprise/tenants/{nidec_id}/exceptions",
        json={
            "exception_type": "PUMP_BREAKDOWN",
            "severity": "CRITICAL",
            "location_label": fac0["name"],
            "reported_depth_cm": 50.0,
            "description": "Hỏng 1 bơm cố định tại xưởng, đề nghị Chỉ huy chi viện +2 máy bơm lưu động.",
        },
        headers=nidec_hdrs,
    )
    assert exc_res.status_code == 201, exc_res.text
    exc_id = exc_res.json()["exceptions"][0]["id"]

    admin_hdrs = auth_headers("admin", "Admin@2026")
    resolve_res = client.post(
        f"/api/v1/marketplace/exceptions/{exc_id}/resolve",
        json={
            "dispatch_override_mode": "GRANT_EXTRA_PUMPS",
            "extra_pumps_granted": 2,
            "command_resolution_note": "Chỉ huy phê duyệt xuất đội +2 máy bơm chi viện gấp cho Nidec.",
            "resolved_by": "Chỉ huy trưởng FEC",
        },
        headers=admin_hdrs,
    )
    assert resolve_res.status_code == 200, resolve_res.text
    linked_m = resolve_res.json()["linked_rescue_mission"]
    assert linked_m is not None
    assert linked_m["assigned_unit_type"] == "MOBILE_PUMP"
    assert len(linked_m["route_polyline"]) >= 2

    tactical2 = client.get("/api/v1/rescue/tactical-feed").json()
    matched_cmd = next((x for x in tactical2["incidents"] if x["id"] == linked_m["id"]), None)
    assert matched_cmd is not None
    assert matched_cmd["mission_source"] == "COMMAND_PUMP_DISPATCH"

    # 7. SSE Event Bus logged full chain
    recent_types = {e["type"] for e in client.get("/api/v1/events/recent", params={"limit": 40}).json()["events"]}
    assert {"SOS_CREATED", "MISSION_DISPATCHED", "EXCEPTION_CREATED", "EXCEPTION_RESOLVED"}.issubset(recent_types)


def test_dashboard_scenario_change_syncs_flood_segments_to_rescue_tactical_feed(auth_client: TestClient, auth_headers):
    client = auth_client
    """Changing weather scenario on /dashboard immediately updates active_scenario & LightGBM flood_segments on /rescue."""
    admin_hdrs = auth_headers("admin", "Admin@2026")
    tactical0 = client.get("/api/v1/rescue/tactical-feed").json()
    ver_id = tactical0["active_scenario"]["dataset_version_id"]

    # 1. Execute Dry Weather scenario (0mm / 0.9m) on /dashboard
    dry_create = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Sync Dry Check (0mm / 0.9m)",
            "dataset_version_id": ver_id,
            "rainfall_accum_3h_mm": 0.0,
            "peak_tide_level_m": 0.9,
            "mitigation_budget_cap_vnd": 10000000,
        },
        headers=admin_hdrs,
    )
    assert dry_create.status_code == 201, dry_create.text
    dry_id = dry_create.json()["data"]["id"]
    assert client.post(f"/api/v1/scenarios/{dry_id}/execute", headers=admin_hdrs).status_code == 200

    feed_dry = client.get("/api/v1/rescue/tactical-feed", params={"dataset_version_id": ver_id}).json()
    assert feed_dry["active_scenario"]["rainfall_mm"] == 0.0
    assert max((s["depth_cm"] for s in feed_dry["flood_segments"]), default=0.0) == 0.0

    # 2. Execute Severe Storm scenario (165mm / 1.95m) on /dashboard
    storm_create = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Sync Storm Check (165mm / 1.95m)",
            "dataset_version_id": ver_id,
            "rainfall_accum_3h_mm": 165.0,
            "peak_tide_level_m": 1.95,
            "mitigation_budget_cap_vnd": 25000000,
        },
        headers=admin_hdrs,
    )
    assert storm_create.status_code == 201, storm_create.text
    storm_id = storm_create.json()["data"]["id"]
    assert client.post(f"/api/v1/scenarios/{storm_id}/execute", headers=admin_hdrs).status_code == 200

    feed_storm = client.get("/api/v1/rescue/tactical-feed", params={"dataset_version_id": ver_id}).json()
    assert feed_storm["active_scenario"]["rainfall_mm"] == 165.0
    assert max((s["depth_cm"] for s in feed_storm["flood_segments"]), default=0.0) >= 25.0

    evts = client.get("/api/v1/events/recent", params={"limit": 20}).json()["events"]
    assert any(e["type"] == "SCENARIO_UPDATED" for e in evts)
