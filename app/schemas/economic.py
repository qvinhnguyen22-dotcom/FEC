# -*- coding: utf-8 -*-
"""Pydantic schemas for Economic Loss Engine (F03) - TEEL, NEB, ROI, and Microeconomic Ledgers."""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# ------------------------------------------------------------------------------
# Input Specifications
# ------------------------------------------------------------------------------

class FuelCostInput(BaseModel):
    distance_km: float = Field(default=0.0, ge=0.0, description="Quãng đường xe chạy vòng phát sinh (km)")
    fuel_consumption_per_100km: float = Field(default=11.5, ge=0.0, description="Mức tiêu hao (L/100km)")
    diesel_price_vnd: int = Field(default=22500, ge=0, description="Giá dầu Diesel thực tế (VNĐ/L)")


class SlaDelayInput(BaseModel):
    delayed_orders_count: int = Field(default=0, ge=0, description="Số lượng đơn hàng giao trễ hạn")
    total_delay_hours: float = Field(default=0.0, ge=0.0, description="Tổng số giờ trễ tích lũy (giờ)")
    hourly_penalty_rate_vnd: int = Field(default=500000, ge=0, description="Đơn giá phạt SLA theo giờ (VNĐ/giờ)")
    flat_contract_penalty_per_order_vnd: int = Field(default=2000000, ge=0, description="Phạt vi phạm hợp đồng cố định mỗi đơn trễ (VNĐ)")


class StallRiskInput(BaseModel):
    stalled_vehicles_count: int = Field(default=0, ge=0, description="Số phương tiện bị chết máy / thủy kích")
    recovery_cost_per_vehicle_vnd: int = Field(default=35000000, ge=0, description="Chi phí cứu hộ & đại tu động cơ (VNĐ/xe)")


class WarehouseInventoryInput(BaseModel):
    warehouse_name: str = Field(default="Kho A", description="Tên kho bãi / depot")
    water_depth_cm: float = Field(default=0.0, ge=0.0, description="Mực nước ngập mặt sàn kho (cm)")
    ground_inventory_value_vnd: int = Field(default=182000000, ge=0, description="Tổng giá trị hàng hóa tầng trệt (VNĐ)")
    pallet_height_cm: float = Field(default=15.0, ge=0.0, description="Độ cao nâng an toàn của pallet (cm)")


class OpportunityLossInput(BaseModel):
    cancelled_orders_count: int = Field(default=0, ge=0, description="Số đơn hàng bị hủy do không thể tiếp cận")
    cancelled_orders_gross_revenue_vnd: int = Field(default=0, ge=0, description="Tổng giá trị doanh thu các đơn hàng bị hủy (VNĐ)")
    contribution_margin_rate: float = Field(default=0.25, ge=0.0, le=1.0, description="Tỷ lệ lợi nhuận biên mất đi (20% - 30%)")


class MitigationCostInput(BaseModel):
    pump_count: int = Field(default=2, ge=0, description="Số máy bơm di động huy động")
    pump_operating_hours: float = Field(default=5.0, ge=0.0, description="Số giờ vận hành máy bơm (giờ)")
    pump_fuel_consumption_l_per_h: float = Field(default=3.0, ge=0.0, description="Tiêu hao xăng/dầu máy bơm (L/h)")
    diesel_price_vnd: int = Field(default=22500, ge=0, description="Đơn giá nhiên liệu (VNĐ/L)")
    worker_count: int = Field(default=4, ge=0, description="Số công nhân ứng cứu kho")
    worker_overtime_hours: float = Field(default=4.0, ge=0.0, description="Số giờ làm thêm chống ngập (giờ)")
    worker_hourly_overtime_wage_vnd: int = Field(default=65000, ge=0, description="Đơn giá lương ngoài giờ (VNĐ/h)")
    barrier_sandbag_material_cost_vnd: int = Field(default=0, ge=0, description="Chi phí bao cát và cửa chắn nước tạm thời (VNĐ)")


class DirectTeelCalculationRequest(BaseModel):
    fuel: FuelCostInput = Field(default_factory=FuelCostInput)
    sla: SlaDelayInput = Field(default_factory=SlaDelayInput)
    stall: StallRiskInput = Field(default_factory=StallRiskInput)
    inventory: WarehouseInventoryInput = Field(default_factory=WarehouseInventoryInput)
    opportunity: OpportunityLossInput = Field(default_factory=OpportunityLossInput)


