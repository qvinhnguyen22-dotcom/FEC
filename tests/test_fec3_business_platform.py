# -*- coding: utf-8 -*-
"""
Automated Verification Suite for FEC 3.0 Tri-Sided Resilience Marketplace & Enterprise SaaS.
Verifies:
1. Ethical Firewall (CITIZEN_RESCUE = 0 VND, 0% commission, 100,000 Lexicographic MILP Shield)
2. Counter-Cyclical Take-Rate (15% standard -> 12% severe -> 8% Red-Alert >=50cm)
3. Dual-Ledger VIP Clearing (PLUS / PRO / ULTRA discounts & vouchers never reduce Rescuer payout)
4. Multi-Enterprise Data Center Hub, Quota Enforcement & Tier Upgrade + Mutual-Aid Pool
5. Two-way Live Messaging & Tenant-Isolated AI Copilot + /enterprise HTML Portal
"""

from fastapi.testclient import TestClient


def test_enterprise_portal_html_and_federated_datacenter_hub(auth_client: TestClient):
    client = auth_client
    ui_res = client.get("/enterprise")
    assert ui_res.status_code == 200
    assert "CỔNG ĐIỀU HÀNH DOANH NGHIỆP" in ui_res.text

    hub_res = client.get("/api/v1/enterprise/tenants")
    assert hub_res.status_code == 200
    body = hub_res.json()
    assert body["status"] == "SUCCESS"
    assert body["aggregated_kpis"]["total_enterprises"] >= 4
    assert body["aggregated_kpis"]["enterprise_facilities_total"] >= 4
    assert len(body["enterprises"]) >= 4


def test_ethical_firewall_and_counter_cyclical_pricing_engine(client: TestClient):
    # 1. Humanitarian Life Rescue -> strictly 0 VND & 0% commission + CSR payout
    life_q = client.post(
        "/api/v1/marketplace/rescue/quote",
        json={
            "lat": 10.7528,
            "lng": 106.7265,
            "incident_category": "CITIZEN_RESCUE",
            "reported_depth_cm": 60.0,
            "requester_tier": "FREE",
        },
    )
    assert life_q.status_code == 200
    lq = life_q.json()
    assert lq["final_user_price_vnd"] == 0
    assert lq["platform_take_rate_pct"] == 0.0
    assert lq["platform_commission_vnd"] == 0
    assert lq["csr_subsidy_vnd"] == 350000
    assert lq["lexicographic_life_shield"] is True
    assert lq["priority_bonus_weight"] == 100000

    # 2. Normal flood (<35cm) Tow Truck -> 15% take-rate
    std_q = client.post(
        "/api/v1/marketplace/rescue/quote",
        json={
            "lat": 10.7420,
            "lng": 106.7235,
            "incident_category": "FLEET_STALL",
            "vehicle_subtype": "CAR",
            "reported_depth_cm": 22.0,
            "requester_tier": "FREE",
        },
    ).json()
    assert std_q["platform_take_rate_pct"] == 15.0

    # 3. Red-Alert Mega-Flood (>=50cm) -> Counter-Cyclical Take-Rate drops to 8%!
    red_q = client.post(
        "/api/v1/marketplace/rescue/quote",
        json={
            "lat": 10.7420,
            "lng": 106.7235,
            "incident_category": "FLEET_STALL",
            "vehicle_subtype": "CAR",
            "reported_depth_cm": 58.0,
            "requester_tier": "FREE",
        },
    ).json()
    assert red_q["platform_take_rate_pct"] == 8.0
    assert red_q["pricing_regime"] == "RED_ALERT_RELIEF_8PCT"
    assert red_q["rescuer_payout_vnd"] + red_q["platform_commission_vnd"] == red_q["gross_reference_fare_vnd"]


