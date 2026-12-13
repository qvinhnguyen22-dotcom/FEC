# -*- coding: utf-8 -*-
"""
API Router for FEC 3.0 Unified Enterprise & Factory Portal (/api/v1/enterprise).
"""

import io
from typing import Any, Optional
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy.orm import Session

from app.api.dependencies import (
    enforce_command_center_access,
    enforce_tenant_access,
    get_current_user,
    get_current_user_from_header_or_query,
)
from app.core.database import get_db
from app.core.exceptions import EntityNotFoundException, ValidationException
from app.models.schema import EnterpriseTenant, Facility, FleetVehicle, LogisticsOrder, User
from app.schemas.auth import UserRole
from app.schemas.business import (
    EnterpriseAssetIngestRequest,
    EnterpriseCreateRequest,
    EnterpriseExceptionCreateRequest,
    EnterpriseOptimizeRequest,
    EnterprisePumpDispatchRequest,
    EnterpriseTierUpgradeRequest,
)
from app.services.business.economic_report_builder import EconomicReportBuilder
from app.services.business.enterprise_portal_service import EnterprisePortalService
from app.services.business.scale_demo_service import ScaleDemoService
from app.services.business.tier_policy_engine import TierPolicyEngine
from app.services.data_profiler import DataProfilerService
from app.services.dataset_service import anonymize_customer, anonymize_plate

router = APIRouter(prefix="/enterprise", tags=["FEC 3.0 - Enterprise & Factory SaaS"])


