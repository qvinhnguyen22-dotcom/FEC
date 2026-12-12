# -*- coding: utf-8 -*-
"""Unit and integration tests for Semantic AI Compiler (F06)."""

import pytest
from fastapi.testclient import TestClient

from app.schemas.ai import DirectiveIntent, CompileDirectiveRequest, ExecuteDirectiveRequest
from app.services.ai_compiler.regex_fallback_compiler import RegexFallbackCompiler
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService


def test_regex_compiler_high_value_order_and_budget():
    """Test extracting high value order priority and budget from Vietnamese directive."""
    compiler = RegexFallbackCompiler()
    cmd = "Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, không vượt ngân sách 20 triệu."
    res = compiler.compile_directive(cmd)

    assert res.intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE
    assert res.priority_criteria == "HIGH_VALUE"
    assert res.overtime_budget_cap_vnd == 20000000
    assert res.guardrails_passed is True
    assert "20,000,000 VNĐ" in res.explanation


def test_regex_compiler_hospital_deadline_wading_and_hold_policy():
    """Test extracting hospital priority, deadline 16h30, 25cm wading limit, and hold policy."""
    compiler = RegexFallbackCompiler()
    cmd = (
        "Ưu tiên giao đơn hàng Bệnh viện Quận 7 trước 16h30, cấp thêm ngân sách làm thêm giờ tối đa 5 triệu đồng, "
        "nếu đường ngập quá 25cm thì cho xe dừng chờ nước rút."
    )
    res = compiler.compile_directive(cmd)

    assert res.intent == DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE
    assert "ORD_MED_HOSP_Q7" in res.priority_order_ids
    assert len(res.deadline_overrides) == 1
    assert res.deadline_overrides[0].deadline_hour == 16.5
    assert res.max_allowable_wading_depth_cm == 25.0
    assert res.overtime_budget_cap_vnd == 5000000
    assert res.hold_policy_if_flooded is True
    assert res.structured_request_payload["route_params"]["strategy_preference"] == "HOLD_AND_WAIT"


def test_regex_compiler_emergency_hold_directive():
    """Test detecting emergency hold and protect contingency command."""
    compiler = RegexFallbackCompiler()
    cmd = "Tình hình ngập sâu nguy hiểm, kích hoạt khẩn cấp hold and protect khóa toàn bộ xe xuất bến."
    res = compiler.compile_directive(cmd)

    assert res.intent == DirectiveIntent.TRIGGER_EMERGENCY_HOLD
    assert res.structured_request_payload.get("force_contingency") is True
    assert "Hold & Protect" in res.explanation


def test_regex_compiler_resource_allocation_pumps_directive():
    """Test detecting mobile pump allocation and mitigation budget directive."""
    compiler = RegexFallbackCompiler()
    cmd = "Điều phối máy bơm di động và nhân sự ứng cứu các kho xung yếu, trần ngân sách 15 triệu."
    res = compiler.compile_directive(cmd)

    assert res.intent == DirectiveIntent.EMERGENCY_RESOURCE_ALLOCATION
    assert res.mitigation_budget_cap_vnd == 15000000
    assert "máy bơm" in res.explanation


def test_safety_guardrails_rejection_negative_budget():
    """Test safety guardrails flag rejection for negative budget inputs."""
    service = SemanticCompilerService()
    req = CompileDirectiveRequest(
        user_command="Ưu tiên đơn hàng ORD_01, ngân sách -5 triệu đồng.",
        actor_role="ROLE_DISPATCHER",
    )
    # Compiler regex won't match negative easily, but let's test guardrails directly
    compiled = service.fallback_compiler.compile_directive(req.user_command)
    compiled.overtime_budget_cap_vnd = -5000000
    service._apply_safety_guardrails(compiled, req.actor_role)

    assert compiled.guardrails_passed is False
    assert any("không thể là giá trị âm" in w for w in compiled.guardrail_warnings)


def test_safety_guardrails_warning_extreme_wading_depth():
    """Test safety guardrails issue warning for physical limit violation (>80cm)."""
    service = SemanticCompilerService()
    req = CompileDirectiveRequest(
        user_command="Cho xe lội nước sâu trên 95cm để giao hàng gấp.",
        actor_role="ROLE_DISPATCHER",
    )
    res = service.compile(req)

    assert res.data.max_allowable_wading_depth_cm == 95.0
    assert any("vượt quá giới hạn lội nước" in w for w in res.data.guardrail_warnings)


