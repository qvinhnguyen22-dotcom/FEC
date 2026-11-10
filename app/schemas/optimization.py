# -*- coding: utf-8 -*-
"""Pydantic schemas for Optimization Engine (F04 VRPTW-F) and Resource Response (F05 MILP EROE)."""

from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    NOT_SOLVED = "NOT_SOLVED"


class DispatchStrategy(str, Enum):
    PRE_DISPATCH = "PRE_DISPATCH"        # Xuất bến sớm trước đỉnh triều 30-60 phút
    HOLD_AND_WAIT = "HOLD_AND_WAIT"      # Giữ xe tại kho chờ nước rút
    DYNAMIC_REROUTE = "DYNAMIC_REROUTE"  # Tái định tuyến qua cung đường cao ráo
    HOLD_AND_PROTECT = "HOLD_AND_PROTECT"# Phòng vệ khẩn cấp cực đoan khi bất khả thi


# ------------------------------------------------------------------------------
# Request Schemas
# ------------------------------------------------------------------------------

class RouteOptimizationRequest(BaseModel):
    scenario_id: str = Field(description="ID kịch bản thủy văn mô phỏng")
    strategy_preference: Optional[DispatchStrategy] = Field(default=None, description="Chiến lược điều vận ưu tiên")
    max_allowable_wading_depth_cm: Optional[float] = Field(default=35.0, ge=10.0, le=100.0, description="Giới hạn lội nước tối đa (cm)")
    overtime_budget_cap_vnd: Optional[int] = Field(default=10000000, ge=0, description="Trần ngân sách can thiệp (VNĐ)")
    force_contingency: bool = Field(default=False, description="Kích hoạt cưỡng bức giao thức Hold & Protect")


class ResourceAllocationRequest(BaseModel):
    scenario_id: str = Field(description="ID kịch bản thủy văn")
    available_mobile_pumps: Optional[int] = Field(default=3, ge=0, description="Số máy bơm di động sẵn sàng")
    available_workers: Optional[int] = Field(default=8, ge=0, description="Số công nhân ứng cứu sẵn sàng")
    unit_pump_cost_vnd: int = Field(default=675000, ge=0, description="Chi phí vận hành mỗi máy bơm (VNĐ)")
    unit_worker_cost_vnd: int = Field(default=260000, ge=0, description="Chi phí làm thêm mỗi công nhân (VNĐ)")
    mitigation_budget_cap_vnd: int = Field(default=10000000, ge=0, description="Trần ngân sách phòng hộ (VNĐ)")


class FullOptimizationRequest(BaseModel):
    scenario_id: str = Field(description="ID kịch bản thủy văn")
    route_params: Optional[RouteOptimizationRequest] = None
    resource_params: Optional[ResourceAllocationRequest] = None


# ------------------------------------------------------------------------------
# Response Schemas: Routing
# ------------------------------------------------------------------------------

class RouteWaypoint(BaseModel):
    node_id: str = Field(description="Mã nút giao thông / điểm giao hàng")
    order_id: Optional[str] = Field(default=None, description="Mã đơn hàng phục vụ (nếu có)")
    arrival_time_min: float = Field(description="Thời điểm đến (phút tính từ xuất bến)")
    arrival_clock: str = Field(description="Giờ đến dự kiến (hh:mm)")
    water_depth_cm: float = Field(description="Độ sâu ngập dự báo tại thời điểm xe đi qua (cm)")
    is_flooded: bool = Field(description="Cung đường có bị ngập hay không")
    is_safe: bool = Field(description="Độ an toàn lội nước của phương tiện")


class VehicleRoutePlan(BaseModel):
    vehicle_id: str
    plate_no_hash: str
    vehicle_type: str
    strategy: DispatchStrategy
    planned_departure_min: float
    planned_departure_clock: str
    total_distance_km: float
    total_duration_min: float
    total_payload_kg: float
    orders_serviced: List[str]
    waypoints: List[RouteWaypoint]
    detour_fuel_cost_vnd: int
    sla_penalty_vnd: int
    stall_risk_cost_vnd: int
    total_route_cost_vnd: int


class RouteOptimizationResult(BaseModel):
    solver_status: SolverStatus
    solve_time_ms: int
    strategy: DispatchStrategy
    total_vehicles_assigned: int
    total_orders_serviced: int
    total_orders_delayed: int
    total_orders_cancelled: int
    total_detour_km: float
    total_fuel_cost_vnd: int
    total_sla_penalty_vnd: int
    total_stall_risk_cost_vnd: int
    total_logistics_cost_vnd: int
    routes: List[VehicleRoutePlan]
    is_contingency_triggered: bool = False
    contingency_reason: Optional[str] = None


# ------------------------------------------------------------------------------
# Response Schemas: Resource Allocation
# ------------------------------------------------------------------------------

class WarehouseAllocationItem(BaseModel):
    facility_id: str
    facility_name: str
    ground_inventory_value_vnd: int
    water_depth_cm: float
    pumps_allocated: int
    workers_allocated: int
    pump_cost_vnd: int
    worker_cost_vnd: int
    total_mitigation_cost_vnd: int
    avoided_inventory_loss_vnd: int
    net_economic_benefit_vnd: int
    benefit_cost_ratio: float
    is_fully_protected: bool


class ResourceAllocationResult(BaseModel):
    solver_status: SolverStatus
    solve_time_ms: int
    total_pumps_deployed: int
    total_workers_deployed: int
    total_mitigation_cost_vnd: int
    total_avoided_inventory_loss_vnd: int
    total_net_economic_benefit_vnd: int
    allocations: List[WarehouseAllocationItem]
    advisory_notes: Optional[str] = None


# ------------------------------------------------------------------------------
# End-to-End Orchestrated Response
# ------------------------------------------------------------------------------

class OptimizationComparisonSummary(BaseModel):
    baseline_teel_vnd: int
    optimized_teel_vnd: int
    gross_avoided_loss_vnd: int
    total_mitigation_cost_vnd: int
    net_economic_benefit_vnd: int
    roi_multiplier: str
    gross_savings_rate_percent: float
    net_savings_rate_percent: float
    narrative: str


class FullOptimizationRunResponse(BaseModel):
    run_id: str
    scenario_id: str
    scenario_name: str
    solver_status: SolverStatus
    solve_time_ms: int
    routing: RouteOptimizationResult
    resources: ResourceAllocationResult
    financial_ledger: OptimizationComparisonSummary
    provenance: str = "[OPTIMAL_DISPATCH_PLAN]"
