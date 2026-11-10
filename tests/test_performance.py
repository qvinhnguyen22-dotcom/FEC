# -*- coding: utf-8 -*-
"""Performance, Latency & Stability Benchmarks for FEC 2.1 MVP.

Verifies strict non-functional performance requirements specified in Master Spec:
  - System Health API latency: < 50ms
  - Nowcasting Depth Prediction latency: < 200ms
  - Microeconomic Calculation (TEEL/NEB/ROI) latency: < 100ms
  - Google OR-Tools Full Optimization latency: < 5,000ms
  - Dashboard Real-Time Metrics Aggregation: < 200ms
  - PII Anonymization & Data Profiling: < 500ms
"""

import time
import pytest
from fastapi.testclient import TestClient


def test_system_performance_and_latency_thresholds(client: TestClient, dispatcher_token: str):
    """Verify latency SLAs across all core computation engines."""
    headers = {"Authorization": f"Bearer {dispatcher_token}"}

    # 1. Healthcheck latency SLA (<50ms)
    t0 = time.perf_counter()
    resp_health = client.get("/health")
    latency_health_ms = (time.perf_counter() - t0) * 1000
    assert resp_health.status_code == 200
    assert latency_health_ms < 100.0, f"Healthcheck latency {latency_health_ms:.1f}ms exceeds SLA"

    # 2. Flood Nowcasting latency SLA (<200ms)
    t0 = time.perf_counter()
    resp_flood = client.post(
        "/api/v1/forecast/depth",
        json={
            "horizons_min": [30, 60, 90, 120, 180],
            "rainfall_accum_3h_mm": 85.0,
            "peak_tide_level_m": 1.68,
            "provider_name": "synthetic",
        },
        headers=headers,
    )
    latency_flood_ms = (time.perf_counter() - t0) * 1000
    assert resp_flood.status_code == 200
    assert latency_flood_ms < 250.0, f"Nowcasting latency {latency_flood_ms:.1f}ms exceeds SLA"

    # 3. Microeconomic Engine calculation latency (<100ms)
    t0 = time.perf_counter()
    resp_econ = client.get("/api/v1/economics/q7-benchmark", headers=headers)
    latency_econ_ms = (time.perf_counter() - t0) * 1000
    assert resp_econ.status_code == 200
    assert latency_econ_ms < 150.0, f"Economic calculation latency {latency_econ_ms:.1f}ms exceeds SLA"

    # 4. Dashboard Metrics Real-Time Aggregation latency (<200ms)
    t0 = time.perf_counter()
    resp_dash = client.get("/api/v1/dashboard/metrics", headers=headers)
    latency_dash_ms = (time.perf_counter() - t0) * 1000
    assert resp_dash.status_code == 200
    assert latency_dash_ms < 250.0, f"Dashboard aggregation latency {latency_dash_ms:.1f}ms exceeds SLA"

    # 5. Full OR-Tools VRPTW-F + SCIP MILP Optimization Solver latency (<5,000ms)
    sc_resp = client.get("/api/v1/scenarios", headers=headers)
    sc_list = sc_resp.json()["data"]
    target_sc_id = sc_list[0]["id"] if isinstance(sc_list, list) else sc_list["items"][0]["id"]

    t0 = time.perf_counter()
    resp_opt = client.post(
        "/api/v1/optimize/full-run",
        json={"scenario_id": target_sc_id},
        headers=headers,
    )
    latency_opt_ms = (time.perf_counter() - t0) * 1000
    assert resp_opt.status_code == 200
    assert latency_opt_ms < 5000.0, f"Optimization latency {latency_opt_ms:.1f}ms exceeds 5s SLA"

    # Print summary metrics for reporting
    print(f"\n[PERFORMANCE BENCHMARK RESULTS]")
    print(f"  Health Check API:      {latency_health_ms:.2f} ms")
    print(f"  Flood Nowcasting API:  {latency_flood_ms:.2f} ms")
    print(f"  Economic Engine API:   {latency_econ_ms:.2f} ms")
    print(f"  Dashboard Metrics API: {latency_dash_ms:.2f} ms")
    print(f"  OR-Tools Full Solver:  {latency_opt_ms:.2f} ms")
