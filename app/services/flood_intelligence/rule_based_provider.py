# -*- coding: utf-8 -*-
"""
Rule-Based Hydrostatic DEM Prediction Provider (Level 3 Fallback).
Computes inundation depth using water balance, DEM road elevation difference, and rainfall runoff factors.
"""

import time
from typing import Dict, List
from app.schemas.flood import ProviderMetadata
from app.services.flood_intelligence.provider_interface import BasePredictionProvider


# Diurnal / Semi-diurnal tidal curve multipliers relative to peak (90 min)
HORIZON_MULTIPLIERS = {
    30: 0.70,   # Rising tide
    60: 0.90,   # Approaching peak
    90: 1.00,   # Tide crest
    120: 0.95,  # Sustained peak
    180: 0.60   # Draining runoff
}


class RuleBasedHydrostaticProvider(BasePredictionProvider):
    """
    Hydrostatic DEM Provider.
    Applies formula: Depth = max(0, (Peak_Tide - Elevation_DEM) * 100 + Rain_Runoff) * Horizon_Factor.
    """

    def predict_flood_depths(
        self,
        segment_elevations: Dict[str, float],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float
    ) -> Dict[str, float]:
        start_time = time.perf_counter()
        results: Dict[str, float] = {}

        # 1. Determine horizon temporal factor
        horizon_factor = HORIZON_MULTIPLIERS.get(horizon_min)
        if horizon_factor is None:
            # Linear interpolation / heuristic if non-standard horizon
            if horizon_min <= 90:
                horizon_factor = 0.5 + (horizon_min / 90.0) * 0.5
            else:
                horizon_factor = max(0.4, 1.0 - ((horizon_min - 90) / 180.0) * 0.6)

        # 2. Compute rain runoff contribution (80mm rainfall yields ~12cm surface water)
        rain_runoff_cm = (max(0.0, rainfall_accum_3h_mm) / 80.0) * 12.0

        # 3. Calculate per segment
        for seg_id, elevation_m in segment_elevations.items():
            tide_head_m = max(0.0, peak_tide_level_m - elevation_m)
            base_depth_cm = (tide_head_m * 100.0) + rain_runoff_cm

            # Apply temporal tidal curve
            final_depth = base_depth_cm * horizon_factor

            # Safety clamp: physical bounds [0.0, 200.0] cm
            clamped_depth = round(min(200.0, max(0.0, final_depth)), 1)
            results[seg_id] = clamped_depth

        self.last_latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return results

    def get_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name="Rule-Based Hydrostatic DEM Provider",
            provenance_label="[FALLBACK/RULE_BASED]",
            model_version="v1.0.0-HYDROSTATIC",
            confidence_interval_percent=85.0,
            latency_ms=getattr(self, "last_latency_ms", 1.2),
            fallback_level=3,
            is_fallback_active=True,
            description="Mô hình cân bằng thủy tĩnh kết hợp cao độ mặt đường DEM và lượng mưa tích lũy 3 giờ."
        )
