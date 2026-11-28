# -*- coding: utf-8 -*-
"""End-to-end automated tests for F08: Field SOS Mobile Portal & AI Rescue Command Center."""

import io
from fastapi.testclient import TestClient


def test_sos_mobile_portal_and_dashboard_f08_rendered(client: TestClient):
    """Verify /sos mobile PWA and /dashboard F08 Rescue Command Center render cleanly."""
    r_sos = client.get("/sos")
    assert r_sos.status_code == 200
    assert "CỔNG CỨU HỘ THỰC ĐỊA" in r_sos.text
    assert "sos-mini-map" in r_sos.text

    r_dash = client.get("/dashboard")
    assert r_dash.status_code == 200
    assert "zone-sos-rescue" in r_dash.text
    assert "sos-qr-modal" in r_dash.text


def test_sos_multipart_photo_upload_triage_and_two_way_dispatch(client: TestClient, auth_headers):
    """Verify citizen multipart SOS with photo -> AI Triage CRITICAL -> RBAC check -> ROLE_EMERGENCY dispatch -> live tracking -> resolve."""
    presets_res = client.get("/api/v1/sos/presets")
    assert presets_res.status_code == 200
    presets = presets_res.json()["presets"]
    assert len(presets) >= 1
    p0 = presets[0]

    # Tiny valid PNG header bytes for field photo upload test
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"

    report_res = client.post(
        "/api/v1/sos/report",
        data={
            "incident_category": "CITIZEN_RESCUE",
            "reporter_name": "Lê Văn Hùng",
            "reporter_phone": "0909112233",
            "lat": str(p0["lat"]),
            "lng": str(p0["lng"]),
            "address_hint": "Hẻm ngập sâu cạnh KCX",
            "people_count": "4",
            "has_vulnerable": "true",
            "reported_depth_cm": "60",
            "description": "Nước dâng nhanh ngập 60cm, có 2 trẻ em và cụ già mắc kẹt trong nhà!",
            "dataset_version_id": p0["dataset_version_id"],
        },
        files={"media_file": ("field_flood.png", io.BytesIO(fake_png), "image/png")},
    )
    assert report_res.status_code == 201, report_res.text
    created = report_res.json()["data"]
    inc_id = created["id"]

    assert created["severity_level"] == "CRITICAL"
    assert created["priority_score"] >= 80
    assert created["has_vulnerable"] is True
    assert created["media_url"].startswith("/uploads/sos/")
    assert created["status"] == "PENDING"
    assert len(created["route_polyline"]) >= 2

    # Check initial station capacity before dispatch
    dash_before = client.get("/api/v1/sos/dashboard", params={"dataset_version_id": p0["dataset_version_id"]}).json()
    avail_before = dash_before["kpis"]["response_teams_available"]
    assert avail_before >= 1

    # Non-emergency role (CFO) must be blocked from dispatching rescue units
    cfo_hdrs = auth_headers("cfo_lead", "Cfo@2026")
    forbidden_res = client.post(f"/api/v1/sos/{inc_id}/dispatch", json={}, headers=cfo_hdrs)
    assert forbidden_res.status_code == 403

    # Emergency Operator (ROLE_EMERGENCY) confirms dispatch (Human-in-the-loop)
    emg_hdrs = auth_headers("emergency_op", "Emergency@2026")
    disp_res = client.post(
        f"/api/v1/sos/{inc_id}/dispatch",
        json={"dispatch_note": "Xuồng cứu hộ số 1 đang tiếp cận khẩn cấp."},
        headers=emg_hdrs,
    )
    assert disp_res.status_code == 200, disp_res.text
    dispatched = disp_res.json()["data"]
    assert dispatched["status"] == "DISPATCHED"
    assert dispatched["dispatched_by"] == "emergency_op"
    assert dispatched["eta_minutes"] > 0

    # Station capacity decrements by 1 while team is on mission
    dash_during = client.get("/api/v1/sos/dashboard", params={"dataset_version_id": p0["dataset_version_id"]}).json()
    assert dash_during["kpis"]["response_teams_available"] == avail_before - 1

    # Citizen's mobile phone tracking endpoint reflects real-time DISPATCHED status & ETA
    trk_res = client.get(f"/api/v1/sos/track/{inc_id}")
    assert trk_res.status_code == 200
    trk_data = trk_res.json()["data"]
    assert trk_data["status"] == "DISPATCHED"
    assert trk_data["assigned_station_name"] is not None

    # Resolve incident -> frees rescue team capacity back to station
    res_done = client.post(
        f"/api/v1/sos/{inc_id}/resolve",
        json={"resolution_note": "Đã đưa 4 người tới nơi an toàn."},
        headers=emg_hdrs,
    )
    assert res_done.status_code == 200
    assert res_done.json()["data"]["status"] == "RESOLVED"

    dash_after = client.get("/api/v1/sos/dashboard", params={"dataset_version_id": p0["dataset_version_id"]}).json()
    assert dash_after["kpis"]["response_teams_available"] == avail_before


def test_ai_milp_multi_incident_suggestion_human_in_the_loop(client: TestClient, auth_headers):
    """Verify OR-Tools MILP suggests priority-ordered assignments without auto-dispatching."""
    presets = client.get("/api/v1/sos/presets").json()["presets"]
    ver_id = presets[0]["dataset_version_id"]

    emg_hdrs = auth_headers("emergency_op", "Emergency@2026")
    sug_res = client.post("/api/v1/sos/ai-suggest", params={"dataset_version_id": ver_id}, headers=emg_hdrs)
    assert sug_res.status_code == 200, sug_res.text
    plan = sug_res.json()
    assert plan["solver_engine"] == "OR_TOOLS_MILP_ASSIGNMENT"
    assert plan["pending_count"] >= 1
    assert plan["assigned_in_plan_count"] >= 1
    assert "ROLE_EMERGENCY" in plan["human_in_the_loop_notice"]

    # Confirm incidents remain PENDING until human operator explicitly confirms
    dash = client.get("/api/v1/sos/dashboard", params={"dataset_version_id": ver_id}).json()
    assert dash["kpis"]["pending_count"] == plan["pending_count"]
