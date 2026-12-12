# -*- coding: utf-8 -*-
"""
Tests for Dual-Mode MVP Architecture (Mode 1: LIVE Open-Meteo + Mode 2: Interactive What-If).
Verifies:
  1. Astronomical tide proxy determinism & provenance labeling.
  2. Open-Meteo Live API parsing, caching, and strict HTTP 503 on failure (zero fake fallback).
  3. End-to-end LightGBM + OR-Tools transition between Dry Day (0mm / 1.10m -> NORMAL_OPERATIONS)
     and Flood Day (85mm / 1.68m -> FLOOD_DISPATCH).
  4. Dashboard HTML dual-mode UI & security check (zero hardcoded passwords).
"""

from datetime import datetime
import pytest
from fastapi.testclient import TestClient

from app.services.flood_intelligence import live_weather_service as lws


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _FakeHttpClient:
    def __init__(self, response: _FakeHttpResponse = None, exc: Exception = None):
        self._response = response
        self._exc = exc
        self.calls = 0

    def get(self, url, params=None):
        self.calls += 1
        if self._exc:
            raise self._exc
        return self._response


def test_astronomical_tide_proxy_deterministic():
    """Verify Saigon River astronomical tide proxy returns bounded values with honest provenance."""
    info = lws.compute_astronomical_tide_features(datetime(2026, 10, 20, 17, 0))
    assert 0.85 <= info["peak_tide_level_m"] <= 1.85
    assert 0.0 <= info["lunar_age_days"] <= 29.54
    assert -1.0 <= info["spring_tide_alignment"] <= 1.0
    assert info["provenance"] == "[ASTRONOMICAL_TIDE_PROXY]"


def test_live_weather_service_parses_open_meteo_payload():
    """Verify live Open-Meteo response parsing, 3h effective accumulation, and TTL caching."""
    lws.clear_live_weather_cache()
    sample_payload = {
        "current": {
            "time": "2026-11-23T14:00",
            "precipitation": 1.2,
            "rain": 1.2,
            "temperature_2m": 31.4,
            "relative_humidity_2m": 72,
            "weather_code": 61,
        },
        "hourly": {
            "time": [
                "2026-11-23T11:00",
                "2026-11-23T12:00",
                "2026-11-23T13:00",
                "2026-11-23T14:00",
                "2026-11-23T15:00",
                "2026-11-23T16:00",
                "2026-11-23T17:00",
            ],
            "precipitation": [0.0, 0.5, 1.0, 1.2, 4.8, 3.0, 0.2],
            "soil_moisture_0_to_7cm": [0.30, 0.31, 0.32, 0.34, 0.36, 0.37, 0.35],
        },
    }
    fake_client = _FakeHttpClient(response=_FakeHttpResponse(200, sample_payload))
    res1 = lws.fetch_live_weather(10.742, 106.725, "Cụm 1 Q7", bypass_cache=True, http_client=fake_client)
    assert res1["mode"] == "LIVE"
    assert res1["current_rain_1h_mm"] == 1.2
    assert res1["next_3h_rain_mm"] == 9.0  # 1.2 + 4.8 + 3.0
    assert res1["rainfall_accum_3h_mm"] == 9.0
    assert res1["provenance"]["rain"] == "[LIVE_OPEN_METEO]"
    assert res1["provenance"]["tide"] == "[ASTRONOMICAL_TIDE_PROXY]"
    assert res1["cached"] is False
    assert len(res1["hourly_24h"]) == 4

    # Second call within TTL hits cache without calling HTTP client again
    res2 = lws.fetch_live_weather(10.742, 106.725, "Cụm 1 Q7", bypass_cache=False, http_client=fake_client)
    assert res2["cached"] is True
    assert fake_client.calls == 1


def test_live_weather_endpoint_returns_503_on_upstream_error(client: TestClient, monkeypatch):
    """Strict Zero-Fake-Data rule: Open-Meteo outage MUST return HTTP 503, never synthetic fallback."""
    lws.clear_live_weather_cache()

    def _raise_unavailable(*args, **kwargs):
        raise lws.LiveWeatherUnavailableError("Simulated Open-Meteo outage")

    monkeypatch.setattr("app.api.v1.flood.fetch_live_weather", _raise_unavailable)
    resp = client.get("/api/v1/weather/live-now?cluster=Q7_NAM_SAIGON&refresh=true")
    assert resp.status_code == 503
    assert "Simulated Open-Meteo outage" in str(resp.json())


