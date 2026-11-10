# -*- coding: utf-8 -*-
"""Fleet Management REST API Endpoints (F04/F05 Operations)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.fleet import (
    FleetVehicleCreate,
    FleetVehicleUpdate,
    FleetVehicleResponse,
    FleetSummary,
    VehicleStatus,
    VehicleType,
    WadingSafetyCheck,
)
from app.schemas.common import UnifiedResponse, PaginatedData
from app.services.fleet_service import FleetService

router = APIRouter(prefix="/fleet", tags=["Fleet Management"])


@router.get("", response_model=UnifiedResponse[PaginatedData[FleetVehicleResponse]])
def list_vehicles(
    dataset_version_id: Optional[str] = Query(None, description="Lọc theo phiên bản dataset"),
    status: Optional[VehicleStatus] = Query(None, description="Lọc theo trạng thái xe"),
    vehicle_type: Optional[VehicleType] = Query(None, description="Lọc theo loại xe"),
    page: int = Query(1, ge=1, description="Số thứ tự trang"),
    page_size: int = Query(50, ge=1, le=200, description="Kích thước trang"),
    db: Session = Depends(get_db),
):
    """Lấy danh sách đội xe vận tải kèm bộ lọc trạng thái và phân trang."""
    service = FleetService(db)
    skip = (page - 1) * page_size
    vehicles = service.get_vehicles(
        dataset_version_id=dataset_version_id,
        status=status,
        vehicle_type=vehicle_type,
        skip=skip,
        limit=page_size,
    )
    total = len(vehicles)
    total_pages = max(1, (total + page_size - 1) // page_size)
    items = [FleetVehicleResponse.model_validate(v) for v in vehicles]
    paginated = PaginatedData[FleetVehicleResponse](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[FleetVehicleResponse]](
        data=paginated,
        message=f"Lấy thành công {len(items)} phương tiện.",
    )


@router.get("/summary", response_model=UnifiedResponse[FleetSummary])
def get_fleet_summary(
    dataset_version_id: Optional[str] = Query(None, description="Lọc theo phiên bản dataset"),
    db: Session = Depends(get_db),
):
    """Tổng hợp chỉ số năng lực đội xe, tải trọng, thể tích và trạng thái khả dụng."""
    service = FleetService(db)
    summary = service.get_fleet_summary(dataset_version_id)
    return UnifiedResponse[FleetSummary](
        data=summary,
        message="Tổng hợp năng lực đội xe thành công.",
    )


@router.get("/{vehicle_id}", response_model=UnifiedResponse[FleetVehicleResponse])
def get_vehicle_detail(
    vehicle_id: str,
    db: Session = Depends(get_db),
):
    """Truy vấn thông tin chi tiết một phương tiện theo ID."""
    service = FleetService(db)
    vehicle = service.get_vehicle_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy phương tiện với ID '{vehicle_id}'.",
        )
    return UnifiedResponse[FleetVehicleResponse](
        data=FleetVehicleResponse.model_validate(vehicle),
        message="Lấy thông tin xe thành công.",
    )


@router.post("", response_model=UnifiedResponse[FleetVehicleResponse], status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: FleetVehicleCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Tạo mới phương tiện vào đội xe (Băm biển số bảo mật theo Nghị định 13/2023)."""
    service = FleetService(db)
    vehicle = service.create_vehicle(payload)
    return UnifiedResponse[FleetVehicleResponse](
        data=FleetVehicleResponse.model_validate(vehicle),
        message="Thêm phương tiện mới vào đội xe thành công.",
    )


@router.put("/{vehicle_id}", response_model=UnifiedResponse[FleetVehicleResponse])
def update_vehicle(
    vehicle_id: str,
    payload: FleetVehicleUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Cập nhật thông tin vận hành, vị trí hoặc trạng thái của xe."""
    service = FleetService(db)
    updated = service.update_vehicle(vehicle_id, payload)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy phương tiện với ID '{vehicle_id}'.",
        )
    return UnifiedResponse[FleetVehicleResponse](
        data=FleetVehicleResponse.model_validate(updated),
        message="Cập nhật thông tin phương tiện thành công.",
    )


@router.delete("/{vehicle_id}", response_model=UnifiedResponse[dict])
def delete_vehicle(
    vehicle_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_role([UserRole.ADMIN])),
):
    """Xóa phương tiện khỏi hệ thống."""
    service = FleetService(db)
    success = service.delete_vehicle(vehicle_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy phương tiện với ID '{vehicle_id}'.",
        )
    return UnifiedResponse[dict](
        data={"deleted_id": vehicle_id},
        message="Xóa phương tiện thành công.",
    )


@router.get("/{vehicle_id}/wading-check", response_model=UnifiedResponse[WadingSafetyCheck])
def check_wading_safety(
    vehicle_id: str,
    flood_depth_cm: float = Query(..., ge=0.0, le=150.0, description="Mực nước ngập cần kiểm tra (cm)"),
    db: Session = Depends(get_db),
):
    """Kiểm tra an toàn lội nước thực nghiệm theo độ sâu ngập và giới hạn phương tiện."""
    service = FleetService(db)
    result = service.check_wading_safety(vehicle_id, flood_depth_cm)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy phương tiện với ID '{vehicle_id}'.",
        )
    return UnifiedResponse[WadingSafetyCheck](
        data=result,
        message=f"Kiểm tra lội nước hoàn tất: Hành động khuyến nghị '{result.recommended_action}'.",
    )
