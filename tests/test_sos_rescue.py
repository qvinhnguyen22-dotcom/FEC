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


def test_rescue_partner_portal_separation_and_map_search_apis(client: TestClient):
    """Verify clean separation between /sos (Citizen), /rescue (Rescue Partner), and /dashboard (Hub) + Geocode APIs."""
    r_sos = client.get("/sos")
    assert r_sos.status_code == 200
    assert "sos-map-search" in r_sos.text
    assert "sos-fullmap-modal" in r_sos.text
    assert "is_proxy_booking" in r_sos.text
    assert 'href="/rescue"' in r_sos.text
    assert 'id="rescue-operator-console"' not in r_sos.text

    r_rescue = client.get("/rescue")
    assert r_rescue.status_code == 200
    assert "CỔNG ĐIỀU PHỐI ĐỘI CỨU HỘ ĐỐI TÁC" in r_rescue.text
    assert "rescue-map" in r_rescue.text
    assert "acceptAndDispatchSos" in r_rescue.text

    r_dash = client.get("/dashboard")
    assert r_dash.status_code == 200
    assert 'id="link-open-rescue-partner"' in r_dash.text

    # Hybrid Geocode & Reverse Geocode APIs (guaranteed deterministic local landmark fallback even offline)
    geo_res = client.get("/api/v1/sos/geocode", params={"q": "Tân Thuận"})
    assert geo_res.status_code == 200, geo_res.text
    geo_data = geo_res.json()
    assert geo_data["status"] == "SUCCESS"
    assert len(geo_data["results"]) >= 1
    assert "lat" in geo_data["results"][0] and "lng" in geo_data["results"][0]

    rev_res = client.get("/api/v1/sos/reverse-geocode", params={"lat": 10.7528, "lng": 106.7265})
    assert rev_res.status_code == 200, rev_res.text
    rev_data = rev_res.json()
    assert rev_data["status"] == "SUCCESS"
    assert len(rev_data["address"]) >= 5


def test_grab_three_party_proxy_sos_rescue_partner_dispatch_and_chat(client: TestClient, auth_headers):
    """End-to-end 3-party Grab flow: Proxy booking on /sos -> Rescue Partner login & dispatch -> Live route + 1-on-1 chat -> Resolve."""
    # Trigger ecosystem seeding so cuuho.namsg@fec-rescue.vn demo Rescue Partner exists
    admin_hdrs = auth_headers("admin", "Admin@2026")
    seed_res = client.get("/api/v1/marketplace/messages", params={"limit": 1}, headers=admin_hdrs)
    assert seed_res.status_code == 200

    presets = client.get("/api/v1/sos/presets").json()["presets"]
    p0 = presets[0]

    # 1. Good Samaritan books rescue on behalf of victim via /sos (Proxy Mode)
    sos_res = client.post(
        "/api/v1/sos/report",
        json={
            "incident_category": "CITIZEN_RESCUE",
            "reporter_name": "Bà Trần Thị Hoa (Đặt dùm bởi Nguyễn Minh)",
            "reporter_phone": "0912345678",
            "lat": p0["lat"],
            "lng": p0["lng"],
            "address_hint": "Hẻm 42 Huỳnh Tấn Phát, Quận 7",
            "people_count": 2,
            "has_vulnerable": True,
            "reported_depth_cm": 58.0,
            "description": "[ĐẶT CỨU HỘ DÙM] Người đặt: Nguyễn Minh (0988777666). Cụ bà lớn tuổi mắc kẹt tầng trệt.",
            "dataset_version_id": p0["dataset_version_id"],
        },
    )
    assert sos_res.status_code == 201, sos_res.text
    inc = sos_res.json()["data"]
    inc_id = inc["id"]
    inc_code = inc["incident_code"]

    # 2. Rescue Partner logs into /rescue with ROLE_EMERGENCY credentials
    rescue_hdrs = auth_headers("cuuho.namsg@fec-rescue.vn", "Rescue1@2026")
    feed = client.get("/api/v1/sos/dashboard", params={"scope": "all"}).json()
    assert any(x["id"] == inc_id for x in feed["incidents"])
    chosen_station = feed["stations"][0]

    # 3. Rescue Partner accepts job & sends flood-avoiding route from their station to victim
    disp = client.post(
        f"/api/v1/sos/{inc_id}/dispatch",
        json={
            "station_id": chosen_station["station_id"],
            "dispatch_note": "Đội xuồng Nam Sài Gòn đã xuất phát theo hành lang né ngập.",
        },
        headers=rescue_hdrs,
    )
    assert disp.status_code == 200, disp.text
    disp_data = disp.json()["data"]
    assert disp_data["status"] == "DISPATCHED"
    assert disp_data["assigned_station_id"] == chosen_station["station_id"]
    assert disp_data["assigned_station_name"] == chosen_station["name"]
    assert len(disp_data["route_polyline"]) >= 2

    # 4. Citizen tracking screen (/sos) immediately receives route & dispatch chat notification
    trk = client.get(f"/api/v1/sos/track/{inc_id}").json()["data"]
    assert trk["status"] == "DISPATCHED"
    assert trk["assigned_station_name"] == chosen_station["name"]
    assert len(trk["route_polyline"]) >= 2

    # 5. Rescue Partner sends 1-on-1 chat update & completes rescue
    chat_post = client.post(
        "/api/v1/marketplace/messages",
        json={
            "channel_type": "SOS_RESCUE_CHAT",
            "incident_code": inc_code,
            "sender_role": "COMMAND_CENTER",
            "sender_name": "Đội Cứu Hộ • Trạm Nam Sài Gòn",
            "message_text": "Đội đã vào đầu hẻm 42, còn 3 phút nữa tới cửa nhà!",
            "trigger_ai_copilot": False,
        },
    )
    assert chat_post.status_code == 201, chat_post.text

    res_done = client.post(
        f"/api/v1/sos/{inc_id}/resolve",
        json={"resolution_note": "Đã đưa cụ bà tới nơi cao ráo an toàn."},
        headers=rescue_hdrs,
    )
    assert res_done.status_code == 200, res_done.text
    assert res_done.json()["data"]["status"] == "RESOLVED"

    # Most recently resolved SOS must appear FIRST among RESOLVED records on /dashboard!
    feed_after = client.get("/api/v1/sos/dashboard", params={"scope": "all"}).json()
    resolved_list = [x for x in feed_after["incidents"] if x["status"] == "RESOLVED"]
    assert resolved_list and resolved_list[0]["id"] == inc_id

    msgs = client.get(
        "/api/v1/marketplace/messages",
        params={"channel_type": "SOS_RESCUE_CHAT", "incident_code": inc_code},
    ).json()["messages"]
    assert any("[ĐÃ XUẤT ĐỘI CỨU HỘ" in m["message_text"] for m in msgs)
    assert any("đầu hẻm 42" in m["message_text"] for m in msgs)
    assert any("[HOÀN TẤT ỨNG CỨU" in m["message_text"] for m in msgs)