def test_consumer_pass_upgrade_and_dual_ledger_vip_protection(client: TestClient):
    phone = "0977888999"
    # Upgrade to PRO
    up_pro = client.post(
        "/api/v1/marketplace/membership/upgrade",
        json={
            "phone_number": phone,
            "member_name": "Tài xế Kiểm thử VIP",
            "vehicle_subtype": "CAR",
            "target_tier": "PRO",
        },
    )
    assert up_pro.status_code == 200
    assert up_pro.json()["membership"]["tier"] == "PRO"
    assert up_pro.json()["membership"]["monthly_fee_vnd"] == 99000

    free_q = client.post(
        "/api/v1/marketplace/rescue/quote",
        json={
            "lat": 10.7420,
            "lng": 106.7235,
            "incident_category": "FLEET_STALL",
            "vehicle_subtype": "CAR",
            "reported_depth_cm": 40.0,
            "requester_tier": "FREE",
        },
    ).json()

    pro_q = client.post(
        "/api/v1/marketplace/rescue/quote",
        json={
            "lat": 10.7420,
            "lng": 106.7235,
            "incident_category": "FLEET_STALL",
            "vehicle_subtype": "CAR",
            "reported_depth_cm": 40.0,
            "requester_phone": phone,
        },
    ).json()

    # PRO user pays significantly less (Zero Surge + 25% discount), YET Rescuer receives IDENTICAL full payout!
    assert pro_q["final_user_price_vnd"] < free_q["final_user_price_vnd"]
    assert pro_q["surge_waived_by_tier"] is True
    assert pro_q["rescuer_payout_vnd"] == free_q["rescuer_payout_vnd"]

    # Upgrade to ULTRA -> Free Voucher makes user price 0 VND while Rescuer still receives full payout!
    up_ultra = client.post(
        "/api/v1/marketplace/membership/upgrade",
        json={
            "phone_number": phone,
            "member_name": "Tài xế Kiểm thử VIP",
            "vehicle_subtype": "CAR",
            "target_tier": "ULTRA",
        },
    )
    assert up_ultra.status_code == 200
    assert up_ultra.json()["membership"]["vouchers_remaining"] == 2

    ultra_book = client.post(
        "/api/v1/marketplace/rescue/book",
        json={
            "reporter_name": "Tài xế Kiểm thử VIP",
            "reporter_phone": phone,
            "lat": 10.7420,
            "lng": 106.7235,
            "incident_category": "FLEET_STALL",
            "reported_depth_cm": 42.0,
            "requester_tier": "ULTRA",
            "vehicle_subtype": "CAR",
        },
    )
    assert ultra_book.status_code == 201
    inc = ultra_book.json()["incident"]
    assert inc["final_user_price_vnd"] == 0
    assert inc["rescuer_payout_vnd"] > 0


def test_enterprise_quota_enforcement_tier_upgrade_and_messaging(auth_client: TestClient):
    client = auth_client
    hub = client.get("/api/v1/enterprise/tenants").json()
    sme = next(t for t in hub["enterprises"] if t["subscription_tier"] == "ENT_PLUS")

    # ENT_PLUS has max 2 facilities; SME already seeded with 2 facilities -> adding a 3rd must enforce quota!
    over_quota = client.post(
        f"/api/v1/enterprise/tenants/{sme['id']}/ingest-assets",
        json={
            "facility": {
                "name": "Kho Vượt Trần Gói Plus",
                "facility_type": "WAREHOUSE",
                "lat": 10.7400,
                "lng": 106.7200,
                "inventory_value_vnd": 300000000,
            }
        },
    )
    assert over_quota.status_code in (400, 422)

    # Upgrade SME to ENT_ULTRA -> unlocks unlimited facilities & Mutual-Aid sharing!
    upgraded = client.post(
        f"/api/v1/enterprise/tenants/{sme['id']}/upgrade-tier",
        json={
            "target_tier": "ENT_ULTRA",
            "mutual_aid_enabled": True,
            "shared_pumps_count": 3,
            "shared_tow_trucks_count": 1,
        },
    )
    assert upgraded.status_code == 200
    ws = upgraded.json()
    assert ws["tenant"]["subscription_tier"] == "ENT_ULTRA"
    assert ws["tenant"]["mutual_aid_enabled"] is True

    # Now ingesting the 3rd facility succeeds and updates Data Center!
    ing_ok = client.post(
        f"/api/v1/enterprise/tenants/{sme['id']}/ingest-assets",
        json={
            "facility": {
                "name": "Nhà Máy Mở Rộng Sau Nâng Cấp Ultra",
                "facility_type": "FACTORY",
                "lat": 10.7405,
                "lng": 106.7215,
                "inventory_value_vnd": 650000000,
            }
        },
    )
    assert ing_ok.status_code == 201
    assert len(ing_ok.json()["facilities"]) >= 3

    # Test 2-way messaging (Enterprise -> AI Copilot + Command Center reply)
    msg_res = client.post(
        "/api/v1/marketplace/messages",
        json={
            "channel_type": "ENTERPRISE_SUPPORT",
            "tenant_id": sme["id"],
            "sender_role": "ENTERPRISE",
            "sender_name": sme["company_name"],
            "message_text": "Báo cáo tình trạng ngập các kho và quyền lợi gói hiện tại?",
            "trigger_ai_copilot": True,
        },
    )
    assert msg_res.status_code == 201
    assert msg_res.json()["ai_auto_reply"] is not None

    cmd_reply = client.post(
        "/api/v1/marketplace/messages",
        json={
            "channel_type": "ENTERPRISE_SUPPORT",
            "tenant_id": sme["id"],
            "sender_role": "COMMAND_CENTER",
            "sender_name": "Chỉ huy trưởng",
            "message_text": "Đã nhận yêu cầu, trạm Quận 7 sẵn sàng chi viện máy bơm trong 10 phút.",
            "trigger_ai_copilot": False,
        },
    )
    assert cmd_reply.status_code == 201
    assert any(m["sender_role"] == "COMMAND_CENTER" for m in cmd_reply.json()["thread"])

    # Verify Platform Revenue Ledger balances cleanly
    ledger = client.get("/api/v1/marketplace/revenue-ledger")
    assert ledger.status_code == 200
    assert ledger.json()["kpis"]["b2b_mrr_vnd"] > 0


