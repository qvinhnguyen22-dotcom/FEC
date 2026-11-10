# -*- coding: utf-8 -*-
"""Logistics Orders Management REST API Endpoints (F04/F03 Operations)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.orders import (
    LogisticsOrderCreate,
    LogisticsOrderUpdate,
    LogisticsOrderResponse,
    OrdersBatchSummary,
    OrderStatus,
    OrderPriority,
)
from app.schemas.common import UnifiedResponse, PaginatedData
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["Logistics Orders"])


@router.get("", response_model=UnifiedResponse[PaginatedData[LogisticsOrderResponse]])
def list_orders(
    dataset_version_id: Optional[str] = Query(None, description="Lọc theo phiên bản dataset"),
    status: Optional[OrderStatus] = Query(None, description="Lọc theo trạng thái đơn hàng"),
    priority: Optional[OrderPriority] = Query(None, description="Lọc theo mức độ ưu tiên"),
    page: int = Query(1, ge=1, description="Số thứ tự trang"),
    page_size: int = Query(50, ge=1, le=200, description="Kích thước trang"),
    db: Session = Depends(get_db),
):
    """Lấy danh sách đơn hàng vận chuyển kèm bộ lọc và phân trang."""
    service = OrderService(db)
    skip = (page - 1) * page_size
    orders = service.get_orders(
        dataset_version_id=dataset_version_id,
        status=status,
        priority=priority,
        skip=skip,
        limit=page_size,
    )
    total = len(orders)
    total_pages = max(1, (total + page_size - 1) // page_size)
    items = [LogisticsOrderResponse.model_validate(o) for o in orders]
    paginated = PaginatedData[LogisticsOrderResponse](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[LogisticsOrderResponse]](
        data=paginated,
        message=f"Lấy thành công {len(items)} đơn hàng.",
    )


@router.get("/summary", response_model=UnifiedResponse[OrdersBatchSummary])
def get_orders_summary(
    dataset_version_id: Optional[str] = Query(None, description="Lọc theo phiên bản dataset"),
    db: Session = Depends(get_db),
):
    """Tổng hợp rủi ro đơn hàng, tổng giá trị doanh thu và phạt SLA tiềm tàng."""
    service = OrderService(db)
    summary = service.get_orders_summary(dataset_version_id)
    return UnifiedResponse[OrdersBatchSummary](
        data=summary,
        message="Tổng hợp thông tin đơn hàng thành công.",
    )


@router.get("/{order_id}", response_model=UnifiedResponse[LogisticsOrderResponse])
def get_order_detail(
    order_id: str,
    db: Session = Depends(get_db),
):
    """Truy vấn thông tin chi tiết một đơn hàng theo ID."""
    service = OrderService(db)
    order = service.get_order_by_id(order_id)
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đơn hàng với ID '{order_id}'.",
        )
    return UnifiedResponse[LogisticsOrderResponse](
        data=LogisticsOrderResponse.model_validate(order),
        message="Lấy thông tin đơn hàng thành công.",
    )


@router.post("", response_model=UnifiedResponse[LogisticsOrderResponse], status_code=status.HTTP_201_CREATED)
def create_order(
    payload: LogisticsOrderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Tạo mới đơn hàng (Ẩn danh mã khách hàng theo Nghị định 13/2023)."""
    service = OrderService(db)
    order = service.create_order(payload)
    return UnifiedResponse[LogisticsOrderResponse](
        data=LogisticsOrderResponse.model_validate(order),
        message="Tạo mới đơn hàng thành công.",
    )


@router.put("/{order_id}", response_model=UnifiedResponse[LogisticsOrderResponse])
def update_order(
    order_id: str,
    payload: LogisticsOrderUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Cập nhật trạng thái đơn hàng hoặc thông số cam kết SLA."""
    service = OrderService(db)
    updated = service.update_order(order_id, payload)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đơn hàng với ID '{order_id}'.",
        )
    return UnifiedResponse[LogisticsOrderResponse](
        data=LogisticsOrderResponse.model_validate(updated),
        message="Cập nhật đơn hàng thành công.",
    )


@router.delete("/{order_id}", response_model=UnifiedResponse[dict])
def delete_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_role([UserRole.ADMIN])),
):
    """Xóa đơn hàng khỏi hệ thống."""
    service = OrderService(db)
    success = service.delete_order(order_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đơn hàng với ID '{order_id}'.",
        )
    return UnifiedResponse[dict](
        data={"deleted_id": order_id},
        message="Xóa đơn hàng thành công.",
    )
