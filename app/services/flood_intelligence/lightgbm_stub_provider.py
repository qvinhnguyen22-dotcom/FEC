# -*- coding: utf-8 -*-
"""
Production LightGBM Inference Provider (Level 1 ML Engine).
Loads real trained LightGBM boosters from ml_registry/models/:
  - lightgbm_model.txt (q50 median depth regressor)
  - lightgbm_q10.txt (q10 lower quantile depth regressor)
  - lightgbm_q90.txt (q90 upper quantile depth regressor)
  - lightgbm_risk_20cm.txt (P(depth > 20cm) binary risk classifier)
  - lightgbm_risk_30cm.txt (P(depth >= 30cm) binary risk classifier)

If model binaries are missing or force_fallback=True, transparently falls back to Level 2.
"""

import os
import json
import time
import math
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Tuple
import numpy as np
import lightgbm as lgb

from app.core.config import settings
from app.core.logging import logger
from app.schemas.flood import ProviderMetadata
from app.services.flood_intelligence.provider_interface import BasePredictionProvider
from app.services.flood_intelligence.synthetic_provider import SyntheticPredictionProvider
from app.services.flood_intelligence.hydrology_utils import (
    calculate_distance_to_river_km,
    calculate_tidal_attenuation,
)

# Default spatial coordinates and canal distances for District 7 road corridors
CORRIDOR_SPATIAL_PRIORS = {
    "NODE_Q7_06->NODE_Q7_10": {"lat": 10.7285, "lng": 106.7295, "dist_to_water_m": 65.0, "prior_cm": 38.5},
    "NODE_Q7_03->NODE_Q7_09": {"lat": 10.7595, "lng": 106.7245, "dist_to_water_m": 45.0, "prior_cm": 42.0},
    "NODE_Q7_01->NODE_Q7_03": {"lat": 10.7550, "lng": 106.7250, "dist_to_water_m": 110.0, "prior_cm": 34.0},
    "NODE_Q7_07->NODE_Q7_05": {"lat": 10.7425, "lng": 106.7170, "dist_to_water_m": 140.0, "prior_cm": 28.0},
    "NODE_Q7_01->NODE_Q7_07": {"lat": 10.7460, "lng": 106.7240, "dist_to_water_m": 210.0, "prior_cm": 22.0},
    "NODE_Q7_01->NODE_Q7_02": {"lat": 10.7455, "lng": 106.7335, "dist_to_water_m": 320.0, "prior_cm": 15.0},
    "NODE_Q7_05->NODE_Q7_06": {"lat": 10.7395, "lng": 106.7185, "dist_to_water_m": 160.0, "prior_cm": 25.0},
    "NODE_Q7_04->NODE_Q7_08": {"lat": 10.7520, "lng": 106.7035, "dist_to_water_m": 480.0, "prior_cm": 10.0},
    "NODE_Q7_08->NODE_Q7_07": {"lat": 10.7485, "lng": 106.7120, "dist_to_water_m": 350.0, "prior_cm": 16.0},
}

HORIZON_WEIGHTS = {30: 0.68, 60: 0.88, 90: 1.00, 120: 0.94, 180: 0.58}


