# -*- coding: utf-8 -*-
"""API Router for Governance, Approvals, Audit Logs, and Dashboard Metrics (Phase 8)."""

from typing import Optional, List
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.common import UnifiedResponse, PaginatedData
from app.schemas.governance import (
    ApprovalAction,
    ApprovalStatus,
    PlanApprovalRequest,
    PlanApprovalResponse,
    AuditLogEntry,
    DashboardMetricsResponse,
)
from app.services.governance_service import GovernanceService
from app.services.realtime_event_bus import event_bus

router = APIRouter(tags=["F08 - Governance, Approvals & Command Dashboard"])


@router.get(
    "/dashboard/metrics",
    response_model=UnifiedResponse[DashboardMetricsResponse],
    status_code=status.HTTP_200_OK,
    summary="Lấy toàn bộ chỉ số KPI thời gian thực cho Bảng Chỉ Huy (Dashboard)",
)
def get_dashboard_metrics_endpoint(
    scenario_id: Optional[str] = Query(default=None, description="Mã kịch bản cụ thể cần hiển thị KPI (mặc định: kịch bản mới nhất)"),
    dataset_version_id: Optional[str] = Query(default=None, description="Mã phiên bản bộ dữ liệu để tự động tải đúng kịch bản & cụm kho bãi của bộ dữ liệu đó"),
    db: Session = Depends(get_db),
):
    """
    Tổng hợp dữ liệu thời gian thực từ toàn bộ các cỗ máy tính toán:
    - Rủi ro ngập lụt Nowcasting.
    - Thiệt hại kinh tế vi mô TEEL (Baseline vs Optimized) và Lợi ích ròng NEB.
    - Tình trạng đội xe và nguy cơ thủy kích.
    - Đơn hàng và tỷ lệ tuân thủ cam kết SLA.
    - Kế hoạch điều phối và trạng thái phê duyệt Human-in-the-Loop.
    """
    service = GovernanceService(db)
    metrics = service.get_dashboard_summary(scenario_id=scenario_id, dataset_version_id=dataset_version_id)
    return UnifiedResponse[DashboardMetricsResponse](
        data=metrics,
        message="Tải thành công các chỉ số chỉ huy điều hành.",
    )


@router.post(
    "/optimize/approve",
    response_model=UnifiedResponse[PlanApprovalResponse],
    status_code=status.HTTP_200_OK,
    summary="Phê duyệt phương án điều phối tối ưu (Human-in-the-Loop)",
)
def approve_optimization_plan_endpoint(
    req: PlanApprovalRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """Trưởng ca điều phối hoặc CFO phê duyệt phương án điều vận và chi tiêu ngân sách can thiệp."""
    service = GovernanceService(db)
    req.action = ApprovalAction.APPROVE
    try:
        user_name = getattr(current_user, "username", "admin")
        result = service.process_approval(req, user_id=user_name)
        event_bus.publish(
            "SCENARIO_UPDATED",
            {
                "source": "GOVERNANCE_APPROVAL",
                "run_id": result.run_id,
                "approval_status": result.approval_status.value,
                "approved_by": result.approved_by,
                "approval_notes": result.approval_notes,
            },
        )
        return UnifiedResponse[PlanApprovalResponse](
            data=result,
            message="Đã phê duyệt phương án & đồng bộ sang Cổng Doanh nghiệp thành công.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/optimize/reject",
    response_model=UnifiedResponse[PlanApprovalResponse],
    status_code=status.HTTP_200_OK,
    summary="Từ chối phương án điều phối, yêu cầu điều chỉnh ràng buộc",
)
def reject_optimization_plan_endpoint(
    req: PlanApprovalRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO)),
):
    """Từ chối phương án điều phối do không phù hợp điều kiện thực địa, ghi rõ lý do vào sổ kiểm toán."""
    service = GovernanceService(db)
    req.action = ApprovalAction.REJECT
    try:
        user_name = getattr(current_user, "username", "admin")
        result = service.process_approval(req, user_id=user_name)
        event_bus.publish(
            "SCENARIO_UPDATED",
            {
                "source": "GOVERNANCE_APPROVAL",
                "run_id": result.run_id,
                "approval_status": result.approval_status.value,
                "approved_by": result.approved_by,
                "approval_notes": result.approval_notes,
            },
        )
        return UnifiedResponse[PlanApprovalResponse](
            data=result,
            message="Đã từ chối phương án điều phối.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/optimize/execute-plan",
    response_model=UnifiedResponse[PlanApprovalResponse],
    status_code=status.HTTP_200_OK,
    summary="Kích hoạt triển khai phương án đã phê duyệt vào thực địa",
)
def execute_optimization_plan_endpoint(
    req: PlanApprovalRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER)),
):
    """Kích hoạt xuất lệnh điều xe và điều động máy bơm sau khi đã được phê duyệt."""
    service = GovernanceService(db)
    req.action = ApprovalAction.EXECUTE
    try:
        user_name = getattr(current_user, "username", "admin")
        result = service.process_approval(req, user_id=user_name)
        event_bus.publish(
            "SCENARIO_UPDATED",
            {
                "source": "GOVERNANCE_APPROVAL",
                "run_id": result.run_id,
                "approval_status": result.approval_status.value,
                "approved_by": result.approved_by,
                "approval_notes": result.approval_notes,
            },
        )
        return UnifiedResponse[PlanApprovalResponse](
            data=result,
            message="Đã kích hoạt triển khai thực địa & phát lệnh tới Cổng Doanh nghiệp thành công.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/audit/logs",
    response_model=UnifiedResponse[PaginatedData[AuditLogEntry]],
    status_code=status.HTTP_200_OK,
    summary="Xem nhật ký kiểm toán bất biến (Audit Trail)",
)
def get_audit_logs_endpoint(
    action_type: Optional[str] = Query(None, description="Lọc theo loại hành động"),
    page: int = Query(1, ge=1, description="Số trang"),
    page_size: int = Query(20, ge=1, le=100, description="Kích thước trang"),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.DISPATCHER, UserRole.CFO, UserRole.WH_MGR, UserRole.EMERGENCY)),
):
    """Truy xuất nhật ký kiểm toán ghi nhận mọi quyết định Human-in-the-Loop và thay đổi trạng thái."""
    service = GovernanceService(db)
    skip = (page - 1) * page_size
    items, total = service.get_audit_logs(skip=skip, limit=page_size, action_type=action_type)
    total_pages = max(1, (total + page_size - 1) // page_size)
    paginated = PaginatedData[AuditLogEntry](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[AuditLogEntry]](
        data=paginated,
        message=f"Tải thành công {len(items)} bản ghi kiểm toán.",
    )
