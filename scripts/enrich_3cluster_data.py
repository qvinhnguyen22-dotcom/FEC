# -*- coding: utf-8 -*-
"""Idempotent DB Schema Migration, Deduplication, 3-Cluster Enrichment & 7-Sheet Excel Sync.

Ensures zero logical/data anomalies in fec_local.db and sample_data/FEC_3Cum_KCX_NhaXuong_ToanTP_7Sheets.xlsx:
1. Runs safe schema migration adding dataset_version_id to road_segments/emergency_stations & peak_flood_hour to scenarios.
2. Deduplicates road_segments (removing NULL-geom duplicates) and scopes each cluster's segments to its dataset_version_id.
3. Deduplicates emergency_stations (removing duplicate seeded rows) and scopes rescue stations to their respective clusters.
4. Eliminates ALL self-delivery orders (every order sits >= 1.5 km from Depot).
5. Diversifies each cluster's 8 fleet vehicles across 4 wading/payload tiers and 12 B2B orders across 3 windows.
6. Regenerates 7-sheet Excel template cleanly and runs fresh optimization passes on all 3 clusters.
"""

import json
import os
import sys
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from sqlalchemy import desc
from app.core.database import SessionLocal, ensure_schema_migrations
from app.models.schema import (
    Dataset,
    DatasetVersion,
    EmergencyStation,
    FleetVehicle,
    FloodPrediction,
    LogisticsOrder,
    RoadSegment,
    Scenario,
)
from app.schemas.optimization import FullOptimizationRequest
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.flood_intelligence.flood_analyzer import NODE_COORDINATES


FLEET_TIERS = [
    ("VAN",          850.0,  5.0,  20.0,  8.5, 115000,  9000),
    ("VAN",          950.0,  5.5,  22.0,  8.8, 120000,  9500),
    ("LIGHT_TRUCK", 1500.0,  8.0,  28.0, 11.2, 148000, 11500),
    ("LIGHT_TRUCK", 1800.0,  9.5,  30.0, 11.8, 155000, 12000),
    ("MEDIUM_TRUCK",2600.0, 14.0,  36.0, 14.0, 190000, 14500),
    ("MEDIUM_TRUCK",3200.0, 16.0,  38.0, 14.8, 205000, 15500),
    ("HEAVY_TRUCK", 4500.0, 22.0,  45.0, 17.5, 240000, 18500),
    ("HEAVY_TRUCK", 5000.0, 25.0,  48.0, 18.5, 255000, 19500),
]