def test_exception_escalation_redispatch_and_two_level_economic_reports(auth_client: TestClient):
    client = auth_client
    tenants = client.get("/api/v1/enterprise/tenants").json()["enterprises"]
    t_a = tenants[0]
    t_b = tenants[1]

    # 1. Enterprise A submits an Operational Exception to Central Command Center
    exc_res = client.post(
        f"/api/v1/enterprise/tenants/{t_a['id']}/exceptions",
        json={
            "exception_type": "PUMP_BREAKDOWN",
            "severity": "CRITICAL",
            "location_label": "Cổng Xưởng Lắp Ráp A",
            "reported_depth_cm": 48.0,
            "description": "Hỏng 1 bơm cố định do quá tải, đề nghị Trung tâm chi viện 2 bơm lưu động!",
        },
    )
    assert exc_res.status_code == 201
    ws_after_exc = exc_res.json()
    assert ws_after_exc["command_center_sync"]["open_exceptions_count"] >= 1

    # 2. Central Command Center views open exceptions and resolves with +2 emergency pumps
    all_exc = client.get("/api/v1/marketplace/exceptions").json()
    assert all_exc["open_count"] >= 1
    target_exc = next(e for e in all_exc["exceptions"] if e["tenant_id"] == t_a["id"] and e["status"] == "OPEN")

    resolved = client.post(
        f"/api/v1/marketplace/exceptions/{target_exc['id']}/resolve",
        json={
            "dispatch_override_mode": "GRANT_EXTRA_PUMPS",
            "extra_pumps_granted": 2,
            "command_resolution_note": "Đã điều 2 bơm chi viện từ Trạm Q7 và cập nhật phương án điều phối tự động.",
            "resolved_by": "Chỉ huy trưởng Kiểm thử",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved_exception"]["status"] == "RESOLVED_REDISPATCHED"

    # Verify Enterprise A's workspace now automatically reflects the Command Center override & direct message
    ws_synced = client.get(f"/api/v1/enterprise/tenants/{t_a['id']}/workspace").json()
    assert ws_synced["command_center_sync"]["latest_command_override"] is not None
    assert any(m["sender_role"] == "COMMAND_CENTER" for m in ws_synced["messages"])

    # 3. Verify Level-1 Microeconomic Report (Strictly isolated to Enterprise A — must NOT leak Enterprise B!)
    rep_a_html = client.get(f"/api/v1/enterprise/tenants/{t_a['id']}/report?format=html")
    assert rep_a_html.status_code == 200
    assert t_a["company_name"] in rep_a_html.text
    assert t_b["company_name"] not in rep_a_html.text

    rep_a_csv = client.get(f"/api/v1/enterprise/tenants/{t_a['id']}/report?format=csv")
    assert rep_a_csv.status_code == 200
    assert t_a["tenant_code"] in rep_a_csv.text
    assert t_b["tenant_code"] not in rep_a_csv.text

    # 4. Verify Level-2 Macro-Consolidated Command Report (Contains ALL Enterprises combined!)
    macro_html = client.get("/api/v1/marketplace/consolidated-report?format=html")
    assert macro_html.status_code == 200
    assert t_a["company_name"] in macro_html.text
    assert t_b["company_name"] in macro_html.text

    macro_csv = client.get("/api/v1/marketplace/consolidated-report?format=csv")
    assert macro_csv.status_code == 200
    assert t_a["tenant_code"] in macro_csv.text
    assert t_b["tenant_code"] in macro_csv.text


def test_command_center_auto_syncs_multi_enterprise_aggregation(auth_client: TestClient):
    client = auth_client
    """Verify Command Center (/dashboard) runs on aggregated Multi-Enterprise data and auto-updates on enterprise asset ingestion."""
    tenants = client.get("/api/v1/enterprise/tenants").json()["enterprises"]
    nidec = next(t for t in tenants if t["tenant_code"] == "ENT-NIDEC-KCX")

    # 1. Dataset registry exposes aggregated enterprises count & names
    ds_list = client.get("/api/v1/data/datasets").json()["data"]
    top_ds = ds_list[0]
    assert top_ds["latest_version"]["enterprises_count"] >= 4
    assert len(top_ds["latest_version"]["enterprise_names"]) >= 4

    # 2. Dashboard metrics default directly to the Multi-Enterprise cluster with enterprise ownership badges
    dash_before = client.get("/api/v1/dashboard/metrics").json()["data"]
    assert dash_before["scenario_info"]["enterprises_count"] >= 4
    veh_before = dash_before["fleet_kpi"]["total_vehicles"]
    fac_before = dash_before["operational_details"]["facilities_count"]
    plans_before = dash_before["operational_details"]["dispatch_plans"]
    assert len(plans_before) == veh_before
    assert any(p.get("enterprise_name") for p in plans_before)

    # 3. Enterprise ingests +2 trucks + 1 warehouse + 1 order -> Command Center automatically re-optimizes!
    ing = client.post(
        f"/api/v1/enterprise/tenants/{nidec['id']}/ingest-assets",
        json={
            "facility": {
                "name": "Kho Vi Mạch Nidec C3 Mới",
                "facility_type": "WAREHOUSE",
                "lat": 10.7560,
                "lng": 106.7275,
                "inventory_value_vnd": 410000000,
            },
            "fleet": {
                "vehicle_type": "MEDIUM_TRUCK",
                "count": 2,
                "max_payload_kg": 3500.0,
                "max_wading_depth_cm": 45.0,
                "plate_prefix": "51H",
            },
            "order": {
                "destination_label": "NODE_Q7_04",
                "delivery_lat": 10.7510,
                "delivery_lng": 106.7190,
                "order_value_vnd": 55000000,
                "weight_kg": 380.0,
                "priority": "CRITICAL",
                "deadline_hour": 11.5,
            },
        },
    )
    assert ing.status_code == 201

    dash_after = client.get("/api/v1/dashboard/metrics").json()["data"]
    assert dash_after["fleet_kpi"]["total_vehicles"] == veh_before + 2
    assert dash_after["operational_details"]["facilities_count"] == fac_before + 1
    assert len(dash_after["operational_details"]["dispatch_plans"]) == veh_before + 2
    assert any(
        a.get("facility_name") == "Kho Vi Mạch Nidec C3 Mới" and a.get("enterprise_name") == nidec["company_name"]
        for a in dash_after["operational_details"]["resource_allocations"]
    )


def test_13_demo_accounts_server_side_rbac_pay_per_use_and_crm_inbox(auth_client: TestClient):
    client = auth_client
    """Verify 13 accounts (3 roles), strict server-side tenant isolation (403), PLUS pay-per-use exception, 10 Excel packs, and CRM status/read APIs."""
    # 1. Login with Enterprise email (Nidec), Rescue email, and Command Center email
    login_nidec = client.post(
        "/api/v1/auth/login",
        json={"username": "nidec@fec-enterprise.vn", "password": "Nidec@2026"},
    )
    assert login_nidec.status_code == 200
    nidec_token = login_nidec.json()["data"]["access_token"]
    nidec_tid = login_nidec.json()["data"]["user"]["tenant_id"]
    assert nidec_tid is not None

    login_rescue = client.post(
        "/api/v1/auth/login",
        json={"username": "cuuho.namsg@fec-rescue.vn", "password": "Rescue1@2026"},
    )
    assert login_rescue.status_code == 200
    assert login_rescue.json()["data"]["user"]["role"] == "ROLE_EMERGENCY"

    login_cmd = client.post(
        "/api/v1/auth/login",
        json={"username": "chihuy@fec-command.vn", "password": "Command@2026"},
    )
    assert login_cmd.status_code == 200
    cmd_token = login_cmd.json()["data"]["access_token"]
    assert login_cmd.json()["data"]["user"]["role"] == "ROLE_ADMIN"

    # 2. Strict Server-Side Tenant Isolation: Nidec can ONLY see itself, and gets 403 on Lotte!
    nidec_headers = {"Authorization": f"Bearer {nidec_token}"}
    cmd_headers = {"Authorization": f"Bearer {cmd_token}"}

    all_tenants_cmd = client.get("/api/v1/enterprise/tenants", headers=cmd_headers).json()["enterprises"]
    assert len(all_tenants_cmd) >= 10
    lotte = next(t for t in all_tenants_cmd if t["tenant_code"] == "ENT-LOTTE-COLD")
    phuthuan = next(t for t in all_tenants_cmd if t["tenant_code"] == "ENT-PHUTHUAN-SME")

    nidec_scoped_list = client.get("/api/v1/enterprise/tenants", headers=nidec_headers).json()["enterprises"]
    assert len(nidec_scoped_list) == 1
    assert nidec_scoped_list[0]["id"] == nidec_tid

    # Cross-tenant access attempt MUST return 403 Forbidden!
    forbidden_ws = client.get(f"/api/v1/enterprise/tenants/{lotte['id']}/workspace", headers=nidec_headers)
    assert forbidden_ws.status_code == 403
    forbidden_rep = client.get(f"/api/v1/enterprise/tenants/{lotte['id']}/report", headers=nidec_headers)
    assert forbidden_rep.status_code == 403

    # Own workspace via /me/workspace succeeds!
    own_ws = client.get("/api/v1/enterprise/me/workspace", headers=nidec_headers)
    assert own_ws.status_code == 200
    assert own_ws.json()["tenant"]["id"] == nidec_tid

    # 3. PLUS Pay-Per-Use Exception (not hard-locked!): requires confirm_pay_per_use=True
    exc_unconfirmed = client.post(
        f"/api/v1/enterprise/tenants/{phuthuan['id']}/exceptions",
        json={
            "exception_type": "FLOOD_SURGE_AT_FACILITY",
            "severity": "HIGH",
            "location_label": "Kho Phú Thuận Q7",
            "reported_depth_cm": 38.0,
            "description": "Nước dâng ngoài dự báo tại sân kho Phú Thuận, cần chi viện gấp.",
            "confirm_pay_per_use": False,
        },
    )
    assert exc_unconfirmed.status_code == 422

    exc_paid = client.post(
        f"/api/v1/enterprise/tenants/{phuthuan['id']}/exceptions",
        json={
            "exception_type": "FLOOD_SURGE_AT_FACILITY",
            "severity": "HIGH",
            "location_label": "Kho Phú Thuận Q7",
            "reported_depth_cm": 38.0,
            "description": "Xác nhận trả phí theo lượt 1.5tr để Trung tâm hỗ trợ can thiệp.",
            "confirm_pay_per_use": True,
        },
    )
    assert exc_paid.status_code == 201
    created_exc = exc_paid.json()["exceptions"][0]
    assert created_exc["billing_mode"] == "PAY_PER_USE"
    assert created_exc["exception_fee_vnd"] == 1500000
    assert created_exc["sla_target_minutes"] == 30

    # 4. CRM Inbox Mark-Read & Conversation Status Lifecycle
    mark_res = client.post(f"/api/v1/marketplace/threads/{phuthuan['id']}/mark-read")
    assert mark_res.status_code == 200
    st_res = client.patch(
        f"/api/v1/marketplace/threads/{phuthuan['id']}/status",
        json={"status": "IN_PROGRESS"},
    )
    assert st_res.status_code == 200
    assert st_res.json()["conversation_status"] == "IN_PROGRESS"

    # 5. Registration API (New Enterprise + New Rescue Partner)
    reg_ent = client.post(
        "/api/v1/auth/register",
        json={
            "account_type": "ENTERPRISE",
            "email": "newfactory@fec-test.vn",
            "password": "NewFactory@2026",
            "full_name": "Giám đốc Nhà Máy Mới",
            "company_name": "Nhà Máy Thực Phẩm Sạch Q7",
            "subscription_tier": "ENT_PRO",
        },
    )
    assert reg_ent.status_code == 201
    assert reg_ent.json()["data"]["user"]["role"] == "ROLE_ENTERPRISE"
    assert reg_ent.json()["data"]["user"]["tenant_id"] is not None

    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "account_type": "RESCUE",
            "email": "newrescue@fec-test.vn",
            "password": "NewRescue@2026",
            "full_name": "Đội trưởng Cứu hộ Mới",
            "station_name": "Trạm Cứu Hộ Đối Tác Phú Mỹ",
        },
    )
    assert reg_res.status_code == 201
    assert reg_res.json()["data"]["user"]["role"] == "ROLE_EMERGENCY"

    # 6. Verify all 10 Excel Test Packs exist & download cleanly
    packs = client.get("/api/v1/enterprise/test-packs").json()["packs"]
    assert len(packs) == 10
    dl = client.get(packs[3]["download_url"])
    assert dl.status_code == 200
    assert "spreadsheetml" in dl.headers["content-type"]


