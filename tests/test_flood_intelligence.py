# -*- coding: utf-8 -*-
"""
Pytest Test Suite for Phase 4 — F02 Flood Intelligence Module.
Tests Severity Classification, ML-Ready Providers, Fallback, GeoJSON Map, and Location Telemetry.
"""

import pytest
from app.schemas.flood import FloodSeverity, ForecastRequest
from app.services.flood_intelligence.prediction_manager import (
    classify_severity,
    calculate_speed_adjustment_factor,
    FloodPredictionManager
)
from app.services.flood_intelligence.rule_based_provider import RuleBasedHydrostaticProvider
from app.services.flood_intelligence.synthetic_provider import SyntheticPredictionProvider
from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider
from app.models.schema import Scenario, FloodPrediction, FloodLocation


def test_flood_severity_classification():
    """Verify 4-tier risk classification boundaries."""
    assert classify_severity(0.0) == FloodSeverity.GREEN_SAFE
    assert classify_severity(8.5) == FloodSeverity.GREEN_SAFE
    assert classify_severity(10.0) == FloodSeverity.YELLOW_WARN
    assert classify_severity(24.9) == FloodSeverity.YELLOW_WARN
    assert classify_severity(25.0) == FloodSeverity.ORANGE_ALERT
    assert classify_severity(34.9) == FloodSeverity.ORANGE_ALERT
    assert classify_severity(35.0) == FloodSeverity.RED_CRITICAL
    assert classify_severity(75.0) == FloodSeverity.RED_CRITICAL


def test_speed_adjustment_factor():
    """Verify speed reduction scaling with water depth."""
    # Dry road: 100% speed
    assert calculate_speed_adjustment_factor(0.0) == 1.0
    # Shallow water (10cm): ~78% speed
    f10 = calculate_speed_adjustment_factor(10.0)
    assert 0.75 <= f10 <= 0.80
    # Moderate water (22.5cm): ~50% speed
    f22 = calculate_speed_adjustment_factor(22.5)
    assert 0.45 <= f22 <= 0.55
    # Extreme water (>= 45cm): Floor at 0.15 (crawling)
    assert calculate_speed_adjustment_factor(45.0) == 0.15
    assert calculate_speed_adjustment_factor(80.0) == 0.15


def test_rule_based_hydrostatic_provider():
    """Verify hydrostatic physics calculation and temporal horizon scaling."""
    provider = RuleBasedHydrostaticProvider()
    meta = provider.get_metadata()

    assert meta.provenance_label == "[FALLBACK/RULE_BASED]"
    assert meta.fallback_level == 3
    assert meta.is_fallback_active is True

    # Segment with 0.9m elevation, tide 1.68m, rain 85mm
    segs = {"SEG_TEST_LOW": 0.9, "SEG_TEST_HIGH": 2.5}
    depths_30m = provider.predict_flood_depths(segs, horizon_min=30, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)
    depths_90m = provider.predict_flood_depths(segs, horizon_min=90, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)
    depths_180m = provider.predict_flood_depths(segs, horizon_min=180, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)

    # Low-lying segment should have highest depth at peak tide (90m)
    assert depths_90m["SEG_TEST_LOW"] > depths_30m["SEG_TEST_LOW"]
    assert depths_90m["SEG_TEST_LOW"] > depths_180m["SEG_TEST_LOW"]
    # High ground segment (2.5m elevation) has no tide head, only minor rain runoff
    assert depths_90m["SEG_TEST_HIGH"] < depths_90m["SEG_TEST_LOW"]


def test_synthetic_benchmark_provider():
    """Verify calibrated historical fixture for District 7 key corridors."""
    provider = SyntheticPredictionProvider()
    meta = provider.get_metadata()

    assert meta.provenance_label == "[SYNTHETIC]"
    assert meta.fallback_level == 2
    assert meta.confidence_interval_percent == 92.0

    segs = {"NODE_Q7_06->NODE_Q7_10": 0.9, "NODE_Q7_04->NODE_Q7_08": 1.7}
    depths = provider.predict_flood_depths(segs, horizon_min=90, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)

    # Huỳnh Tấn Phát near Phú Xuân (NODE_06->NODE_10) calibrated to severe inundation (~38.5cm)
    assert 35.0 <= depths["NODE_Q7_06->NODE_Q7_10"] <= 45.0
    # Nguyễn Hữu Thọ high ground calibrated to dry (0cm)
    assert depths["NODE_Q7_04->NODE_Q7_08"] == 0.0