class LightGBMModelProvider(BasePredictionProvider):
    """
    Production LightGBM Two-Stage Flood Risk & Quantile Depth Provider.
    """

    def __init__(self, force_fallback: bool = False):
        self.registry_dir = os.path.join(settings.PROJECT_ROOT, "ml_registry", "models")
        self.model_card_path = os.path.join(self.registry_dir, "lightgbm_v2_1.json")
        self.fallback_provider = SyntheticPredictionProvider()
        self.model_metadata = self._load_model_card()

        self.booster_q50: Optional[lgb.Booster] = None
        self.booster_q10: Optional[lgb.Booster] = None
        self.booster_q90: Optional[lgb.Booster] = None
        self.booster_risk20: Optional[lgb.Booster] = None
        self.booster_risk30: Optional[lgb.Booster] = None
        self.model_loaded = False
        self.last_quantiles_and_risk: Dict[str, Dict[str, float]] = {}

        if not force_fallback:
            self._try_load_boosters()

    def _load_model_card(self) -> dict:
        if os.path.exists(self.model_card_path):
            try:
                with open(self.model_card_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Could not load LightGBM model card: {e}")
        return {
            "model_id": "FEC_LIGHTGBM_REAL_IRD_ERA5_V3.0",
            "model_type": "Two-Stage LightGBM",
            "readiness_status": "READY_FOR_INTEGRATION",
        }

    @staticmethod
    def _load_booster_safe(model_path: str) -> lgb.Booster:
        """Load LightGBM booster safely across Windows/Linux even if CRLF line endings occur."""
        with open(model_path, "r", encoding="utf-8") as f:
            model_text = f.read().replace("\r\n", "\n")
        return lgb.Booster(model_str=model_text)

    def _try_load_boosters(self):
        q50_path = os.path.join(self.registry_dir, "lightgbm_model.txt")
        q10_path = os.path.join(self.registry_dir, "lightgbm_q10.txt")
        q90_path = os.path.join(self.registry_dir, "lightgbm_q90.txt")
        r20_path = os.path.join(self.registry_dir, "lightgbm_risk_20cm.txt")
        r30_path = os.path.join(self.registry_dir, "lightgbm_risk_30cm.txt")

        if os.path.exists(q50_path) and os.path.getsize(q50_path) > 0:
            try:
                self.booster_q50 = self._load_booster_safe(q50_path)
                if os.path.exists(q10_path):
                    self.booster_q10 = self._load_booster_safe(q10_path)
                if os.path.exists(q90_path):
                    self.booster_q90 = self._load_booster_safe(q90_path)
                if os.path.exists(r20_path):
                    self.booster_risk20 = self._load_booster_safe(r20_path)
                if os.path.exists(r30_path):
                    self.booster_risk30 = self._load_booster_safe(r30_path)
                self.model_loaded = True
            except Exception as e:
                logger.warning(f"Failed to load LightGBM boosters: {e}")
                self.model_loaded = False

    def _build_feature_matrix(
        self,
        segment_elevations: Dict[str, float],
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float,
        segment_coords: Optional[Dict[str, Tuple[float, float]]] = None,
        month: Optional[int] = None,
    ):
        seg_ids = list(segment_elevations.keys())
        rows = []
        tide_attenuations: List[float] = []

        # Map 3h rainfall and peak tide to the 17 trained features using real spatial coordinates & active month
        rain_3h = max(0.0, float(rainfall_accum_3h_mm))
        rain_1h = round(rain_3h * 0.55, 2)
        rain_6h = round(rain_3h * 1.25, 2)
        rain_24h = round(rain_3h * 1.45, 2)
        rain_prev_1d = round(rain_3h * 0.25, 2)
        rain_prev_3d = round(rain_3h * 0.50, 2)
        soil_moisture = min(0.48, 0.28 + (rain_3h / 250.0))

        eff_month = int(month) if (month is not None and 1 <= int(month) <= 12) else datetime.now(timezone.utc).month
        is_monsoon = 1.0 if 5 <= eff_month <= 11 else 0.0
        m_sin = math.sin(2.0 * math.pi * eff_month / 12.0)
        m_cos = math.cos(2.0 * math.pi * eff_month / 12.0)

        for seg_id in seg_ids:
            elev_m = float(segment_elevations[seg_id])
            sp = CORRIDOR_SPATIAL_PRIORS.get(seg_id, {})
            if segment_coords and seg_id in segment_coords:
                lat, lng = float(segment_coords[seg_id][0]), float(segment_coords[seg_id][1])
                d_river_km = calculate_distance_to_river_km(lat, lng)
                dist_w = max(35.0, min(5000.0, d_river_km * 1000.0))
                t_atten = calculate_tidal_attenuation(lat, lng)
            else:
                lat = sp.get("lat", 10.7420)
                lng = sp.get("lng", 106.7220)
                dist_w = sp.get("dist_to_water_m", max(50.0, elev_m * 180.0))
                t_atten = calculate_tidal_attenuation(lat, lng)

            tide_attenuations.append(t_atten)
            eff_local_tide = 1.15 + max(0.0, peak_tide_level_m - 1.15) * t_atten
            spring_align = max(-1.0, min(1.0, (eff_local_tide - 1.32) / 0.35))

            elev_head_cm = max(0.0, (eff_local_tide - elev_m) * 100.0)
            base_prior = sp.get("prior_cm", max(8.0, elev_head_cm * 0.75 + 8.0))
            scale = 0.65 * (eff_local_tide / 1.68) + 0.35 * ((rain_3h + 15.0) / 100.0)
            loc_prior = max(0.0, base_prior * scale)

            tide_minus_elev = eff_local_tide - elev_m
            rain3h_x_tide = rain_3h * max(0.0, eff_local_tide - 1.10)
            log_dist_water = math.log1p(max(0.0, dist_w))
            wetness_rain_idx = soil_moisture * (rain_3h + 0.5 * rain_prev_1d)

            rows.append([
                elev_m,
                dist_w,
                rain_1h,
                rain_3h,
                rain_6h,
                rain_24h,
                rain_prev_1d,
                rain_prev_3d,
                soil_moisture,
                eff_local_tide,
                spring_align,
                is_monsoon,
                m_sin,
                m_cos,
                lat,
                lng,
                loc_prior,
                tide_minus_elev,
                rain3h_x_tide,
                log_dist_water,
                wetness_rain_idx,
            ])
        return seg_ids, np.asarray(rows, dtype=np.float64), tide_attenuations

    def predict_quantiles_and_risk(
        self,
        segment_elevations: Dict[str, float],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float,
        segment_coords: Optional[Dict[str, Tuple[float, float]]] = None,
        month: Optional[int] = None,
    ) -> Dict[str, Dict[str, float]]:
        """
        Execute Hybrid LightGBM + Physical Relief inference ([HYBRID_LIGHTGBM_PHYSICS]) returning:
          q10_cm, q50_cm, q90_cm, p_gt_20cm, p_ge_30cm for each road segment.
        """
        if not self.model_loaded or self.booster_q50 is None:
            fb = self.fallback_provider.predict_flood_depths(
                segment_elevations, horizon_min, rainfall_accum_3h_mm, peak_tide_level_m
            )
            return {
                k: {
                    "q10_cm": round(v * 0.75, 1),
                    "q50_cm": v,
                    "q90_cm": round(v * 1.25, 1),
                    "p_gt_20cm": 0.85 if v > 20.0 else 0.15,
                    "p_ge_30cm": 0.85 if v >= 30.0 else 0.10,
                }
                for k, v in fb.items()
            }

        seg_ids, X, tide_attens = self._build_feature_matrix(
            segment_elevations, rainfall_accum_3h_mm, peak_tide_level_m, segment_coords=segment_coords, month=month
        )
        t_factor = HORIZON_WEIGHTS.get(horizon_min, 0.85)

        raw_q50 = self.booster_q50.predict(X)
        raw_q10 = self.booster_q10.predict(X) if self.booster_q10 else raw_q50 * 0.75
        raw_q90 = self.booster_q90.predict(X) if self.booster_q90 else raw_q50 * 1.30
        p20 = self.booster_risk20.predict(X) if self.booster_risk20 else (raw_q50 > 20.0).astype(float)
        p30 = self.booster_risk30.predict(X) if self.booster_risk30 else (raw_q50 >= 30.0).astype(float)

        out: Dict[str, Dict[str, float]] = {}
        for idx, seg_id in enumerate(seg_ids):
            elev_m = float(segment_elevations[seg_id])
            t_atten = tide_attens[idx]
            tide_component = 0.65 * max(0.0, (peak_tide_level_m - 1.10) / 0.58) * t_atten
            rain_component = 0.35 * (max(0.0, rainfall_accum_3h_mm) / 85.0)
            intensity_factor = max(0.0, tide_component + rain_component)

            elev_relief = max(0.0, min(1.3, (1.75 - elev_m) / 0.75))
            scale = t_factor * intensity_factor * elev_relief
            q50 = float(np.clip(raw_q50[idx] * scale, 0.0, 150.0))
            q10 = float(np.clip(min(raw_q10[idx] * scale, q50), 0.0, 150.0))
            q90 = float(np.clip(max(raw_q90[idx] * scale, q50), 0.0, 150.0))
            prob20 = float(np.clip(p20[idx] * min(1.2, scale), 0.0, 1.0))
            prob30 = float(np.clip(p30[idx] * min(1.2, scale), 0.0, 1.0))
            out[seg_id] = {
                "q10_cm": round(q10, 1),
                "q50_cm": round(q50, 1),
                "q90_cm": round(q90, 1),
                "p_gt_20cm": round(prob20, 3),
                "p_ge_30cm": round(prob30, 3),
            }
        self.last_quantiles_and_risk = out
        return out

    def predict_flood_depths(
        self,
        segment_elevations: Dict[str, float],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float,
        segment_coords: Optional[Dict[str, Tuple[float, float]]] = None,
        month: Optional[int] = None,
    ) -> Dict[str, float]:
        start_time = time.perf_counter()

        if self.model_loaded and self.booster_q50 is not None:
            q_map = self.predict_quantiles_and_risk(
                segment_elevations=segment_elevations,
                horizon_min=horizon_min,
                rainfall_accum_3h_mm=rainfall_accum_3h_mm,
                peak_tide_level_m=peak_tide_level_m,
                segment_coords=segment_coords,
                month=month,
            )
            results = {seg_id: vals["q50_cm"] for seg_id, vals in q_map.items()}
        else:
            logger.info("LightGBM binary not loaded; executing Level 2 Synthetic Benchmark Fallback.")
            results = self.fallback_provider.predict_flood_depths(
                segment_elevations, horizon_min, rainfall_accum_3h_mm, peak_tide_level_m
            )

        self.last_latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return results

    def get_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name="Hybrid LightGBM + Physical Relief Nowcasting [HYBRID_LIGHTGBM_PHYSICS]",
            provenance_label="[FORECAST]",
            model_version=self.model_metadata.get("model_id", "FEC_LIGHTGBM_REAL_IRD_ERA5_V3.0"),
            confidence_interval_percent=80.0 if self.model_loaded else 90.0,
            latency_ms=getattr(self, "last_latency_ms", 1.5),
            fallback_level=1,
            is_fallback_active=not self.model_loaded,
            description=(
                "Mô hình lai [HYBRID_LIGHTGBM_PHYSICS]: LightGBM 2 tầng (Risk Classifier P(>20cm)/P(>=30cm) + "
                "Quantile Regressor [q10, q50, q90]) huấn luyện trên 425 điểm ngập IRD + Open-Meteo ERA5, "
                "kết hợp suy giảm triều theo khoảng cách sông exp(-d_river/8km) và cao độ DEM thực tế."
            ),
        )
