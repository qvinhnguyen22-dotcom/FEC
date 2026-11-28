# -*- coding: utf-8 -*-
"""
Pydantic Schemas for Flood Intelligence & Nowcasting (Module F02).
Defines request/response contracts, prediction metadata, risk levels, and GeoJSON structures.
"""

from enum import Enum
from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class FloodSeverity(str, Enum):
    GREEN_SAFE = "GREEN_SAFE"       # Depth < 10cm: An toàn cho mọi phương tiện
    YELLOW_WARN = "YELLOW_WARN"     # 10cm <= Depth < 25cm: Cảnh báo xe máy, xe tải nhẹ giảm tốc
    ORANGE_ALERT = "ORANGE_ALERT"   # 25cm <= Depth < 35cm: Báo động ngập bánh xe, nguy cơ thủy kích xe nhẹ
    RED_CRITICAL = "RED_CRITICAL"   # Depth >= 35cm: Nguy hiểm cực độ, tê liệt giao thông, cấm xe


SEVERITY_COLORS = {
    FloodSeverity.GREEN_SAFE: "#10b981",    # Emerald Green
    FloodSeverity.YELLOW_WARN: "#f59e0b",   # Amber Yellow
    FloodSeverity.ORANGE_ALERT: "#f97316",  # Orange Alert
    FloodSeverity.RED_CRITICAL: "#ef4444"   # Red Critical
}


class ProviderMetadata(BaseModel):
    """Metadata describing the active ML/Heuristic prediction provider."""
    provider_name: str
    provenance_label: str  # [OBSERVED], [FORECAST], [SYNTHETIC], [FALLBACK/RULE_BASED]
    model_version: str
    confidence_interval_percent: float
    latency_ms: float
    fallback_level: int = 1  # 1: ML Real-time, 2: Synthetic Fixture, 3: Rule-based Hydrostatic
    is_fallback_active: bool = False
    description: str = ""


class ForecastRequest(BaseModel):
    """Parameters for invoking road flood depth nowcasting."""
    scenario_id: Optional[str] = None
    dataset_version_id: Optional[str] = None
    rainfall_accum_3h_mm: float = Field(default=85.0, ge=0.0, description="Lượng mưa tích lũy 3 giờ (mm)")
    peak_tide_level_m: float = Field(default=1.68, ge=0.0, le=3.0, description="Mực nước đỉnh triều (mét)")
    horizons_min: List[int] = Field(default=[30, 60, 90, 120, 180], description="Khung thời gian dự báo (phút)")
    segment_ids: Optional[List[str]] = Field(default=None, description="Danh sách đoạn đường cần dự báo (bỏ qua = toàn mạng lưới)")
    provider_name: str = Field(default="auto", description="'auto', 'rule_based', 'synthetic', 'lightgbm'")


class SegmentPrediction(BaseModel):
    """Predicted inundation metrics for an individual road segment at a specific horizon."""
    segment_id: str
    from_node: str
    to_node: str
    distance_km: float
    elevation_m: float
    horizon_min: int
    predicted_depth_cm: float
    severity_level: FloodSeverity
    severity_color: str
    speed_adjustment_factor: float  # Multiplier for travel speed (0.1 to 1.0)
    wading_passable_for_30cm: bool  # Whether light truck (30cm limit) can safely pass


class ForecastResponse(BaseModel):
    """Complete prediction output across all requested horizons."""
    scenario_name: str
    provider_metadata: ProviderMetadata
    horizons_min: List[int]
    total_segments_evaluated: int
    summary_by_severity: Dict[str, int]  # GREEN_SAFE, YELLOW_WARN, etc.
    predictions: List[SegmentPrediction]
    timestamp: str


class FloodLocationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    lat: float
    lng: float
    elevation_m: float
    district: str
    ward: Optional[str] = None
    critical_threshold_cm: float
    current_depth_cm: float = 0.0
    current_severity: FloodSeverity = FloodSeverity.GREEN_SAFE
    current_severity_color: str = "#10b981"
    latest_observation_time: Optional[datetime] = None
    source_type: str = "OBSERVED"  # OBSERVED or SYNTHETIC


class FloodObservationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    timestamp: datetime
    rainfall_accum_1h_mm: float
    rainfall_accum_3h_mm: float
    tide_level_m: float
    water_depth_cm: float
    severity_level: str
    source_type: str


class GeoJSONGeometry(BaseModel):
    type: str  # Point or LineString
    coordinates: Any


class GeoJSONFeature(BaseModel):
    type: str = "Feature"
    geometry: GeoJSONGeometry
    properties: Dict[str, Any]


class RealtimeMapResponse(BaseModel):
    """GeoJSON FeatureCollection compliant map payload."""
    type: str = "FeatureCollection"
    metadata: Dict[str, Any]
    features: List[GeoJSONFeature]
