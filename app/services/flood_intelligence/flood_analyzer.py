# -*- coding: utf-8 -*-
"""
Flood Analyzer & GeoJSON Mapping Service.
Aggregates ground observations, road segments, and Nowcasting predictions into GeoJSON FeatureCollections.
Clearly separates [OBSERVED] telemetry from [SYNTHETIC] simulations.
"""

from datetime import datetime, timezone
import json
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from app.models.schema import FloodLocation, FloodObservation, RoadSegment, Scenario, Facility, DatasetVersion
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
from app.services.flood_intelligence.hydrology_utils import haversine_km


# Approximate coordinates for HCMC 3-cluster road network nodes ([lng, lat])
NODE_COORDINATES = {
    # Cluster 1: Nam Sài Gòn (Quận 7 - Nhà Bè)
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
    # Cluster 2: Khu Đông (TP. Thủ Đức - QL13 - Cát Lái)
    "NODE_TD_01": [106.7712, 10.8664],  # KCX Linh Trung 1
    "NODE_TD_02": [106.7830, 10.8580],  # Khu Công Nghệ Cao SHTP
    "NODE_TD_03": [106.7585, 10.8510],  # Chợ Thủ Đức - Võ Văn Ngân
    "NODE_TD_04": [106.7608, 10.8430],  # KCN Trường Thọ
    "NODE_TD_05": [106.7570, 10.8228],  # Đỗ Xuân Hợp - Phước Long
    "NODE_TD_06": [106.7950, 10.7667],  # Cảng Cát Lái
    "NODE_TD_07": [106.7220, 10.8280],  # Quốc Lộ 13 - Cầu Ông Dầu
    "NODE_TD_08": [106.7855, 10.8552],  # Ngã tư Thủ Đức - Xa Lộ Hà Nội
    "NODE_TD_09": [106.7310, 10.8695],  # Chợ Đầu Mối Thủ Đức
    "NODE_TD_10": [106.8290, 10.8810],  # ICD Long Bình
    "NODE_TD_11": [106.7365, 10.8045],  # Thảo Điền
    "NODE_TD_12": [106.7380, 10.8780],  # KCN Bình Chiểu
    # Cluster 3: Khu Tây (Bình Tân - KCN Tân Tạo - Bình Chánh)
    "NODE_BT_01": [106.5917, 10.7375],  # KCN Tân Tạo
    "NODE_BT_02": [106.6002, 10.7429],  # KCN Tân Tạo mở rộng
    "NODE_BT_03": [106.5909, 10.8241],  # KCN Vĩnh Lộc
    "NODE_BT_04": [106.6323, 10.7375],  # Nhà máy Biti's - Kinh Dương Vương
    "NODE_BT_05": [106.6654, 10.7534],  # Khu dân cư Cholimex - Q6
    "NODE_BT_06": [106.5980, 10.7460],  # PouYuen - Quốc Lộ 1A
    "NODE_BT_07": [106.6125, 10.7425],  # Aeon Mall Tên Lửa
    "NODE_BT_08": [106.5350, 10.7285],  # KCN Lê Minh Xuân
    "NODE_BT_09": [106.6120, 10.7035],  # Chợ Bình Điền
    "NODE_BT_10": [106.6140, 10.7250],  # Vòng xoay An Lạc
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
        scenario_id: Optional[str] = None,
        dataset_version_id: Optional[str] = None,
        rainfall_accum_3h_mm: Optional[float] = None,
        peak_tide_level_m: Optional[float] = None,
    ) -> RealtimeMapResponse:
        """
        Build complete GeoJSON FeatureCollection for MapLibre / Leaflet map rendering.
        Includes Point features (monitoring stations within 35km) and LineString features (road segments).
        Respects Scenario or direct dataset_version_id so switching datasets flies immediately to any city!
        """
        features: List[GeoJSONFeature] = []

        # Resolve scenario rainfall/tide & active dataset_version_id
        active_scenario: Optional[Scenario] = None
        if scenario_id:
            active_scenario = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
        elif dataset_version_id:
            active_scenario = (
                self.db.query(Scenario)
                .filter(Scenario.dataset_version_id == dataset_version_id)
                .order_by(desc(Scenario.created_at))
                .first()
            )

        active_ver_id = (
            dataset_version_id
            or (active_scenario.dataset_version_id if active_scenario else None)
        )
        if not active_ver_id:
            latest_ver = self.db.query(DatasetVersion).order_by(desc(DatasetVersion.created_at)).first()
            active_ver_id = latest_ver.id if latest_ver else None

        eff_rain = (
            rainfall_accum_3h_mm
            if rainfall_accum_3h_mm is not None
            else (active_scenario.rainfall_accum_3h_mm if active_scenario else 85.0)
        )
        eff_tide = (
            peak_tide_level_m
            if peak_tide_level_m is not None
            else (active_scenario.peak_tide_level_m if active_scenario else 1.68)
        )

        # 1. Fetch or create predictions for road segments scoped to active_ver_id at requested horizon
        forecast_req = ForecastRequest(
            scenario_id=active_scenario.id if active_scenario else scenario_id,
            dataset_version_id=active_ver_id,
            rainfall_accum_3h_mm=eff_rain,
            peak_tide_level_m=eff_tide,
            horizons_min=[horizon_min],
            provider_name=provider_name
        )
        forecast_resp = self.pred_manager.execute_nowcast(forecast_req, self.db)
        pred_lookup = {p.segment_id: p for p in forecast_resp.predictions if p.horizon_min == horizon_min}

        facilities_meta: List[Dict[str, Any]] = []
        if active_ver_id:
            facs = self.db.query(Facility).filter(Facility.dataset_version_id == active_ver_id).all()
            for fac in facs:
                facilities_meta.append({
                    "id": fac.id,
                    "name": fac.name,
                    "facility_type": getattr(fac, "facility_type", "WAREHOUSE"),
                    "lat": fac.lat,
                    "lng": fac.lng,
                    "ground_elevation_offset_cm": fac.ground_elevation_offset_cm,
                    "inventory_value_vnd": fac.inventory_value_vnd,
                    "hourly_downtime_loss_vnd": getattr(fac, "hourly_downtime_loss_vnd", 0) or 0,
                })

        center_lng, center_lat = 106.7250, 10.7420
        if facilities_meta:
            center_lat = round(sum(f["lat"] for f in facilities_meta) / len(facilities_meta), 5)
            center_lng = round(sum(f["lng"] for f in facilities_meta) / len(facilities_meta), 5)

        # 2. Add Deduplicated & Dataset-Scoped Road Segment LineString features
        segments = []
        if active_ver_id:
            segments = self.db.scalars(
                select(RoadSegment).where(RoadSegment.dataset_version_id == active_ver_id)
            ).all()
        if not segments:
            all_segs = self.db.scalars(select(RoadSegment)).all()
            # Filter spatially within 18km of active cluster centroid if facilities exist
            for s in all_segs:
                if facilities_meta and s.geom:
                    try:
                        parsed = json.loads(s.geom)
                        pts = parsed.get("coordinates") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
                        if pts and len(pts) >= 2:
                            mid = pts[len(pts) // 2]
                            if haversine_km(center_lat, center_lng, float(mid[1]), float(mid[0])) <= 18.0:
                                segments.append(s)
                            continue
                    except Exception:
                        pass
                segments.append(s)
            if not segments:
                segments = all_segs

        # Deduplicate (from_node, to_node) preferring rows with persisted geom
        dedup_segs: Dict[str, RoadSegment] = {}
        for s in segments:
            k = f"{s.from_node}->{s.to_node}"
            if k not in dedup_segs or (s.geom and not dedup_segs[k].geom):
                dedup_segs[k] = s
        segments = list(dedup_segs.values())

        peak_pred_depth = 0.0
        severe_seg_count = 0

        for seg in segments:
            coords = None
            if seg.geom:
                try:
                    parsed = json.loads(seg.geom)
                    if isinstance(parsed, dict) and parsed.get("type") == "LineString" and parsed.get("coordinates"):
                        coords = parsed["coordinates"]
                    elif isinstance(parsed, list) and len(parsed) >= 2:
                        coords = parsed
                except Exception:
                    coords = None

            if not coords:
                from_coords = NODE_COORDINATES.get(seg.from_node, [center_lng - 0.005, center_lat - 0.005])
                to_coords = NODE_COORDINATES.get(seg.to_node, [center_lng + 0.005, center_lat + 0.005])
                coords = [from_coords, to_coords]

            pred = pred_lookup.get(seg.id) or pred_lookup.get(f"{seg.from_node}->{seg.to_node}")
            depth_cm = pred.predicted_depth_cm if pred else 0.0
            sev = pred.severity_level if pred else FloodSeverity.GREEN_SAFE
            color = SEVERITY_COLORS[sev]
            speed_factor = pred.speed_adjustment_factor if pred else 1.0
            passable = pred.wading_passable_for_30cm if pred else True

            if depth_cm > peak_pred_depth:
                peak_pred_depth = depth_cm
            if depth_cm >= 25.0:
                severe_seg_count += 1

            # Crisp line weight tuned for dense real OSM arterial networks
            line_weight = (
                3.2 if sev == FloodSeverity.GREEN_SAFE
                else (4.5 if sev == FloodSeverity.YELLOW_WARN else (5.5 if sev == FloodSeverity.ORANGE_ALERT else 6.5))
            )
            display_road_name = (getattr(seg, "road_name", None) or "").strip() or f"{seg.from_node} ➔ {seg.to_node}"

            feature = GeoJSONFeature(
                geometry=GeoJSONGeometry(
                    type="LineString",
                    coordinates=coords
                ),
                properties={
                    "feature_type": "ROAD_SEGMENT",
                    "segment_id": seg.id,
                    "from_node": seg.from_node,
                    "to_node": seg.to_node,
                    "name": display_road_name,
                    "highway_type": getattr(seg, "highway_type", None) or "secondary",
                    "road_source": getattr(seg, "source", "MANUAL"),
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

        # 3. Add Flood Location Point features within 35km of active region (never show HCMC gauges on Da Nang / Can Tho!)
        stmt_locs = select(FloodLocation)
        locations = self.db.scalars(stmt_locs).all()

        for loc in locations:
            if facilities_meta and haversine_km(center_lat, center_lng, float(loc.lat), float(loc.lng)) > 35.0:
                continue
            latest_obs = None
            if loc.observations:
                latest_obs = sorted(loc.observations, key=lambda x: x.timestamp, reverse=True)[0]

            raw_obs_depth = float(latest_obs.water_depth_cm) if latest_obs else 0.0
            depth_cm = round(min(120.0, max(0.0, raw_obs_depth)), 1)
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
            "center": [center_lng, center_lat],
            "zoom": 12 if len(facilities_meta) > 5 else 13,
            "horizon_min": horizon_min,
            "scenario_id": scenario_id,
            "rainfall_accum_3h_mm": eff_rain,
            "peak_tide_level_m": eff_tide,
            "peak_predicted_depth_cm": round(peak_pred_depth, 1),
            "severe_segments_count": severe_seg_count,
            "road_segments_count": len(segments),
            "osm_network_active": any(getattr(s, "source", "") == "OSM_REAL" for s in segments),
            "provider_metadata": forecast_resp.provider_metadata.model_dump(),
            "facilities": facilities_meta,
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