def test_lightgbm_stub_provider_hierarchical_fallback():
    """Verify real trained LightGBM inference when boosters exist, and graceful fallback when forced/missing."""
    provider = LightGBMModelProvider()
    meta = provider.get_metadata()

    assert meta.provenance_label == "[FORECAST]"
    assert meta.fallback_level == 1
    assert provider.model_loaded is True
    assert meta.is_fallback_active is False

    segs = {"NODE_Q7_06->NODE_Q7_10": 0.9, "NODE_Q7_04->NODE_Q7_08": 1.7}
    depths = provider.predict_flood_depths(segs, horizon_min=90, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)
    assert "NODE_Q7_06->NODE_Q7_10" in depths
    assert depths["NODE_Q7_06->NODE_Q7_10"] > depths["NODE_Q7_04->NODE_Q7_08"]

    q_risk = provider.predict_quantiles_and_risk(segs, horizon_min=90, rainfall_accum_3h_mm=85.0, peak_tide_level_m=1.68)
    low_seg = q_risk["NODE_Q7_06->NODE_Q7_10"]
    assert low_seg["q10_cm"] <= low_seg["q50_cm"] <= low_seg["q90_cm"]
    assert 0.0 <= low_seg["p_gt_20cm"] <= 1.0
    assert 0.0 <= low_seg["p_ge_30cm"] <= 1.0

    # Also verify fallback mode when model binary is bypassed
    fb_provider = LightGBMModelProvider(force_fallback=True)
    assert fb_provider.get_metadata().is_fallback_active is True


def test_forecast_depth_api_endpoint(client):
    """Test POST /api/v1/forecast/depth with custom parameters."""
    req_payload = {
        "rainfall_accum_3h_mm": 85.0,
        "peak_tide_level_m": 1.68,
        "horizons_min": [30, 60, 90, 120, 180],
        "provider_name": "synthetic"
    }
    resp = client.post("/api/v1/forecast/depth", json=req_payload)
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "success"
    assert body["provenance"] == "[SYNTHETIC]"
    data = body["data"]

    assert data["total_segments_evaluated"] > 0
    assert len(data["horizons_min"]) == 5
    assert len(data["predictions"]) > 0

    # Inspect individual prediction
    pred = data["predictions"][0]
    assert "predicted_depth_cm" in pred
    assert "severity_level" in pred
    assert "severity_color" in pred
    assert "speed_adjustment_factor" in pred
    assert "wading_passable_for_30cm" in pred


def test_forecast_depth_with_scenario_persistence(client, db_session):
    """Test POST /api/v1/forecast/depth persists predictions when scenario_id is provided."""
    # Find existing seeded scenario
    scenario = db_session.query(Scenario).first()
    assert scenario is not None

    req_payload = {
        "scenario_id": scenario.id,
        "rainfall_accum_3h_mm": 90.0,
        "peak_tide_level_m": 1.70,
        "horizons_min": [90],
        "provider_name": "rule_based"
    }
    resp = client.post("/api/v1/forecast/depth", json=req_payload)
    assert resp.status_code == 200

    # Query DB to check persisted predictions
    persisted = db_session.query(FloodPrediction).filter(
        FloodPrediction.scenario_id == scenario.id,
        FloodPrediction.horizon_min == 90
    ).all()
    assert len(persisted) > 0


def test_realtime_flood_map_geojson_endpoint(client):
    """Test GET /api/v1/flood/realtime-map returns compliant GeoJSON FeatureCollection."""
    resp = client.get("/api/v1/flood/realtime-map?horizon_min=90&provider=synthetic")
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "success"
    geojson = body["data"]
    assert geojson["type"] == "FeatureCollection"
    assert "features" in geojson
    assert len(geojson["features"]) > 0

    # Check both LineString (segments) and Point (stations) exist
    geom_types = {f["geometry"]["type"] for f in geojson["features"]}
    assert "Point" in geom_types
    assert "LineString" in geom_types

    # Check point feature has [OBSERVED] or [SYNTHETIC] tag
    point_feat = next(f for f in geojson["features"] if f["geometry"]["type"] == "Point")
    assert "water_depth_cm" in point_feat["properties"]
    assert "source_type" in point_feat["properties"]
    assert point_feat["properties"]["source_type"] in ["OBSERVED", "SYNTHETIC"]


def test_list_flood_monitoring_locations(client):
    """Test GET /api/v1/flood/locations returns seeded District 7 stations."""
    resp = client.get("/api/v1/flood/locations")
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "success"
    locations = body["data"]
    assert len(locations) >= 10

    loc = locations[0]
    assert "name" in loc
    assert "lat" in loc
    assert "lng" in loc
    assert "critical_threshold_cm" in loc
    assert "current_severity" in loc
    assert "source_type" in loc


def test_location_history_endpoint(client, db_session):
    """Test GET /api/v1/flood/locations/{id}/history."""
    loc = db_session.query(FloodLocation).first()
    assert loc is not None

    resp = client.get(f"/api/v1/flood/locations/{loc.id}/history")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    history = body["data"]
    assert len(history) > 0
    assert "water_depth_cm" in history[0]
    assert "source_type" in history[0]


def test_list_providers_endpoint(client):
    """Test GET /api/v1/flood/providers returns ML-ready providers metadata."""
    resp = client.get("/api/v1/flood/providers")
    assert resp.status_code == 200
    body = resp.json()

    providers = body["data"]
    names = [p["provider_name"] for p in providers]
    assert any("Hydrostatic" in n for n in names)
    assert any("Synthetic" in n for n in names)
    assert any("LightGBM" in n for n in names)


def test_flood_map_ui_endpoint(client):
    """Verify that GET /flood-map serves the interactive Leaflet/MapLibre UI."""
    resp = client.get("/flood-map")
    assert resp.status_code == 200
    assert "html" in resp.headers["content-type"]
    assert "FLOOD INTELLIGENCE" in resp.text
    assert "Nowcasting" in resp.text
