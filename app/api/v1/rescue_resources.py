# -*- coding: utf-8 -*-
"""
API Router for Dedicated Rescue Partner Tactical Feed & Resource Management (/api/v1/rescue).

Powers:
  - 4-Layer Rescue GIS Tactical Map (Flood LightGBM + SOS/B2B Missions + Stations/Mutual-Aid + Facilities)
  - Full RBAC CRUD & Excel/CSV upload for EmergencyStation resources (mobile pumps, tow trucks, response teams, workers)
  - Closed-loop synchronization back to Central Command (/dashboard MILP & F08) via SSE Event Bus.
"""

from __future__ import annotations

import io
import json
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_role
from app.core.database import get_db
from app.models.schema import (
    AuditLog,
    Dataset,
    DatasetVersion,
    EmergencyStation,
    EnterpriseTenant,
    Facility,
    FloodPrediction,
    RoadSegment,
    Scenario,
    SosIncident,
)
from app.schemas.auth import UserRole
from app.schemas.sos import SosStatus, SosUnitType
from app.services.flood_intelligence.hydrology_utils import (
    calculate_effective_flood_depth_cm,
    haversine_km,
)
from app.services.realtime_event_bus import event_bus
from app.services.rescue.sos_rescue_service import SosRescueService

router = APIRouter(prefix="/rescue", tags=["FEC 3.0 - Rescue Partner Resources & 4-Layer Tactical Feed"])


class RescueStationCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    lat: float = Field(..., ge=8.0, le=24.0)
    lng: float = Field(..., ge=102.0, le=110.5)
    dataset_version_id: Optional[str] = Field(default=None)
    station_kind: str = Field(default="PUBLIC_PARTNER", max_length=24)
    mobile_pumps_count: int = Field(default=3, ge=0, le=100)
    tow_trucks_count: int = Field(default=2, ge=0, le=100)
    response_teams_count: int = Field(default=4, ge=0, le=100)


class RescueStationUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    lat: Optional[float] = Field(default=None, ge=8.0, le=24.0)
    lng: Optional[float] = Field(default=None, ge=102.0, le=110.5)
    dataset_version_id: Optional[str] = Field(default=None)
    station_kind: Optional[str] = Field(default=None, max_length=24)
    mobile_pumps_count: Optional[int] = Field(default=None, ge=0, le=100)
    tow_trucks_count: Optional[int] = Field(default=None, ge=0, le=100)
    response_teams_count: Optional[int] = Field(default=None, ge=0, le=100)


def _list_ready_clusters(db: Session) -> List[Dict[str, Any]]:
    versions = list(
        db.scalars(
            select(DatasetVersion)
            .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
            .where(
                Dataset.readiness_status == "READY",
                DatasetVersion.version_no == Dataset.current_version_no,
            )
            .order_by(DatasetVersion.created_at.asc())
        ).all()
    )
    if not versions:
        versions = list(db.scalars(select(DatasetVersion)).all())
    out: List[Dict[str, Any]] = []
    for v in versions:
        ds = db.get(Dataset, v.dataset_id) if v.dataset_id else None
        out.append(
            {
                "dataset_version_id": v.id,
                "cluster_name": ds.name if ds else f"Cụm {v.id[:6]}",
            }
        )
    return out


def _resolve_nearest_cluster_version_id(
    db: Session,
    lat: float,
    lng: float,
    explicit_ver_id: Optional[str] = None,
) -> Optional[str]:
    if explicit_ver_id and db.get(DatasetVersion, explicit_ver_id):
        return explicit_ver_id
    clusters = _list_ready_clusters(db)
    best_vid: Optional[str] = clusters[0]["dataset_version_id"] if clusters else None
    best_dist = 1e9
    for c in clusters:
        vid = c["dataset_version_id"]
        facs = list(db.scalars(select(Facility).where(Facility.dataset_version_id == vid)).all())
        if not facs:
            continue
        c_lat = sum(float(f.lat) for f in facs) / len(facs)
        c_lng = sum(float(f.lng) for f in facs) / len(facs)
        d = haversine_km(lat, lng, c_lat, c_lng)
        if d < best_dist:
            best_dist = d
            best_vid = vid
    return best_vid


def _build_station_inventory_payload(
    db: Session,
    dataset_version_id: Optional[str] = None,
) -> Dict[str, Any]:
    stmt = select(EmergencyStation)
    if dataset_version_id:
        stmt = stmt.where(EmergencyStation.dataset_version_id == dataset_version_id)
    stations = list(db.scalars(stmt.order_by(EmergencyStation.name.asc())).all())

    clusters = _list_ready_clusters(db)
    cluster_name_map = {c["dataset_version_id"]: c["cluster_name"] for c in clusters}
    tenant_name_map = {t.id: t.company_name for t in db.scalars(select(EnterpriseTenant)).all()}

    dispatched = list(
        db.scalars(select(SosIncident).where(SosIncident.status == SosStatus.DISPATCHED.value)).all()
    )

    items: List[Dict[str, Any]] = []
    tot_pumps = busy_pumps = 0
    tot_tow = busy_tow = 0
    tot_teams = busy_teams = 0
    mutual_aid_cnt = 0

    for st in stations:
        t_busy = sum(
            1
            for inc in dispatched
            if inc.assigned_station_id == st.id and inc.assigned_unit_type == SosUnitType.RESPONSE_TEAM.value
        )
        w_busy = sum(
            1
            for inc in dispatched
            if inc.assigned_station_id == st.id and inc.assigned_unit_type == SosUnitType.TOW_TRUCK.value
        )
        p_busy = sum(
            1
            for inc in dispatched
            if inc.assigned_station_id == st.id and inc.assigned_unit_type == SosUnitType.MOBILE_PUMP.value
        )
        t_tot = int(st.response_teams_count or 0)
        w_tot = int(st.tow_trucks_count or 0)
        p_tot = int(st.mobile_pumps_count or 0)
        t_avail = max(0, t_tot - t_busy)
        w_avail = max(0, w_tot - w_busy)
        p_avail = max(0, p_tot - p_busy)

        tot_pumps += p_tot
        busy_pumps += p_busy
        tot_tow += w_tot
        busy_tow += w_busy
        tot_teams += t_tot
        busy_teams += t_busy
        if st.station_kind == "MUTUAL_AID_B2B":
            mutual_aid_cnt += 1

        items.append(
            {
                "station_id": st.id,
                "name": st.name,
                "lat": float(st.lat),
                "lng": float(st.lng),
                "dataset_version_id": st.dataset_version_id,
                "cluster_name": cluster_name_map.get(st.dataset_version_id or "", "Toàn hệ thống"),
                "station_kind": st.station_kind or "PUBLIC_PARTNER",
                "partner_tenant_id": st.partner_tenant_id,
                "partner_company_name": tenant_name_map.get(st.partner_tenant_id or ""),
                "response_teams_total": t_tot,
                "response_teams_busy": t_busy,
                "response_teams_available": t_avail,
                "tow_trucks_total": w_tot,
                "tow_trucks_busy": w_busy,
                "tow_trucks_available": w_avail,
                "mobile_pumps_total": p_tot,
                "mobile_pumps_busy": p_busy,
                "mobile_pumps_available": p_avail,
                "workers_total": t_tot * 4,
                "workers_available": t_avail * 4,
            }
        )

    pool_summary = {
        "stations_count": len(items),
        "mutual_aid_stations_count": mutual_aid_cnt,
        "mobile_pumps_total": tot_pumps,
        "mobile_pumps_busy": busy_pumps,
        "mobile_pumps_available": max(0, tot_pumps - busy_pumps),
        "tow_trucks_total": tot_tow,
        "tow_trucks_busy": busy_tow,
        "tow_trucks_available": max(0, tot_tow - busy_tow),
        "response_teams_total": tot_teams,
        "response_teams_busy": busy_teams,
        "response_teams_available": max(0, tot_teams - busy_teams),
        "workers_total": tot_teams * 4,
        "workers_available": max(0, tot_teams - busy_teams) * 4,
    }
    return {
        "stations": items,
        "pool_summary": pool_summary,
        "clusters": clusters,
    }


def _classify_mission_source(inc_dict: Dict[str, Any]) -> str:
    desc_txt = str(inc_dict.get("description") or "")
    if "[LỆNH CHỈ HUY" in desc_txt:
        return "COMMAND_PUMP_DISPATCH"
    if "[ULTRA TỰ ĐIỀU ĐỘNG" in desc_txt:
        return "ULTRA_PUMP_DISPATCH"
    if inc_dict.get("tenant_id") or "[B2B" in desc_txt:
        return "B2B_RESCUE_BOOKING"
    return "CITIZEN_SOS"


def _sync_cluster_and_broadcast(
    db: Session,
    dataset_version_id: Optional[str],
    reason_label: str,
    actor: str,
    station_id: Optional[str] = None,
) -> None:
    """Re-run Central Command cluster optimization (MILP + VRPTW) and broadcast realtime SSE updates."""
    if dataset_version_id:
        try:
            from app.services.business.enterprise_portal_service import EnterprisePortalService

            EnterprisePortalService(db).sync_central_cluster_optimization(
                dataset_version_id,
                reason_label=reason_label,
            )
        except Exception:
            pass
    event_bus.publish(
        "STATION_INVENTORY_UPDATED",
        {
            "dataset_version_id": dataset_version_id,
            "station_id": station_id,
            "reason": reason_label,
            "actor": actor,
        },
    )
    event_bus.publish(
        "SCENARIO_UPDATED",
        {
            "dataset_version_id": dataset_version_id,
            "reason": reason_label,
        },
    )


