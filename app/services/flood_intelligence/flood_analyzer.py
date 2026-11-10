# -*- coding: utf-8 -*-
"""
Flood Analyzer & GeoJSON Mapping Service.
Aggregates ground observations, road segments, and Nowcasting predictions into GeoJSON FeatureCollections.
Clearly separates [OBSERVED] telemetry from [SYNTHETIC] simulations.
"""

from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.schema import FloodLocation, FloodObservation, RoadSegment, Scenario
from app.schemas.flood import (
    RealtimeMapResponse,
    GeoJSONFeature,
    GeoJSONGeometry,
    FloodLocationSummary,
    FloodObservationItem,
    FloodSeverity,
    SEVERITY_COLORS,
    ForecastRequest
)
from app.services.flood_intelligence.prediction_manager import (
    FloodPredictionManager,
    classify_severity,
    calculate_speed_adjustment_factor
)


# Approximate coordinates for District 7 nodes
NODE_COORDINATES = {
    "NODE_Q7_01": [106.7290, 10.7480],  # Huỳnh Tấn Phát - Nguyễn Thị Thập
    "NODE_Q7_02": [106.7380, 10.7430],  # Cầu Phú Mỹ
    "NODE_Q7_03": [106.7210, 10.7620],  # KCX Tân Thuận
    "NODE_Q7_04": [106.7020, 10.7510],  # Nguyễn Hữu Thọ
    "NODE_Q7_05": [106.7150, 10.7410],  # Bệnh viện Quận 7
    "NODE_Q7_06": [106.7220, 10.7380],  # Cầu Đa Khoa
    "NODE_Q7_07": [106.7190, 10.7440],  # Lâm Văn Bền
    "NODE_Q7_08": [106.7050, 10.7530],  # Lotte Mart Q7
    "NODE_Q7_09": [106.7250, 10.7580],  # Chợ Tân Thuận Đông
    "NODE_Q7_10": [106.7320, 10.7210],  # Cầu Phú Xuân
}