def test_ai_exception_orchestration_closed_loop(auth_client: TestClient):
    client = auth_client
    """Verify full closed loop: Enterprise Exception -> AI FEC updates field telemetry & proposes dispatch -> Commander approves via AI/UI -> Enterprise portal updated."""
    cmd_login = client.post(
        "/api/v1/auth/login",
        json={"username": "chihuy@fec-command.vn", "password": "Command@2026"},
    )
    assert cmd_login.status_code == 200
    cmd_headers = {"Authorization": f"Bearer {cmd_login.json()['data']['access_token']}"}

    tenants = client.get("/api/v1/enterprise/tenants", headers=cmd_headers).json()["enterprises"]
    lotte = next(t for t in tenants if t["tenant_code"] == "ENT-LOTTE-COLD")

    # 1. Enterprise submits field exception (48cm flood surge + pump breakdown)
    exc_res = client.post(
        f"/api/v1/enterprise/tenants/{lotte['id']}/exceptions",
        json={
            "exception_type": "PUMP_BREAKDOWN",
            "severity": "CRITICAL",
            "location_label": "Kho Lạnh Lotte Phú Mỹ",
            "reported_depth_cm": 48.0,
            "description": "Ngập thực đo 48cm, hỏng 1 bơm chính, nhờ Chỉ huy & AI lập điều phối mới gấp!",
        },
    )
    assert exc_res.status_code == 201
    exc_item = exc_res.json()["exceptions"][0]
    exc_id = exc_item["id"]
    exc_code = exc_item["exception_code"]

    # 2. Command Center asks AI FEC to update field telemetry & propose new dispatch
    ai_prop = client.post(
        f"/api/v1/marketplace/exceptions/{exc_id}/ai-propose",
        json={"commander_instruction": "Cập nhật mực nước 48cm và tính lại phương án cứu kho lạnh"},
    )
    assert ai_prop.status_code == 200
    prop_body = ai_prop.json()
    assert prop_body["exception"]["status"] == "AI_PROPOSED"
    assert prop_body["proposal"]["field_telemetry_updated"]["reported_depth_cm"] == 48.0
    assert prop_body["proposal"]["recommended_extra_pumps"] >= 2
    assert prop_body["proposal"]["simulated_kpis"]["net_economic_benefit_vnd"] > 0

    # 3. Commander approves & pushes new AI dispatch via AI Copilot F06 Vietnamese command!
    chat_approve = client.post(
        "/api/v1/ai/chat",
        headers=cmd_headers,
        json={"message": f"Phê duyệt và gửi điều phối ngoại lệ #{exc_code} về doanh nghiệp"},
    )
    assert chat_approve.status_code == 200
    assert chat_approve.json()["provenance"] == "[AI_EXCEPTION_APPROVED_AND_PUSHED]"

    # 4. Enterprise portal (/enterprise workspace) automatically reflects the updated field depth & AI+Command dispatch!
    ws_updated = client.get(f"/api/v1/enterprise/tenants/{lotte['id']}/workspace").json()
    ovr = ws_updated["command_center_sync"]["latest_command_override"]
    assert ovr is not None
    assert ovr["exception_code"] == exc_code
    assert ovr["status"] == "RESOLVED_REDISPATCHED"
    assert ovr["extra_pumps_granted"] >= 2
    assert "Thực đo hiện trường (48cm)" in ws_updated["optimization"]["scenario_name"]


