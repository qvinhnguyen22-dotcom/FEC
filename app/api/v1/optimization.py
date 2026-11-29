# -*- coding: utf-8 -*-
"""Optimization Engine and Resource Response REST API Endpoints (F04/F05)."""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Body, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.common import UnifiedResponse, PaginatedData
from app.schemas.optimization import (
    RouteOptimizationRequest,
    RouteOptimizationResult,
    ResourceAllocationRequest,
    ResourceAllocationResult,
    FullOptimizationRequest,
    FullOptimizationRunResponse,
)
from app.schemas.entities import DispatchPlanResponse, OptimizationRunResponse
from app.models.schema import Scenario, FleetVehicle, LogisticsOrder, Facility, OptimizationRun, DispatchPlan
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.milp_resource_allocator import MilpResourceAllocator
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.optimization.street_routing_service import fetch_street_route_geometry

router = APIRouter(prefix="", tags=["Optimization Engine & Resource Response (F04/F05)"])


@router.post("/optimize/dispatch", response_model=UnifiedResponse[RouteOptimizationResult])
def optimize_dispatch_routes(
    payload: RouteOptimizationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Thực thi giải thuật Google OR-Tools VRPTW-F né ngập, điều phối tuyến xe và khung thời gian."""
    scenario = db.query(Scenario).filter(Scenario.id == payload.scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy kịch bản với ID '{payload.scenario_id}'.")

    vehicles = db.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == scenario.dataset_version_id).all()
    orders = db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == scenario.dataset_version_id).all()

    solver = VrptwFloodSolver(db)
    result = solver.solve(vehicles, orders, scenario, payload)
    return UnifiedResponse[RouteOptimizationResult](
        data=result,
        message=f"Giải thuật VRPTW-F hoàn tất: Trạng thái '{result.solver_status}', điều phối {result.total_vehicles_assigned} phương tiện.",
    )


@router.post("/optimize/resources", response_model=UnifiedResponse[ResourceAllocationResult])
def optimize_warehouse_resources(
    payload: ResourceAllocationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """Thực thi giải thuật quy hoạch tuyến tính SCIP MILP EROE tối ưu hóa phân bổ máy bơm và nhân lực."""
    scenario = db.query(Scenario).filter(Scenario.id == payload.scenario_id).first()
    if not scenario:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy kịch bản với ID '{payload.scenario_id}'.")

    facilities = db.query(Facility).filter(Facility.dataset_version_id == scenario.dataset_version_id).all()

    allocator = MilpResourceAllocator(db)
    result = allocator.solve(facilities, scenario, payload)
    return UnifiedResponse[ResourceAllocationResult](
        data=result,
        message=f"Giải thuật MILP hoàn tất: Triển khai {result.total_pumps_deployed} máy bơm, NEB đạt {result.total_net_economic_benefit_vnd:,} VNĐ.",
    )


@router.post("/optimize/full-run", response_model=UnifiedResponse[FullOptimizationRunResponse])
def run_full_coordinated_optimization(
    payload: FullOptimizationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """Điều phối toàn diện: VRPTW-F + MILP EROE + Hạch toán Economic Ledger + Lưu trữ kế hoạch điều vận."""
    orchestrator = OptimizationOrchestrator(db)
    try:
        response = orchestrator.run_full_optimization(payload, persist_to_db=True)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    from app.services.realtime_event_bus import event_bus
    event_bus.publish("SCENARIO_UPDATED", {"scenario_id": payload.scenario_id, "source": "FULL_OPTIMIZATION"})
    return UnifiedResponse[FullOptimizationRunResponse](
        data=response,
        message=f"Điều phối tối ưu hóa toàn diện hoàn tất: NEB đạt {response.financial_ledger.net_economic_benefit_vnd:,} VNĐ, ROI {response.financial_ledger.roi_multiplier}.",
    )


@router.post("/emergency/hold-and-protect", response_model=UnifiedResponse[FullOptimizationRunResponse])
def trigger_emergency_hold_and_protect(
    scenario_id: str = Query(..., description="ID kịch bản khẩn cấp"),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.EMERGENCY)),
):
    """Kích hoạt khẩn cấp giao thức phòng vệ cực đoan Hold & Protect khi lũ lụt chia cắt giao thông hoàn toàn."""
    orchestrator = OptimizationOrchestrator(db)
    forced_req = FullOptimizationRequest(
        scenario_id=scenario_id,
        route_params=RouteOptimizationRequest(
            scenario_id=scenario_id,
            force_contingency=True,
        ),
    )
    try:
        response = orchestrator.run_full_optimization(forced_req, persist_to_db=True)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return UnifiedResponse[FullOptimizationRunResponse](
        data=response,
        message="GIAO THỨC PHÒNG VỆ KHẨN CẤP HOLD & PROTECT ĐÃ KÍCH HOẠT THÀNH CÔNG: Đã khóa đội xe, tập trung bơm và miễn phạt SLA.",
    )


@router.get("/dispatch/plans/{run_id}", response_model=UnifiedResponse[List[DispatchPlanResponse]])
def get_dispatch_plans_by_run(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Truy vấn các kế hoạch lộ trình xuất bến của từng phương tiện theo mã phiên tối ưu hóa."""
    plans = db.query(DispatchPlan).filter(DispatchPlan.run_id == run_id).all()
    items = [DispatchPlanResponse.model_validate(p) for p in plans]
    return UnifiedResponse[List[DispatchPlanResponse]](
        data=items,
        message=f"Lấy thành công {len(items)} kế hoạch điều vận.",
    )


@router.get("/optimize/runs", response_model=UnifiedResponse[PaginatedData[OptimizationRunResponse]])
def list_optimization_runs(
    scenario_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Lấy lịch sử các phiên chạy tối ưu hóa."""
    query = db.query(OptimizationRun)
    if scenario_id:
        query = query.filter(OptimizationRun.scenario_id == scenario_id)
    total = query.count()
    total_pages = max(1, (total + page_size - 1) // page_size)
    runs = query.order_by(OptimizationRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = [OptimizationRunResponse.model_validate(r) for r in runs]
    paginated = PaginatedData[OptimizationRunResponse](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[OptimizationRunResponse]](
        data=paginated,
        message=f"Lấy thành công {len(items)} phiên chạy tối ưu hóa.",
    )


@router.post("/optimize/street-route", summary="Lấy hình học mặt đường thật (OSRM) cho các tuyến điều phối")
def get_real_street_routes(
    payload: Dict[str, Any] = Body(...),
):
    """
    Nhận danh sách tuyến: {"routes": [{"vehicle_id": "...", "points": [[lat, lng], ...]}]}
    Trả về hình học bám mặt đường thật (qua OSRM có cache + fallback an toàn khi offline).
    """
    routes_in = payload.get("routes") or []
    results: Dict[str, Dict[str, Any]] = {}
    for item in routes_in[:16]:
        vid = str(item.get("vehicle_id") or "")
        pts = item.get("points") or []
        if not vid or len(pts) < 2:
            continue
        results[vid] = fetch_street_route_geometry(pts)
    return UnifiedResponse[Dict[str, Any]](
        data=results,
        message=f"Đã tổng hợp hình học mặt đường cho {len(results)} tuyến xe.",
    )