class ScenarioComparisonRequest(BaseModel):
    scenario_name: str = Field(default="Kịch bản Triều Cường Quận 7 (20/10/2023)")
    baseline: DirectTeelCalculationRequest
    optimized: DirectTeelCalculationRequest
    mitigation: MitigationCostInput = Field(default_factory=MitigationCostInput)


# ------------------------------------------------------------------------------
# Breakdown Output Specifications
# ------------------------------------------------------------------------------

class LogisticsLossDetail(BaseModel):
    extra_fuel_cost_vnd: int = Field(description="Chi phí nhiên liệu vòng xe (VNĐ)")
    sla_delay_penalty_vnd: int = Field(description="Chi phí phạt trễ hạn cam kết SLA (VNĐ)")
    stall_recovery_cost_vnd: int = Field(description="Tổn thất thủy kích động cơ (VNĐ)")
    total_c_logistics_vnd: int = Field(description="Tổng tổn thất vận tải đứt gãy C_logistics (VNĐ)")


class InventoryLossDetail(BaseModel):
    water_depth_cm: float = Field(description="Mực nước sàn kho thực tế (cm)")
    pallet_height_cm: float = Field(description="Độ cao bảo vệ của pallet (cm)")
    effective_submersion_depth_cm: float = Field(description="Độ ngập lút trên mặt pallet (cm)")
    damage_rate_percent: float = Field(description="Tỷ lệ hư hại tài sản theo đường cong Depth-Damage (%)")
    inventory_loss_vnd: int = Field(description="Tổn thất hàng tồn kho C_inventory (VNĐ)")


class OpportunityLossDetail(BaseModel):
    lost_revenue_gross_vnd: int = Field(description="Tổng doanh thu đơn hàng bị hủy (VNĐ)")
    contribution_margin_rate: float = Field(description="Tỷ lệ lợi nhuận biên quy ước")
    lost_profit_opportunity_vnd: int = Field(description="Chi phí cơ hội lợi nhuận mất đi C_opportunity (VNĐ)")


class TeelBreakdown(BaseModel):
    c_logistics: LogisticsLossDetail
    c_inventory: InventoryLossDetail
    c_opportunity: OpportunityLossDetail
    total_teel_vnd: int = Field(description="Tổng tổn thất kinh tế kỳ vọng TEEL = C_logistics + C_inventory + C_opportunity (VNĐ)")
    formula_expression: str = Field(default="TEEL = C_logistics + C_inventory + C_opportunity")


class MitigationCostBreakdown(BaseModel):
    pumping_fuel_cost_vnd: int = Field(description="Chi phí nhiên liệu vận hành máy bơm (VNĐ)")
    worker_overtime_cost_vnd: int = Field(description="Chi phí lương làm thêm giờ của nhân công (VNĐ)")
    barrier_sandbag_cost_vnd: int = Field(description="Chi phí vật liệu bao cát, vách ngăn chống tràn (VNĐ)")
    total_mitigation_cost_vnd: int = Field(description="Tổng chi phí can thiệp phòng hộ C_mitigation (VNĐ)")


class EconomicLedgerComparison(BaseModel):
    baseline_teel_vnd: int = Field(description="Tổn thất kịch bản thụ động (Baseline TEEL)")
    optimized_teel_vnd: int = Field(description="Tổn thất sau khi tối ưu hóa FEC (Optimized TEEL)")
    gross_avoided_loss_vnd: int = Field(description="Tổn thất tránh được = Baseline - Optimized (Gross Avoided Loss)")
    total_mitigation_cost_vnd: int = Field(description="Tổng chi phí can thiệp phòng hộ (Mitigation Cost)")
    net_economic_benefit_vnd: int = Field(description="Lợi ích kinh tế ròng (NEB = Gross Avoided Loss - Mitigation Cost)")
    gross_savings_rate_percent: float = Field(description="Tỷ lệ giảm tổn thất thô = (Gross Avoided Loss / Baseline) * 100%")
    net_savings_rate_percent: float = Field(description="Tỷ lệ tiết kiệm ròng = (NEB / Baseline) * 100%")
    roi_multiplier: str = Field(description="Hệ số sinh lợi đầu tư = Gross Avoided Loss / Mitigation Cost (vd: '88.5x')")
    benefit_cost_ratio: float = Field(description="Tỷ số lợi ích trên chi phí (BCR)")
    baseline_breakdown: TeelBreakdown
    optimized_breakdown: TeelBreakdown
    mitigation_breakdown: MitigationCostBreakdown
    provenance: str = Field(default="[AUDITED_CALCULATION]", description="Nhãn xác thực dòng tiền kế toán quản trị")
