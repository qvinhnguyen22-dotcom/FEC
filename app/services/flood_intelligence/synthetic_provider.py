# -*- coding: utf-8 -*-
"""
Synthetic Benchmark Prediction Provider (Level 2 Fixture).
Uses calibrated benchmark historical flood curves from District 7 high-tide event (20/10/2023).
Guarantees 100% deterministic, consistent results for pitch presentations and integration tests.
"""

import time
from typing import Dict
from app.schemas.flood import ProviderMetadata
from app.services.flood_intelligence.provider_interface import BasePredictionProvider


class SyntheticPredictionProvider(BasePredictionProvider):
    """
    Synthetic Benchmark Provider.
    Simulates high-tide and extreme rainfall inundation matching District 7 historical benchmarks.
    """

    # Baseline segment severity offsets (simulating real vulnerable low-lying spots)
    CORRIDOR_DEPTH_CALIBRATION = {
        # Huỳnh Tấn Phát near Phú Xuân (severe)
        "NODE_Q7_06->NODE_Q7_10": 38.5,
        "NODE_Q7_03->NODE_Q7_09": 42.0,
        "NODE_Q7_01->NODE_Q7_03": 34.0,
        "NODE_Q7_07->NODE_Q7_05": 28.0,
        "NODE_Q7_01->NODE_Q7_07": 18.0,
        "NODE_Q7_01->NODE_Q7_02": 8.0,
        "NODE_Q7_05->NODE_Q7_06": 22.0,
        "NODE_Q7_04->NODE_Q7_08": 0.0,
        "NODE_Q7_08->NODE_Q7_07": 12.0
    }

    def predict_flood_depths(
        self,
        segment_elevations: Dict[str, float],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float
    ) -> Dict[str, float]:
        start_time = time.perf_counter()
        results: Dict[str, float] = {}

        # Scale factor based on user scenario overrides relative to baseline (1.68m tide, 85mm rain)
        tide_ratio = max(0.5, peak_tide_level_m / 1.68)
        rain_ratio = max(0.5, (rainfall_accum_3h_mm + 20.0) / 105.0)
        scenario_multiplier = (tide_ratio * 0.7) + (rain_ratio * 0.3)

        # Horizon tidal wave curve
        horizon_weights = {30: 0.65, 60: 0.88, 90: 1.00, 120: 0.94, 180: 0.55}
        time_factor = horizon_weights.get(horizon_min, 0.80)

        for seg_id, elevation_m in segment_elevations.items():
            # Check if this segment matches known key corridor
            if seg_id in self.CORRIDOR_DEPTH_CALIBRATION:
                base_peak = self.CORRIDOR_DEPTH_CALIBRATION[seg_id]
            else:
                # Estimate from DEM elevation relative to average 1.2m
                elevation_diff = max(0.0, 1.8 - elevation_m) * 100.0
                base_peak = max(0.0, (elevation_diff * 0.35) + 12.0)

            # Apply scenario scaling and time factors
            simulated_depth = base_peak * scenario_multiplier * time_factor
            clamped = round(min(200.0, max(0.0, simulated_depth)), 1)
            results[seg_id] = clamped

        self.last_latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return results

    def get_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name="Synthetic Historical Benchmark Provider",
            provenance_label="[SYNTHETIC]",
            model_version="v2.1-SYNTHETIC-Q7",
            confidence_interval_percent=92.0,
            latency_ms=getattr(self, "last_latency_ms", 1.8),
            fallback_level=2,
            is_fallback_active=False,
            description="Dữ liệu tổng hợp đối chuẩn số hóa từ trận ngập triều cường lịch sử 20/10/2023 tại Quận 7."
        )
