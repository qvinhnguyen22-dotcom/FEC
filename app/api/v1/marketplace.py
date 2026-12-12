# -*- coding: utf-8 -*-
"""
API Router for FEC 3.0 Grab-Style Rescue Marketplace, Subscriptions & Live Messaging (/api/v1/marketplace).
"""

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import (
    enforce_command_center_access,
    enforce_tenant_access,
    get_current_user,
    get_current_user_from_header_or_query,
    get_optional_current_user,
)
from app.core.database import get_db
from app.core.exceptions import UnauthorizedException
from app.models.schema import User
from app.schemas.auth import UserRole
from app.schemas.business import (
    ChatMessageCreateRequest,
    ConversationStatusUpdateRequest,
    EnterpriseExceptionAiProposeRequest,
    EnterpriseExceptionResolveRequest,
    MembershipUpgradeRequest,
    RescueQuoteRequest,
    RescueQuoteResponse,
)
from app.schemas.sos import SosJsonCreateRequest
from app.services.business.economic_report_builder import EconomicReportBuilder
from app.services.business.enterprise_portal_service import EnterprisePortalService
from app.services.business.messaging_service import HybridMessagingService
from app.services.business.rescue_pricing_engine import RescuePricingEngine
from app.services.business.tier_policy_engine import (
    CONSUMER_TIER_SPECS,
    ENTERPRISE_TIER_SPECS,
    TierPolicyEngine,
)
from app.services.rescue.sos_rescue_service import SosRescueService

router = APIRouter(prefix="/marketplace", tags=["FEC 3.0 - Grab-for-Rescue Marketplace & Revenue Ledger"])


@router.get(
    "/tiers",
    summary="Danh mục bảng giá & đặc quyền gói thuê bao PLUS / PRO / ULTRA (B2C & B2B)",
)
def get_tier_catalog():
    return {
        "status": "SUCCESS",
        "consumer_tiers": CONSUMER_TIER_SPECS,
        "enterprise_tiers": ENTERPRISE_TIER_SPECS,
    }