def test_whatif_normal_day_vs_flood_day_transition(client: TestClient, dispatcher_token: str):
    """
    End-to-end verification that:
      - Dry / Normal weather (0 mm rain, 1.10 m tide) -> 0.0 cm GREEN_SAFE, NORMAL_OPERATIONS, 0 pumps, 0 flood loss.
      - Flood weather (85 mm rain, 1.68 m tide)       -> Flood alert, FLOOD_DISPATCH, >= 1 pump, positive NEB.
    """
    headers = {"Authorization": f"Bearer {dispatcher_token}"}

    # 1. Normal / Dry Day (0mm rain, 1.10m tide)
    dry_create = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Test Ngày Nắng Bình Thường (0mm / 1.10m)",
            "rainfall_accum_3h_mm": 0.0,
            "peak_tide_level_m": 1.10,
            "mitigation_budget_cap_vnd": 10000000,
        },
        headers=headers,
    )
    assert dry_create.status_code == 201
    dry_sc_id = dry_create.json()["data"]["id"]

    dry_exec = client.post(
        f"/api/v1/scenarios/{dry_sc_id}/execute?preferred_provider=lightgbm",
        headers=headers,
    )
    assert dry_exec.status_code == 200
    dry_opt = dry_exec.json()["data"]["optimization_summary"]
    assert dry_opt["total_mitigation_cost_vnd"] == 0
    assert dry_opt["gross_avoided_loss_vnd"] == 0
    assert dry_opt["net_economic_benefit_vnd"] == 0

    dry_metrics = client.get(f"/api/v1/dashboard/metrics?scenario_id={dry_sc_id}").json()["data"]
    assert dry_metrics["flood_risk_kpi"]["peak_depth_cm"] == 0.0
    assert dry_metrics["flood_risk_kpi"]["risk_tier"] == "GREEN_SAFE"
    assert dry_metrics["operational_details"]["operating_mode"] == "NORMAL_OPERATIONS"
    assert dry_metrics["operational_details"]["total_pumps_deployed"] == 0
    assert dry_metrics["operational_details"]["total_workers_deployed"] == 0

    dry_map = client.get(f"/api/v1/flood/realtime-map?horizon_min=90&provider=lightgbm&scenario_id={dry_sc_id}").json()["data"]
    assert dry_map["metadata"]["peak_predicted_depth_cm"] == 0.0
    assert dry_map["metadata"]["severe_segments_count"] == 0

    # 2. Flood Day (85mm rain, 1.68m tide)
    flood_create = client.post(
        "/api/v1/scenarios",
        json={
            "name": "Test Mưa Lớn Triều Cường (85mm / 1.68m)",
            "rainfall_accum_3h_mm": 85.0,
            "peak_tide_level_m": 1.68,
            "mitigation_budget_cap_vnd": 10000000,
        },
        headers=headers,
    )
    assert flood_create.status_code == 201
    flood_sc_id = flood_create.json()["data"]["id"]

    flood_exec = client.post(
        f"/api/v1/scenarios/{flood_sc_id}/execute?preferred_provider=lightgbm",
        headers=headers,
    )
    assert flood_exec.status_code == 200
    flood_opt = flood_exec.json()["data"]["optimization_summary"]
    assert flood_opt["baseline_teel_vnd"] > flood_opt["optimized_teel_vnd"]
    assert flood_opt["net_economic_benefit_vnd"] > 0

    flood_metrics = client.get(f"/api/v1/dashboard/metrics?scenario_id={flood_sc_id}").json()["data"]
    assert flood_metrics["flood_risk_kpi"]["peak_depth_cm"] >= 25.0
    assert flood_metrics["flood_risk_kpi"]["risk_tier"] in ("ORANGE_ALERT", "RED_CRITICAL")
    assert flood_metrics["operational_details"]["operating_mode"] == "FLOOD_DISPATCH"
    assert flood_metrics["operational_details"]["total_pumps_deployed"] >= 1
    assert flood_metrics["operational_details"]["total_workers_deployed"] >= 2

    flood_map = client.get(f"/api/v1/flood/realtime-map?horizon_min=90&provider=lightgbm&scenario_id={flood_sc_id}").json()["data"]
    assert flood_map["metadata"]["peak_predicted_depth_cm"] >= 25.0
    assert len(flood_map["metadata"]["facilities"]) >= 1


