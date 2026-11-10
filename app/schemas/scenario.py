# -*- coding: utf-8 -*-
"""Pydantic schemas for Scenario Builder (F07)."""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class ScenarioPresetItem(BaseModel):
    preset_id: str = Field(description="Mã định danh kịch bản mẫu")
    name: str = Field(description="Tên kịch bản mẫu")
    description: str = Field(description="Mô tả bối cảnh khí tượng thủy văn")
    rainfall_accum_3h_mm: float = Field(description="Lượng mưa tích lũy 3 giờ (mm)")
    peak_tide_level_m: float = Field(description="Mực nước triều đỉnh (m)")
    mitigation_budget_cap_vnd: int = Field(description="Trần ngân sách can thiệp (VNĐ)")
    category: str = Field(description="Phân loại: HISTORIC_FLOOD, EXTREME_WEATHER, BUDGET_AUSTERITY")


class ScenarioCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128, description="Tên kịch bản mô phỏng What-If")
    dataset_version_id: Optional[str] = Field(default=None, description="Mã phiên bản tập dữ liệu logistics (mặc định lấy bản mới nhất)")
    rainfall_accum_3h_mm: float = Field(default=85.0, ge=0.0, le=500.0, description="Lượng mưa tích lũy 3 giờ (mm)")
    peak_tide_level_m: float = Field(default=1.68, ge=0.5, le=3.0, description="Đỉnh triều cường (m)")
    mitigation_budget_cap_vnd: int = Field(default=10000000, ge=0, description="Trần ngân sách can thiệp khẩn cấp (VNĐ)")
    base_scenario_id: Optional[str] = Field(default=None, description="Mã kịch bản gốc nếu nhân bản (clone)")


class ScenarioUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    rainfall_accum_3h_mm: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    peak_tide_level_m: Optional[float] = Field(default=None, ge=0.5, le=3.0)
    mitigation_budget_cap_vnd: Optional[int] = Field(default=None, ge=0)


class ScenarioResponse(BaseModel):
    id: str
    dataset_version_id: str
    name: str
    rainfall_accum_3h_mm: float
    peak_tide_level_m: float
    mitigation_budget_cap_vnd: int
    created_at: str
    latest_optimization_run_id: Optional[str] = None
    latest_solver_status: Optional[str] = None
    latest_ledger: Optional[Dict[str, Any]] = None


class ScenarioExecutionResult(BaseModel):
    scenario: ScenarioResponse
    forecast_summary: Dict[str, Any] = Field(description="Tóm tắt dự báo ngập lụt động")
    optimization_summary: Dict[str, Any] = Field(description="Tóm tắt kết quả tối ưu hóa điều phối")
    run_id: str
    ledger_id: Optional[str] = None
    solve_time_ms: int
    timestamp: str


class ScenarioComparisonRequest(BaseModel):
    scenario_ids: List[str] = Field(min_length=2, max_length=10, description="Danh sách các mã kịch bản cần so sánh song song")


class ScenarioMetricItem(BaseModel):
    scenario_id: str
    scenario_name: str
    rainfall_mm: float
    peak_tide_m: float
    budget_cap_vnd: int
    baseline_teel_vnd: int
    optimized_teel_vnd: int
    gross_avoided_loss_vnd: int
    total_mitigation_cost_vnd: int
    net_economic_benefit_vnd: int
    roi_multiplier: str
    gross_savings_rate_percent: float
    net_savings_rate_percent: float
    solver_status: str
    orders_serviced: int
    pumps_deployed: int


class ScenarioComparisonResponse(BaseModel):
    compared_scenarios: List[ScenarioMetricItem]
    best_neb_scenario_id: str
    best_neb_scenario_name: str
    highest_roi_scenario_id: str
    highest_roi_multiplier: str
    comparative_analysis: str = Field(description="Báo cáo phân tích so sánh kinh tế vi mô tự động")
    timestamp: str