@router.get(
    "/tenants",
    summary="Danh sách các Doanh nghiệp & Nhà máy cùng Thống kê Tổng hợp Data Center",
)
def list_enterprise_tenants(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = EnterprisePortalService(db)
    only_tid = (
        current_user.tenant_id
        if (current_user.role == UserRole.ENTERPRISE.value and current_user.tenant_id)
        else None
    )
    return service.list_tenants_and_datacenter_summary(only_tenant_id=only_tid)


@router.get(
    "/me/workspace",
    summary="Tải không gian điều hành của chính Doanh nghiệp đang đăng nhập (cô lập theo JWT)",
)
def get_my_enterprise_workspace(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.tenant_id:
        raise ValidationException("Tài khoản hiện tại không gắn với một Doanh nghiệp cụ thể.")
    service = EnterprisePortalService(db)
    return service.get_tenant_workspace(current_user.tenant_id)


@router.post(
    "/tenants",
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký mới Doanh nghiệp Logistics / Nhà máy sản xuất vào hệ sinh thái FEC 3.0",
)
def create_enterprise_tenant(
    req: EnterpriseCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    service = EnterprisePortalService(db)
    return service.create_tenant(req)


@router.get(
    "/tenants/{tenant_id}/workspace",
    summary="Không gian điều hành hợp nhất riêng biệt của 1 Doanh nghiệp / Nhà máy",
)
def get_enterprise_workspace(
    tenant_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.get_tenant_workspace(tenant_id)


@router.get(
    "/workspace/default",
    summary="Tải không gian điều hành Doanh nghiệp mặc định khi mở trang /enterprise",
)
def get_default_enterprise_workspace(
    tenant_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == UserRole.ENTERPRISE.value and current_user.tenant_id:
        tenant_id = current_user.tenant_id
    elif tenant_id:
        enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.get_tenant_workspace(tenant_id)


@router.post(
    "/tenants/{tenant_id}/upgrade-tier",
    summary="Nâng cấp gói PLUS / PRO / ULTRA và cấu hình Chia sẻ Máy bơm Liên Nhà máy (Mutual-Aid)",
)
def upgrade_enterprise_tier(
    tenant_id: str,
    req: EnterpriseTierUpgradeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.upgrade_tenant_tier(tenant_id, req)


@router.post(
    "/tenants/{tenant_id}/ingest-assets",
    status_code=status.HTTP_201_CREATED,
    summary="Nạp nhanh Kho hàng / Nhà máy / Đội xe / Đơn hàng và đồng bộ lên Data Center chung",
)
def ingest_enterprise_assets(
    tenant_id: str,
    req: EnterpriseAssetIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.ingest_quick_assets(tenant_id, req)


@router.post(
    "/tenants/{tenant_id}/upload-file",
    status_code=status.HTTP_201_CREATED,
    summary="Doanh nghiệp tải tệp Excel/CSV kho hàng & đội xe trực tiếp lên Data Center tổng hợp",
)
async def upload_enterprise_excel_or_csv(
    tenant_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    tenant = db.get(EnterpriseTenant, tenant_id)
    if not tenant:
        raise EntityNotFoundException("EnterpriseTenant", tenant_id)
    if not file.filename:
        raise ValidationException("Vui lòng chọn tệp Excel (.xlsx) hoặc CSV (.csv) hợp lệ.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise ValidationException("Tệp tải lên đang rỗng.")

    # Record official SHA-256 ImportBatch in Data Center so /datacenter displays full audit trail
    profiler = DataProfilerService(db)
    batch = profiler.ingest_and_profile_file(
        filename=file.filename,
        content=raw_bytes,
        uploaded_by=tenant.tenant_code,
    )
    batch.tenant_id = tenant.id
    db.commit()

    # Parse facilities & fleet rows into this tenant's isolated workspace (respecting tier quotas)
    fname_lower = file.filename.lower()
    dfs = {}
    try:
        if fname_lower.endswith(".csv"):
            from app.services.data_profiler import parse_csv_to_named_dataframes
            for sname, sdf in parse_csv_to_named_dataframes(raw_bytes, default_sheet_name="sheet1").items():
                dfs[sname.lower()] = sdf
        else:
            xls = pd.ExcelFile(io.BytesIO(raw_bytes))
            for sname in xls.sheet_names:
                dfs[sname.lower()] = xls.parse(sname)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể đọc cấu trúc tệp: {exc}")

    added_fac = 0
    skipped_fac_quota = 0
    added_veh = 0
    skipped_veh_quota = 0
    added_ord = 0
    ver_id = tenant.dataset_version_id

    # Anchor coordinates to the tenant's own existing facilities (or cluster facilities) — never hardcode Q7 for other regions!
    existing_facs = db.query(Facility).filter(Facility.tenant_id == tenant.id).all()
    if not existing_facs and ver_id:
        existing_facs = db.query(Facility).filter(Facility.dataset_version_id == ver_id).all()
    anchor_lat = (
        round(sum(float(f.lat) for f in existing_facs) / len(existing_facs), 5)
        if existing_facs
        else 10.7415
    )
    anchor_lng = (
        round(sum(float(f.lng) for f in existing_facs) / len(existing_facs), 5)
        if existing_facs
        else 106.7230
    )
    if anchor_lat >= 15.0:
        default_dest_node = "NODE_DN_01"
    elif anchor_lng <= 106.1:
        default_dest_node = "NODE_CT_01"
    elif anchor_lng >= 106.76:
        default_dest_node = "NODE_TD_01"
    elif anchor_lng <= 106.65:
        default_dest_node = "NODE_BT_01"
    else:
        default_dest_node = "NODE_Q7_03"

    def _norm_col(col_name: Any) -> str:
        import re
        import unicodedata

        txt = str(col_name or "").replace("đ", "d").replace("Đ", "D")
        txt = unicodedata.normalize("NFD", txt)
        txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn").lower()
        return re.sub(r"[^a-z0-9]+", "_", txt).strip("_")

    def _pick_col(cols_map: dict, *candidates: str):
        for cand in candidates:
            if cand in cols_map:
                return cols_map[cand]
        return None

    def _map_facility_type(raw_val: Any) -> str:
        norm = _norm_col(raw_val)
        if any(k in norm for k in ("factory", "nha_may", "xuong")):
            return "FACTORY"
        if any(k in norm for k in ("port", "depot", "cang", "bai_cang", "icd")):
            return "PORT_DEPOT"
        if any(k in norm for k in ("warehouse", "kho")):
            return "WAREHOUSE"
        return str(raw_val).strip().upper() if raw_val else "WAREHOUSE"

    def _map_vehicle_type(raw_val: Any) -> str:
        norm = _norm_col(raw_val)
        if "van" in norm:
            return "VAN"
        if any(k in norm for k in ("heavy", "nang", "container")):
            return "HEAVY_TRUCK"
        if any(k in norm for k in ("medium", "trung")):
            return "MEDIUM_TRUCK"
        if any(k in norm for k in ("light", "nhe")):
            return "LIGHT_TRUCK"
        return str(raw_val).strip().upper() if raw_val else "LIGHT_TRUCK"

    for sname, df in dfs.items():
        if df is None or df.empty:
            continue
        cols_lower = {}
        for c in df.columns:
            cols_lower[str(c).strip().lower()] = c
            cols_lower.setdefault(_norm_col(c), c)

        # Detect Facility sheet (supports English + Vietnamese columns)
        if any(
            k in cols_lower
            for k in (
                "inventory_value_vnd",
                "gia_tri_ton_kho",
                "gia_tri_ton_kho_vnd",
                "facility_type",
                "loai_co_so",
                "ten_co_so_kho_xuong",
            )
        ):
            for _, row in df.head(6).iterrows():
                q_chk = TierPolicyEngine.check_enterprise_quota(db, tenant, add_facilities=1)
                if not q_chk["allowed"]:
                    skipped_fac_quota += 1
                    continue
                name_col = _pick_col(cols_lower, "name", "facility_name", "ten_co_so_kho_xuong", "ten_kho")
                lat_col = _pick_col(cols_lower, "lat", "latitude", "vi_do_lat", "vi_do")
                lng_col = _pick_col(cols_lower, "lng", "lon", "longitude", "kinh_do_lng", "kinh_do")
                inv_col = _pick_col(cols_lower, "inventory_value_vnd", "gia_tri_ton_kho_vnd", "gia_tri_ton_kho")
                dt_col = _pick_col(cols_lower, "hourly_downtime_loss_vnd", "thiet_hai_ngung_hoat_dong_gio_vnd")
                type_col = _pick_col(cols_lower, "facility_type", "loai_co_so")
                new_lat = float(row[lat_col]) if lat_col and pd.notna(row[lat_col]) else anchor_lat
                new_lng = float(row[lng_col]) if lng_col and pd.notna(row[lng_col]) else anchor_lng
                anchor_lat, anchor_lng = new_lat, new_lng
                db.add(
                    Facility(
                        dataset_version_id=ver_id,
                        tenant_id=tenant.id,
                        name=str(row[name_col]) if name_col else f"Kho {tenant.tenant_code}",
                        facility_type=_map_facility_type(row[type_col]) if type_col and pd.notna(row[type_col]) else "WAREHOUSE",
                        lat=new_lat,
                        lng=new_lng,
                        inventory_value_vnd=int(float(row[inv_col])) if inv_col and pd.notna(row[inv_col]) else 350000000,
                        hourly_downtime_loss_vnd=int(float(row[dt_col])) if dt_col and pd.notna(row[dt_col]) else 12000000,
                        fixed_pumps=1,
                        mobile_pumps_capacity=2,
                    )
                )
                db.flush()
                added_fac += 1

        # Detect Fleet sheet (supports English + Vietnamese columns)
        elif any(
            k in cols_lower
            for k in (
                "max_wading_depth_cm",
                "gioi_han_loi_nuoc_gam_xe_cm",
                "gioi_han_loi_nuoc_cm",
                "plate_no",
                "bien_so_xe",
                "bien_so",
                "max_payload_kg",
                "tai_trong_toi_da_kg",
            )
        ):
            for _, row in df.head(20).iterrows():
                q_chk = TierPolicyEngine.check_enterprise_quota(db, tenant, add_vehicles=1)
                if not q_chk["allowed"]:
                    skipped_veh_quota += 1
                    continue
                plate_col = _pick_col(cols_lower, "plate_no", "bien_so_xe", "bien_so", "vehicle_id")
                wade_col = _pick_col(cols_lower, "max_wading_depth_cm", "gioi_han_loi_nuoc_gam_xe_cm", "gioi_han_loi_nuoc_cm")
                pay_col = _pick_col(cols_lower, "max_payload_kg", "tai_trong_toi_da_kg", "tai_trong_kg")
                vtype_col = _pick_col(cols_lower, "vehicle_type", "loai_phuong_tien", "loai_xe")
                vlat_col = _pick_col(cols_lower, "current_lat", "lat", "vi_do_lat", "vi_do")
                vlng_col = _pick_col(cols_lower, "current_lng", "lng", "kinh_do_lng", "kinh_do")
                db.add(
                    FleetVehicle(
                        dataset_version_id=ver_id,
                        tenant_id=tenant.id,
                        plate_no_hash=anonymize_plate(str(row[plate_col]) if plate_col else f"{tenant.tenant_code}-{added_veh}"),
                        vehicle_type=_map_vehicle_type(row[vtype_col]) if vtype_col and pd.notna(row[vtype_col]) else "LIGHT_TRUCK",
                        max_payload_kg=float(row[pay_col]) if pay_col and pd.notna(row[pay_col]) else 1500.0,
                        capacity_volume_m3=8.5,
                        max_wading_depth_cm=float(row[wade_col]) if wade_col and pd.notna(row[wade_col]) else 35.0,
                        current_status="AVAILABLE",
                        current_lat=float(row[vlat_col]) if vlat_col and pd.notna(row[vlat_col]) else anchor_lat,
                        current_lng=float(row[vlng_col]) if vlng_col and pd.notna(row[vlng_col]) else anchor_lng,
                    )
                )
                db.flush()
                added_veh += 1

        # Detect Orders sheet (supports English + Vietnamese columns)
        elif any(
            k in cols_lower
            for k in (
                "order_value_vnd",
                "gia_tri_don_hang_vnd",
                "deadline_hour",
                "destination_node",
                "diem_giao_hang",
                "diem_giao",
            )
        ):
            for _, row in df.head(10).iterrows():
                dest_col = _pick_col(cols_lower, "destination_node", "diem_giao_hang", "diem_giao")
                val_col = _pick_col(cols_lower, "order_value_vnd", "gia_tri_don_hang_vnd")
                wt_col = _pick_col(cols_lower, "weight_kg", "khoi_luong_hang_kg", "khoi_luong_kg")
                lat_col = _pick_col(cols_lower, "delivery_lat", "vi_do_diem_giao_lat", "vi_do_lat", "lat")
                lng_col = _pick_col(cols_lower, "delivery_lng", "kinh_do_diem_giao_lng", "kinh_do_lng", "lng")
                db.add(
                    LogisticsOrder(
                        dataset_version_id=ver_id,
                        tenant_id=tenant.id,
                        destination_node=str(row[dest_col]) if dest_col and pd.notna(row[dest_col]) else default_dest_node,
                        customer_node_code=anonymize_customer(f"{tenant.tenant_code}_XLS_{added_ord}"),
                        order_value_vnd=int(float(row[val_col])) if val_col and pd.notna(row[val_col]) else 25000000,
                        deadline_hour=11.0,
                        sla_penalty_rate_vnd_per_hour=500000,
                        priority="HIGH",
                        delivery_lat=float(row[lat_col]) if lat_col and pd.notna(row[lat_col]) else round(anchor_lat + 0.004, 5),
                        delivery_lng=float(row[lng_col]) if lng_col and pd.notna(row[lng_col]) else round(anchor_lng + 0.003, 5),
                        weight_kg=float(row[wt_col]) if wt_col and pd.notna(row[wt_col]) else 220.0,
                        volume_m3=1.5,
                    )
                )
                added_ord += 1

    db.commit()
    service = EnterprisePortalService(db)
    service.sync_central_cluster_optimization(ver_id, reason_label=f"Tải tệp {file.filename} từ {tenant.company_name}")
    ws = service.get_tenant_workspace(tenant.id)
    quota_parts = []
    spec_cur = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
    if skipped_fac_quota > 0:
        quota_parts.append(f"{skipped_fac_quota} kho/xưởng vượt hạn mức tối đa ({spec_cur['max_facilities']} cơ sở)")
    if skipped_veh_quota > 0:
        quota_parts.append(f"{skipped_veh_quota} xe tải vượt hạn mức tối đa ({spec_cur['max_vehicles']} xe)")
    quota_note = (
        f" ⚠️ Đã chặn {' và '.join(quota_parts)} của gói {spec_cur['short_label']} — hãy nâng cấp lên ENTERPRISE PRO/ULTRA để mở rộng!"
        if quota_parts
        else ""
    )
    ws["quota_exceeded_warning"] = quota_note.strip() if quota_parts else None
    ws["skipped_fac_quota"] = skipped_fac_quota
    ws["skipped_veh_quota"] = skipped_veh_quota
    ws["ingest_message"] = (
        f"Đã kiểm định SHA-256 tệp '{file.filename}' (Mã lô: {batch.id[:8]}), nạp thêm "
        f"{added_fac} cơ sở, {added_veh} xe, {added_ord} đơn hàng vào Data Center và tự động cập nhật điều phối tại Trung tâm Chỉ huy!{quota_note}"
    )
    return ws


@router.get(
    "/test-packs",
    summary="Danh sách 10 bộ tệp Excel (.xlsx) dữ liệu test dành riêng cho 10 Doanh nghiệp",
)
def list_enterprise_test_packs():
    from app.services.business.demo_pack_generator import PACK_SPECS, ensure_enterprise_demo_packs_generated

    out_dir = ensure_enterprise_demo_packs_generated()
    return {
        "status": "SUCCESS",
        "directory": out_dir,
        "packs": [
            {
                "tenant_code": p["tenant_code"],
                "company_name": p["company_name"],
                "email": p["email"],
                "filename": p["filename"],
                "facilities_rows": len(p["facilities"]),
                "fleet_rows": len(p["fleet"]),
                "orders_rows": len(p["orders"]),
                "download_url": f"/api/v1/enterprise/test-packs/{p['filename']}/download",
            }
            for p in PACK_SPECS
        ],
    }


@router.get(
    "/test-packs/{filename}/download",
    summary="Tải xuống bộ tệp Excel (.xlsx) dữ liệu test của Doanh nghiệp để nạp thử",
)
def download_enterprise_test_pack(filename: str):
    import os
    from app.services.business.demo_pack_generator import ensure_enterprise_demo_packs_generated

    out_dir = ensure_enterprise_demo_packs_generated()
    safe_name = os.path.basename(filename)
    fpath = os.path.join(out_dir, safe_name)
    if not os.path.exists(fpath):
        raise EntityNotFoundException("EnterpriseTestPack", safe_name)
    return FileResponse(
        path=fpath,
        filename=safe_name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.post(
    "/tenants/{tenant_id}/optimize",
    summary="Đồng bộ kết quả tối ưu từ Trung tâm Chỉ huy xuống Doanh nghiệp",
)
def optimize_enterprise_operations(
    tenant_id: str,
    req: EnterpriseOptimizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return {
        "status": "SUCCESS",
        "optimization": service.run_tenant_optimization(tenant_id, req),
    }


@router.post(
    "/tenants/{tenant_id}/exceptions",
    status_code=status.HTTP_201_CREATED,
    summary="Doanh nghiệp gửi Báo cáo Sự cố Ngoại lệ thực địa về Trung tâm Chỉ huy xử lý",
)
def submit_enterprise_exception(
    tenant_id: str,
    req: EnterpriseExceptionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.create_exception(tenant_id, req)


@router.post(
    "/tenants/{tenant_id}/dispatch-pump-mission",
    status_code=status.HTTP_201_CREATED,
    summary="Doanh nghiệp (Gói PRO/ULTRA) tự kích hoạt lệnh xuất đội máy bơm lưu động tới kho/xưởng sang Cổng Đội Cứu Hộ (/rescue)",
)
def dispatch_enterprise_pump_mission_endpoint(
    tenant_id: str,
    req: EnterprisePumpDispatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_tenant_access(tenant_id, current_user)
    service = EnterprisePortalService(db)
    return service.dispatch_enterprise_pump_mission(
        tenant_id=tenant_id,
        facility_id=req.facility_id,
        pumps_requested=req.pumps_requested,
        reported_depth_cm=req.reported_depth_cm,
        note=req.note,
    )


@router.get(
    "/tenants/{tenant_id}/report",
    summary="Xuất Báo cáo Kinh tế Vi mô Độc lập riêng cho Doanh nghiệp đó (HTML/PDF hoặc CSV)",
)
def export_single_enterprise_economic_report(
    tenant_id: str,
    format: str = Query(default="html", description="html hoặc csv"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user_from_header_or_query),
):
    enforce_tenant_access(tenant_id, current_user)
    builder = EconomicReportBuilder(db)
    if format.lower() == "csv":
        csv_data = builder.export_enterprise_csv(tenant_id)
        return Response(
            content=csv_data.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=fec_enterprise_report_{tenant_id[:8]}.csv"},
        )
    return HTMLResponse(
        content=builder.export_enterprise_html(tenant_id),
        headers={
            "Content-Security-Policy": "default-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/scale-demo/overview",
    summary="Kiểm chứng quy mô hệ sinh thái thực (1.000 Users / 50 Doanh nghiệp) với tìm kiếm & phân trang SQL",
)
def get_ecosystem_scale_overview(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=5, le=50),
    search: str = Query(default=""),
    tier: str = Query(default=""),
    cluster_version_id: str = Query(default=""),
    user_page: int = Query(default=1, ge=1),
    user_page_size: int = Query(default=15, ge=5, le=50),
    user_search: str = Query(default=""),
    role: str = Query(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    return ScaleDemoService(db).get_scale_overview(
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        tier=tier,
        cluster_version_id=cluster_version_id,
        user_page=user_page,
        user_page_size=user_page_size,
        user_search=user_search,
    )


@router.post(
    "/scale-demo/activate",
    summary="Kích hoạt Scale Demo 50 Doanh nghiệp & 1.000 Users thực trong Database (< 0.5s)",
)
def activate_ecosystem_scale_demo(
    target_enterprises: int = Query(default=50, ge=10, le=100),
    target_users: int = Query(default=1000, ge=50, le=5000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    return ScaleDemoService(db).activate_scale_demo(
        target_enterprises=target_enterprises,
        target_users=target_users,
    )


@router.post(
    "/scale-demo/reset",
    summary="Thu gọn dữ liệu Scale Demo về lại 10 Doanh nghiệp chuẩn (an toàn 100%)",
)
def reset_ecosystem_scale_demo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_command_center_access(current_user)
    return ScaleDemoService(db).reset_scale_demo()