def test_dashboard_html_dual_mode_and_security(client: TestClient):
    """Verify Dashboard HTML exposes both LIVE & WHAT-IF modes and contains zero hardcoded passwords."""
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    html = resp.text

    # Core dual-mode UI controls
    assert "mode-panel-live" in html
    assert "mode-panel-whatif" in html
    assert "input-rain" in html
    assert "input-tide" in html
    assert "input-budget" in html
    assert "dataset-version-select" in html
    assert "login-modal" in html
    assert "/api/v1/weather/live-now" in html
    assert "preferred_provider=lightgbm" in html

    # Strict security check: zero hardcoded demo passwords in client HTML/JS
    for forbidden_secret in ("Admin@2026", "Dispatcher@2026", "Cfo@2026", "Warehouse@2026", "Emergency@2026"):
        assert forbidden_secret not in html


def test_live_weather_429_falls_back_to_real_met_norway_or_503(monkeypatch):
    """When Open-Meteo returns HTTP 429 (e.g. Render shared IP), fetch_live_weather uses MET Norway real API; if both fail, raises 503."""
    lws.clear_live_weather_cache()

    metno_sample = {
        "properties": {
            "timeseries": [
                {
                    "time": "2026-12-12T10:00:00Z",
                    "data": {
                        "instant": {"details": {"air_temperature": 30.5, "relative_humidity": 75.0}},
                        "next_1_hours": {"summary": {"symbol_code": "heavyrain"}, "details": {"precipitation_amount": 8.4}},
                    },
                },
                {
                    "time": "2026-12-12T11:00:00Z",
                    "data": {
                        "instant": {"details": {"air_temperature": 29.8, "relative_humidity": 78.0}},
                        "next_1_hours": {"summary": {"symbol_code": "rain"}, "details": {"precipitation_amount": 4.6}},
                    },
                },
                {
                    "time": "2026-12-12T12:00:00Z",
                    "data": {
                        "instant": {"details": {"air_temperature": 29.0, "relative_humidity": 80.0}},
                        "next_1_hours": {"summary": {"symbol_code": "lightrain"}, "details": {"precipitation_amount": 1.0}},
                    },
                },
            ]
        }
    }

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def get(self, url, params=None):
            if "open-meteo.com" in url:
                return _FakeHttpResponse(429, {})
            if "api.met.no" in url:
                return _FakeHttpResponse(200, metno_sample)
            return _FakeHttpResponse(500, {})

    monkeypatch.setattr(lws.httpx, "Client", _MockClient)
    res = lws.fetch_live_weather(10.742, 106.725, "Cụm 1 Q7", bypass_cache=True)
    assert res["mode"] == "LIVE"
    assert res["current_rain_1h_mm"] == 8.4
    assert res["next_3h_rain_mm"] == 14.0
    assert res["provenance"]["rain"] == "[LIVE_MET_NORWAY]"
    assert res["weather_code"] == 65

    # Now simulate BOTH Open-Meteo 429 AND MET Norway 503 with empty cache -> MUST raise LiveWeatherUnavailableError (503)
    lws.clear_live_weather_cache()

    class _MockBothDown:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def get(self, url, params=None):
            if "open-meteo.com" in url:
                return _FakeHttpResponse(429, {})
            return _FakeHttpResponse(503, {})

    monkeypatch.setattr(lws.httpx, "Client", _MockBothDown)
    with pytest.raises(lws.LiveWeatherUnavailableError):
        lws.fetch_live_weather(10.742, 106.725, "Cụm 1 Q7", bypass_cache=True)