def test_goi_a_and_goi_b_logic_sync_and_rbac_hardening(client: TestClient):
    """Verify all 8 fixes from Gói A (Budget Sync, Exception Expiry, Multi-Cluster Geo, Regional Tides) + Gói B (Command RBAC)."""
    from app.services.flood_intelligence.live_weather_service import compute_astronomical_tide_features

    # 1. Regional tide station proxy (Đà Nẵng / Cần Thơ / TP.HCM)
    dn_tide = compute_astronomical_tide_features(lat=16.0544, lng=108.2022)
    ct_tide = compute_astronomical_tide_features(lat=10.0452, lng=105.7469)
    hcm_tide = compute_astronomical_tide_features(lat=10.7420, lng=106.7250)
    assert "Sơn Trà" in dn_tide["station_reference"]
    assert "Cần Thơ" in ct_tide["station_reference"]
    assert "Phú An" in hcm_tide["station_reference"]

    # 2. Authenticate Enterprise (Nidec) and Command Center (chihuy)
    ent_login = client.post(
        "/api/v1/auth/login",
        json={"username": "nidec@fec-enterprise.vn", "password": "Nidec@2026"},
    )
    assert ent_login.status_code == 200
    ent_headers = {"Authorization": f"Bearer {ent_login.json()['data']['access_token']}"}
    nidec_id = ent_login.json()["data"]["user"]["tenant_id"]

    cmd_login = client.post(
        "/api/v1/auth/login",
        json={"username": "chihuy@fec-command.vn", "password": "Command@2026"},
    )
    assert cmd_login.status_code == 200
    cmd_headers = {"Authorization": f"Bearer {cmd_login.json()['data']['access_token']}"}

    # 3. Gói B RBAC: ROLE_ENTERPRISE MUST receive 403 on Command Center-only APIs & scoped GET /exceptions
    all_excs_cmd = client.get("/api/v1/marketplace/exceptions", headers=cmd_headers).json()["exceptions"]
    assert len(all_excs_cmd) >= 1
    first_exc_id = all_excs_cmd[0]["id"]

    assert client.post(f"/api/v1/marketplace/exceptions/{first_exc_id}/ai-propose", headers=ent_headers).status_code == 403
    assert client.post(
        f"/api/v1/marketplace/exceptions/{first_exc_id}/resolve",
        headers=ent_headers,
        json={"dispatch_override_mode": "GRANT_EXTRA_PUMPS", "extra_pumps_granted": 2},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/marketplace/threads/{nidec_id}/status",
        headers=ent_headers,
        json={"status": "RESOLVED"},
    ).status_code == 403
    assert client.get("/api/v1/marketplace/consolidated-report", headers=ent_headers).status_code == 403
    ent_excs = client.get("/api/v1/marketplace/exceptions", headers=ent_headers).json()["exceptions"]
    assert all(e["tenant_id"] == nidec_id for e in ent_excs)

    # 4. Gói A Budget Sync & Dry-Scenario Exception Expiry:
    # First resolve EXC-001 as Command Center
    r_ok = client.post(
        f"/api/v1/marketplace/exceptions/{first_exc_id}/resolve",
        headers=cmd_headers,
        json={"dispatch_override_mode": "GRANT_EXTRA_PUMPS", "extra_pumps_granted": 2},
    )
    assert r_ok.status_code == 200

    # Now Command Center runs a brand-new 0mm / 0.8m / 0 VND scenario on Nidec's cluster
    ws_before = client.get(f"/api/v1/enterprise/tenants/{nidec_id}/workspace", headers=ent_headers).json()
    ver_id = ws_before["tenant"]["dataset_version_id"]
    sc_dry = client.post(
        "/api/v1/scenarios",
        headers=cmd_headers,
        json={
            "name": "What-If (0mm / 0.8m / 0tr)",
            "rainfall_accum_3h_mm": 0.0,
            "peak_tide_level_m": 0.8,
            "mitigation_budget_cap_vnd": 0,
            "dataset_version_id": ver_id,
        },
    )
    assert sc_dry.status_code in (200, 201)
    sc_dry_id = sc_dry.json()["data"]["id"]
    exec_dry = client.post(f"/api/v1/scenarios/{sc_dry_id}/execute?preferred_provider=lightgbm", headers=cmd_headers)
    assert exec_dry.status_code == 200

    ws_dry = client.get(f"/api/v1/enterprise/tenants/{nidec_id}/workspace", headers=ent_headers).json()
    assert ws_dry["optimization"]["resources"]["total_pumps_deployed"] == 0
    assert max((r["depth_cm"] for r in ws_dry["flood_roads"]), default=0.0) == 0.0
    assert ws_dry["command_center_sync"]["latest_command_override"] is None

    # Also verify 0 VND budget during heavy rain (85mm / 1.68m / 0tr) deploys 0 pumps on Enterprise!
    sc_zero_budget = client.post(
        "/api/v1/scenarios",
        headers=cmd_headers,
        json={
            "name": "What-If Rain Zero Budget (85mm / 1.68m / 0tr)",
            "rainfall_accum_3h_mm": 85.0,
            "peak_tide_level_m": 1.68,
            "mitigation_budget_cap_vnd": 0,
            "dataset_version_id": ver_id,
        },
    )
    assert sc_zero_budget.status_code in (200, 201)
    ws_zb = client.get(f"/api/v1/enterprise/tenants/{nidec_id}/workspace", headers=ent_headers).json()
    assert ws_zb["optimization"]["resources"]["total_pumps_deployed"] == 0

    # 5. Gói A Multi-Cluster Geo: Upload CSV fleet for Đà Nẵng (Hòa Thọ) must anchor to Đà Nẵng (~16.07), NOT Q7 (10.74)!
    tenants_all = client.get("/api/v1/enterprise/tenants", headers=cmd_headers).json()["enterprises"]
    hoatho = next(t for t in tenants_all if t["tenant_code"] == "ENT-HOATHO-DN")
    csv_bytes = "plate_no,vehicle_type,max_payload_kg,max_wading_depth_cm\n43C-99988,MEDIUM_TRUCK,3500,45\n".encode("utf-8")
    up_res = client.post(
        f"/api/v1/enterprise/tenants/{hoatho['id']}/upload-file",
        headers=cmd_headers,
        files={"file": ("hoatho_fleet.csv", csv_bytes, "text/csv")},
    )
    assert up_res.status_code == 201
    vehs = up_res.json()["vehicles"]
    assert any(float(v["lat"]) >= 15.0 for v in vehs)