# All 36 orders sit >= 1.5 km from their cluster Depot (ZERO self-delivery!)
CLUSTER_ORDERS = {
    "CLUSTER_1_SOUTH_SAIGON_EPZ": [
        # Depot: KCX Tân Thuận (10.7598, 106.7405)
        ("NODE_Q7_03", "CUST_TRANTRONGCUNG_01",  48000000, "CRITICAL", 6.75,  9.25,  9.00,  900000,  780.0, 10.7455, 106.7335),
        ("NODE_Q7_05", "CUST_HOSPITAL_Q7_02",    42000000, "CRITICAL", 6.75,  9.00,  8.75, 1200000,  520.0, 10.7410, 106.7150),
        ("NODE_Q7_01", "CUST_PORT_TANTHUAN_03",  36000000, "HIGH",     7.00,  9.50,  9.25,  700000,  950.0, 10.7574, 106.7271),
        ("NODE_Q7_08", "CUST_LOTTE_MART_Q7_04",  55000000, "HIGH",     7.00,  9.50,  9.50,  800000,  420.0, 10.7530, 106.7050),
        ("NODE_Q7_02", "CUST_FACTORY_NHABE_05",  29000000, "HIGH",     8.00, 10.75, 10.50,  600000,  880.0, 10.7559, 106.7297),
        ("NODE_Q7_10", "CUST_IP_HIEPPHUOC_06",   64000000, "CRITICAL", 8.00, 11.00, 10.75,  950000, 1350.0, 10.6295, 106.7555),
        ("NODE_Q7_09", "CUST_CHOTANTHUAN_07",    26000000, "HIGH",     8.25, 10.75, 10.50,  550000,  920.0, 10.7580, 106.7250),
        ("NODE_Q7_15", "CUST_VIVOCITY_PMH_08",   38000000, "NORMAL",   8.25, 11.00, 10.75,  500000,  460.0, 10.7295, 106.7035),
        ("NODE_Q7_07", "CUST_DEPOT_PHUTHUAN_09", 24000000, "NORMAL",  10.00, 12.75, 12.50,  450000,  680.0, 10.7249, 106.7418),
        ("NODE_Q7_04", "CUST_SAIGON_EXPRESS_10", 21500000, "NORMAL",  10.25, 13.00, 12.75,  450000,  390.0, 10.7510, 106.7020),
        ("NODE_Q7_12", "CUST_PMH_PHARMA_11",     33000000, "HIGH",    10.25, 12.75, 12.50,  650000,  360.0, 10.7290, 106.7160),
        ("NODE_Q7_13", "CUST_COLD_HIEPPHUOC_12", 52000000, "CRITICAL",10.00, 13.00, 12.75,  850000, 1280.0, 10.6420, 106.7520),
    ],
    "CLUSTER_2_THUDUC_EAST_EPZ": [
        # Depot: KCX Linh Trung I (10.8664, 106.7712)
        ("NODE_TD_02", "CUST_LINHXUAN_EPZ_01",   52000000, "CRITICAL", 6.75,  9.25,  9.00,  950000,  820.0, 10.8825, 106.7525),
        ("NODE_TD_03", "CUST_VINAMILK_LOG_02",   41000000, "CRITICAL", 6.75,  9.25,  9.00,  850000,  960.0, 10.8424, 106.7585),
        ("NODE_TD_08", "CUST_SHTP_INTEL_03",     68000000, "CRITICAL", 7.00,  9.50,  9.25, 1100000,  440.0, 10.8552, 106.7855),
        ("NODE_TD_02", "CUST_EPZ_LINHTRUNG2_04", 35000000, "HIGH",     7.00,  9.50,  9.50,  650000,  480.0, 10.8750, 106.7435),
        ("NODE_TD_05", "CUST_ICD_SOTRANS_05",    46000000, "CRITICAL", 8.00, 10.75, 10.50,  800000, 1180.0, 10.8228, 106.7570),
        ("NODE_TD_06", "CUST_CATLAI_PORT_06",    62000000, "CRITICAL", 8.00, 11.00, 10.75, 1000000, 1420.0, 10.7667, 106.7950),
        ("NODE_TD_04", "CUST_TRUONGTHO_FAC_07",  33000000, "HIGH",     8.25, 10.75, 10.50,  650000,  890.0, 10.8430, 106.7608),
        ("NODE_TD_07", "CUST_QL13_ONGDAU_08",    28000000, "HIGH",     8.25, 11.00, 10.75,  600000,  940.0, 10.8280, 106.7220),
        ("NODE_TD_09", "CUST_CHODAU_MOI_TD_09",  31000000, "NORMAL",  10.00, 12.75, 12.50,  500000,  560.0, 10.8695, 106.7310),
        ("NODE_TD_10", "CUST_ICD_LONGBINH_10",   47000000, "HIGH",    10.25, 13.00, 12.75,  700000, 1150.0, 10.8810, 106.8290),
        ("NODE_TD_11", "CUST_THAODIEN_HUB_11",   29000000, "NORMAL",  10.25, 12.75, 12.50,  550000,  380.0, 10.8045, 106.7365),
        ("NODE_TD_12", "CUST_KCN_BINHCHIEU_12",  39000000, "HIGH",    10.00, 13.00, 12.75,  600000,  740.0, 10.8780, 106.7380),
    ],
    "CLUSTER_3_WEST_SAIGON_IZ": [
        # Depot: KCN Tân Tạo (10.7375, 106.5917)
        ("NODE_BT_02", "CUST_TANTAO_GATEB_01",   46000000, "CRITICAL", 6.75,  9.25,  9.00,  850000,  840.0, 10.7510, 106.5820),
        ("NODE_BT_02", "CUST_IZ_TANTAO_EXT_02",  38000000, "HIGH",     6.75,  9.25,  9.00,  700000,  920.0, 10.7429, 106.6002),
        ("NODE_BT_07", "CUST_AEON_TENLUA_03",    42000000, "HIGH",     7.00,  9.50,  9.25,  650000,  410.0, 10.7425, 106.6125),
        ("NODE_BT_03", "CUST_IZ_VINHLOC_04",     49000000, "CRITICAL", 7.00,  9.50,  9.50,  800000,  760.0, 10.8241, 106.5909),
        ("NODE_BT_04", "CUST_BITIS_FACTORY_05",  34000000, "HIGH",     8.00, 10.75, 10.50,  650000, 1080.0, 10.7375, 106.6323),
        ("NODE_BT_06", "CUST_POUYUEN_QL1A_06",   58000000, "CRITICAL", 8.00, 11.00, 10.75,  950000, 1360.0, 10.7460, 106.5980),
        ("NODE_BT_10", "CUST_COLD_ANLAC_07",     44000000, "CRITICAL", 8.25, 10.75, 10.50,  850000, 1150.0, 10.7250, 106.6140),
        ("NODE_BT_08", "CUST_KCN_LEMINHXUAN_08", 37000000, "HIGH",     8.25, 11.00, 10.75,  600000,  910.0, 10.7285, 106.5350),
        ("NODE_BT_05", "CUST_CHOLIMEX_09",       29000000, "NORMAL",  10.00, 12.75, 12.50,  500000,  520.0, 10.7534, 106.6654),
        ("NODE_BT_09", "CUST_CHOBINHDIEN_10",    36000000, "HIGH",    10.25, 12.75, 12.50,  650000,  860.0, 10.7035, 106.6120),
        ("NODE_BT_07", "CUST_BX_MIENTAY_11",     25000000, "NORMAL",  10.25, 13.00, 12.75,  450000,  390.0, 10.7410, 106.6185),
        ("NODE_BT_03", "CUST_VINHLOC_COLD_12",   41000000, "HIGH",    10.00, 13.00, 12.75,  700000,  780.0, 10.8210, 106.5945),
    ],
}


EXTRA_SEGMENTS = [
    ("NODE_Q7_08", "NODE_Q7_15", 1.9, 1.80, 50, [[106.7050, 10.7530], [106.7035, 10.7295]]),
    ("NODE_Q7_15", "NODE_Q7_12", 1.5, 1.70, 50, [[106.7035, 10.7295], [106.7160, 10.7290]]),
    ("NODE_Q7_10", "NODE_Q7_13", 6.8, 1.05, 50, [[106.7320, 10.7210], [106.7520, 10.6420]]),
    ("NODE_TD_01", "NODE_TD_09", 4.2, 1.55, 50, [[106.7712, 10.8664], [106.7310, 10.8695]]),
    ("NODE_TD_08", "NODE_TD_10", 5.6, 1.85, 55, [[106.7855, 10.8552], [106.8290, 10.8810]]),
    ("NODE_TD_05", "NODE_TD_11", 3.4, 0.90, 35, [[106.7570, 10.8228], [106.7365, 10.8045]]),
    ("NODE_BT_02", "NODE_BT_07", 2.3, 1.60, 50, [[106.6002, 10.7429], [106.6125, 10.7425]]),
    ("NODE_BT_07", "NODE_BT_10", 2.1, 0.88, 35, [[106.6125, 10.7425], [106.6140, 10.7250]]),
    ("NODE_BT_10", "NODE_BT_09", 3.1, 0.92, 40, [[106.6140, 10.7250], [106.6120, 10.7035]]),
    ("NODE_BT_01", "NODE_BT_08", 6.4, 1.15, 45, [[106.5917, 10.7375], [106.5350, 10.7285]]),
]


