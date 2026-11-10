# -*- coding: utf-8 -*-
"""Pydantic schemas for Semantic AI Compiler (F06)."""

from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class DirectiveIntent(str, Enum):
    LOGISTICS_DISPATCH_OVERRIDE = "LOGISTICS_DISPATCH_OVERRIDE"
    EMERGENCY_RESOURCE_ALLOCATION = "EMERGENCY_RESOURCE_ALLOCATION"
    TRIGGER_EMERGENCY_HOLD = "TRIGGER_EMERGENCY_HOLD"
    SIMULATE_SCENARIO = "SIMULATE_SCENARIO"
    EVALUATE_ECONOMICS = "EVALUATE_ECONOMICS"


class DeadlineOverride(BaseModel):
    order_id: str = Field(description="Mã đơn hàng áp dụng hạn chót mới")
    deadline_hour: float = Field(description="Giờ hạn chót dạng thập phân (ví dụ 16.5 = 16h30)")


class CompiledDirectiveData(BaseModel):
    intent: DirectiveIntent = Field(default=DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE, description="Ý định điều hành trích xuất")
    priority_order_ids: List[str] = Field(default_factory=list, description="Danh sách mã đơn hàng ưu tiên")
    priority_criteria: Optional[str] = Field(default=None, description="Tiêu chí ưu tiên (HIGH_VALUE, MED_HOSPITAL, PERISHABLE)")
    deadline_overrides: List[DeadlineOverride] = Field(default_factory=list, description="Danh sách ghi đè hạn chót giao hàng")
    max_allowable_wading_depth_cm: Optional[float] = Field(default=None, description="Giới hạn lội nước tối đa cho phép (cm)")
    overtime_budget_cap_vnd: Optional[int] = Field(default=None, description="Trần ngân sách làm thêm giờ/vận hành (VNĐ)")
    mitigation_budget_cap_vnd: Optional[int] = Field(default=None, description="Trần ngân sách phòng hộ máy bơm/ứng cứu (VNĐ)")
    hold_policy_if_flooded: bool = Field(default=False, description="Chính sách dừng xe chờ nước rút khi gặp ngập")
    rainfall_override_mm: Optional[float] = Field(default=None, description="Lượng mưa ghi đè cho mô phỏng (mm)")
    tide_override_m: Optional[float] = Field(default=None, description="Mực nước triều ghi đè (m)")
    guardrails_passed: bool = Field(default=True, description="Trạng thái kiểm duyệt an toàn ngữ nghĩa")
    guardrail_warnings: List[str] = Field(default_factory=list, description="Cảnh báo an toàn nếu vi phạm ngưỡng quy định")
    explanation: str = Field(description="Giải trình ý định và ràng buộc bằng tiếng Việt tự nhiên")
    structured_request_payload: Dict[str, Any] = Field(default_factory=dict, description="Payload cấu trúc sẵn sàng nạp vào module tối ưu")


class CompileDirectiveRequest(BaseModel):
    user_command: str = Field(min_length=3, max_length=1000, description="Khẩu lệnh điều hành tiếng Việt tự nhiên")
    scenario_id: Optional[str] = Field(default=None, description="ID kịch bản ngữ cảnh đang mở")
    actor_role: Optional[str] = Field(default="ROLE_DISPATCHER", description="Vai trò người ra lệnh (DISPATCHER, CFO, ADMIN)")


class CompileDirectiveResponse(BaseModel):
    status: str = "SUCCESS"
    data: CompiledDirectiveData
    provenance: str = Field(default="[LOCAL_RULE_BASED_FALLBACK]", description="Nguồn gốc xử lý: LLM_TOOL_CALLING hoặc LOCAL_RULE_BASED_FALLBACK")
    timestamp: str


class ExecuteDirectiveRequest(BaseModel):
    user_command: str = Field(min_length=3, max_length=1000, description="Khẩu lệnh điều hành tiếng Việt tự nhiên")
    scenario_id: Optional[str] = Field(default=None, description="ID kịch bản ngữ cảnh")
    actor_role: Optional[str] = Field(default="ROLE_DISPATCHER", description="Vai trò người ra lệnh")
    auto_execute: bool = Field(default=True, description="Tự động thực thi sau khi biên dịch thành công")


class ExecuteDirectiveResponse(BaseModel):
    status: str = "SUCCESS"
    data: CompiledDirectiveData
    execution_result: Optional[Dict[str, Any]] = None
    execution_summary: str = Field(description="Tóm tắt kết quả thực thi điều hành")
    provenance: str
    timestamp: str
