# -*- coding: utf-8 -*-
"""API Router for Scenario Builder (F07)."""

from typing import Optional, List
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.common import UnifiedResponse, PaginatedData
from app.schemas.scenario import (
    ScenarioPresetItem,
    ScenarioCreateRequest,
    ScenarioUpdateRequest,
    ScenarioResponse,
    ScenarioExecutionResult,
    ScenarioComparisonRequest,
    ScenarioComparisonResponse,
)
from app.services.scenario_service import ScenarioService

router = APIRouter(prefix="/scenarios", tags=["F07 - Scenario Builder"])


@router.get(
    "/presets",
    response_model=UnifiedResponse[List[ScenarioPresetItem]],
    status_code=status.HTTP_200_OK,
    summary="Lấy danh mục các kịch bản mẫu cài đặt sẵn (Demo nhanh 3 phút)",
)
def get_scenario_presets_endpoint():
    """Trả về 3 kịch bản khí tượng thủy văn chuẩn hóa định cấu hình sẵn."""
    service = ScenarioService(None)
    presets = service.get_presets()
    return UnifiedResponse[List[ScenarioPresetItem]](
        data=presets,
        message=f"Tải thành công {len(presets)} kịch bản mẫu cài đặt sẵn.",
    )


@router.post(
    "",
    response_model=UnifiedResponse[ScenarioResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo hoặc nhân bản kịch bản mô phỏng What-If",
)
def create_scenario_endpoint(
    req: ScenarioCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """Tạo mới hoặc nhân bản kịch bản mô phỏng với tham số mưa, triều, trần ngân sách."""
    service = ScenarioService(db)
    try:
        created = service.create_scenario(req)
        return UnifiedResponse[ScenarioResponse](
            data=created,
            message=f"Đã tạo thành công kịch bản mô phỏng '{created.name}'.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.get(
    "",
    response_model=UnifiedResponse[PaginatedData[ScenarioResponse]],
    status_code=status.HTTP_200_OK,
    summary="Danh sách các kịch bản mô phỏng What-If",
)
def list_scenarios_endpoint(
    page: int = Query(1, ge=1, description="Số trang"),
    page_size: int = Query(20, ge=1, le=100, description="Kích thước trang"),
    db: Session = Depends(get_db),
):
    """Lấy danh sách kịch bản What-If kèm kết quả tính toán tài chính và giải thuật gần nhất."""
    service = ScenarioService(db)
    skip = (page - 1) * page_size
    items, total = service.list_scenarios(skip=skip, limit=page_size)
    total_pages = max(1, (total + page_size - 1) // page_size)
    paginated = PaginatedData[ScenarioResponse](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[ScenarioResponse]](
        data=paginated,
        message=f"Tải thành công {len(items)} kịch bản.",
    )


@router.get(
    "/{scenario_id}",
    response_model=UnifiedResponse[ScenarioResponse],
    status_code=status.HTTP_200_OK,
    summary="Chi tiết một kịch bản mô phỏng What-If",
)
def get_scenario_endpoint(
    scenario_id: str,
    db: Session = Depends(get_db),
):
    """Lấy chi tiết kịch bản theo ID."""
    service = ScenarioService(db)
    try:
        sc = service.get_scenario(scenario_id)
        return UnifiedResponse[ScenarioResponse](
            data=sc,
            message="Tải thông tin kịch bản thành công.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put(
    "/{scenario_id}",
    response_model=UnifiedResponse[ScenarioResponse],
    status_code=status.HTTP_200_OK,
    summary="Cập nhật tham số kịch bản",
)
def update_scenario_endpoint(
    scenario_id: str,
    req: ScenarioUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """Cập nhật các tham số thủy văn hoặc ngân sách của kịch bản."""
    service = ScenarioService(db)
    try:
        updated = service.update_scenario(scenario_id, req)
        return UnifiedResponse[ScenarioResponse](
            data=updated,
            message=f"Đã cập nhật thành công kịch bản '{updated.name}'.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.delete(
    "/{scenario_id}",
    response_model=UnifiedResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Xóa kịch bản mô phỏng",
)
def delete_scenario_endpoint(
    scenario_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Xóa kịch bản và các dự báo, đợt tối ưu liên kết."""
    service = ScenarioService(db)
    success = service.delete_scenario(scenario_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy kịch bản với ID '{scenario_id}'.")
    return UnifiedResponse[dict](
        data={"scenario_id": scenario_id, "deleted": True},
        message="Đã xóa kịch bản thành công.",
    )


@router.post(
    "/{scenario_id}/execute",
    response_model=UnifiedResponse[ScenarioExecutionResult],
    status_code=status.HTTP_200_OK,
    summary="Thực thi mô phỏng toàn trình cho kịch bản",
)
def execute_scenario_endpoint(
    scenario_id: str,
    preferred_provider: str = Query("synthetic", description="Nhà cung cấp dự báo ngập (synthetic, rule_based, lightgbm)"),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """
    Kích hoạt mô phỏng toàn trình:
    1. Nowcasting dự báo ngập lụt động.
    2. Google OR-Tools VRPTW-F né ngập và SCIP MILP phân bổ máy bơm.
    3. Hạch toán tổn thất TEEL, Avoided Loss, NEB, ROI và ghi sổ cái tài chính.
    """
    service = ScenarioService(db)
    try:
        result = service.execute_scenario(scenario_id, preferred_provider=preferred_provider)
        from app.services.realtime_event_bus import event_bus
        event_bus.publish("SCENARIO_UPDATED", {"scenario_id": scenario_id, "provider": preferred_provider})
        return UnifiedResponse[ScenarioExecutionResult](
            data=result,
            message="Mô phỏng toàn trình kịch bản hoàn tất thành công.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/compare",
    response_model=UnifiedResponse[ScenarioComparisonResponse],
    status_code=status.HTTP_200_OK,
    summary="So sánh song song nhiều kịch bản (What-If Matrix)",
)
def compare_scenarios_endpoint(
    req: ScenarioComparisonRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """
    So sánh song song từ 2 đến 10 kịch bản trên cùng hệ thống chỉ số:
    Baseline TEEL, Optimized TEEL, Avoided Loss, Chi phí can thiệp, Lợi ích kinh tế ròng (NEB), ROI và Tỷ lệ tiết kiệm ròng.
    """
    service = ScenarioService(db)
    try:
        comparison = service.compare_scenarios(req)
        return UnifiedResponse[ScenarioComparisonResponse](
            data=comparison,
            message=f"So sánh thành công {len(comparison.compared_scenarios)} kịch bản.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