def test_api_compile_directive_endpoint(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/ai/compile-directive endpoint returns structured JSON."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    payload = {
        "user_command": "Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, không vượt ngân sách 20 triệu.",
        "actor_role": "ROLE_DISPATCHER",
    }
    resp = client.post("/api/v1/ai/compile-directive", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"] == "SUCCESS"
    assert data["data"]["intent"] == "LOGISTICS_DISPATCH_OVERRIDE"
    assert data["data"]["priority_criteria"] == "HIGH_VALUE"
    assert data["data"]["overtime_budget_cap_vnd"] == 20000000
    assert data["provenance"] == "[LOCAL_RULE_BASED_FALLBACK]"


def test_api_execute_directive_endpoint_full_run(client: TestClient, dispatcher_token: str):
    """Test POST /api/v1/ai/execute-directive automatically executes compiled directive."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    payload = {
        "user_command": "Ưu tiên giao đơn hàng Bệnh viện Quận 7 trước 16h30, nếu ngập sâu thì dừng chờ nước rút.",
        "actor_role": "ROLE_DISPATCHER",
        "auto_execute": True,
    }
    resp = client.post("/api/v1/ai/execute-directive", json=payload, headers=headers)
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "SUCCESS"
    assert body["execution_result"] is not None
    assert "Đã thực thi điều phối né ngập" in body["execution_summary"]
    assert "financial_ledger" in body["execution_result"]


def test_dynamic_db_facility_priority_tan_thuan_fid76(client: TestClient, db_session, dispatcher_token: str):
    """
    Verify Phương án B end-to-end:
    Command 'ưu tiên Khu chế xuất (KCX) Tân Thuận (fid=76)' dynamically matches the real Facility
    from DB, passes guardrails, and forces SCIP MILP to allocate a mobile pump to it FIRST.
    """
    from app.models.schema import Dataset, DatasetVersion, Scenario, Facility

    ds = Dataset(name="AI Priority Test Cluster", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="ai_prio_chk")
    db_session.add(ver)
    db_session.commit()

    # Create a wealthier warehouse AND KCX Tân Thuận (fid=76) with smaller inventory,
    # plus a tight budget cap allowing only 1 pump -> proves MILP truly honors commander priority!
    fac_rich = Facility(
        dataset_version_id=ver.id,
        name="Kho Đại Gia Phú Mỹ Hưng",
        facility_type="WAREHOUSE",
        lat=10.7280,
        lng=106.7080,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=900_000_000,
        hourly_downtime_loss_vnd=50_000_000,
    )
    fac_tan_thuan = Facility(
        dataset_version_id=ver.id,
        name="Khu chế xuất (KCX) Tân Thuận (fid=76)",
        facility_type="EPZ_HUB",
        lat=10.7600,
        lng=106.7280,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=150_000_000,
        hourly_downtime_loss_vnd=10_000_000,
    )
    db_session.add_all([fac_rich, fac_tan_thuan])
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name="Test AI Priority Scenario",
        rainfall_accum_3h_mm=85.0,
        peak_tide_level_m=1.68,
        mitigation_budget_cap_vnd=1_500_000,  # Enough for ONLY 1 pump + 2 workers (1.195M VND)
    )
    db_session.add(sc)
    db_session.commit()

    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    cmd = "ưu tiên Khu chế xuất (KCX) Tân Thuận (fid=76)"

    # 1. Compile check
    comp = client.post(
        "/api/v1/ai/compile-directive",
        json={"user_command": cmd, "scenario_id": sc.id, "dataset_version_id": ver.id},
        headers=headers,
    )
    assert comp.status_code == 200
    c_body = comp.json()
    assert c_body["status"] == "SUCCESS"
    assert c_body["data"]["guardrails_passed"] is True
    assert c_body["data"]["intent"] == "EMERGENCY_RESOURCE_ALLOCATION"
    assert fac_tan_thuan.id in c_body["data"]["priority_facility_ids"]
    assert any("Tân Thuận" in n for n in c_body["data"]["priority_facility_names"])

    # 2. Execute check: verify MILP prioritized KCX Tân Thuận over wealthier warehouse under 1-pump budget!
    exe = client.post(
        "/api/v1/ai/execute-directive",
        json={"user_command": cmd, "scenario_id": sc.id, "dataset_version_id": ver.id, "auto_execute": True},
        headers=headers,
    )
    assert exe.status_code == 200
    e_body = exe.json()
    assert e_body["status"] == "SUCCESS"
    allocs = e_body["execution_result"]["resources"]["allocations"]
    tt_alloc = next(a for a in allocs if a["facility_id"] == fac_tan_thuan.id)
    assert tt_alloc["pumps_allocated"] == 1
    assert tt_alloc["workers_allocated"] >= 2
    assert "Tân Thuận" in e_body["execution_summary"]


def test_dynamic_db_newly_uploaded_facility_recognized_automatically(client: TestClient, db_session, dispatcher_token: str):
    """Any brand-new facility uploaded later via Data Center is immediately recognized with zero code changes."""
    from app.models.schema import Dataset, DatasetVersion, Facility

    ds = Dataset(name="New Upload Test DS", domain="LOGISTICS_HCMC")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="new_fac_chk")
    db_session.add(ver)
    db_session.commit()
    new_fac = Facility(
        dataset_version_id=ver.id,
        name="Nhà máy Dược phẩm Mekong Pharma",
        facility_type="FACTORY",
        lat=10.7500,
        lng=106.7100,
        ground_elevation_offset_cm=5.0,
        inventory_value_vnd=300_000_000,
    )
    db_session.add(new_fac)
    db_session.commit()

    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        "/api/v1/ai/compile-directive",
        json={"user_command": "ưu tiên bảo vệ Mekong Pharma trước", "dataset_version_id": ver.id},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SUCCESS"
    assert new_fac.id in body["data"]["priority_facility_ids"]


def test_ai_natural_language_whatif_simulation(client: TestClient, dispatcher_token: str):
    """Verify natural language rain/tide override triggers SIMULATE_SCENARIO end-to-end."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        "/api/v1/ai/execute-directive",
        json={"user_command": "Giả lập mưa 120mm triều 1.75m, ngân sách 18 triệu", "auto_execute": True},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SUCCESS"
    assert body["data"]["intent"] == "SIMULATE_SCENARIO"
    assert body["data"]["rainfall_override_mm"] == 120.0
    assert body["data"]["tide_override_m"] == 1.75
    assert body["data"]["mitigation_budget_cap_vnd"] == 18_000_000
    assert body["execution_result"] is not None


def test_gemini_tier1_grounding_filters_hallucinated_ids():
    """Verify Tier 1 Gemini output grounding strips hallucinated IDs and preserves real DB IDs."""
    from app.services.ai_compiler.llm_compiler import GeminiLLMCompiler

    compiler = GeminiLLMCompiler(api_key="dummy_unit_test_key")
    db_facs = [
        {"id": "real-uuid-76", "name": "Khu chế xuất (KCX) Tân Thuận (fid=76)", "dataset_version_id": "v1"},
    ]
    parsed = {
        "intent": "EMERGENCY_RESOURCE_ALLOCATION",
        "priority_facility_ids": ["real-uuid-76", "fake-hallucinated-uuid-999"],
        "mitigation_budget_cap_vnd": 15000000,
        "explanation": "Ưu tiên bảo vệ KCX Tân Thuận.",
    }
    res = compiler._build_grounded_directive(
        parsed=parsed,
        user_command="ưu tiên KCX Tân Thuận",
        scenario_id="sc1",
        actor_role="ROLE_DISPATCHER",
        facilities=db_facs,
        preferred_ver_id="v1",
    )
    assert res.priority_facility_ids == ["real-uuid-76"]
    assert res.priority_facility_names == ["Khu chế xuất (KCX) Tân Thuận (fid=76)"]
    assert "fake-hallucinated-uuid-999" not in res.priority_facility_ids


def test_exclusive_allocate_all_pumps_with_tradeoff_warning(client: TestClient, db_session, dispatcher_token: str):
    """
    Verify 'Dồn toàn bộ máy bơm cho duy nhất KCX Tân Thuận (fid=76)' concentrates ALL 3/3 pumps
    onto KCX Tân Thuận, sets other facilities to 0 pumps, and emits an explicit economic Trade-off warning.
    """
    from app.models.schema import Dataset, DatasetVersion, Scenario, Facility

    ds = Dataset(name="Exclusive Pump Concentration DS", domain="LOGISTICS_Q7")
    db_session.add(ds)
    db_session.commit()
    ver = DatasetVersion(dataset_id=ds.id, version_no=1, checksum_sha256="excl_pump_chk")
    db_session.add(ver)
    db_session.commit()

    fac_other = Facility(
        dataset_version_id=ver.id,
        name="Kho Cảng Hiệp Phước",
        facility_type="PORT_DEPOT",
        lat=10.6900,
        lng=106.7400,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=600_000_000,
        hourly_downtime_loss_vnd=40_000_000,
    )
    fac_tan_thuan = Facility(
        dataset_version_id=ver.id,
        name="Khu chế xuất (KCX) Tân Thuận (fid=76)",
        facility_type="EPZ_HUB",
        lat=10.7600,
        lng=106.7280,
        ground_elevation_offset_cm=0.0,
        inventory_value_vnd=250_000_000,
        hourly_downtime_loss_vnd=20_000_000,
    )
    db_session.add_all([fac_other, fac_tan_thuan])
    db_session.commit()

    sc = Scenario(
        dataset_version_id=ver.id,
        name="Exclusive Pump Test Scenario",
        rainfall_accum_3h_mm=85.0,
        peak_tide_level_m=1.68,
        mitigation_budget_cap_vnd=10_000_000,
    )
    db_session.add(sc)
    db_session.commit()

    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        "/api/v1/ai/chat",
        json={
            "message": "Dồn toàn bộ máy bơm cho duy nhất Khu chế xuất (KCX) Tân Thuận (fid=76)",
            "scenario_id": sc.id,
            "dataset_version_id": ver.id,
        },
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SUCCESS"
    assert body["mode"] == "ACTION"
    assert body["directive_data"]["allocate_all_to_priority"] is True
    assert body["suggested_tab"] == "tab-resources"

    allocs = body["execution_result"]["resources"]["allocations"]
    tt_alloc = next(a for a in allocs if a["facility_id"] == fac_tan_thuan.id)
    other_alloc = next(a for a in allocs if a["facility_id"] == fac_other.id)
    assert tt_alloc["pumps_allocated"] == 3  # All 3/3 available mobile pumps concentrated here!
    assert tt_alloc["workers_allocated"] >= 6
    assert other_alloc["pumps_allocated"] == 0  # Exclusive concentration!
    assert body["trade_off_warning"] is not None
    assert "Trade-off" in body["trade_off_warning"] or "đánh đổi" in body["trade_off_warning"]


def test_copilot_chat_qa_mode_exact_live_db_counts(client: TestClient, db_session, dispatcher_token: str):
    """Verify Copilot QA mode answers vehicle & facility count questions directly from live SQLite."""
    from app.models.schema import Scenario, FleetVehicle, Facility

    sc = db_session.query(Scenario).first()
    assert sc is not None
    expected_vehicles = db_session.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == sc.dataset_version_id).count()
    expected_facilities = db_session.query(Facility).filter(Facility.dataset_version_id == sc.dataset_version_id).count()

    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        "/api/v1/ai/chat",
        json={
            "message": "Hiện tại có bao nhiêu xe tải và mấy kho/cơ sở?",
            "scenario_id": sc.id,
            "dataset_version_id": sc.dataset_version_id,
        },
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "SUCCESS"
    assert body["mode"] == "QA"
    assert body["provenance"] == "[LOCAL_DB_QA]"
    assert f"{expected_vehicles} xe" in body["reply"]
    assert f"{expected_facilities} cơ sở" in body["reply"]


def test_copilot_chat_vague_command_rejected_by_guardrails(client: TestClient, dispatcher_token: str):
    """Vague non-question directive still gets rejected cleanly by safety guardrails in Copilot Chat."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}
    resp = client.post(
        "/api/v1/ai/chat",
        json={"message": "Cho xe chạy cẩn thận"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "REJECTED_GUARDRAILS"
    assert body["mode"] == "REJECTED_GUARDRAILS"


def test_dashboard_html_has_floating_copilot_drawer(client: TestClient):
    """Verify Dashboard HTML includes the floating Copilot Chat widget and synced /api/v1/ai/chat calls."""
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    html = resp.text
    assert "copilot-fab" in html
    assert "copilot-drawer" in html
    assert "/api/v1/ai/chat" in html
    assert "quickFillCmdRole" in html
