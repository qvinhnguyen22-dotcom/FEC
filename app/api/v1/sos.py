# -*- coding: utf-8 -*-
"""API Router for F08: Field SOS Mobile Portal & AI Rescue Command Center."""

import os
import socket
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.config import settings
from app.core.database import get_db
from app.schemas.auth import UserRole
from app.schemas.sos import (
    SosAiPlanResponse,
    SosDashboardResponse,
    SosDispatchConfirmRequest,
    SosIncidentCategory,
    SosIncidentItem,
    SosJsonCreateRequest,
    SosResolveRequest,
)
from app.services.rescue.sos_rescue_service import SosRescueService

router = APIRouter(prefix="/sos", tags=["F08 - Field SOS & AI Rescue Command"])

ALLOWED_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".webm"}
MAX_SOS_MEDIA_BYTES = 15 * 1024 * 1024  # 15 MB


def _detect_lan_ip() -> str:
    """Detect active Wi-Fi / LAN IPv4 address so phone QR scans connect to laptop instead of 127.0.0.1."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip and not hostname_ip.startswith("127."):
            return hostname_ip
    except Exception:
        pass
    return "127.0.0.1"


@router.get(
    "/presets",
    summary="Danh sách tọa độ điểm nóng theo 5 Cụm và địa chỉ mạng LAN cho cổng di động /sos",
)
def get_sos_presets(
    request: Request,
    db: Session = Depends(get_db),
):
    service = SosRescueService(db)
    lan_ip = _detect_lan_ip()
    fwd_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
    fwd_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    host_only = fwd_host.split(":")[0].lower()
    if host_only and host_only not in ("127.0.0.1", "localhost", "0.0.0.0"):
        recommended_url = f"{fwd_proto}://{fwd_host}/sos"
    else:
        port = request.url.port or 8000
        recommended_url = f"http://{lan_ip}:{port}/sos"
    return {
        "status": "SUCCESS",
        "lan_ip": lan_ip,
        "recommended_mobile_url": recommended_url,
        "presets": service.get_cluster_presets(),
    }


@router.post(
    "/report",
    status_code=status.HTTP_201_CREATED,
    summary="Người dân / Công nhân / Tài xế gửi tín hiệu SOS thực địa (hỗ trợ cả Multipart đính kèm ảnh/video và JSON)",
)
async def submit_sos_report(
    request: Request,
    db: Session = Depends(get_db),
):
    content_type = (request.headers.get("content-type") or "").lower()
    media_url: Optional[str] = None

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        upload = form.get("media_file")
        if upload is not None and getattr(upload, "filename", None):
            ext = os.path.splitext(upload.filename)[1].lower()
            if ext not in ALLOWED_MEDIA_EXTS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Định dạng tệp đính kèm '{ext}' không hỗ trợ. Chỉ nhận ảnh (.jpg, .png, .webp) hoặc video ngắn (.mp4, .mov, .webm).",
                )
            raw_bytes = await upload.read()
            if len(raw_bytes) > MAX_SOS_MEDIA_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Dung lượng ảnh/video vượt quá giới hạn 15MB.",
                )
            if raw_bytes:
                sos_dir = os.path.join(settings.UPLOAD_DIR, "sos")
                os.makedirs(sos_dir, exist_ok=True)
                safe_name = f"sos_{uuid.uuid4().hex[:12]}{ext}"
                full_path = os.path.join(sos_dir, safe_name)
                with open(full_path, "wb") as f:
                    f.write(raw_bytes)
                media_url = f"/uploads/sos/{safe_name}"

        raw_vuln = str(form.get("has_vulnerable", "false")).strip().lower()
        has_vuln = raw_vuln in ("1", "true", "yes", "on")
        cat_str = str(form.get("incident_category", SosIncidentCategory.CITIZEN_RESCUE.value)).strip()
        try:
            category = SosIncidentCategory(cat_str)
        except ValueError:
            category = SosIncidentCategory.CITIZEN_RESCUE

        try:
            payload = SosJsonCreateRequest(
                reporter_name=str(form.get("reporter_name") or "Người dân vùng ngập"),
                reporter_phone=str(form.get("reporter_phone") or "0900000000"),
                lat=float(form.get("lat")),
                lng=float(form.get("lng")),
                incident_category=category,
                address_hint=str(form.get("address_hint") or "") or None,
                people_count=int(form.get("people_count") or 1),
                has_vulnerable=has_vuln,
                reported_depth_cm=float(form.get("reported_depth_cm") or 35.0),
                description=str(form.get("description") or ""),
                dataset_version_id=str(form.get("dataset_version_id") or "") or None,
                media_url=media_url,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Thông tin SOS chưa hợp lệ: {exc}",
            )
    else:
        body = await request.json()
        payload = SosJsonCreateRequest(**body)

    service = SosRescueService(db)
    item = service.create_sos_report(payload)
    return {
        "status": "SUCCESS",
        "message": f"Đã tiếp nhận tín hiệu khẩn cấp {item.incident_code}. Trung tâm cứu hộ đang xử lý!",
        "data": item,
    }


@router.get(
    "/track/{incident_id}",
    summary="Người gửi SOS theo dõi trạng thái đội cứu hộ thời gian thực trên điện thoại",
)
def track_sos_incident(
    incident_id: str,
    db: Session = Depends(get_db),
):
    service = SosRescueService(db)
    try:
        item = service.get_incident_tracking(incident_id)
        return {"status": "SUCCESS", "data": item}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get(
    "/dashboard",
    response_model=SosDashboardResponse,
    summary="Dữ liệu Trung tâm Cứu hộ Khẩn cấp (F08) trên Dashboard",
)
def get_sos_dashboard_feed(
    dataset_version_id: Optional[str] = Query(default=None),
    scenario_id: Optional[str] = Query(default=None),
    scope: str = Query(default="cluster", description="'all' (toàn hệ thống) hoặc 'cluster' (chỉ cụm đang mở)"),
    db: Session = Depends(get_db),
):
    service = SosRescueService(db)
    return service.get_dashboard_summary(
        dataset_version_id=dataset_version_id,
        scenario_id=scenario_id,
        scope=scope,
    )


@router.post(
    "/ai-suggest",
    response_model=SosAiPlanResponse,
    summary="AI Rescue Engine (OR-Tools MILP) đề xuất phân bổ tối ưu đội cứu hộ cho hàng đợi SOS",
)
def suggest_ai_rescue_plan(
    dataset_version_id: Optional[str] = Query(default=None),
    scenario_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN, UserRole.DISPATCHER)),
):
    service = SosRescueService(db)
    return service.suggest_optimal_assignments(
        dataset_version_id=dataset_version_id,
        scenario_id=scenario_id,
    )


@router.post(
    "/{incident_id}/dispatch",
    summary="Nhân viên cứu hộ (ROLE_EMERGENCY / ROLE_ADMIN) xác nhận điều động đội cứu hộ (Human-in-the-Loop)",
)
def dispatch_rescue_team(
    incident_id: str,
    req: SosDispatchConfirmRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    service = SosRescueService(db)
    actor = getattr(current_user, "username", "emergency_op")
    try:
        item: SosIncidentItem = service.confirm_dispatch(incident_id, req, actor)
        return {
            "status": "SUCCESS",
            "message": f"Đã điều động đội cứu hộ từ {item.assigned_station_name} tới {item.incident_code} (ETA {item.eta_minutes} phút).",
            "data": item,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/{incident_id}/resolve",
    summary="Hoàn tất ứng cứu hiện trường và giải phóng quân số đội cứu hộ về trạm",
)
def resolve_rescue_incident(
    incident_id: str,
    req: SosResolveRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    service = SosRescueService(db)
    actor = getattr(current_user, "username", "emergency_op")
    try:
        item = service.resolve_incident(incident_id, req.resolution_note, actor)
        return {
            "status": "SUCCESS",
            "message": f"Đã xác nhận ứng cứu an toàn hồ sơ {item.incident_code}. Đội cứu hộ đã sẵn sàng cho nhiệm vụ tiếp theo.",
            "data": item,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
