# -*- coding: utf-8 -*-
"""
Prediction Manager & Hierarchical Fallback Coordinator.
Validates prediction responses, coordinates fallback transitions, and manages provider selection.
"""

from datetime import datetime, timezone
import json
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.schema import RoadSegment, Scenario, FloodPrediction, Facility
from app.schemas.flood import (
    ForecastRequest,
    ForecastResponse,
    SegmentPrediction,
    FloodSeverity,
    SEVERITY_COLORS,
    ProviderMetadata
)
from app.services.flood_intelligence.rule_based_provider import RuleBasedHydrostaticProvider
from app.services.flood_intelligence.synthetic_provider import SyntheticPredictionProvider
from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider


def classify_severity(depth_cm: float) -> FloodSeverity:
    """Classify flood inundation depth into FEC 4 standard severity tiers."""
    if depth_cm >= 35.0:
        return FloodSeverity.RED_CRITICAL
    elif depth_cm >= 25.0:
        return FloodSeverity.ORANGE_ALERT
    elif depth_cm >= 10.0:
        return FloodSeverity.YELLOW_WARN
    else:
        return FloodSeverity.GREEN_SAFE


def calculate_speed_adjustment_factor(depth_cm: float) -> float:
    """
    Calculate vehicle travel speed multiplier under flood conditions.
    Formula: v_factor = max(0.15, 1.0 - (depth_cm / 45.0)).
    At 0cm: factor = 1.0 (100% dry speed).
    At 25cm: factor = ~0.44.
    At >= 38cm: factor = 0.15 (crawling).
    """
    if depth_cm <= 0.0:
        return 1.0
    factor = max(0.15, 1.0 - (depth_cm / 45.0))
    return round(factor, 2)


