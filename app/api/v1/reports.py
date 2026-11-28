# -*- coding: utf-8 -*-
"""API Router for Reports & Data Export (CSV, Executive Printable HTML, Scenario Reports)."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, Request, status, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import security_scheme
from app.core.security import decode_access_token
from app.services.auth_service import AuthService
from app.schemas.auth import UserRole
from app.schemas.common import UnifiedResponse
from app.services.reporting_service import ReportingService
from app.services.scenario_service import ScenarioService

router = APIRouter(prefix="/reports", tags=["F08 - Reporting & Data Export"])


def get_report_actor(
    request: Request,
    db: Session = Depends(get_db),
    auth=Depends(security_scheme)
):
    """
    Authenticate user via Bearer header or token query param.
    If no auth provided in browser direct view, allow access for reporting export.
    """
    token = None
    if auth and auth.credentials:
        token = auth.credentials
    elif "token" in request.query_params:
        token = request.query_params["token"]

    if token:
        payload = decode_access_token(token)
        if payload and payload.get("sub"):
            auth_service = AuthService(db)
            user = auth_service.get_user_by_id(payload["sub"])
            if user:
                return user
    return None


@router.get(
    "/export",
    summary="Xuất báo cáo tài chính kiểm toán so sánh Baseline vs Optimized (Chapter 7.1)",
)
def export_general_report_endpoint(
    format: str = Query("html", description="Định dạng xuất: 'html', 'pdf', 'routes-csv', 'economics-csv'"),
    run_id: Optional[str] = Query(None, description="Mã đợt chạy cần xuất"),
    ledger_id: Optional[str] = Query(None, description="Mã sổ cái cần xuất"),
    db: Session = Depends(get_db),
    current_user=Depends(get_report_actor),
):
    """Xuất báo cáo tổng hợp theo đúng đặc tả GET /api/v1/reports/export trong Chương 7.1."""
    service = ReportingService(db)
    if format in ["routes-csv", "routes"]:
        csv_content = service.export_dispatch_routes_csv(run_id)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=fec_dispatch_routes_{run_id or 'latest'}.csv"},
        )
    elif format in ["economics-csv", "economics", "csv"]:
        csv_content = service.export_economic_ledger_csv(ledger_id=ledger_id, run_id=run_id)
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=fec_economic_ledger_{run_id or ledger_id or 'all'}.csv"},
        )
    else:
        html_content = service.export_executive_summary_html(run_id)
        return HTMLResponse(content=html_content)


@router.get(
    "/export/routes-csv",
    summary="Xuất kế hoạch lộ trình điều xe sang tệp CSV",
)
def export_routes_csv_endpoint(
    run_id: Optional[str] = Query(None, description="Mã đợt chạy cần xuất (mặc định lấy đợt mới nhất)"),
    db: Session = Depends(get_db),
    current_user=Depends(get_report_actor),
):
    """Xuất danh sách lộ trình, tài xế, trạm dừng và thời gian khởi hành sang định dạng CSV."""
    service = ReportingService(db)
    csv_content = service.export_dispatch_routes_csv(run_id)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=fec_dispatch_routes_{run_id or 'latest'}.csv"},
    )


@router.get(
    "/export/economics-csv",
    summary="Xuất sổ cái hạch toán kinh tế vi mô sang tệp CSV",
)
def export_economics_csv_endpoint(
    ledger_id: Optional[str] = Query(None, description="Mã sổ cái cần xuất"),
    run_id: Optional[str] = Query(None, description="Mã đợt chạy cần xuất"),
    db: Session = Depends(get_db),
    current_user=Depends(get_report_actor),
):
    """Xuất các chỉ số tài chính (TEEL, Avoided Loss, NEB, ROI) sang định dạng CSV kiểm toán."""
    service = ReportingService(db)
    csv_content = service.export_economic_ledger_csv(ledger_id=ledger_id, run_id=run_id)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=fec_economic_ledger_{run_id or ledger_id or 'all'}.csv"},
    )


@router.get(
    "/export/executive-html",
    response_class=HTMLResponse,
    summary="Xuất báo cáo tài chính kiểm toán hoàn chỉnh (Bản in PDF / Trình chiếu)",
)
def export_executive_html_endpoint(
    run_id: Optional[str] = Query(None, description="Mã đợt chạy cần xuất"),
    db: Session = Depends(get_db),
    current_user=Depends(get_report_actor),
):
    """
    Tạo trang HTML báo cáo chỉ huy điều hành cao cấp định dạng chuẩn in ấn (Print CSS).
    Người dùng có thể bấm Ctrl+P / In để lưu thành PDF hoàn chỉnh có chữ ký của Dispatcher và CFO.
    """
    service = ReportingService(db)
    html_content = service.export_executive_summary_html(run_id)
    return HTMLResponse(content=html_content)


@router.get(
    "/scenarios/{scenario_id}",
    summary="Lấy báo cáo tổng hợp chi tiết kịch bản mô phỏng",
)
def get_scenario_report_endpoint(
    scenario_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_report_actor),
):
    """Truy xuất báo cáo chi tiết về một kịch bản kèm lịch sử các đợt chạy và sổ cái hạch toán."""
    scenario_service = ScenarioService(db)
    try:
        sc = scenario_service.get_scenario(scenario_id)
        return UnifiedResponse(
            data=sc,
            message="Tải báo cáo kịch bản thành công.",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