@router.get(
    "/membership",
    summary="Tra cứu gói thành viên FEC Rescue Pass của Người dân / Tài xế theo SĐT",
)
def get_consumer_membership(
    phone: str = Query(default="0901234567"),
    db: Session = Depends(get_db),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    mem = TierPolicyEngine.get_or_create_consumer_membership(db, phone)
    spec = TierPolicyEngine.get_consumer_spec(mem.tier)
    return {
        "status": "SUCCESS",
        "membership": {
            "phone_number": mem.phone_number,
            "member_name": mem.member_name,
            "vehicle_subtype": mem.vehicle_subtype,
            "tier": mem.tier,
            "monthly_fee_vnd": mem.monthly_fee_vnd,
            "vouchers_remaining": mem.vouchers_remaining,
            "sponsor_tenant_id": mem.sponsor_tenant_id,
            "spec": spec,
        },
        "catalog": CONSUMER_TIER_SPECS,
    }


@router.post(
    "/membership/upgrade",
    summary="Người dùng nâng cấp gói FREE / PLUS / PRO / ULTRA giống ứng dụng GrabUnlimited",
)
def upgrade_consumer_membership(
    req: MembershipUpgradeRequest,
    db: Session = Depends(get_db),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    mem = TierPolicyEngine.get_or_create_consumer_membership(db, req.phone_number, req.member_name)
    spec = TierPolicyEngine.get_consumer_spec(req.target_tier.value)

    mem.member_name = req.member_name.strip() or mem.member_name
    mem.vehicle_subtype = req.vehicle_subtype.strip().upper() or mem.vehicle_subtype
    mem.tier = req.target_tier.value
    mem.monthly_fee_vnd = int(spec["monthly_fee_vnd"])
    if req.target_tier.value == "ULTRA":
        mem.vouchers_remaining = max(int(mem.vouchers_remaining or 0), 2)
    elif req.target_tier.value != "ULTRA":
        mem.vouchers_remaining = 0
    mem.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(mem)

    return {
        "status": "SUCCESS",
        "message": f"Chúc mừng! Bạn đã kích hoạt gói {spec['name']} ({mem.monthly_fee_vnd:,}đ/tháng).",
        "membership": {
            "phone_number": mem.phone_number,
            "member_name": mem.member_name,
            "vehicle_subtype": mem.vehicle_subtype,
            "tier": mem.tier,
            "monthly_fee_vnd": mem.monthly_fee_vnd,
            "vouchers_remaining": mem.vouchers_remaining,
            "spec": spec,
        },
    }


@router.post(
    "/rescue/quote",
    response_model=RescueQuoteResponse,
    summary="Tính báo giá trực tiếp & ETA lộ trình né ngập trước khi đặt cứu hộ (Grab-Style Quote)",
)
def calculate_rescue_quote(
    req: RescueQuoteRequest,
    db: Session = Depends(get_db),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    engine = RescuePricingEngine(db)
    return engine.calculate_quote(req)


@router.post(
    "/rescue/book",
    status_code=status.HTTP_201_CREATED,
    summary="Đặt chuyến cứu hộ khẩn cấp / công nghiệp B2B với hạch toán hoa hồng tự động",
)
def book_rescue_order(
    req: SosJsonCreateRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    if req.tenant_id:
        enforce_tenant_access(req.tenant_id, current_user)
    service = SosRescueService(db)
    item = service.create_sos_report(req)
    return {
        "status": "SUCCESS",
        "message": f"Đã đặt chuyến cứu hộ #{item.incident_code} thành công!",
        "incident": item,
    }


@router.get(
    "/revenue-ledger",
    summary="Sổ cái Kinh tế Nền tảng & % Hoa hồng thu từ Trung tâm Cứu hộ (Cho trang /dashboard)",
)
def get_platform_revenue_ledger(
    dataset_version_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    engine = RescuePricingEngine(db)
    return engine.get_platform_revenue_ledger(dataset_version_id=dataset_version_id)


@router.get(
    "/messages",
    summary="Tải luồng tin nhắn trực tuyến giữa Doanh nghiệp / Người dân và Hệ thống Chỉ huy",
)
def list_platform_messages(
    channel_type: Optional[str] = None,
    tenant_id: Optional[str] = None,
    incident_code: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=250),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    if current_user is None:
        # Unauthenticated citizen may ONLY read messages scoped to an explicit SOS incident_code
        if not (incident_code and incident_code.strip() and not tenant_id):
            raise UnauthorizedException("Yêu cầu xác thực Bearer Token để đọc luồng tin nhắn B2B/Hệ thống.")
    elif current_user.role == UserRole.ENTERPRISE.value and current_user.tenant_id:
        if tenant_id:
            enforce_tenant_access(tenant_id, current_user)
        elif not incident_code:
            tenant_id = current_user.tenant_id
    svc = HybridMessagingService(db)
    return {
        "status": "SUCCESS",
        "messages": svc.list_messages(
            channel_type=channel_type,
            tenant_id=tenant_id,
            incident_code=incident_code,
            limit=limit,
        ),
    }


@router.post(
    "/messages",
    status_code=status.HTTP_201_CREATED,
    summary="Gửi tin nhắn 2 chiều trực tiếp giữa Doanh nghiệp / Người dân và Trung tâm Chỉ huy",
)
def post_platform_message(
    req: ChatMessageCreateRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    EnterprisePortalService(db).ensure_ecosystem_seeded()
    is_citizen_sos_chat = (
        not req.tenant_id
        and bool(req.incident_code and req.incident_code.strip())
        and (req.channel_type or "").upper() != "ENTERPRISE_COMMAND"
    )
    if req.tenant_id:
        enforce_tenant_access(req.tenant_id, current_user)
    elif not is_citizen_sos_chat:
        enforce_command_center_access(current_user)
    svc = HybridMessagingService(db)
    return svc.send_message(req)


@router.post(
    "/threads/{tenant_id}/mark-read",
    summary="Trung tâm Chỉ huy đánh dấu đã đọc toàn bộ tin nhắn trong hội thoại của 1 Doanh nghiệp",
)
def mark_enterprise_thread_read(
    tenant_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    svc = EnterprisePortalService(db)
    return svc.mark_thread_read(tenant_id)


@router.patch(
    "/threads/{tenant_id}/status",
    summary="Cập nhật trạng thái hội thoại CRM của Doanh nghiệp (OPEN / IN_PROGRESS / RESOLVED)",
)
def update_enterprise_thread_status(
    tenant_id: str,
    req: ConversationStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    svc = EnterprisePortalService(db)
    return svc.update_conversation_status(tenant_id, req.status)


@router.get(
    "/exceptions",
    summary="Trung tâm Chỉ huy xem danh sách toàn bộ Sự cố Ngoại lệ từ các Doanh nghiệp gửi về",
)
def list_all_enterprise_exceptions(
    status_filter: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == UserRole.ENTERPRISE.value and current_user.tenant_id:
        if tenant_id:
            enforce_tenant_access(tenant_id, current_user)
        else:
            tenant_id = current_user.tenant_id
    svc = EnterprisePortalService(db)
    items = svc.list_exceptions(tenant_id=tenant_id, status_filter=status_filter)
    open_cnt = sum(1 for x in items if x["status"] in ("OPEN", "AI_PROPOSED"))
    return {
        "status": "SUCCESS",
        "open_count": open_cnt,
        "exceptions": items,
    }


@router.post(
    "/exceptions/{exception_id}/ai-propose",
    summary="Nhờ Trợ lý AI FEC cập nhật thông số hiện trường của Ngoại lệ & lập Bản đề xuất điều phối mới chờ Chỉ huy duyệt",
)
def ai_propose_enterprise_exception(
    exception_id: str,
    req: Optional[EnterpriseExceptionAiProposeRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    svc = EnterprisePortalService(db)
    instr = req.commander_instruction if req else None
    return svc.ai_analyze_and_propose_exception(exception_id, commander_instruction=instr)


@router.post(
    "/exceptions/{exception_id}/resolve",
    summary="Trung tâm Chỉ huy xử lý Sự cố Ngoại lệ, chi viện máy bơm & tự động tái điều phối cho Doanh nghiệp",
)
def resolve_enterprise_exception(
    exception_id: str,
    req: EnterpriseExceptionResolveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    svc = EnterprisePortalService(db)
    return svc.resolve_exception(exception_id, req)


@router.get(
    "/consolidated-report",
    summary="Trung tâm Chỉ huy xuất Báo cáo Kinh tế Vĩ mô Tổng hợp TẤT CẢ Doanh nghiệp & Sàn Cứu hộ",
)
def export_consolidated_command_report(
    format: str = Query(default="html", description="html hoặc csv"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_header_or_query),
):
    enforce_command_center_access(current_user)
    builder = EconomicReportBuilder(db)
    if format.lower() == "csv":
        csv_data = builder.export_consolidated_command_csv()
        return Response(
            content=csv_data.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=fec_macro_consolidated_all_enterprises.csv"},
        )
    return HTMLResponse(
        content=builder.export_consolidated_command_html(),
        headers={
            "Content-Security-Policy": "default-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )
