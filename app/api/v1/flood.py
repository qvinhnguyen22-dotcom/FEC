# -*- coding: utf-8 -*-
"""
Flood Intelligence RESTful API Endpoints (Module F02).
Provides Nowcasting flood depth predictions, GeoJSON GIS layers, and location telemetry.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.schema import Facility, DatasetVersion
from app.schemas.common import UnifiedResponse, ProvenanceLabel
from app.schemas.flood import (
    ForecastRequest,
    ForecastResponse,
    RealtimeMapResponse,
    FloodLocationSummary,
    FloodObservationItem,
    ProviderMetadata
)
from app.services.flood_intelligence.prediction_manager import FloodPredictionManager
from app.services.flood_intelligence.flood_analyzer import FloodAnalyzerService
from app.services.flood_intelligence.live_weather_service import (
    CLUSTER_LOCATIONS,
    fetch_live_weather,
    LiveWeatherUnavailableError,
)

router = APIRouter(tags=["Flood Intelligence (F02)"])


@router.post("/forecast/depth", response_model=UnifiedResponse[ForecastResponse])
def predict_flood_depths(
    req: ForecastRequest,
    db: Session = Depends(get_db)
):
    """
    Kích hoạt mô hình dự báo độ sâu ngập động trên mạng lưới đường sá trong 3 giờ.
    Sử dụng kiến trúc ML-Ready với chuỗi fallback phân cấp tự động.
    """
    pred_manager = FloodPredictionManager()
    forecast = pred_manager.execute_nowcast(req, db)

    # Resolve provenance from active provider
    prov_label_str = forecast.provider_metadata.provenance_label
    try:
        prov = ProvenanceLabel(prov_label_str)
    except Exception:
        prov = ProvenanceLabel.DERIVED

    return UnifiedResponse(
        status="success",
        data=forecast,
        provenance=prov
    )


@router.get("/flood/realtime-map", response_model=UnifiedResponse[RealtimeMapResponse])
def get_realtime_flood_map(
    horizon_min: int = Query(default=90, ge=30, le=180, description="Mốc thời gian dự báo (phút)"),
    provider: str = Query(default="auto", description="Nhà cung cấp: 'auto', 'lightgbm', 'synthetic', 'rule_based'"),
    scenario_id: Optional[str] = Query(default=None, description="Mã kịch bản nếu muốn mô phỏng theo kịch bản"),
    dataset_version_id: Optional[str] = Query(default=None, description="Mã phiên bản bộ dữ liệu để xem trực tiếp đúng cụm kho & mạng đường OSM"),
    rainfall_accum_3h_mm: Optional[float] = Query(default=None, ge=0.0, le=500.0, description="Ghi đè lượng mưa tích lũy 3h (mm)"),
    peak_tide_level_m: Optional[float] = Query(default=None, ge=0.0, le=3.5, description="Ghi đè đỉnh triều (m)"),
    db: Session = Depends(get_db)
):
    """
    Trả về lớp dữ liệu GeoJSON FeatureCollection phục vụ render bản đồ GIS.
    Phân tách minh bạch giữa Point quan sát [OBSERVED] và LineString dự báo [FORECAST/SYNTHETIC].
    """
    analyzer = FloodAnalyzerService(db)
    geojson_map = analyzer.get_realtime_map_geojson(
        horizon_min=horizon_min,
        provider_name=provider,
        scenario_id=scenario_id,
        dataset_version_id=dataset_version_id,
        rainfall_accum_3h_mm=rainfall_accum_3h_mm,
        peak_tide_level_m=peak_tide_level_m,
    )

    prov_str = geojson_map.metadata.get("provider_metadata", {}).get("provenance_label", "[DERIVED]")
    try:
        prov = ProvenanceLabel(prov_str)
    except Exception:
        prov = ProvenanceLabel.DERIVED

    return UnifiedResponse(
        status="success",
        data=geojson_map,
        provenance=prov
    )


@router.get("/flood/locations", response_model=UnifiedResponse[List[FloodLocationSummary]])
def list_flood_locations(db: Session = Depends(get_db)):
    """Lấy danh sách các trạm quan trắc và điểm ngập trọng yếu tại Quận 7."""
    analyzer = FloodAnalyzerService(db)
    locations = analyzer.list_monitoring_locations()

    return UnifiedResponse(
        status="success",
        data=locations,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/flood/locations/{location_id}/history", response_model=UnifiedResponse[List[FloodObservationItem]])
def get_location_observations_history(
    location_id: str,
    db: Session = Depends(get_db)
):
    """Lấy chuỗi dữ liệu quan trắc lịch sử mưa, triều cường và ngập của điểm quan trắc."""
    analyzer = FloodAnalyzerService(db)
    history = analyzer.get_location_history(location_id)

    return UnifiedResponse(
        status="success",
        data=history,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/flood/providers", response_model=UnifiedResponse[List[ProviderMetadata]])
def list_prediction_providers():
    """Liệt kê danh sách các nhà cung cấp dự báo ML-Ready và trạng thái Fallback."""
    manager = FloodPredictionManager()
    metadata_list = [p.get_metadata() for p in manager.providers.values()]

    return UnifiedResponse(
        status="success",
        data=metadata_list,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/weather/live-now", response_model=UnifiedResponse[Dict[str, Any]])
def get_live_weather_now(
    cluster: Optional[str] = Query(
        default=None,
        description="Mã cụm địa lý: Q7_NAM_SAIGON, THU_DUC_KHU_DONG, BINH_TAN_KHU_TAY, HCMC_ALL",
    ),
    dataset_version_id: Optional[str] = Query(
        default=None,
        description="Nếu truyền, tự động lấy tọa độ trung tâm các kho/nhà xưởng trong bộ dữ liệu này",
    ),
    lat: Optional[float] = Query(default=None, ge=8.5, le=23.5, description="Vĩ độ tùy chọn (toàn Việt Nam)"),
    lng: Optional[float] = Query(default=None, ge=102.0, le=110.0, description="Kinh độ tùy chọn (toàn Việt Nam)"),
    refresh: bool = Query(default=False, description="Bỏ qua cache 5 phút và gọi trực tiếp Open-Meteo"),
    db: Session = Depends(get_db),
):
    """
    Đồng bộ thời tiết thực tế ngay lúc này từ Open-Meteo Live API [LIVE_OPEN_METEO]
    kết hợp ước lượng triều thiên văn hôm nay tại Trạm Phú An [ASTRONOMICAL_TIDE_PROXY].
    Không tạo dữ liệu giả nếu API bên ngoài gặp sự cố (trả HTTP 503).
    """
    resolved_lat, resolved_lng, label = CLUSTER_LOCATIONS["Q7_NAM_SAIGON"]

    if cluster and cluster in CLUSTER_LOCATIONS:
        resolved_lat, resolved_lng, label = CLUSTER_LOCATIONS[cluster]

    if dataset_version_id:
        facs = db.query(Facility).filter(Facility.dataset_version_id == dataset_version_id).all()
        if facs:
            resolved_lat = sum(f.lat for f in facs) / len(facs)
            resolved_lng = sum(f.lng for f in facs) / len(facs)
            ver = db.query(DatasetVersion).filter(DatasetVersion.id == dataset_version_id).first()
            ds_name = ver.dataset.name if ver and ver.dataset else f"Dataset {dataset_version_id[:8]}"
            label = f"{ds_name} ({len(facs)} cơ sở)"

    if lat is not None and lng is not None:
        resolved_lat = lat
        resolved_lng = lng
        if not cluster and not dataset_version_id:
            label = f"Tọa độ ({lat:.4f}, {lng:.4f})"

    try:
        live_data = fetch_live_weather(
            lat=resolved_lat,
            lng=resolved_lng,
            location_label=label,
            bypass_cache=refresh,
        )
    except LiveWeatherUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    return UnifiedResponse(
        status="success",
        data=live_data,
        message=f"Đồng bộ thời tiết thực tế từ Open-Meteo thành công cho {label}.",
        provenance=ProvenanceLabel.OBSERVED,
    )
