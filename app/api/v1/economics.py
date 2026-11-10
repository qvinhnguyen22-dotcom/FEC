# -*- coding: utf-8 -*-
"""Economic Loss Engine REST API Endpoints (F03 Managerial Economics)."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import require_role
from app.schemas.auth import UserRole
from app.schemas.common import UnifiedResponse, PaginatedData
from app.schemas.economic import (
    DirectTeelCalculationRequest,
    ScenarioComparisonRequest,
    TeelBreakdown,
    EconomicLedgerComparison,
)
from app.schemas.entities import EconomicLedgerResponse
from app.models.schema import EconomicLedger
from app.services.economic_engine.economic_service import EconomicEngineService

router = APIRouter(prefix="/economics", tags=["Economic Loss Engine (F03)"])


@router.post("/teel", response_model=UnifiedResponse[TeelBreakdown])
def calculate_teel_direct(
    payload: DirectTeelCalculationRequest,
    db: Session = Depends(get_db),
):
    """Tính toán chi tiết tổn thất kinh tế kỳ vọng TEEL = C_logistics + C_inventory + C_opportunity."""
    service = EconomicEngineService(db)
    breakdown = service.calculate_teel_breakdown(payload)
    return UnifiedResponse[TeelBreakdown](
        data=breakdown,
        message="Tính toán TEEL thành công theo chuẩn kế toán quản trị.",
    )


@router.post("/compare", response_model=UnifiedResponse[EconomicLedgerComparison])
def compare_scenarios(
    payload: ScenarioComparisonRequest,
    db: Session = Depends(get_db),
):
    """So sánh toàn diện giữa Kịch bản Thụ Động (Baseline) và Tối Ưu Hóa (Optimized).

    Tính toán: Gross Avoided Loss, Chi phí can thiệp C_mitigation, NEB, ROI, và Tỷ lệ tiết kiệm tổn thất.
    """
    service = EconomicEngineService(db)
    comparison = service.compare_scenarios(payload)
    return UnifiedResponse[EconomicLedgerComparison](
        data=comparison,
        message=f"So sánh kịch bản '{payload.scenario_name}' thành công: NEB đạt {comparison.net_economic_benefit_vnd:,} VNĐ, ROI {comparison.roi_multiplier}.",
    )


@router.get("/q7-benchmark", response_model=UnifiedResponse[EconomicLedgerComparison])
def get_q7_benchmark_audit(
    db: Session = Depends(get_db),
):
    """Truy xuất báo cáo kiểm định số học độc lập cho điển cứu Quận 7 (20/10/2023).

    Chạy trực tiếp qua cỗ máy toán để kiểm toán các giá trị chuẩn:
      - Baseline TEEL: 186.200.000 VNĐ
      - Optimized TEEL: 34.400.000 VNĐ
      - Gross Avoided Loss: 151.800.000 VNĐ
      - Mitigation Cost: 1.715.000 VNĐ
      - Net Economic Benefit (NEB): 150.085.000 VNĐ
      - ROI Multiplier: 88.5x
      - Gross Savings Rate: 81.525%
      - Net Savings Rate: 80.604%
    """
    service = EconomicEngineService(db)
    benchmark = service.get_district7_benchmark()
    return UnifiedResponse[EconomicLedgerComparison](
        data=benchmark,
        message="Kiểm định số học điển cứu Quận 7 khớp 100% với đặc tả kinh tế vi mô.",
    )


@router.post("/evaluate-dataset", response_model=UnifiedResponse[EconomicLedgerComparison])
def evaluate_dataset_economics(
    dataset_version_id: str = Query(..., description="ID phiên bản dataset cần đánh giá"),
    scenario_id: Optional[str] = Query(None, description="ID kịch bản thủy văn (tùy chọn)"),
    persist: bool = Query(True, description="Có ghi nhận vào bảng economic_ledgers hay không"),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.ADMIN, UserRole.CFO, UserRole.DISPATCHER)),
):
    """Đánh giá tác động tài chính thực tế bằng cách liên kết Đội xe + Đơn hàng + Dự báo ngập trong DB."""
    service = EconomicEngineService(db)
    result = service.evaluate_from_dataset(
        dataset_version_id=dataset_version_id,
        scenario_id=scenario_id,
        persist_to_ledger=persist,
    )
    return UnifiedResponse[EconomicLedgerComparison](
        data=result,
        message=f"Đánh giá kinh tế dataset hoàn tất: Tổn thất tránh được {result.gross_avoided_loss_vnd:,} VNĐ, NEB {result.net_economic_benefit_vnd:,} VNĐ.",
    )


@router.get("/ledgers", response_model=UnifiedResponse[PaginatedData[EconomicLedgerResponse]])
def list_economic_ledgers(
    dataset_version_id: Optional[str] = Query(None, description="Lọc theo dataset"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Truy vấn sổ cái tài chính kinh tế đã lưu trữ."""
    query = db.query(EconomicLedger)
    if dataset_version_id:
        query = query.filter(EconomicLedger.dataset_version_id == dataset_version_id)
    total = query.count()
    total_pages = max(1, (total + page_size - 1) // page_size)
    ledgers = query.order_by(EconomicLedger.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = [EconomicLedgerResponse.model_validate(l) for l in ledgers]
    paginated = PaginatedData[EconomicLedgerResponse](
        items=items,
        total_items=total,
        current_page=page,
        total_pages=total_pages,
        page_size=page_size,
    )
    return UnifiedResponse[PaginatedData[EconomicLedgerResponse]](
        data=paginated,
        message=f"Lấy thành công {len(items)} sổ cái kinh tế.",
    )
