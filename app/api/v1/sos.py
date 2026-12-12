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
                requester_tier=str(form.get("requester_tier") or "") or None,
                vehicle_subtype=str(form.get("vehicle_subtype") or "CAR_OR_TRUCK"),
                tenant_id=str(form.get("tenant_id") or "") or None,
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


def _strip_vn_accents(text: str) -> str:
    """Normalize Vietnamese text by removing diacritics for accent-insensitive landmark matching."""
    import unicodedata

    nfd = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").lower()


@router.get(
    "/geocode",
    summary="Tìm kiếm địa chỉ / địa điểm cứu hộ tại Việt Nam (Mốc FEC không dấu + Photon OSM + Nominatim)",
)
def geocode_sos_location(
    q: str = Query(..., min_length=2, max_length=200),
    limit: int = Query(default=6, ge=1, le=10),
    db: Session = Depends(get_db),
):
    import httpx
    from sqlalchemy import select
    from app.models.schema import EmergencyStation, Facility

    query = q.strip()
    q_low = query.lower()
    q_norm = _strip_vn_accents(query)
    results = []
    seen = set()

    def _add_candidate(lat_v: float, lng_v: float, label: str, sublabel: str, source: str) -> None:
        key = (round(lat_v, 4), round(lng_v, 4))
        if key in seen:
            return
        seen.add(key)
        results.append(
            {
                "label": label,
                "sublabel": sublabel,
                "lat": float(lat_v),
                "lng": float(lng_v),
                "source": source,
            }
        )

    # 1. Fast local DB landmarks with accent-insensitive matching (instant offline)
    for fac in db.scalars(select(Facility)).all():
        fname = fac.name or ""
        if q_low in fname.lower() or (q_norm and q_norm in _strip_vn_accents(fname)):
            _add_candidate(
                float(fac.lat),
                float(fac.lng),
                fname,
                f"Cơ sở / KCN FEC • ({fac.lat:.4f}, {fac.lng:.4f})",
                "FEC_LANDMARK",
            )
    for st in db.scalars(select(EmergencyStation)).all():
        sname = st.name or ""
        if q_low in sname.lower() or (q_norm and q_norm in _strip_vn_accents(sname)):
            _add_candidate(
                float(st.lat),
                float(st.lng),
                sname,
                f"Trạm Cứu Hộ • ({st.lat:.4f}, {st.lng:.4f})",
                "FEC_STATION",
            )

    headers = {"User-Agent": "FEC-Flood-Economic-Commander/3.0 (rescue@fec.vn)"}

    # 2. Live Photon OSM Autocomplete (handles fuzzy/unaccented names, abbreviations like HCMUTE, malls, hospitals)
    if len(results) < limit:
        try:
            with httpx.Client(timeout=4.0, headers=headers) as client:
                p_resp = client.get(
                    "https://photon.komoot.io/api/",
                    params={
                        "q": query,
                        "limit": limit,
                        "bbox": "102.1,8.1,109.5,23.4",
                        "lat": 10.7769,
                        "lon": 106.7009,
                    },
                )
                if p_resp.status_code == 200:
                    for feat in p_resp.json().get("features", []):
                        coords = (feat.get("geometry") or {}).get("coordinates") or []
                        if len(coords) < 2:
                            continue
                        lng_v, lat_v = float(coords[0]), float(coords[1])
                        if not (8.0 <= lat_v <= 24.0 and 102.0 <= lng_v <= 110.0):
                            continue
                        props = feat.get("properties") or {}
                        street_line = " ".join(
                            p for p in [props.get("housenumber"), props.get("street")] if p
                        ).strip()
                        title = str(props.get("name") or street_line or query)
                        sub_parts = [
                            str(p)
                            for p in [
                                street_line if props.get("name") and street_line != props.get("name") else "",
                                props.get("district") or props.get("locality"),
                                props.get("city") or props.get("county") or props.get("state"),
                            ]
                            if p
                        ]
                        _add_candidate(
                            lat_v,
                            lng_v,
                            title,
                            ", ".join(sub_parts) or "Việt Nam",
                            "OSM_PHOTON",
                        )
        except Exception:
            pass

    # 3. Complementary Live OSM Nominatim Vietnam Search (house numbers & structured streets)
    if len(results) < limit:
        try:
            with httpx.Client(timeout=4.5, headers=headers) as client:
                resp = client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={
                        "q": query,
                        "format": "json",
                        "addressdetails": 1,
                        "countrycodes": "vn",
                        "accept-language": "vi",
                        "limit": limit,
                    },
                )
                if resp.status_code == 200:
                    for item in resp.json():
                        lat_v = float(item["lat"])
                        lng_v = float(item["lon"])
                        disp = str(item.get("display_name") or query)
                        parts = [p.strip() for p in disp.split(",") if p.strip()]
                        short_title = ", ".join(parts[:2]) if len(parts) >= 2 else disp
                        sub = ", ".join(parts[2:5]) if len(parts) > 2 else "Việt Nam"
                        _add_candidate(lat_v, lng_v, short_title, sub, "OSM_NOMINATIM")
        except Exception:
            pass

    return {"status": "SUCCESS", "query": query, "results": results[:limit]}


@router.get(
    "/reverse-geocode",
    summary="Dịch ngược tọa độ ghim bản đồ (lat, lng) thành địa chỉ tiếng Việt",
)
def reverse_geocode_sos_location(
    lat: float = Query(...),
    lng: float = Query(...),
    db: Session = Depends(get_db),
):
    import httpx
    from sqlalchemy import select
    from app.models.schema import Facility
    from app.services.flood_intelligence.hydrology_utils import haversine_km

    # 1. Try live OpenStreetMap Nominatim reverse geocoding
    try:
        with httpx.Client(timeout=4.0, headers={"User-Agent": "FEC-Flood-Economic-Commander/3.0 (rescue@fec.vn)"}) as client:
            resp = client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={
                    "lat": lat,
                    "lon": lng,
                    "format": "json",
                    "accept-language": "vi",
                    "zoom": 17,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                disp = str(data.get("display_name") or "").strip()
                if disp:
                    parts = [p.strip() for p in disp.split(",") if p.strip()]
                    clean_addr = ", ".join(parts[:4])
                    return {"status": "SUCCESS", "address": clean_addr, "source": "OSM_NOMINATIM"}
    except Exception:
        pass

    # 2. Deterministic offline fallback using nearest FEC facility
    best_name = f"Tọa độ ({lat:.5f}, {lng:.5f})"
    best_d = 999.0
    for fac in db.scalars(select(Facility)).all():
        d = haversine_km(lat, lng, float(fac.lat), float(fac.lng))
        if d < best_d:
            best_d = d
            best_name = f"Gần {fac.name} (~{d:.1f} km)"
    return {"status": "SUCCESS", "address": best_name, "source": "FEC_NEAREST_LANDMARK"}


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