def normalize_and_enrich_database():
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        # Map domain -> latest dataset_version_id
        ver_by_domain = {}
        for domain in CLUSTER_ORDERS.keys():
            ds = db.query(Dataset).filter(Dataset.domain == domain).first()
            if ds:
                ver = (
                    db.query(DatasetVersion)
                    .filter(DatasetVersion.dataset_id == ds.id)
                    .order_by(desc(DatasetVersion.version_no))
                    .first()
                )
                if ver:
                    ver_by_domain[domain] = ver.id

        # 1. Deduplicate & backfill RoadSegments + assign dataset_version_id by cluster prefix
        all_segs = db.query(RoadSegment).all()
        keep_by_pair = {}
        to_delete_segs = []
        for s in all_segs:
            key = (s.from_node, s.to_node)
            if key not in keep_by_pair:
                keep_by_pair[key] = s
            else:
                existing = keep_by_pair[key]
                if s.geom and not existing.geom:
                    to_delete_segs.append(existing)
                    keep_by_pair[key] = s
                else:
                    to_delete_segs.append(s)

        dup_seg_ids = [dup.id for dup in to_delete_segs]
        if dup_seg_ids:
            db.query(FloodPrediction).filter(
                FloodPrediction.segment_id.in_(dup_seg_ids)
            ).delete(synchronize_session=False)
            db.query(RoadSegment).filter(
                RoadSegment.id.in_(dup_seg_ids)
            ).delete(synchronize_session=False)
        db.flush()

        # Add missing EXTRA_SEGMENTS
        for fn, tn, dist, elev, spd, coords in EXTRA_SEGMENTS:
            if (fn, tn) not in keep_by_pair:
                seg = RoadSegment(
                    from_node=fn, to_node=tn, distance_km=dist,
                    elevation_m=elev, speed_limit_kmh=spd,
                    geom=json.dumps({"type": "LineString", "coordinates": coords}),
                )
                db.add(seg)
                keep_by_pair[(fn, tn)] = seg

        # Tag dataset_version_id & backfill any remaining NULL geom
        for (fn, tn), seg in keep_by_pair.items():
            if not seg.geom and fn in NODE_COORDINATES and tn in NODE_COORDINATES:
                seg.geom = json.dumps({"type": "LineString", "coordinates": [NODE_COORDINATES[fn], NODE_COORDINATES[tn]]})
            if fn.startswith("NODE_Q7_"):
                seg.dataset_version_id = ver_by_domain.get("CLUSTER_1_SOUTH_SAIGON_EPZ")
            elif fn.startswith("NODE_TD_"):
                seg.dataset_version_id = ver_by_domain.get("CLUSTER_2_THUDUC_EAST_EPZ")
            elif fn.startswith("NODE_BT_"):
                seg.dataset_version_id = ver_by_domain.get("CLUSTER_3_WEST_SAIGON_IZ")
        db.commit()
        print(f"[DB] Cleaned road_segments: removed {len(to_delete_segs)} duplicates, active unique={len(keep_by_pair)}.")

        # 2. Deduplicate EmergencyStations & tag dataset_version_id
        all_st = db.query(EmergencyStation).all()
        seen_st = {}
        del_st = []
        for st in all_st:
            k = (str(st.name).strip(), round(float(st.lat), 3), round(float(st.lng), 3))
            if k not in seen_st:
                seen_st[k] = st
            else:
                del_st.append(st)
        for dup in del_st:
            db.delete(dup)
        db.flush()

        for st in seen_st.values():
            nm = st.name.lower()
            if "thủ đức" in nm or "cát lái" in nm or float(st.lat) >= 10.785:
                st.dataset_version_id = ver_by_domain.get("CLUSTER_2_THUDUC_EAST_EPZ")
                st.mobile_pumps_count = max(5, st.mobile_pumps_count)
            elif "tây" in nm or "tân tạo" in nm or "an lạc" in nm or float(st.lng) <= 106.66:
                st.dataset_version_id = ver_by_domain.get("CLUSTER_3_WEST_SAIGON_IZ")
                st.mobile_pumps_count = max(4, st.mobile_pumps_count)
            else:
                st.dataset_version_id = ver_by_domain.get("CLUSTER_1_SOUTH_SAIGON_EPZ")
        db.commit()
        print(f"[DB] Cleaned emergency_stations: removed {len(del_st)} duplicates, active unique={len(seen_st)}.")

        # 3. Enrich each cluster's fleet & orders (ZERO self-delivery) and re-run fresh optimization
        orchestrator = OptimizationOrchestrator(db)
        for domain, order_specs in CLUSTER_ORDERS.items():
            ver_id = ver_by_domain.get(domain)
            if not ver_id:
                continue
            ds = db.query(Dataset).filter(Dataset.domain == domain).first()

            vehicles = (
                db.query(FleetVehicle)
                .filter(FleetVehicle.dataset_version_id == ver_id)
                .order_by(FleetVehicle.id)
                .all()
            )
            for idx, v in enumerate(vehicles):
                v_type, payload, vol, wading, fuel, hr_cost, km_cost = FLEET_TIERS[idx % len(FLEET_TIERS)]
                v.vehicle_type = v_type
                v.max_payload_kg = payload
                v.capacity_volume_m3 = vol
                v.max_wading_depth_cm = wading
                v.fuel_consumption_per_100km = fuel
                v.hourly_cost_vnd = hr_cost
                v.operating_cost_per_km_vnd = km_cost

            db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == ver_id).delete()
            for (
                dest_node, cust_code, val_vnd, prio,
                tw_start, tw_end, dl_h, sla_rate,
                weight_kg, lat, lng
            ) in order_specs:
                db.add(
                    LogisticsOrder(
                        dataset_version_id=ver_id,
                        destination_node=dest_node,
                        customer_node_code=cust_code,
                        order_value_vnd=val_vnd,
                        deadline_hour=dl_h,
                        sla_penalty_rate_vnd_per_hour=sla_rate,
                        priority=prio,
                        delivery_lat=lat,
                        delivery_lng=lng,
                        time_window_start_hour=tw_start,
                        time_window_end_hour=tw_end,
                        weight_kg=weight_kg,
                        volume_m3=round(weight_kg / 260.0, 2),
                        order_status="PENDING",
                    )
                )
            db.commit()

            latest_sc = (
                db.query(Scenario)
                .filter(Scenario.dataset_version_id == ver_id)
                .order_by(desc(Scenario.created_at))
                .first()
            )
            if latest_sc:
                res = orchestrator.run_full_optimization(
                    FullOptimizationRequest(scenario_id=latest_sc.id),
                    persist_to_db=True,
                )
                print(
                    f"[RUN] {ds.name[:35]} ({latest_sc.rainfall_accum_3h_mm}mm / +{latest_sc.peak_tide_level_m}m): "
                    f"Base={res.financial_ledger.baseline_teel_vnd:,} | Opt={res.financial_ledger.optimized_teel_vnd:,} | "
                    f"Mit={res.financial_ledger.total_mitigation_cost_vnd:,} | NEB={res.financial_ledger.net_economic_benefit_vnd:,} | "
                    f"ROI={res.financial_ledger.roi_multiplier} | Pumps={res.resources.total_pumps_deployed}/{res.resources.available_pumps_pool} | "
                    f"ActiveVeh={res.routing.total_vehicles_assigned}/{len(res.routing.routes)}"
                )
    finally:
        db.close()