def test_ai_copilot_exclude_and_exact_pumps_sync_to_enterprise(client: TestClient):
    """Verify AI Copilot commands ('không phân bổ máy bơm nào cho X' & 'phân bổ 5 máy bơm cho X') enforce hard MILP constraints AND sync 1-to-1 to /enterprise."""
    cmd_login = client.post(
        "/api/v1/auth/login",
        json={"username": "chihuy@fec-command.vn", "password": "Command@2026"},
    )
    assert cmd_login.status_code == 200
    cmd_headers = {"Authorization": f"Bearer {cmd_login.json()['data']['access_token']}"}

    tenants = client.get("/api/v1/enterprise/tenants", headers=cmd_headers).json()["enterprises"]
    nidec = next(t for t in tenants if t["tenant_code"] == "ENT-NIDEC-KCX")
    ws_init = client.get(f"/api/v1/enterprise/tenants/{nidec['id']}/workspace", headers=cmd_headers).json()
    target_fac = ws_init["facilities"][0]
    target_fac_id = target_fac["id"]
    target_fac_name = target_fac["name"]
    ver_id = ws_init["tenant"]["dataset_version_id"]

    # Ensure active flood scenario with ample budget on Nidec's cluster
    sc_res = client.post(
        "/api/v1/scenarios",
        headers=cmd_headers,
        json={
            "name": "Mưa lớn Kiểm thử Đồng bộ AI Copilot (120mm / 1.78m / 30tr)",
            "rainfall_accum_3h_mm": 120.0,
            "peak_tide_level_m": 1.78,
            "mitigation_budget_cap_vnd": 30000000,
            "dataset_version_id": ver_id,
        },
    )
    assert sc_res.status_code in (200, 201)
    sc_id = sc_res.json()["data"]["id"]
    assert client.post(f"/api/v1/scenarios/{sc_id}/execute?preferred_provider=lightgbm", headers=cmd_headers).status_code == 200

    # 1. Commander orders AI Copilot (/api/v1/ai/chat): DO NOT allocate any pumps to target facility
    excl_res = client.post(
        "/api/v1/ai/chat",
        headers=cmd_headers,
        json={
            "message": f"không phân bổ bất kỳ máy bơm nào cho {target_fac_name}",
            "scenario_id": sc_id,
            "dataset_version_id": ver_id,
            "auto_execute_actions": True,
        },
    )
    assert excl_res.status_code == 200
    excl_body = excl_res.json()
    assert excl_body["mode"] == "ACTION"
    assert target_fac_id in excl_body["directive_data"]["excluded_facility_ids"]
    cmd_allocs_1 = excl_body["execution_result"]["resources"]["allocations"]
    cmd_target_1 = next(a for a in cmd_allocs_1 if a["facility_id"] == target_fac_id)
    assert cmd_target_1["pumps_allocated"] == 0

    # Verify /enterprise reflects EXACTLY 0 pumps for that facility!
    ws_after_excl = client.get(f"/api/v1/enterprise/tenants/{nidec['id']}/workspace", headers=cmd_headers).json()
    ent_allocs_1 = ws_after_excl["optimization"]["resources"]["allocations"]
    ent_target_1 = next(a for a in ent_allocs_1 if a["facility_id"] == target_fac_id)
    assert ent_target_1["pumps_allocated"] == 0
    assert ws_after_excl["command_center_sync"]["active_command_directive"] is not None

    # 2. Commander orders AI Copilot (/api/v1/ai/chat): Allocate EXACTLY 5 pumps to target facility
    exact_res = client.post(
        "/api/v1/ai/chat",
        headers=cmd_headers,
        json={
            "message": f"phân bổ 5 máy bơm cho {target_fac_name}",
            "scenario_id": sc_id,
            "dataset_version_id": ver_id,
            "auto_execute_actions": True,
        },
    )
    assert exact_res.status_code == 200
    exact_body = exact_res.json()
    assert exact_body["mode"] == "ACTION"
    assert exact_body["directive_data"]["facility_pump_targets"].get(target_fac_id) == 5
    res_block = exact_body["execution_result"]["resources"]
    avail_pool = res_block["available_pumps_pool"]
    avail_workers = res_block["available_workers_pool"]
    expected_k = min(5, avail_pool, max(1, avail_workers // 2))
    cmd_allocs_2 = res_block["allocations"]
    cmd_target_2 = next(a for a in cmd_allocs_2 if a["facility_id"] == target_fac_id)
    assert cmd_target_2["pumps_allocated"] == expected_k
    assert cmd_target_2["pumps_allocated"] >= 3

    # Verify /enterprise reflects the EXACT SAME pump allocation as Command Center (/dashboard)!
    ws_after_exact = client.get(f"/api/v1/enterprise/tenants/{nidec['id']}/workspace", headers=cmd_headers).json()
    ent_allocs_2 = ws_after_exact["optimization"]["resources"]["allocations"]
    ent_target_2 = next(a for a in ent_allocs_2 if a["facility_id"] == target_fac_id)
    assert ent_target_2["pumps_allocated"] == cmd_target_2["pumps_allocated"]





