# -*- coding: utf-8 -*-
"""Hydrate All 3 HCMC Clusters in fec_local.db with Real OpenStreetMap Arterial Road Graphs
and Re-Run Flood-Aware Dijkstra + OR-Tools Optimization.
"""

import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from sqlalchemy import desc
from app.core.database import SessionLocal, ensure_schema_migrations
from app.models.schema import Dataset, DatasetVersion, Scenario
from app.schemas.optimization import FullOptimizationRequest
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.road_network.osm_network_service import OsmRoadNetworkService


TARGET_DOMAINS = (
    "CLUSTER_1_SOUTH_SAIGON_EPZ",
    "CLUSTER_2_THUDUC_EAST_EPZ",
    "CLUSTER_3_WEST_SAIGON_IZ",
)


def main():
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        osm_svc = OsmRoadNetworkService(db)
        orch = OptimizationOrchestrator(db)

        for domain in TARGET_DOMAINS:
            ds = db.query(Dataset).filter(Dataset.domain == domain).first()
            if not ds:
                print(f"[SKIP] Missing dataset {domain}")
                continue
            ver = (
                db.query(DatasetVersion)
                .filter(DatasetVersion.dataset_id == ds.id)
                .order_by(desc(DatasetVersion.version_no))
                .first()
            )
            if not ver:
                continue

            print(f"\n=== Hydrating OSM Real Street Network: {ds.name} ({ver.id[:8]}) ===")
            stats = osm_svc.hydrate_dataset_osm_network(
                dataset_version_id=ver.id,
                replace_existing=True,
                max_pairs=34,
                max_segments=580,
                allow_network=True,
            )
            print(
                f"  [OSM] status={stats['status']} | segments={stats.get('segments_created')} | "
                f"intersections={stats.get('unique_intersections')} | named_streets={stats.get('named_streets_count')} | "
                f"avg_verts={stats.get('avg_vertices_per_segment')}"
            )
            print(f"  [OSM] sample streets: {stats.get('sample_streets', [])[:8]}")

            # Re-run latest scenario optimization using the brand-new Flood-Aware OSM Graph!
            sc = (
                db.query(Scenario)
                .filter(Scenario.dataset_version_id == ver.id)
                .order_by(desc(Scenario.created_at))
                .first()
            )
            if sc:
                res = orch.run_full_optimization(
                    FullOptimizationRequest(scenario_id=sc.id),
                    persist_to_db=True,
                )
                led = res.financial_ledger
                active = [r for r in res.routing.routes if r.orders_serviced]
                print(
                    f"  [OPT] ({sc.rainfall_accum_3h_mm}mm / +{sc.peak_tide_level_m}m) | "
                    f"Base={led.baseline_teel_vnd:,} | Opt={led.optimized_teel_vnd:,} | "
                    f"ROI={led.roi_multiplier} | ActiveVeh={len(active)}/{len(res.routing.routes)} | "
                    f"SolveMs={res.routing.solve_time_ms}ms"
                )
                for r in active[:4]:
                    poly_n = len(r.route_geometry or [])
                    print(
                        f"    -> {r.vehicle_type} ({r.strategy.value}, wading={r.max_wading_depth_cm}cm): "
                        f"{r.total_distance_km}km | max_d={r.max_water_depth_cm}cm | poly_pts={poly_n} | "
                        f"src={r.routing_engine_source} | via={r.bypass_corridor}"
                    )
    finally:
        db.close()


if __name__ == "__main__":
    main()
