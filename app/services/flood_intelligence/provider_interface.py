# -*- coding: utf-8 -*-
"""
Prediction Provider Interface for ML-Ready Architecture.
Establishes standard contract for hydrostatic, synthetic, and LightGBM nowcasting providers.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any
from app.schemas.flood import ProviderMetadata


class BasePredictionProvider(ABC):
    """Abstract Base Class for all road flood depth prediction providers."""

    @abstractmethod
    def predict_flood_depths(
        self,
        segment_elevations: Dict[str, float],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float
    ) -> Dict[str, float]:
        """
        Compute predicted flood depths (in cm) for a mapping of {segment_id: elevation_m}.
        Returns {segment_id: predicted_depth_cm}.
        """
        pass

    @abstractmethod
    def get_metadata(self) -> ProviderMetadata:
        """Return operational metadata, confidence score, and provenance label."""
        pass
