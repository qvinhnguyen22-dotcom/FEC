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
    QUERY_SYSTEM_INFO = "QUERY_SYSTEM_INFO"


class DeadlineOverride(BaseModel):
    order_id: str = Field(description="Mã đơn hàng áp dụng hạn chót mới")
    deadline_hour: float = Field(description="Giờ hạn chót dạng thập phân (ví dụ 16.5 = 16h30)")


class CompiledDirectiveData(BaseModel):
    intent: DirectiveIntent = Field(default=DirectiveIntent.LOGISTICS_DISPATCH_OVERRIDE, description="Ý định điều hành trích xuất")
    priority_order_ids: List[str] = Field(default_factory=list, description="Danh sách mã đơn hàng ưu tiên")
    priority_facility_ids: List[str] = Field(default_factory=list, description="Danh sách ID cơ sở/KCX/nhà xưởng/kho ưu tiên bảo vệ")
    priority_facility_names: List[str] = Field(default_factory=list, description="Tên các cơ sở/KCX/nhà xưởng/kho đã khớp từ CSDL")
    excluded_facility_ids: List[str] = Field(default_factory=list, description="Danh sách ID cơ sở bị CẤM cấp máy bơm (ép = 0 bơm)")
    excluded_facility_names: List[str] = Field(default_factory=list, description="Tên các cơ sở bị cấm cấp máy bơm")
    facility_pump_targets: Dict[str, int] = Field(default_factory=dict, description="Số máy bơm mục tiêu cụ thể cho từng cơ sở (facility_id -> số bơm)")
    allocate_all_to_priority: bool = Field(default=False, description="Dồn toàn bộ máy bơm khả dụng cho duy nhất cơ sở ưu tiên (độc quyền)")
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
    dataset_version_id: Optional[str] = Field(default=None, description="ID phiên bản bộ dữ liệu đang chọn trên Dashboard")
    actor_role: Optional[str] = Field(default="ROLE_DISPATCHER", description="Vai trò người ra lệnh (DISPATCHER, CFO, ADMIN)")


class CompileDirectiveResponse(BaseModel):
    status: str = "SUCCESS"
    data: CompiledDirectiveData
    provenance: str = Field(default="[LOCAL_RULE_BASED_FALLBACK]", description="Nguồn gốc xử lý: LLM_TOOL_CALLING hoặc LOCAL_RULE_BASED_FALLBACK")
    timestamp: str


class ExecuteDirectiveRequest(BaseModel):
    user_command: str = Field(min_length=3, max_length=1000, description="Khẩu lệnh điều hành tiếng Việt tự nhiên")
    scenario_id: Optional[str] = Field(default=None, description="ID kịch bản ngữ cảnh")
    dataset_version_id: Optional[str] = Field(default=None, description="ID phiên bản bộ dữ liệu đang chọn trên Dashboard")
    actor_role: Optional[str] = Field(default="ROLE_DISPATCHER", description="Vai trò người ra lệnh")
    auto_execute: bool = Field(default=True, description="Tự động thực thi sau khi biên dịch thành công")


class ExecuteDirectiveResponse(BaseModel):
    status: str = "SUCCESS"
    data: CompiledDirectiveData
    execution_result: Optional[Dict[str, Any]] = None
    execution_summary: str = Field(description="Tóm tắt kết quả thực thi điều hành")
    provenance: str
    timestamp: str


class ChatHistoryItem(BaseModel):
    role: str = Field(description="'user' hoặc 'assistant'")
    content: str = Field(max_length=2000)


class CopilotChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=1500, description="Câu hỏi về dữ liệu hệ thống hoặc khẩu lệnh điều phối tiếng Việt")
    scenario_id: Optional[str] = Field(default=None, description="ID kịch bản đang mở trên Dashboard")
    dataset_version_id: Optional[str] = Field(default=None, description="ID bộ dữ liệu đang chọn trên Dashboard")
    actor_role: Optional[str] = Field(default=None, description="Vai trò người dùng")
    auto_execute_actions: bool = Field(default=True, description="Tự động thực thi nếu là khẩu lệnh điều phối")
    history: List[ChatHistoryItem] = Field(default_factory=list, description="Lịch sử hội thoại gần nhất trong phiên")


class CopilotChatResponse(BaseModel):
    status: str = "SUCCESS"
    mode: str = Field(description="QA (Hỏi-Đáp dữ liệu thật) hoặc ACTION (Thực thi điều phối) hoặc REJECTED_GUARDRAILS")
    reply: str = Field(description="Câu trả lời tự nhiên tiếng Việt dựa trên dữ liệu thật / kết quả thực thi")
    provenance: str = Field(description="[LLM_GROUNDED_QA], [LOCAL_DB_QA], [LLM_TOOL_CALLING], [LOCAL_RULE_BASED_FALLBACK]")
    directive_data: Optional[CompiledDirectiveData] = None
    execution_summary: Optional[str] = None
    execution_result: Optional[Dict[str, Any]] = None
    scenario_id: Optional[str] = None
    trade_off_warning: Optional[str] = None
    suggested_tab: Optional[str] = None
    timestamp: str
