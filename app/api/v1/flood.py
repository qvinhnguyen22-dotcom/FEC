# -*- coding: utf-8 -*-
"""
Flood Intelligence RESTful API Endpoints (Module F02).
Provides Nowcasting flood depth predictions, GeoJSON GIS layers, and location telemetry.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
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
    provider: str = Query(default="auto", description="Nhà cung cấp: 'auto', 'synthetic', 'rule_based'"),
    scenario_id: Optional[str] = Query(default=None, description="Mã kịch bản nếu muốn mô phỏng theo kịch bản"),
    db: Session = Depends(get_db)
):
    """
    Trả về lớp dữ liệu GeoJSON FeatureCollection phục vụ render bản đồ GIS.
    Phân tách minh bạch giữa Point quan sát [OBSERVED] và LineString dự báo [SYNTHETIC/FORECAST].
    """
    analyzer = FloodAnalyzerService(db)
    geojson_map = analyzer.get_realtime_map_geojson(
        horizon_min=horizon_min,
        provider_name=provider,
        scenario_id=scenario_id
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
