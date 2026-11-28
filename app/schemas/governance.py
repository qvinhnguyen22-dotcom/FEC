# -*- coding: utf-8 -*-
"""Pydantic schemas for Governance, Approval, Audit, and Dashboard Metrics (Phase 8)."""

from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class ApprovalAction(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    EXECUTE = "EXECUTE"


class ApprovalStatus(str, Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"


class PlanApprovalRequest(BaseModel):
    run_id: str = Field(description="Mã đợt tối ưu hóa cần xử lý phê duyệt")
    action: ApprovalAction = Field(description="Hành động: APPROVE (Phê duyệt), REJECT (Từ chối), EXECUTE (Triển khai)")
    notes: Optional[str] = Field(default=None, max_length=1000, description="Ghi chú phê duyệt hoặc lý do yêu cầu điều chỉnh")


class PlanApprovalResponse(BaseModel):
    run_id: str
    approval_status: ApprovalStatus
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    approval_notes: Optional[str] = None
    audit_log_id: str
    message: str


class AuditLogEntry(BaseModel):
    id: str
    user_id: str
    action_type: str
    old_state_json: Optional[str] = None
    new_state_json: Optional[str] = None
    timestamp: str


class DashboardMetricsResponse(BaseModel):
    scenario_info: Dict[str, Any]
    flood_risk_kpi: Dict[str, Any]
    economics_kpi: Dict[str, Any]
    fleet_kpi: Dict[str, Any]
    orders_kpi: Dict[str, Any]
    latest_optimization: Optional[Dict[str, Any]] = None
    operational_details: Optional[Dict[str, Any]] = None
    contingency_active: bool = False
    timestamp: str
