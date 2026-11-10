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