@router.get(
    "/stations",
    summary="Danh sách toàn bộ Trạm Cứu Hộ, máy bơm, xe kéo, đội xuồng, nhân lực & tổng pool sống của cụm",
)
def list_rescue_stations(
    dataset_version_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    inv = _build_station_inventory_payload(db, dataset_version_id=dataset_version_id)
    return {"status": "SUCCESS", **inv}


@router.get(
    "/tactical-feed",
    summary="Nguồn dữ liệu Bản đồ Tác chiến 4 lớp (Ngập LightGBM + SOS/B2B + Trạm/Mutual-Aid + Kho/Nhà máy) cho /rescue",
)
def get_rescue_tactical_feed(
    dataset_version_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    # 1. Active weather scenario synced from Central Command
    sc_stmt = select(Scenario).where(~Scenario.name.like("[ENT-%"))
    if dataset_version_id:
        sc_stmt = sc_stmt.where(Scenario.dataset_version_id == dataset_version_id)
    active_sc = (
        db.scalars(sc_stmt.order_by(desc(Scenario.created_at))).first()
        or db.scalars(select(Scenario).order_by(desc(Scenario.created_at))).first()
    )
    rain_mm = float(active_sc.rainfall_accum_3h_mm) if active_sc else 85.0
    tide_m = float(active_sc.peak_tide_level_m) if active_sc else 1.68
    sc_ver_id = dataset_version_id or (active_sc.dataset_version_id if active_sc else None)

    # 2. Live LightGBM flood road segments for the active scenario
    seg_stmt = select(RoadSegment)
    if sc_ver_id:
        seg_stmt = seg_stmt.where(RoadSegment.dataset_version_id == sc_ver_id)
    segments = list(db.scalars(seg_stmt).all())
    if not segments:
        segments = list(db.scalars(select(RoadSegment)).all())

    is_dry = rain_mm < 1.0 and tide_m <= 1.10
    pred_map: Dict[str, float] = {}
    if active_sc and not is_dry:
        for p in db.scalars(
            select(FloodPrediction).where(
                FloodPrediction.scenario_id == active_sc.id,
                FloodPrediction.horizon_min == 90,
            )
        ).all():
            pred_map[p.segment_id] = float(p.predicted_depth_cm)

    from app.services.flood_intelligence.flood_analyzer import NODE_COORDINATES

    flood_segments: List[Dict[str, Any]] = []
    for seg in segments:
        coords: List[List[float]] = []
        if seg.geom:
            try:
                g = json.loads(seg.geom)
                raw_c = g.get("coordinates", []) if isinstance(g, dict) else g
                coords = [[float(pt[1]), float(pt[0])] for pt in raw_c if len(pt) >= 2]
            except Exception:
                coords = []
        if not coords:
            fc = NODE_COORDINATES.get(seg.from_node)
            tc = NODE_COORDINATES.get(seg.to_node)
            if fc and tc:
                coords = [[float(fc[1]), float(fc[0])], [float(tc[1]), float(tc[0])]]
            else:
                coords = [[10.7420, 106.7210], [10.7480, 106.7290]]
        if is_dry:
            d_cm = 0.0
        else:
            d_cm = pred_map.get(seg.id)
            if d_cm is None:
                mid = coords[len(coords) // 2]
                d_cm = calculate_effective_flood_depth_cm(
                    rain_mm, tide_m, mid[0], mid[1], elevation_m=float(seg.elevation_m or 1.2)
                )
        sev = "CRITICAL" if d_cm >= 35.0 else ("WARNING" if d_cm >= 10.0 else "SAFE")
        flood_segments.append(
            {
                "id": seg.id,
                "road_name": seg.road_name or f"{seg.from_node} → {seg.to_node}",
                "depth_cm": round(float(d_cm), 1),
                "severity": sev,
                "latlngs": coords,
            }
        )

    # 3. Key Facilities (Warehouses / Factories / EPZ Hubs)
    tenant_name_map = {t.id: t.company_name for t in db.scalars(select(EnterpriseTenant)).all()}
    fac_stmt = select(Facility)
    if dataset_version_id:
        fac_stmt = fac_stmt.where(Facility.dataset_version_id == dataset_version_id)
    facilities_out: List[Dict[str, Any]] = []
    for fac in db.scalars(fac_stmt).all():
        f_depth = (
            0.0
            if is_dry
            else calculate_effective_flood_depth_cm(
                rain_mm,
                tide_m,
                float(fac.lat),
                float(fac.lng),
                elevation_m=1.15,
                ground_offset_cm=float(fac.ground_elevation_offset_cm or 0.0),
            )
        )
        facilities_out.append(
            {
                "id": fac.id,
                "name": fac.name,
                "facility_type": fac.facility_type,
                "lat": float(fac.lat),
                "lng": float(fac.lng),
                "tenant_id": fac.tenant_id,
                "company_name": tenant_name_map.get(fac.tenant_id or "", "Cơ sở hạ tầng Cụm"),
                "fixed_pumps": int(fac.fixed_pumps or 0),
                "mobile_pumps_capacity": int(fac.mobile_pumps_capacity or 0),
                "predicted_depth_cm": round(float(f_depth), 1),
                "dataset_version_id": fac.dataset_version_id,
            }
        )

    # 4. Stations Inventory + Pool Summary
    inv = _build_station_inventory_payload(db, dataset_version_id=dataset_version_id)

    # 5. Live SOS & B2B/Command Pump Missions
    sos_summary = SosRescueService(db).get_dashboard_summary(
        dataset_version_id=dataset_version_id,
        scenario_id=active_sc.id if active_sc else None,
        scope="cluster" if dataset_version_id else "all",
    )
    incidents_out: List[Dict[str, Any]] = []
    for inc in sos_summary.incidents:
        d = inc.model_dump()
        d["mission_source"] = _classify_mission_source(d)
        d["tenant_name"] = tenant_name_map.get(d.get("tenant_id") or "")
        incidents_out.append(d)

    return {
        "status": "SUCCESS",
        "active_scenario": {
            "id": active_sc.id if active_sc else None,
            "name": active_sc.name if active_sc else "Mặc định",
            "dataset_version_id": sc_ver_id,
            "rainfall_mm": round(rain_mm, 1),
            "tide_level_m": round(tide_m, 2),
            "peak_flood_hour": float(active_sc.peak_flood_hour) if active_sc else 17.0,
            "mitigation_budget_cap_vnd": int(active_sc.mitigation_budget_cap_vnd) if active_sc else 10000000,
        },
        "flood_segments": flood_segments,
        "facilities": facilities_out,
        "stations": inv["stations"],
        "pool_summary": inv["pool_summary"],
        "clusters": inv["clusters"],
        "incidents": incidents_out,
        "kpis": sos_summary.kpis,
    }


@router.post(
    "/stations",
    status_code=status.HTTP_201_CREATED,
    summary="Thêm mới Trạm Cứu Hộ / Đội máy bơm / Xe kéo trên /rescue và đồng bộ ngay về /dashboard",
)
def create_rescue_station(
    req: RescueStationCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    ver_id = _resolve_nearest_cluster_version_id(db, req.lat, req.lng, req.dataset_version_id)
    st = EmergencyStation(
        dataset_version_id=ver_id,
        station_kind=req.station_kind.strip().upper() or "PUBLIC_PARTNER",
        name=req.name.strip(),
        lat=round(float(req.lat), 6),
        lng=round(float(req.lng), 6),
        mobile_pumps_count=req.mobile_pumps_count,
        tow_trucks_count=req.tow_trucks_count,
        response_teams_count=req.response_teams_count,
    )
    db.add(st)
    actor = getattr(current_user, "username", "emergency_op")
    db.add(
        AuditLog(
            user_id=actor,
            action_type="RESCUE_STATION_CREATED",
            new_state_json=json.dumps(
                {
                    "name": st.name,
                    "mobile_pumps_count": st.mobile_pumps_count,
                    "tow_trucks_count": st.tow_trucks_count,
                    "response_teams_count": st.response_teams_count,
                    "dataset_version_id": ver_id,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(st)
    _sync_cluster_and_broadcast(
        db,
        ver_id,
        reason_label=f"Đội cứu hộ thêm trạm '{st.name}' (+{st.mobile_pumps_count} bơm, +{st.response_teams_count} đội)",
        actor=actor,
        station_id=st.id,
    )
    inv = _build_station_inventory_payload(db)
    created_item = next((x for x in inv["stations"] if x["station_id"] == st.id), None)
    return {
        "status": "SUCCESS",
        "message": f"Đã thêm trạm '{st.name}' và đồng bộ lực lượng lên Trung tâm Chỉ huy!",
        "station": created_item,
        "pool_summary": inv["pool_summary"],
    }


@router.patch(
    "/stations/{station_id}",
    summary="Cập nhật số lượng máy bơm, xe kéo, đội xuồng, vị trí Trạm Cứu Hộ và đồng bộ ngược lên /dashboard",
)
def update_rescue_station(
    station_id: str,
    req: RescueStationUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    st = db.get(EmergencyStation, station_id)
    if not st:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy trạm cứu hộ.")

    old_state = {
        "name": st.name,
        "lat": st.lat,
        "lng": st.lng,
        "mobile_pumps_count": st.mobile_pumps_count,
        "tow_trucks_count": st.tow_trucks_count,
        "response_teams_count": st.response_teams_count,
        "dataset_version_id": st.dataset_version_id,
    }
    if req.name is not None:
        st.name = req.name.strip()
    if req.lat is not None:
        st.lat = round(float(req.lat), 6)
    if req.lng is not None:
        st.lng = round(float(req.lng), 6)
    if req.dataset_version_id is not None and db.get(DatasetVersion, req.dataset_version_id):
        st.dataset_version_id = req.dataset_version_id
    if req.station_kind is not None:
        st.station_kind = req.station_kind.strip().upper()
    if req.mobile_pumps_count is not None:
        st.mobile_pumps_count = int(req.mobile_pumps_count)
    if req.tow_trucks_count is not None:
        st.tow_trucks_count = int(req.tow_trucks_count)
    if req.response_teams_count is not None:
        st.response_teams_count = int(req.response_teams_count)

    actor = getattr(current_user, "username", "emergency_op")
    db.add(
        AuditLog(
            user_id=actor,
            action_type="RESCUE_STATION_UPDATED",
            old_state_json=json.dumps(old_state, ensure_ascii=False),
            new_state_json=json.dumps(
                {
                    "name": st.name,
                    "lat": st.lat,
                    "lng": st.lng,
                    "mobile_pumps_count": st.mobile_pumps_count,
                    "tow_trucks_count": st.tow_trucks_count,
                    "response_teams_count": st.response_teams_count,
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(st)
    _sync_cluster_and_broadcast(
        db,
        st.dataset_version_id,
        reason_label=f"Cập nhật quân số trạm '{st.name}' ({st.mobile_pumps_count} bơm, {st.response_teams_count} đội, {st.tow_trucks_count} xe kéo)",
        actor=actor,
        station_id=st.id,
    )
    inv = _build_station_inventory_payload(db)
    updated_item = next((x for x in inv["stations"] if x["station_id"] == st.id), None)
    return {
        "status": "SUCCESS",
        "message": f"Đã cập nhật nguồn lực trạm '{st.name}' và đồng bộ lên Trung tâm Chỉ huy & bộ giải MILP!",
        "station": updated_item,
        "pool_summary": inv["pool_summary"],
    }


@router.delete(
    "/stations/{station_id}",
    summary="Xóa Trạm Cứu Hộ không có nhiệm vụ đang chạy và đồng bộ về /dashboard",
)
def delete_rescue_station(
    station_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    st = db.get(EmergencyStation, station_id)
    if not st:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy trạm cứu hộ.")

    active_missions = db.scalars(
        select(SosIncident).where(
            SosIncident.assigned_station_id == station_id,
            SosIncident.status == SosStatus.DISPATCHED.value,
        )
    ).all()
    if active_missions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Trạm '{st.name}' đang có {len(active_missions)} đội xuất phát trên tuyến. Vui lòng hoàn tất nhiệm vụ trước khi xóa.",
        )

    ver_id = st.dataset_version_id
    st_name = st.name
    actor = getattr(current_user, "username", "emergency_op")
    db.add(
        AuditLog(
            user_id=actor,
            action_type="RESCUE_STATION_DELETED",
            old_state_json=json.dumps({"station_id": st.id, "name": st_name}, ensure_ascii=False),
        )
    )
    db.delete(st)
    db.commit()
    _sync_cluster_and_broadcast(
        db,
        ver_id,
        reason_label=f"Gỡ trạm cứu hộ '{st_name}'",
        actor=actor,
        station_id=station_id,
    )
    inv = _build_station_inventory_payload(db)
    return {
        "status": "SUCCESS",
        "message": f"Đã xóa trạm '{st_name}' và cập nhật tổng nguồn lực cụm.",
        "pool_summary": inv["pool_summary"],
    }


@router.post(
    "/stations/upload",
    summary="Nạp nhanh / cập nhật danh sách Trạm Cứu Hộ, máy bơm, xe kéo, nhân lực từ tệp Excel (.xlsx) hoặc CSV",
)
async def upload_rescue_stations_file(
    file: UploadFile = File(...),
    dataset_version_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(require_role(UserRole.EMERGENCY, UserRole.ADMIN)),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Vui lòng chọn tệp .xlsx hoặc .csv hợp lệ.")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Tệp tải lên đang rỗng.")

    fname = file.filename.lower()
    try:
        if fname.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw))
        else:
            df = pd.read_excel(io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể đọc tệp nguồn lực cứu hộ: {exc}")

    if df is None or df.empty:
        raise HTTPException(status_code=400, detail="Tệp không có dòng dữ liệu nào.")

    cols = {str(c).strip().lower(): c for c in df.columns}
    name_col = cols.get("name") or cols.get("station_name") or cols.get("ten_tram")
    lat_col = cols.get("lat") or cols.get("latitude") or cols.get("vi_do")
    lng_col = cols.get("lng") or cols.get("lon") or cols.get("longitude") or cols.get("kinh_do")
    pumps_col = cols.get("mobile_pumps_count") or cols.get("mobile_pumps") or cols.get("may_bom") or cols.get("pumps")
    tow_col = cols.get("tow_trucks_count") or cols.get("tow_trucks") or cols.get("xe_keo")
    teams_col = cols.get("response_teams_count") or cols.get("response_teams") or cols.get("doi_cuu_ho") or cols.get("teams")

    if not name_col:
        raise HTTPException(
            status_code=422,
            detail="Thiếu cột tên trạm ('name', 'station_name' hoặc 'ten_tram') trong tệp tải lên.",
        )

    created_cnt = 0
    updated_cnt = 0
    touched_versions = set()
    for _, row in df.head(50).iterrows():
        raw_name = str(row[name_col]).strip() if pd.notna(row[name_col]) else ""
        if not raw_name:
            continue
        lat_v = float(row[lat_col]) if lat_col and pd.notna(row[lat_col]) else 10.7425
        lng_v = float(row[lng_col]) if lng_col and pd.notna(row[lng_col]) else 106.7235
        pumps_v = max(0, int(float(row[pumps_col]))) if pumps_col and pd.notna(row[pumps_col]) else 3
        tow_v = max(0, int(float(row[tow_col]))) if tow_col and pd.notna(row[tow_col]) else 2
        teams_v = max(0, int(float(row[teams_col]))) if teams_col and pd.notna(row[teams_col]) else 4

        ver_id = _resolve_nearest_cluster_version_id(db, lat_v, lng_v, dataset_version_id)
        existing = db.scalars(select(EmergencyStation).where(EmergencyStation.name == raw_name)).first()
        if existing:
            existing.lat = round(lat_v, 6)
            existing.lng = round(lng_v, 6)
            existing.mobile_pumps_count = pumps_v
            existing.tow_trucks_count = tow_v
            existing.response_teams_count = teams_v
            if ver_id:
                existing.dataset_version_id = ver_id
            updated_cnt += 1
        else:
            db.add(
                EmergencyStation(
                    dataset_version_id=ver_id,
                    station_kind="PUBLIC_PARTNER",
                    name=raw_name,
                    lat=round(lat_v, 6),
                    lng=round(lng_v, 6),
                    mobile_pumps_count=pumps_v,
                    tow_trucks_count=tow_v,
                    response_teams_count=teams_v,
                )
            )
            created_cnt += 1
        if ver_id:
            touched_versions.add(ver_id)

    actor = getattr(current_user, "username", "emergency_op")
    db.add(
        AuditLog(
            user_id=actor,
            action_type="RESCUE_STATIONS_FILE_UPLOAD",
            new_state_json=json.dumps(
                {"filename": file.filename, "created": created_cnt, "updated": updated_cnt},
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    for vid in touched_versions or {dataset_version_id}:
        _sync_cluster_and_broadcast(
            db,
            vid,
            reason_label=f"Nạp tệp nguồn lực cứu hộ '{file.filename}' (+{created_cnt} mới, {updated_cnt} cập nhật)",
            actor=actor,
        )

    inv = _build_station_inventory_payload(db)
    return {
        "status": "SUCCESS",
        "message": f"Đã nạp thành công từ '{file.filename}': {created_cnt} trạm mới, {updated_cnt} trạm cập nhật — đã đồng bộ lên Trung tâm Chỉ huy!",
        "created_count": created_cnt,
        "updated_count": updated_cnt,
        "pool_summary": inv["pool_summary"],
        "stations": inv["stations"],
    }