class FloodAnalyzerService:
    """Service producing GIS GeoJSON layers and flood telemetry analysis."""

    def __init__(self, db: Session):
        self.db = db
        self.pred_manager = FloodPredictionManager()

    def get_realtime_map_geojson(
        self,
        horizon_min: int = 90,
        provider_name: str = "auto",
        scenario_id: Optional[str] = None
    ) -> RealtimeMapResponse:
        """
        Build complete GeoJSON FeatureCollection for MapLibre / Leaflet map rendering.
        Includes Point features (monitoring stations) and LineString features (road segments).
        """
        features: List[GeoJSONFeature] = []

        # 1. Fetch or create predictions for road segments at requested horizon
        forecast_req = ForecastRequest(
            scenario_id=scenario_id,
            horizons_min=[horizon_min],
            provider_name=provider_name
        )
        forecast_resp = self.pred_manager.execute_nowcast(forecast_req, self.db)
        pred_lookup = {p.segment_id: p for p in forecast_resp.predictions if p.horizon_min == horizon_min}

        # 2. Add Road Segment LineString features
        stmt_segs = select(RoadSegment)
        segments = self.db.scalars(stmt_segs).all()

        for seg in segments:
            from_coords = NODE_COORDINATES.get(seg.from_node, [106.72, 10.74])
            to_coords = NODE_COORDINATES.get(seg.to_node, [106.73, 10.75])

            pred = pred_lookup.get(seg.id) or pred_lookup.get(f"{seg.from_node}->{seg.to_node}")
            depth_cm = pred.predicted_depth_cm if pred else 0.0
            sev = pred.severity_level if pred else FloodSeverity.GREEN_SAFE
            color = SEVERITY_COLORS[sev]
            speed_factor = pred.speed_adjustment_factor if pred else 1.0
            passable = pred.wading_passable_for_30cm if pred else True

            # Determine line weight based on severity
            line_weight = 4 if sev == FloodSeverity.GREEN_SAFE else (6 if sev == FloodSeverity.YELLOW_WARN else 8)

            feature = GeoJSONFeature(
                geometry=GeoJSONGeometry(
                    type="LineString",
                    coordinates=[from_coords, to_coords]
                ),
                properties={
                    "feature_type": "ROAD_SEGMENT",
                    "segment_id": seg.id,
                    "from_node": seg.from_node,
                    "to_node": seg.to_node,
                    "name": f"{seg.from_node} ➔ {seg.to_node}",
                    "distance_km": seg.distance_km,
                    "elevation_m": seg.elevation_m,
                    "speed_limit_kmh": seg.speed_limit_kmh,
                    "predicted_depth_cm": depth_cm,
                    "severity_level": sev.value,
                    "color": color,
                    "line_weight": line_weight,
                    "speed_adjustment_factor": speed_factor,
                    "wading_passable_for_30cm": passable,
                    "provenance": forecast_resp.provider_metadata.provenance_label,
                    "horizon_min": horizon_min
                }
            )
            features.append(feature)

        # 3. Add Flood Location Point features (Ground Gauges & Sensors)
        stmt_locs = select(FloodLocation)
        locations = self.db.scalars(stmt_locs).all()

        for loc in locations:
            # Get latest observation if available
            latest_obs = None
            if loc.observations:
                latest_obs = sorted(loc.observations, key=lambda x: x.timestamp, reverse=True)[0]

            depth_cm = latest_obs.water_depth_cm if latest_obs else 0.0
            sev_str = latest_obs.severity_level if latest_obs else "GREEN_SAFE"
            try:
                sev = FloodSeverity(sev_str)
            except Exception:
                sev = classify_severity(depth_cm)
            color = SEVERITY_COLORS[sev]
            source_type = latest_obs.source_type if latest_obs else "SYNTHETIC"

            feature = GeoJSONFeature(
                geometry=GeoJSONGeometry(
                    type="Point",
                    coordinates=[loc.lng, loc.lat]
                ),
                properties={
                    "feature_type": "FLOOD_MONITORING_POINT",
                    "id": loc.id,
                    "name": loc.name,
                    "district": loc.district,
                    "ward": loc.ward or "Đang cập nhật",
                    "elevation_m": loc.elevation_m,
                    "critical_threshold_cm": loc.critical_threshold_cm,
                    "water_depth_cm": depth_cm,
                    "severity_level": sev.value,
                    "color": color,
                    "source_type": source_type,
                    "provenance": f"[{source_type}]",
                    "rainfall_accum_3h_mm": latest_obs.rainfall_accum_3h_mm if latest_obs else 0.0,
                    "tide_level_m": latest_obs.tide_level_m if latest_obs else 1.0,
                    "observed_at": latest_obs.timestamp.isoformat() if latest_obs else None
                }
            )
            features.append(feature)

        metadata = {
            "center": [106.7250, 10.7420],  # District 7 center [lng, lat]
            "zoom": 13,
            "horizon_min": horizon_min,
            "provider_metadata": forecast_resp.provider_metadata.model_dump(),
            "total_features": len(features),
            "generated_at": datetime.now(timezone.utc).isoformat()
        }

        return RealtimeMapResponse(
            type="FeatureCollection",
            metadata=metadata,
            features=features
        )

    def list_monitoring_locations(self) -> List[FloodLocationSummary]:
        """Fetch all flood observation locations with their latest status."""
        stmt = select(FloodLocation)
        locations = self.db.scalars(stmt).all()

        summaries = []
        for loc in locations:
            latest_obs = None
            if loc.observations:
                latest_obs = sorted(loc.observations, key=lambda x: x.timestamp, reverse=True)[0]

            depth = latest_obs.water_depth_cm if latest_obs else 0.0
            sev = classify_severity(depth)
            source = latest_obs.source_type if latest_obs else "SYNTHETIC"

            summaries.append(
                FloodLocationSummary(
                    id=loc.id,
                    name=loc.name,
                    lat=loc.lat,
                    lng=loc.lng,
                    elevation_m=loc.elevation_m,
                    district=loc.district,
                    ward=loc.ward,
                    critical_threshold_cm=loc.critical_threshold_cm,
                    current_depth_cm=depth,
                    current_severity=sev,
                    current_severity_color=SEVERITY_COLORS[sev],
                    latest_observation_time=latest_obs.timestamp if latest_obs else None,
                    source_type=source
                )
            )

        return summaries

    def get_location_history(self, location_id: str) -> List[FloodObservationItem]:
        """Fetch historical observation readings for a specific location."""
        loc = self.db.get(FloodLocation, location_id)
        if not loc:
            return []

        observations = sorted(loc.observations, key=lambda x: x.timestamp)
        return [FloodObservationItem.model_validate(o) for o in observations]