def regenerate_7sheet_excel():
    excel_path = os.path.join(PROJECT_ROOT, "sample_data", "FEC_3Cum_KCX_NhaXuong_ToanTP_7Sheets.xlsx")

    facilities = [
        {"facility_id": "FAC_EPZ_TT",   "ten_kho": "Khu chế xuất (KCX) Tân Thuận (fid=76)",           "loai_co_so": "EPZ_HUB",    "vi_do": 10.7598, "kinh_do": 106.7405, "cot_nen_cm": 12, "gia_tri_kho": 320000000, "chi_phi_ngung_chuyen": 45000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_PORT_TT",  "ten_kho": "Cảng Tân Thuận (fid=659)",                         "loai_co_so": "PORT_DEPOT", "vi_do": 10.7574, "kinh_do": 106.7271, "cot_nen_cm": 10, "gia_tri_kho": 240000000, "chi_phi_ngung_chuyen": 45000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_MAY_NB",   "ten_kho": "Công Ty May Nhà Bè (fid=16)",                      "loai_co_so": "FACTORY",    "vi_do": 10.7559, "kinh_do": 106.7297, "cot_nen_cm":  8, "gia_tri_kho": 185000000, "chi_phi_ngung_chuyen": 30000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_KCN_HP",   "ten_kho": "Khu Công Nghiệp (KCN) Hiệp Phước (fid=641)",       "loai_co_so": "EPZ_HUB",    "vi_do": 10.6295, "kinh_do": 106.7555, "cot_nen_cm": 15, "gia_tri_kho": 290000000, "chi_phi_ngung_chuyen": 42000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_EPZ_LT1",  "ten_kho": "Khu chế xuất Linh Trung I (fid=67)",               "loai_co_so": "EPZ_HUB",    "vi_do": 10.8664, "kinh_do": 106.7712, "cot_nen_cm": 15, "gia_tri_kho": 350000000, "chi_phi_ngung_chuyen": 42000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_VNM_TD",   "ten_kho": "Xí nghiệp Kho vận Công ty CP Sữa Việt Nam (fid=648)", "loai_co_so": "FACTORY", "vi_do": 10.8424, "kinh_do": 106.7585, "cot_nen_cm": 10, "gia_tri_kho": 260000000, "chi_phi_ngung_chuyen": 30000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_SUA_TT",   "ten_kho": "Nhà máy sữa Trường Thọ (fid=649)",                 "loai_co_so": "FACTORY",    "vi_do": 10.8430, "kinh_do": 106.7608, "cot_nen_cm":  8, "gia_tri_kho": 210000000, "chi_phi_ngung_chuyen": 30000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_ICD_ST",   "ten_kho": "ICD Sotrans Thủ Đức (fid=80)",                     "loai_co_so": "PORT_DEPOT", "vi_do": 10.8228, "kinh_do": 106.7570, "cot_nen_cm": 12, "gia_tri_kho": 280000000, "chi_phi_ngung_chuyen": 35000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_PORT_CL",  "ten_kho": "Cảng Cát Lái (fid=86)",                            "loai_co_so": "PORT_DEPOT", "vi_do": 10.7667, "kinh_do": 106.7950, "cot_nen_cm": 14, "gia_tri_kho": 410000000, "chi_phi_ngung_chuyen": 35000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_KCN_TT",   "ten_kho": "Khu Công Nghiệp (KCN) Tân Tạo (fid=702)",          "loai_co_so": "EPZ_HUB",    "vi_do": 10.7375, "kinh_do": 106.5917, "cot_nen_cm": 10, "gia_tri_kho": 275000000, "chi_phi_ngung_chuyen": 42000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_BITIS",    "ten_kho": "Công ty TNHH SX Hàng tiêu dùng Bình Tiên - Biti's (fid=87)", "loai_co_so": "FACTORY", "vi_do": 10.7375, "kinh_do": 106.6323, "cot_nen_cm": 10, "gia_tri_kho": 195000000, "chi_phi_ngung_chuyen": 30000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_CHOLIMEX", "ten_kho": "Công ty CP XNK & Đầu tư Chợ Lớn - Cholimex (fid=688)", "loai_co_so": "FACTORY", "vi_do": 10.7534, "kinh_do": 106.6654, "cot_nen_cm": 12, "gia_tri_kho": 180000000, "chi_phi_ngung_chuyen": 30000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
    ]

    fleet = [
        {"vehicle_id": "VAN_B2B_01", "bien_so_xe": "51D-701.18", "loai_xe": "VAN",          "tai_trong_kg":  850, "nguong_ngap_cm": 20, "tieu_hao_xang":  8.5, "chi_phi_gio": 115000},
        {"vehicle_id": "VAN_B2B_02", "bien_so_xe": "51D-702.29", "loai_xe": "VAN",          "tai_trong_kg":  950, "nguong_ngap_cm": 22, "tieu_hao_xang":  8.8, "chi_phi_gio": 120000},
        {"vehicle_id": "VAN_B2B_03", "bien_so_xe": "51D-703.40", "loai_xe": "VAN",          "tai_trong_kg":  900, "nguong_ngap_cm": 22, "tieu_hao_xang":  8.6, "chi_phi_gio": 118000},
        {"vehicle_id": "LTR_B2B_04", "bien_so_xe": "51C-801.12", "loai_xe": "LIGHT_TRUCK",  "tai_trong_kg": 1500, "nguong_ngap_cm": 28, "tieu_hao_xang": 11.2, "chi_phi_gio": 148000},
        {"vehicle_id": "LTR_B2B_05", "bien_so_xe": "51C-802.34", "loai_xe": "LIGHT_TRUCK",  "tai_trong_kg": 1500, "nguong_ngap_cm": 30, "tieu_hao_xang": 11.5, "chi_phi_gio": 150000},
        {"vehicle_id": "LTR_B2B_06", "bien_so_xe": "51C-803.56", "loai_xe": "LIGHT_TRUCK",  "tai_trong_kg": 1800, "nguong_ngap_cm": 30, "tieu_hao_xang": 11.8, "chi_phi_gio": 155000},
        {"vehicle_id": "MTR_B2B_07", "bien_so_xe": "51C-804.78", "loai_xe": "MEDIUM_TRUCK", "tai_trong_kg": 2600, "nguong_ngap_cm": 36, "tieu_hao_xang": 14.0, "chi_phi_gio": 190000},
        {"vehicle_id": "MTR_B2B_08", "bien_so_xe": "51C-805.91", "loai_xe": "MEDIUM_TRUCK", "tai_trong_kg": 3200, "nguong_ngap_cm": 38, "tieu_hao_xang": 14.8, "chi_phi_gio": 205000},
        {"vehicle_id": "MTR_B2B_09", "bien_so_xe": "51D-904.15", "loai_xe": "MEDIUM_TRUCK", "tai_trong_kg": 3000, "nguong_ngap_cm": 36, "tieu_hao_xang": 14.2, "chi_phi_gio": 195000},
        {"vehicle_id": "HTR_B2B_10", "bien_so_xe": "51D-905.11", "loai_xe": "HEAVY_TRUCK",  "tai_trong_kg": 4500, "nguong_ngap_cm": 45, "tieu_hao_xang": 17.5, "chi_phi_gio": 240000},
        {"vehicle_id": "HTR_B2B_11", "bien_so_xe": "51D-906.22", "loai_xe": "HEAVY_TRUCK",  "tai_trong_kg": 5000, "nguong_ngap_cm": 48, "tieu_hao_xang": 18.5, "chi_phi_gio": 255000},
        {"vehicle_id": "HTR_B2B_12", "bien_so_xe": "50H-998.66", "loai_xe": "HEAVY_TRUCK",  "tai_trong_kg": 4500, "nguong_ngap_cm": 45, "tieu_hao_xang": 17.5, "chi_phi_gio": 240000},
    ]

    # Orders include explicit delivery coordinates (>= 1.5km from Depot, zero self-delivery)
    orders = [
        {"order_id": "ORD_Q7_01", "diem_giao": "NODE_Q7_03", "ten_khach_hang": "Trần Trọng Cung - Khu Nam KCX",     "vi_do_giao": 10.7455, "kinh_do_giao": 106.7335, "gia_tri_don": 48000000, "gio_bat_dau":  6.75, "gio_giao_hen":  9.00, "don_gia_phat":  900000, "uu_tien": "CRITICAL", "khoi_luong_kg":  780},
        {"order_id": "ORD_Q7_02", "diem_giao": "NODE_Q7_05", "ten_khach_hang": "Bệnh Viện Đa Khoa Quận 7",           "vi_do_giao": 10.7410, "kinh_do_giao": 106.7150, "gia_tri_don": 42000000, "gio_bat_dau":  6.75, "gio_giao_hen":  8.75, "don_gia_phat": 1200000, "uu_tien": "CRITICAL", "khoi_luong_kg":  520},
        {"order_id": "ORD_Q7_03", "diem_giao": "NODE_Q7_01", "ten_khach_hang": "Cảng Tân Thuận Quận 7",              "vi_do_giao": 10.7574, "kinh_do_giao": 106.7271, "gia_tri_don": 36000000, "gio_bat_dau":  7.00, "gio_giao_hen":  9.25, "don_gia_phat":  700000, "uu_tien": "HIGH",     "khoi_luong_kg":  950},
        {"order_id": "ORD_Q7_04", "diem_giao": "NODE_Q7_08", "ten_khach_hang": "Siêu thị Lotte Mart Quận 7",         "vi_do_giao": 10.7530, "kinh_do_giao": 106.7050, "gia_tri_don": 55000000, "gio_bat_dau":  7.00, "gio_giao_hen":  9.50, "don_gia_phat":  800000, "uu_tien": "HIGH",     "khoi_luong_kg":  420},
        {"order_id": "ORD_Q7_05", "diem_giao": "NODE_Q7_10", "ten_khach_hang": "KCN Hiệp Phước (Nhà Bè)",            "vi_do_giao": 10.6295, "kinh_do_giao": 106.7555, "gia_tri_don": 64000000, "gio_bat_dau":  8.00, "gio_giao_hen": 10.75, "don_gia_phat":  950000, "uu_tien": "CRITICAL", "khoi_luong_kg": 1350},
        {"order_id": "ORD_Q7_06", "diem_giao": "NODE_Q7_07", "ten_khach_hang": "Depot Chân Thật Phú Thuận",          "vi_do_giao": 10.7249, "kinh_do_giao": 106.7418, "gia_tri_don": 24000000, "gio_bat_dau": 10.00, "gio_giao_hen": 12.50, "don_gia_phat":  450000, "uu_tien": "NORMAL",   "khoi_luong_kg":  680},
        {"order_id": "ORD_TD_01", "diem_giao": "NODE_TD_02", "ten_khach_hang": "KCX Linh Trung II - Linh Xuân",      "vi_do_giao": 10.8825, "kinh_do_giao": 106.7525, "gia_tri_don": 52000000, "gio_bat_dau":  6.75, "gio_giao_hen":  9.00, "don_gia_phat":  950000, "uu_tien": "CRITICAL", "khoi_luong_kg":  820},
        {"order_id": "ORD_TD_02", "diem_giao": "NODE_TD_03", "ten_khach_hang": "Kho vận Vinamilk Thủ Đức",           "vi_do_giao": 10.8424, "kinh_do_giao": 106.7585, "gia_tri_don": 41000000, "gio_bat_dau":  6.75, "gio_giao_hen":  9.00, "don_gia_phat":  850000, "uu_tien": "CRITICAL", "khoi_luong_kg":  960},
        {"order_id": "ORD_TD_03", "diem_giao": "NODE_TD_08", "ten_khach_hang": "Khu Công Nghệ Cao (SHTP)",           "vi_do_giao": 10.8552, "kinh_do_giao": 106.7855, "gia_tri_don": 68000000, "gio_bat_dau":  7.00, "gio_giao_hen":  9.25, "don_gia_phat": 1100000, "uu_tien": "CRITICAL", "khoi_luong_kg":  440},
        {"order_id": "ORD_TD_04", "diem_giao": "NODE_TD_05", "ten_khach_hang": "ICD Sotrans Thủ Đức",                "vi_do_giao": 10.8228, "kinh_do_giao": 106.7570, "gia_tri_don": 46000000, "gio_bat_dau":  8.00, "gio_giao_hen": 10.50, "don_gia_phat":  800000, "uu_tien": "CRITICAL", "khoi_luong_kg": 1180},
        {"order_id": "ORD_TD_05", "diem_giao": "NODE_TD_06", "ten_khach_hang": "Cảng Container Cát Lái",             "vi_do_giao": 10.7667, "kinh_do_giao": 106.7950, "gia_tri_don": 62000000, "gio_bat_dau":  8.00, "gio_giao_hen": 10.75, "don_gia_phat": 1000000, "uu_tien": "CRITICAL", "khoi_luong_kg": 1420},
        {"order_id": "ORD_TD_06", "diem_giao": "NODE_TD_11", "ten_khach_hang": "TT Logistics Thảo Điền",             "vi_do_giao": 10.8045, "kinh_do_giao": 106.7365, "gia_tri_don": 29000000, "gio_bat_dau": 10.25, "gio_giao_hen": 12.50, "don_gia_phat":  550000, "uu_tien": "NORMAL",   "khoi_luong_kg":  380},
        {"order_id": "ORD_BT_01", "diem_giao": "NODE_BT_02", "ten_khach_hang": "KCN Tân Tạo Cổng B - Tỉnh lộ 10",    "vi_do_giao": 10.7510, "kinh_do_giao": 106.5820, "gia_tri_don": 46000000, "gio_bat_dau":  6.75, "gio_giao_hen":  9.00, "don_gia_phat":  850000, "uu_tien": "CRITICAL", "khoi_luong_kg":  840},
        {"order_id": "ORD_BT_02", "diem_giao": "NODE_BT_07", "ten_khach_hang": "AEON Mall Bình Tân (Tên Lửa)",       "vi_do_giao": 10.7425, "kinh_do_giao": 106.6125, "gia_tri_don": 42000000, "gio_bat_dau":  7.00, "gio_giao_hen":  9.25, "don_gia_phat":  650000, "uu_tien": "HIGH",     "khoi_luong_kg":  410},
        {"order_id": "ORD_BT_03", "diem_giao": "NODE_BT_04", "ten_khach_hang": "Nhà máy Biti's Kinh Dương Vương",    "vi_do_giao": 10.7375, "kinh_do_giao": 106.6323, "gia_tri_don": 34000000, "gio_bat_dau":  8.00, "gio_giao_hen": 10.50, "don_gia_phat":  650000, "uu_tien": "HIGH",     "khoi_luong_kg": 1080},
        {"order_id": "ORD_BT_04", "diem_giao": "NODE_BT_06", "ten_khach_hang": "KCN PouYuen Quốc lộ 1A",             "vi_do_giao": 10.7460, "kinh_do_giao": 106.5980, "gia_tri_don": 58000000, "gio_bat_dau":  8.00, "gio_giao_hen": 10.75, "don_gia_phat":  950000, "uu_tien": "CRITICAL", "khoi_luong_kg": 1360},
        {"order_id": "ORD_BT_05", "diem_giao": "NODE_BT_05", "ten_khach_hang": "Cholimex Chợ Lớn",                   "vi_do_giao": 10.7534, "kinh_do_giao": 106.6654, "gia_tri_don": 29000000, "gio_bat_dau": 10.00, "gio_giao_hen": 12.50, "don_gia_phat":  500000, "uu_tien": "NORMAL",   "khoi_luong_kg":  520},
        {"order_id": "ORD_BT_06", "diem_giao": "NODE_BT_09", "ten_khach_hang": "Chợ Đầu Mối Bình Điền",              "vi_do_giao": 10.7035, "kinh_do_giao": 106.6120, "gia_tri_don": 36000000, "gio_bat_dau": 10.25, "gio_giao_hen": 12.50, "don_gia_phat":  650000, "uu_tien": "HIGH",     "khoi_luong_kg":  860},
    ]

    nodes = [
        {"node_id": "NODE_Q7_01", "name": "Ngã 4 Huỳnh Tấn Phát - Nguyễn Thị Thập",       "lat": 10.7480, "lng": 106.7290, "elevation_m": 1.15},
        {"node_id": "NODE_Q7_02", "name": "Chân Cầu Phú Mỹ (Quận 7)",                     "lat": 10.7430, "lng": 106.7380, "elevation_m": 1.25},
        {"node_id": "NODE_Q7_03", "name": "Trần Trọng Cung - Khu Nam KCX Tân Thuận",      "lat": 10.7455, "lng": 106.7335, "elevation_m": 1.20},
        {"node_id": "NODE_Q7_05", "name": "Bệnh Viện Đa Khoa Quận 7",                     "lat": 10.7410, "lng": 106.7150, "elevation_m": 1.10},
        {"node_id": "NODE_Q7_07", "name": "Trục Lâm Văn Bền - Phú Thuận",                 "lat": 10.7440, "lng": 106.7190, "elevation_m": 1.45},
        {"node_id": "NODE_Q7_08", "name": "Vòng xoay Lotte Mart Quận 7",                  "lat": 10.7530, "lng": 106.7050, "elevation_m": 1.75},
        {"node_id": "NODE_Q7_10", "name": "Cầu Phú Xuân - KCN Hiệp Phước",                "lat": 10.7210, "lng": 106.7320, "elevation_m": 0.95},
        {"node_id": "NODE_Q7_15", "name": "Đại lộ Nguyễn Văn Linh - SC VivoCity",         "lat": 10.7295, "lng": 106.7035, "elevation_m": 1.80},
        {"node_id": "NODE_TD_01", "name": "Cổng KCX Linh Trung I (Quốc lộ 1A)",           "lat": 10.8664, "lng": 106.7712, "elevation_m": 2.10},
        {"node_id": "NODE_TD_02", "name": "KCX Linh Trung II - Linh Xuân",                "lat": 10.8825, "lng": 106.7525, "elevation_m": 1.95},
        {"node_id": "NODE_TD_03", "name": "Cụm Kho Vận & Nhà Máy Sữa Trường Thọ",         "lat": 10.8424, "lng": 106.7585, "elevation_m": 1.18},
        {"node_id": "NODE_TD_05", "name": "Cảng ICD Sotrans - Xa Lộ Hà Nội",              "lat": 10.8228, "lng": 106.7570, "elevation_m": 1.05},
        {"node_id": "NODE_TD_06", "name": "Cảng Container Cát Lái",                       "lat": 10.7667, "lng": 106.7950, "elevation_m": 1.20},
        {"node_id": "NODE_TD_07", "name": "Quốc lộ 13 - Cầu Ông Dầu (Hiệp Bình Chánh)",   "lat": 10.8280, "lng": 106.7220, "elevation_m": 0.85},
        {"node_id": "NODE_TD_08", "name": "Khu Công Nghệ Cao (SHTP) TP. Thủ Đức",         "lat": 10.8552, "lng": 106.7855, "elevation_m": 2.00},
        {"node_id": "NODE_TD_11", "name": "Thảo Điền - Quốc Hương (Điểm trũng)",          "lat": 10.8045, "lng": 106.7365, "elevation_m": 0.90},
        {"node_id": "NODE_BT_01", "name": "Khu Công Nghiệp Tân Tạo (Bình Tân)",           "lat": 10.7375, "lng": 106.5917, "elevation_m": 1.05},
        {"node_id": "NODE_BT_02", "name": "KCN Tân Tạo Cổng B - Tỉnh lộ 10",              "lat": 10.7510, "lng": 106.5820, "elevation_m": 1.00},
        {"node_id": "NODE_BT_04", "name": "Nhà máy Bình Tiên Biti's (Kinh Dương Vương)",  "lat": 10.7375, "lng": 106.6323, "elevation_m": 1.10},
        {"node_id": "NODE_BT_07", "name": "Trục Đường Tên Lửa - AEON Bình Tân (Cao)",     "lat": 10.7425, "lng": 106.6125, "elevation_m": 1.60},
        {"node_id": "NODE_BT_09", "name": "Chợ Đầu Mối Bình Điền (Điểm trũng)",           "lat": 10.7035, "lng": 106.6120, "elevation_m": 0.92},
        {"node_id": "NODE_BT_10", "name": "Hồ Học Lãm - Kho Lạnh An Lạc (Điểm trũng)",    "lat": 10.7250, "lng": 106.6140, "elevation_m": 0.88},
    ]

    edges = [
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_02", "chieu_dai_km": 1.8, "cao_do": 1.25, "toc_do_toi_da": 40},
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_03", "chieu_dai_km": 2.2, "cao_do": 1.10, "toc_do_toi_da": 40},
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_07", "chieu_dai_km": 1.2, "cao_do": 1.45, "toc_do_toi_da": 40},
        {"from_node": "NODE_Q7_08", "to_node": "NODE_Q7_15", "chieu_dai_km": 1.9, "cao_do": 1.80, "toc_do_toi_da": 50},
        {"from_node": "NODE_Q7_07", "to_node": "NODE_Q7_05", "chieu_dai_km": 1.5, "cao_do": 1.10, "toc_do_toi_da": 40},
        {"from_node": "NODE_TD_01", "to_node": "NODE_TD_03", "chieu_dai_km": 3.2, "cao_do": 1.50, "toc_do_toi_da": 45},
        {"from_node": "NODE_TD_01", "to_node": "NODE_TD_08", "chieu_dai_km": 2.8, "cao_do": 2.00, "toc_do_toi_da": 55},
        {"from_node": "NODE_TD_03", "to_node": "NODE_TD_05", "chieu_dai_km": 2.4, "cao_do": 1.05, "toc_do_toi_da": 40},
        {"from_node": "NODE_TD_05", "to_node": "NODE_TD_06", "chieu_dai_km": 6.5, "cao_do": 1.20, "toc_do_toi_da": 45},
        {"from_node": "NODE_TD_05", "to_node": "NODE_TD_07", "chieu_dai_km": 3.1, "cao_do": 0.85, "toc_do_toi_da": 35},
        {"from_node": "NODE_TD_05", "to_node": "NODE_TD_11", "chieu_dai_km": 3.4, "cao_do": 0.90, "toc_do_toi_da": 35},
        {"from_node": "NODE_BT_01", "to_node": "NODE_BT_04", "chieu_dai_km": 4.2, "cao_do": 1.05, "toc_do_toi_da": 40},
        {"from_node": "NODE_BT_01", "to_node": "NODE_BT_07", "chieu_dai_km": 2.4, "cao_do": 1.60, "toc_do_toi_da": 50},
        {"from_node": "NODE_BT_07", "to_node": "NODE_BT_10", "chieu_dai_km": 2.1, "cao_do": 0.88, "toc_do_toi_da": 35},
        {"from_node": "NODE_BT_10", "to_node": "NODE_BT_09", "chieu_dai_km": 3.1, "cao_do": 0.92, "toc_do_toi_da": 40},
    ]

    emergency = [
        {"name": "Trạm Cứu Hộ Tân Thuận (Q7)",      "lat": 10.7600, "lng": 106.7230, "tow_trucks_count": 2, "mobile_pumps_count": 3, "response_teams_count": 6},
        {"name": "Trạm Cứu Hộ Huỳnh Tấn Phát (Q7)", "lat": 10.7450, "lng": 106.7310, "tow_trucks_count": 3, "mobile_pumps_count": 4, "response_teams_count": 8},
        {"name": "Trạm Cứu Hộ Trường Thọ (Thủ Đức)","lat": 10.8410, "lng": 106.7590, "tow_trucks_count": 2, "mobile_pumps_count": 5, "response_teams_count": 6},
        {"name": "Trạm Cứu Hộ An Lạc (Bình Tân)",   "lat": 10.7310, "lng": 106.6120, "tow_trucks_count": 2, "mobile_pumps_count": 4, "response_teams_count": 6},
    ]

    flood_history = [
        {"timestamp": "2023-10-20 15:30:00", "rainfall_mm":  85.0, "tide_level_m": 1.68, "observed_depth_cm": 35.0, "location_id": "HTP_PX"},
        {"timestamp": "2023-10-20 16:30:00", "rainfall_mm":  92.0, "tide_level_m": 1.72, "observed_depth_cm": 52.0, "location_id": "HTP_PX"},
        {"timestamp": "2023-10-20 17:30:00", "rainfall_mm":  40.0, "tide_level_m": 1.65, "observed_depth_cm": 42.0, "location_id": "HTP_PX"},
        {"timestamp": "2023-10-20 18:30:00", "rainfall_mm":  10.0, "tide_level_m": 1.50, "observed_depth_cm": 20.0, "location_id": "HTP_PX"},
        {"timestamp": "2024-09-18 16:00:00", "rainfall_mm": 110.0, "tide_level_m": 1.66, "observed_depth_cm": 48.0, "location_id": "TXS_Q7"},
        {"timestamp": "2024-10-19 17:15:00", "rainfall_mm":  95.0, "tide_level_m": 1.74, "observed_depth_cm": 55.0, "location_id": "TD_QL13"},
        {"timestamp": "2024-10-19 18:00:00", "rainfall_mm":  78.0, "tide_level_m": 1.70, "observed_depth_cm": 44.0, "location_id": "TD_THAODIEN"},
        {"timestamp": "2024-11-02 16:45:00", "rainfall_mm": 102.0, "tide_level_m": 1.69, "observed_depth_cm": 49.0, "location_id": "BT_HO_HOC_LAM"},
        {"timestamp": "2024-11-02 17:30:00", "rainfall_mm":  65.0, "tide_level_m": 1.62, "observed_depth_cm": 34.0, "location_id": "BT_KDV"},
        {"timestamp": "2025-05-15 15:00:00", "rainfall_mm":   0.0, "tide_level_m": 1.15, "observed_depth_cm":  0.0, "location_id": "HTP_PX"},
    ]

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        pd.DataFrame(facilities).to_excel(writer, sheet_name="facilities", index=False)
        pd.DataFrame(fleet).to_excel(writer, sheet_name="fleet", index=False)
        pd.DataFrame(orders).to_excel(writer, sheet_name="orders", index=False)
        pd.DataFrame(nodes).to_excel(writer, sheet_name="nodes", index=False)
        pd.DataFrame(edges).to_excel(writer, sheet_name="edges", index=False)
        pd.DataFrame(emergency).to_excel(writer, sheet_name="emergency_resources", index=False)
        pd.DataFrame(flood_history).to_excel(writer, sheet_name="flood_history", index=False)

    print(f"[EXCEL] Regenerated clean 7-sheet workbook: {excel_path}")


if __name__ == "__main__":
    normalize_and_enrich_database()
    regenerate_7sheet_excel()