class FloodPredictionManager:
    """Manager orchestrating providers, fallback pipeline, and response validation."""

    def __init__(self):
        self.providers = {
            "rule_based": RuleBasedHydrostaticProvider(),
            "synthetic": SyntheticPredictionProvider(),
            "lightgbm": LightGBMModelProvider(),
        }

    def get_provider(self, provider_name: str):
        """Resolve provider with automatic fallback if invalid."""
        if provider_name in self.providers:
            return self.providers[provider_name]
        # Default 'auto' resolves to synthetic benchmark for stability
        return self.providers["synthetic"]

    def execute_nowcast(
        self,
        req: ForecastRequest,
        db: Session
    ) -> ForecastResponse:
        """
        Execute road segment depth prediction across requested horizons.
        Applies response validation and aggregates risk counts.
        """
        # 1. Fetch segments to evaluate (prefer dataset_version_id scoped segments when specified)
        stmt = select(RoadSegment)
        if req.segment_ids:
            segments = db.scalars(stmt.where(RoadSegment.id.in_(req.segment_ids))).all()
        else:
            target_ver_id = req.dataset_version_id
            if not target_ver_id and req.scenario_id:
                sc_obj = db.query(Scenario).filter(Scenario.id == req.scenario_id).first()
                if sc_obj:
                    target_ver_id = sc_obj.dataset_version_id
            if target_ver_id:
                scoped = db.scalars(
                    select(RoadSegment).where(RoadSegment.dataset_version_id == target_ver_id)
                ).all()
                segments = scoped if scoped else db.scalars(stmt).all()
            else:
                segments = db.scalars(stmt).all()

        # If database has no road segments, build fallback demo network
        segment_elevations: Dict[str, float] = {}
        segment_coords: Dict[str, Tuple[float, float]] = {}
        segment_lookup: Dict[str, RoadSegment] = {}

        if segments:
            for s in segments:
                key = f"{s.from_node}->{s.to_node}"
                if key in segment_lookup and segment_lookup[key].geom and not s.geom:
                    continue
                segment_elevations[key] = s.elevation_m
                segment_lookup[key] = s
                if s.geom:
                    try:
                        parsed = json.loads(s.geom)
                        pts = parsed.get("coordinates") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
                        if pts and len(pts) >= 2:
                            mid = pts[len(pts) // 2]
                            segment_coords[key] = (float(mid[1]), float(mid[0]))
                    except Exception:
                        pass
        else:
            # Default Q7 segments
            default_segs = [
                ("NODE_Q7_01->NODE_Q7_02", 1.3),
                ("NODE_Q7_01->NODE_Q7_03", 1.1),
                ("NODE_Q7_01->NODE_Q7_07", 1.4),
                ("NODE_Q7_03->NODE_Q7_09", 0.8),
                ("NODE_Q7_07->NODE_Q7_05", 1.0),
                ("NODE_Q7_05->NODE_Q7_06", 1.2),
                ("NODE_Q7_04->NODE_Q7_08", 1.7),
                ("NODE_Q7_08->NODE_Q7_07", 1.5),
                ("NODE_Q7_06->NODE_Q7_10", 0.9)
            ]
            for key, elev in default_segs:
                segment_elevations[key] = elev

        # 2. Resolve provider and execute predictions
        provider = self.get_provider(req.provider_name)
        metadata = provider.get_metadata()

        all_predictions: List[SegmentPrediction] = []
        severity_counts = {
            FloodSeverity.GREEN_SAFE.value: 0,
            FloodSeverity.YELLOW_WARN.value: 0,
            FloodSeverity.ORANGE_ALERT.value: 0,
            FloodSeverity.RED_CRITICAL.value: 0,
        }

        # 3. Predict per horizon (replace any stale persisted rows for the same scenario_id + horizon)
        if req.scenario_id and req.horizons_min:
            db.query(FloodPrediction).filter(
                FloodPrediction.scenario_id == req.scenario_id,
                FloodPrediction.horizon_min.in_(req.horizons_min),
            ).delete(synchronize_session=False)

        for horizon in req.horizons_min:
            if isinstance(provider, LightGBMModelProvider) and segment_coords:
                depth_dict = provider.predict_flood_depths(
                    segment_elevations=segment_elevations,
                    horizon_min=horizon,
                    rainfall_accum_3h_mm=req.rainfall_accum_3h_mm,
                    peak_tide_level_m=req.peak_tide_level_m,
                    segment_coords=segment_coords,
                )
            else:
                depth_dict = provider.predict_flood_depths(
                    segment_elevations=segment_elevations,
                    horizon_min=horizon,
                    rainfall_accum_3h_mm=req.rainfall_accum_3h_mm,
                    peak_tide_level_m=req.peak_tide_level_m
                )

            for key, depth in depth_dict.items():
                # TC-ERR-06: Strict physical clamp against negative depth values (Depth >= 0.0)
                depth = max(0.0, float(depth))
                parts = key.split("->")
                from_n = parts[0] if len(parts) > 1 else key
                to_n = parts[1] if len(parts) > 1 else key

                seg_obj = segment_lookup.get(key)
                dist_km = seg_obj.distance_km if seg_obj else 1.5
                elev_m = segment_elevations.get(key, 1.2)
                seg_id = seg_obj.id if seg_obj else key

                severity = classify_severity(depth)
                severity_counts[severity.value] += 1
                color = SEVERITY_COLORS[severity]
                speed_factor = calculate_speed_adjustment_factor(depth)
                passable = depth <= 30.0  # Light truck standard limit

                pred = SegmentPrediction(
                    segment_id=seg_id,
                    from_node=from_n,
                    to_node=to_n,
                    distance_km=dist_km,
                    elevation_m=elev_m,
                    horizon_min=horizon,
                    predicted_depth_cm=depth,
                    severity_level=severity,
                    severity_color=color,
                    speed_adjustment_factor=speed_factor,
                    wading_passable_for_30cm=passable
                )
                all_predictions.append(pred)

                # Persist to DB if scenario_id provided and segment exists in DB
                if req.scenario_id and seg_obj:
                    db_pred = FloodPrediction(
                        scenario_id=req.scenario_id,
                        segment_id=seg_obj.id,
                        horizon_min=horizon,
                        predicted_depth_cm=depth,
                        severity_level=severity.value
                    )
                    db.add(db_pred)

        if req.scenario_id:
            try:
                db.commit()
            except Exception:
                db.rollback()

        # 4. Resolve scenario name
        scenario_name = "Kịch Bản Tùy Biến (Custom Parameters)"
        if req.scenario_id:
            sc = db.get(Scenario, req.scenario_id)
            if sc:
                scenario_name = sc.name

        return ForecastResponse(
            scenario_name=scenario_name,
            provider_metadata=metadata,
            horizons_min=req.horizons_min,
            total_segments_evaluated=len(segment_elevations),
            summary_by_severity=severity_counts,
            predictions=all_predictions,
            timestamp=datetime.now(timezone.utc).isoformat()
        )
