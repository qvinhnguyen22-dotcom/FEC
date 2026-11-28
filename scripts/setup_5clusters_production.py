# -*- coding: utf-8 -*-
"""Production 5-Cluster Database Normalization, Legacy Junk Cleanup, OSM Hydration & Excel Export.

Actions performed idempotently on `fec_local.db`:
  1. Removes the 3 obsolete/incomplete test datasets from dropdown & DB:
       - 'Tập Dữ Liệu Đơn Hàng Mới Q7 - Tác Chiến Thực Địa' (0 facilities, 0 vehicles)
       - 'Đội Xe & Kho Vận Quận 7' (legacy 4 versions, 0 OSM segments)
       - 'Bộ Dữ Liệu Mẫu Logistics Quận 7' (legacy 1 facility, 0 OSM segments)
  2. Tunes the 3 HCMC clusters to crisp, council-ready showcase scenarios with real OSM graphs:
       - Cụm 1: Nam Sài Gòn (Q7)      -> 95 mm / +1.74 m (clear red vs green detour contrast)
       - Cụm 2: Khu Đông (Thủ Đức)    -> 115 mm / +1.78 m (Xa lộ Hà Nội / Ngã tư Thủ Đức bypass)
       - Cụm 3: Khu Tây (Bình Tân)    -> 0 mm / +1.66 m (dry inland tidal attenuation contrast)
  3. Seeds & OSM-hydrates 2 brand-new out-of-HCMC clusters proving 100% nationwide Data-Agnostic GIS:
       - Cụm 4: ĐBSCL - TP. Cần Thơ   -> 105 mm / +1.85 m (Cảng Cái Cui, KCN Trà Nóc, Ninh Kiều)
       - Cụm 5: Miền Trung - Đà Nẵng  -> 125 mm / +1.65 m (Cảng Tiên Sa, KCN Hòa Khánh, Sân Bay)
  4. Runs full Flood-Aware OSM Dijkstra + OR-Tools + SCIP MILP optimization on all 5 clusters.
  5. Exports standalone ready-to-upload 7-sheet Excel templates for Cần Thơ and Đà Nẵng in `sample_data/`.
"""

import hashlib
import os
import sys
from typing import Dict, List, Any

import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from sqlalchemy import desc
from app.core.database import SessionLocal, ensure_schema_migrations
from app.models.schema import (
    Dataset,
    DatasetVersion,
    DispatchPlan,
    EconomicLedger,
    EmergencyStation,
    Facility,
    FleetVehicle,
    FloodLocation,
    FloodPrediction,
    LogisticsOrder,
    OptimizationRun,
    RoadSegment,
    Scenario,
)
from app.schemas.optimization import FullOptimizationRequest
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator
from app.services.road_network.osm_network_service import OsmRoadNetworkService


LEGACY_JUNK_DOMAINS_OR_NAMES = {
    "Tập Dữ Liệu Đơn Hàng Mới Q7 - Tác Chiến Thực Địa",
    "Đội Xe & Kho Vận Quận 7",
    "Bộ Dữ Liệu Mẫu Logistics Quận 7",
}

HCMC_SHOWCASE_SCENARIOS = {
    "CLUSTER_1_SOUTH_SAIGON_EPZ": (
        "Mưa Triều Chuẩn Nam Sài Gòn (95mm / +1.74m)",
        95.0,
        1.74,
        10_000_000,
    ),
    "CLUSTER_2_THUDUC_EAST_EPZ": (
        "Mưa Lớn & Triều Cường Khu Đông Thủ Đức (115mm / +1.78m)",
        115.0,
        1.78,
        10_000_000,
    ),
    "CLUSTER_3_WEST_SAIGON_IZ": (
        "Ngày Khô Triều Cao Khu Tây Bình Tân (0mm / +1.66m)",
        0.0,
        1.66,
        10_000_000,
    ),
}


def _hash_plate(raw_plate: str) -> str:
    clean = raw_plate.strip().upper().replace(" ", "").replace("-", "").replace(".", "")
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()


NEW_PROVINCE_CLUSTERS: List[Dict[str, Any]] = [
    {
        "domain": "CLUSTER_4_CANTHO_MEKONG_HUB",
        "name": "Cụm 4: ĐBSCL - TP. Cần Thơ (Cảng Cái Cui - KCN Trà Nóc - Ninh Kiều)",
        "excel_filename": "FEC_Cum4_CanTho_DBSCL_7Sheets.xlsx",
        "depot_coords": (10.0055, 105.8210),
        "scenario": ("Mưa Lớn & Triều Cường Sông Hậu Cần Thơ (105mm / +1.85m)", 105.0, 1.85, 12_000_000),
        "facilities": [
            ("FAC_CT_01", "Cảng Cái Cui & Trung Tâm Logistics Cần Thơ", "PORT_DEPOT", 10.0055, 105.8210, 4.0, 480_000_000, 38_000_000, 1, 4),
            ("FAC_CT_02", "KCN Trà Nóc 1 — Nhà Máy Chế Biến Thủy Sản", "EPZ_HUB", 10.0915, 105.7025, 6.0, 520_000_000, 45_000_000, 1, 4),
            ("FAC_CT_03", "KCN Trà Nóc 2 — Tổng Kho Xuất Khẩu Gạo", "FACTORY", 10.0850, 105.6890, 8.0, 310_000_000, 28_000_000, 1, 3),
            ("FAC_CT_04", "Kho Lạnh Nông Sản Chợ Nổi Cái Răng", "WAREHOUSE", 10.0022, 105.7445, 2.0, 265_000_000, 22_000_000, 0, 3),
            ("FAC_CT_05", "KCN Hưng Phú 1 — Cụm Cầu Cần Thơ", "EPZ_HUB", 10.0155, 105.7925, 10.0, 340_000_000, 30_000_000, 1, 3),
        ],
        "stations": [
            ("Trạm Ứng Cứu Khẩn Cấp Cảng Cái Cui & Hưng Phú", 10.0125, 105.8050, 2, 4, 6),
            ("Trạm Cứu Hộ KCN Trà Nóc & Bình Thủy", 10.0750, 105.7220, 2, 3, 5),
        ],
        "fleet": [
            ("V_CT_01", "65C-101.01", "VAN", 850.0, 20.0, 8.5, 115_000),
            ("V_CT_02", "65C-102.02", "VAN", 950.0, 22.0, 8.8, 120_000),
            ("V_CT_03", "65C-203.03", "LIGHT_TRUCK", 1500.0, 28.0, 11.2, 148_000),
            ("V_CT_04", "65C-204.04", "LIGHT_TRUCK", 1800.0, 30.0, 11.8, 155_000),
            ("V_CT_05", "65C-305.05", "MEDIUM_TRUCK", 2800.0, 36.0, 14.2, 195_000),
            ("V_CT_06", "65C-306.06", "MEDIUM_TRUCK", 3200.0, 38.0, 14.8, 205_000),
            ("V_CT_07", "65C-507.07", "HEAVY_TRUCK", 4500.0, 45.0, 17.5, 240_000),
            ("V_CT_08", "65C-508.08", "HEAVY_TRUCK", 5200.0, 48.0, 18.5, 255_000),
        ],
        "orders": [
            # Early shift (6:45 - 9:30)
            ("ORD_CT_01", "NODE_CT_02", "CUST_TRANOC1_SEAFOOD", 58_000_000, "CRITICAL", 6.75, 9.25, 9.00, 950_000, 920.0, 10.0915, 105.7025),
            ("ORD_CT_02", "NODE_CT_05", "CUST_HUNGPHU_EPZ_02", 49_000_000, "CRITICAL", 6.75, 9.25, 9.00, 850_000, 680.0, 10.0180, 105.7910),
            ("ORD_CT_03", "NODE_CT_03", "CUST_NINHKIEU_WHARF", 38_000_000, "HIGH",     7.00, 9.50, 9.25, 700_000, 420.0, 10.0342, 105.7876),
            ("ORD_CT_04", "NODE_CT_08", "CUST_NAMCANTHO_HUB",   41_000_000, "HIGH",     7.00, 9.50, 9.50, 650_000, 560.0, 10.0140, 105.7780),
            # Peak shift (8:00 - 11:00)
            ("ORD_CT_05", "NODE_CT_04", "CUST_CAIRANG_COLD_05", 52_000_000, "CRITICAL", 8.00, 10.75, 10.50, 900_000, 1180.0, 10.0022, 105.7445),
            ("ORD_CT_06", "NODE_CT_06", "CUST_CANTHO_AIRPORT",  64_000_000, "CRITICAL", 8.00, 11.00, 10.75, 1_050_000, 1320.0, 10.0852, 105.7118),
            ("ORD_CT_07", "NODE_CT_09", "CUST_BV_TW_CANTHO",    44_000_000, "CRITICAL", 8.25, 10.75, 10.50, 800_000, 740.0, 10.0320, 105.7565),
            ("ORD_CT_08", "NODE_CT_11", "CUST_TRANOC2_RICE",    51_000_000, "HIGH",     8.25, 11.00, 10.75, 750_000, 1250.0, 10.0850, 105.6890),
            # Post-peak shift (10:00 - 13:00)
            ("ORD_CT_09", "NODE_CT_07", "CUST_DH_CANTHO_32",    31_000_000, "NORMAL",  10.00, 12.75, 12.50, 500_000, 480.0, 10.0299, 105.7706),
            ("ORD_CT_10", "NODE_CT_10", "CUST_BX_TRUNGTAM_CT",  34_000_000, "HIGH",    10.25, 13.00, 12.75, 600_000, 810.0, 9.9920, 105.7595),
            ("ORD_CT_11", "NODE_CT_12", "CUST_CHO_ANTHOI_BT",   29_000_000, "NORMAL",  10.25, 12.75, 12.50, 480_000, 520.0, 10.0585, 105.7530),
            ("ORD_CT_12", "NODE_CT_13", "CUST_KDC_HONGPHAT",    36_000_000, "HIGH",    10.00, 13.00, 12.75, 580_000, 690.0, 10.0165, 105.7520),
        ],
    },
    {
        "domain": "CLUSTER_5_DANANG_CENTRAL_PORT",
        "name": "Cụm 5: Miền Trung - TP. Đà Nẵng (Cảng Tiên Sa - KCN Hòa Khánh - Sân Bay)",
        "excel_filename": "FEC_Cum5_DaNang_MienTrung_7Sheets.xlsx",
        "depot_coords": (16.1105, 108.2215),
        "scenario": ("Mưa Lớn Miền Trung — Ngập Cục Bộ Đà Nẵng (125mm / +1.65m)", 125.0, 1.65, 12_000_000),
        "facilities": [
            ("FAC_DN_01", "Cảng Biển Quốc Tế Tiên Sa Đà Nẵng", "PORT_DEPOT", 16.1105, 108.2215, 6.0, 550_000_000, 42_000_000, 1, 4),
            ("FAC_DN_02", "KCN Hòa Khánh (Quận Liên Chiểu)", "EPZ_HUB", 16.0775, 108.1495, 3.0, 490_000_000, 46_000_000, 1, 4),
            ("FAC_DN_03", "KCN Đà Nẵng — An Đồn (Quận Sơn Trà)", "FACTORY", 16.0735, 108.2340, 8.0, 320_000_000, 28_000_000, 1, 3),
            ("FAC_DN_04", "Trung Tâm Logistics Hòa Cầm (Cẩm Lệ)", "WAREHOUSE", 16.0125, 108.1875, 5.0, 295_000_000, 25_000_000, 0, 3),
            ("FAC_DN_05", "Kho Hàng Hóa Sân Bay Quốc Tế Đà Nẵng", "WAREHOUSE", 16.0535, 108.2025, 12.0, 360_000_000, 30_000_000, 1, 3),
        ],
        "stations": [
            ("Trạm Ứng Cứu Khẩn Cấp Cảng Tiên Sa & Sơn Trà", 16.0910, 108.2290, 2, 4, 6),
            ("Trạm Cứu Hộ KCN Hòa Khánh & Liên Chiểu", 16.0710, 108.1610, 2, 4, 6),
        ],
        "fleet": [
            ("V_DN_01", "43C-101.01", "VAN", 850.0, 20.0, 8.5, 115_000),
            ("V_DN_02", "43C-102.02", "VAN", 950.0, 22.0, 8.8, 120_000),
            ("V_DN_03", "43C-203.03", "LIGHT_TRUCK", 1500.0, 28.0, 11.2, 148_000),
            ("V_DN_04", "43C-204.04", "LIGHT_TRUCK", 1800.0, 30.0, 11.8, 155_000),
            ("V_DN_05", "43C-305.05", "MEDIUM_TRUCK", 2800.0, 36.0, 14.2, 195_000),
            ("V_DN_06", "43C-306.06", "MEDIUM_TRUCK", 3200.0, 38.0, 14.8, 205_000),
            ("V_DN_07", "43C-507.07", "HEAVY_TRUCK", 4500.0, 45.0, 17.5, 240_000),
            ("V_DN_08", "43C-508.08", "HEAVY_TRUCK", 5200.0, 48.0, 18.5, 255_000),
        ],
        "orders": [
            # Early shift (6:45 - 9:30)
            ("ORD_DN_01", "NODE_DN_03", "CUST_ANDON_IZ_01",     54_000_000, "CRITICAL", 6.75, 9.25, 9.00, 900_000, 860.0, 16.0735, 108.2340),
            ("ORD_DN_02", "NODE_DN_12", "CUST_THOQUANG_PORT",   46_000_000, "HIGH",     6.75, 9.25, 9.00, 750_000, 620.0, 16.1030, 108.2410),
            ("ORD_DN_03", "NODE_DN_06", "CUST_CAURONG_HAICHAU", 42_000_000, "CRITICAL", 7.00, 9.50, 9.25, 800_000, 450.0, 16.0610, 108.2205),
            ("ORD_DN_04", "NODE_DN_11", "CUST_GA_DANANG_TK",    39_000_000, "HIGH",     7.00, 9.50, 9.50, 680_000, 540.0, 16.0718, 108.2125),
            # Peak shift (8:00 - 11:00)
            ("ORD_DN_05", "NODE_DN_02", "CUST_HOAKHANH_EPZ_05", 66_000_000, "CRITICAL", 8.00, 10.75, 10.50, 1_050_000, 1380.0, 16.0775, 108.1495),
            ("ORD_DN_06", "NODE_DN_04", "CUST_DANANG_AIRPORT",  62_000_000, "CRITICAL", 8.00, 11.00, 10.75, 980_000, 1120.0, 16.0535, 108.2025),
            ("ORD_DN_07", "NODE_DN_05", "CUST_HOACAM_LOGISTICS",48_000_000, "CRITICAL", 8.25, 10.75, 10.50, 820_000, 1050.0, 16.0125, 108.1875),
            ("ORD_DN_08", "NODE_DN_09", "CUST_LIENCHIEU_PORT",  57_000_000, "HIGH",     8.25, 11.00, 10.75, 860_000, 1290.0, 16.1195, 108.1285),
            # Post-peak shift (10:00 - 13:00)
            ("ORD_DN_09", "NODE_DN_07", "CUST_CHO_HOACUONG",    35_000_000, "NORMAL",  10.00, 12.75, 12.50, 550_000, 590.0, 16.0385, 108.2185),
            ("ORD_DN_10", "NODE_DN_08", "CUST_BX_TRUNGTAM_DN",  33_000_000, "HIGH",    10.25, 13.00, 12.75, 620_000, 760.0, 16.0560, 108.1715),
            ("ORD_DN_11", "NODE_DN_13", "CUST_NGABAHUE_HUB",    38_000_000, "HIGH",    10.00, 12.75, 12.50, 640_000, 670.0, 16.0628, 108.1825),
            ("ORD_DN_12", "NODE_DN_10", "CUST_FPT_NGUHANHSON",  45_000_000, "NORMAL",  10.25, 13.00, 12.75, 580_000, 510.0, 15.9785, 108.2595),
        ],
    },
]


def _purge_dataset(db, ds: Dataset):
    """Safely cascade-delete an obsolete dataset and all its versions, scenarios, runs, segments & stations."""
    ver_ids = [v.id for v in db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id).all()]
    if ver_ids:
        sc_ids = [s.id for s in db.query(Scenario).filter(Scenario.dataset_version_id.in_(ver_ids)).all()]
        if sc_ids:
            run_ids = [r.id for r in db.query(OptimizationRun).filter(OptimizationRun.scenario_id.in_(sc_ids)).all()]
            if run_ids:
                db.query(DispatchPlan).filter(DispatchPlan.run_id.in_(run_ids)).delete(synchronize_session=False)
                db.query(EconomicLedger).filter(EconomicLedger.run_id.in_(run_ids)).delete(synchronize_session=False)
                db.query(OptimizationRun).filter(OptimizationRun.id.in_(run_ids)).delete(synchronize_session=False)
            db.query(EconomicLedger).filter(EconomicLedger.scenario_id.in_(sc_ids)).delete(synchronize_session=False)
            db.query(FloodPrediction).filter(FloodPrediction.scenario_id.in_(sc_ids)).delete(synchronize_session=False)
            db.query(Scenario).filter(Scenario.id.in_(sc_ids)).delete(synchronize_session=False)

        seg_ids = [s.id for s in db.query(RoadSegment).filter(RoadSegment.dataset_version_id.in_(ver_ids)).all()]
        if seg_ids:
            db.query(FloodPrediction).filter(FloodPrediction.segment_id.in_(seg_ids)).delete(synchronize_session=False)
            db.query(FloodLocation).filter(FloodLocation.segment_id.in_(seg_ids)).update({"segment_id": None}, synchronize_session=False)
            db.query(RoadSegment).filter(RoadSegment.id.in_(seg_ids)).delete(synchronize_session=False)

        db.query(EmergencyStation).filter(EmergencyStation.dataset_version_id.in_(ver_ids)).delete(synchronize_session=False)
        db.query(FleetVehicle).filter(FleetVehicle.dataset_version_id.in_(ver_ids)).delete(synchronize_session=False)
        db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id.in_(ver_ids)).delete(synchronize_session=False)
        db.query(Facility).filter(Facility.dataset_version_id.in_(ver_ids)).delete(synchronize_session=False)
        db.query(DatasetVersion).filter(DatasetVersion.id.in_(ver_ids)).delete(synchronize_session=False)

    db.query(Dataset).filter(Dataset.id == ds.id).delete(synchronize_session=False)
    db.commit()


def _export_province_excel(spec: Dict[str, Any]):
    """Export standalone 7-sheet Excel template ready for live upload in Data Center."""
    out_path = os.path.join(PROJECT_ROOT, "sample_data", spec["excel_filename"])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    fac_rows = [
        {
            "facility_id": fid,
            "ten_kho": name,
            "vi_do": lat,
            "kinh_do": lng,
            "gia_tri_kho": inv,
            "may_bom_co_dinh": fp,
            "suc_chua_may_bom": mp,
            "loai_co_so": ftype,
            "chi_phi_ngung_chuyen": dt,
            "cot_nen_cm": off,
        }
        for fid, name, ftype, lat, lng, off, inv, dt, fp, mp in spec["facilities"]
    ]
    fleet_rows = [
        {
            "vehicle_id": vid,
            "bien_so_xe": plate,
            "loai_xe": vtype,
            "tai_trong_kg": pay,
            "tieu_hao_xang": fuel,
            "chi_phi_gio": hrc,
            "nguong_ngap_cm": wad,
        }
        for vid, plate, vtype, pay, wad, fuel, hrc in spec["fleet"]
    ]
    order_rows = [
        {
            "order_id": oid,
            "diem_giao": node,
            "ten_khach_hang": cust,
            "gia_tri_don": val,
            "gio_bat_dau": s_h,
            "gio_giao_hen": dl_h,
            "don_gia_phat": sla,
            "uu_tien": prio,
            "khoi_luong_kg": w_kg,
            "vi_do_giao": lat,
            "kinh_do_giao": lng,
        }
        for oid, node, cust, val, prio, s_h, e_h, dl_h, sla, w_kg, lat, lng in spec["orders"]
    ]

    # Nodes sheet combining depot + all delivery points
    depot_lat, depot_lng = spec["depot_coords"]
    nodes_rows = [
        {"node_id": "NODE_DEPOT_01", "name": spec["facilities"][0][1], "lat": depot_lat, "lng": depot_lng, "elevation_m": 1.15}
    ]
    seen_n = set()
    for _, node, cust, *_rest, lat, lng in spec["orders"]:
        if node in seen_n:
            continue
        seen_n.add(node)
        nodes_rows.append({"node_id": node, "name": cust, "lat": lat, "lng": lng, "elevation_m": 1.10})

    # Minimal starter edges (Data Center auto-hydrates full OSM real road graph on import!)
    edges_rows = [
        {
            "from_node": "NODE_DEPOT_01",
            "to_node": nr["node_id"],
            "chieu_dai_km": 4.5,
            "cao_do": nr["elevation_m"],
            "toc_do_toi_da": 45,
        }
        for nr in nodes_rows[1:5]
    ]
    station_rows = [
        {
            "name": nm,
            "lat": lat,
            "lng": lng,
            "tow_trucks_count": tow,
            "mobile_pumps_count": pumps,
            "response_teams_count": teams,
        }
        for nm, lat, lng, tow, pumps, teams in spec["stations"]
    ]
    sc_name, rain_mm, tide_m, _ = spec["scenario"]
    flood_hist_rows = [
        {
            "timestamp": "2026-10-15 17:30:00",
            "rainfall_mm": rain_mm,
            "tide_level_m": tide_m,
            "observed_depth_cm": 38.0,
            "location_id": spec["facilities"][1][1],
        },
        {
            "timestamp": "2026-10-28 08:30:00",
            "rainfall_mm": round(rain_mm * 0.65, 1),
            "tide_level_m": round(tide_m - 0.12, 2),
            "observed_depth_cm": 24.5,
            "location_id": spec["facilities"][3][1],
        },
    ]

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        pd.DataFrame(fac_rows).to_excel(writer, sheet_name="facilities", index=False)
        pd.DataFrame(fleet_rows).to_excel(writer, sheet_name="fleet", index=False)
        pd.DataFrame(order_rows).to_excel(writer, sheet_name="orders", index=False)
        pd.DataFrame(nodes_rows).to_excel(writer, sheet_name="nodes", index=False)
        pd.DataFrame(edges_rows).to_excel(writer, sheet_name="edges", index=False)
        pd.DataFrame(station_rows).to_excel(writer, sheet_name="emergency_resources", index=False)
        pd.DataFrame(flood_hist_rows).to_excel(writer, sheet_name="flood_history", index=False)

    print(f"  [EXCEL] Exported 7-sheet template: {out_path}")


def main():
    ensure_schema_migrations()
    db = SessionLocal()
    try:
        # 1. Purge obsolete / incomplete legacy datasets so dropdown contains ONLY clean OSM-ready clusters
        purged = 0
        for ds in db.query(Dataset).all():
            if ds.name in LEGACY_JUNK_DOMAINS_OR_NAMES or ds.domain == "LOGISTICS_Q7":
                print(f"[PURGE] Removing obsolete dataset: '{ds.name}' (domain={ds.domain})")
                _purge_dataset(db, ds)
                purged += 1
        print(f"[CLEANUP] Removed {purged} legacy/incomplete datasets.")

        osm_svc = OsmRoadNetworkService(db)
        orch = OptimizationOrchestrator(db)

        # 2. Refresh the 3 HCMC clusters with crisp council-showcase scenarios (reusing their hydrated OSM networks)
        for domain, (sc_name, rain_mm, tide_m, cap_vnd) in HCMC_SHOWCASE_SCENARIOS.items():
            ds = db.query(Dataset).filter(Dataset.domain == domain).first()
            if not ds:
                continue
            ver = (
                db.query(DatasetVersion)
                .filter(DatasetVersion.dataset_id == ds.id)
                .order_by(desc(DatasetVersion.version_no))
                .first()
            )
            if not ver:
                continue

            seg_cnt = db.query(RoadSegment).filter(RoadSegment.dataset_version_id == ver.id).count()
            if seg_cnt < 50:
                osm_svc.hydrate_dataset_osm_network(ver.id, replace_existing=True, max_pairs=34, max_segments=550, allow_network=True)

            sc = Scenario(
                dataset_version_id=ver.id,
                name=sc_name,
                rainfall_accum_3h_mm=rain_mm,
                peak_tide_level_m=tide_m,
                mitigation_budget_cap_vnd=cap_vnd,
            )
            db.add(sc)
            db.commit()
            db.refresh(sc)

            res = orch.run_full_optimization(FullOptimizationRequest(scenario_id=sc.id), persist_to_db=True)
            led = res.financial_ledger
            act = [r for r in res.routing.routes if r.orders_serviced]
            print(
                f"[HCMC OK] {ds.name[:42]} | {rain_mm}mm/+{tide_m}m | Base={led.baseline_teel_vnd:,} | "
                f"Opt={led.optimized_teel_vnd:,} | ROI={led.roi_multiplier} | "
                f"Pumps={res.resources.total_pumps_deployed}/{res.resources.available_pumps_pool} | "
                f"ActiveVeh={len(act)}/8 | OSM_segs={seg_cnt}"
            )

        # 3. Create / Reset Cụm 4 (Cần Thơ) & Cụm 5 (Đà Nẵng) + Hydrate Real OSM Networks + Optimize + Export Excel
        for spec in NEW_PROVINCE_CLUSTERS:
            existing_ds = db.query(Dataset).filter(Dataset.domain == spec["domain"]).first()
            if existing_ds:
                _purge_dataset(db, existing_ds)

            ds = Dataset(
                name=spec["name"],
                domain=spec["domain"],
                current_version_no=1,
                readiness_status="READY",
            )
            db.add(ds)
            db.commit()
            db.refresh(ds)

            ver = DatasetVersion(
                dataset_id=ds.id,
                version_no=1,
                checksum_sha256=hashlib.sha256(spec["domain"].encode("utf-8")).hexdigest(),
                provenance_json='{"source": "FEC_PRODUCTION_5CLUSTER_3.0", "osm_network": true}',
            )
            db.add(ver)
            db.commit()
            db.refresh(ver)

            # Facilities
            for _, fname, ftype, lat, lng, off, inv, dt, fp, mp in spec["facilities"]:
                db.add(Facility(
                    dataset_version_id=ver.id,
                    name=fname,
                    facility_type=ftype,
                    lat=lat,
                    lng=lng,
                    ground_elevation_offset_cm=off,
                    inventory_value_vnd=inv,
                    hourly_downtime_loss_vnd=dt,
                    fixed_pumps=fp,
                    mobile_pumps_capacity=mp,
                ))

            # Emergency stations
            for st_name, lat, lng, tow, pumps, teams in spec["stations"]:
                db.add(EmergencyStation(
                    dataset_version_id=ver.id,
                    name=st_name,
                    lat=lat,
                    lng=lng,
                    tow_trucks_count=tow,
                    mobile_pumps_count=pumps,
                    response_teams_count=teams,
                ))

            # Fleet anchored to Depot
            d_lat, d_lng = spec["depot_coords"]
            for _, plate, vtype, pay, wad, fuel, hrc in spec["fleet"]:
                db.add(FleetVehicle(
                    dataset_version_id=ver.id,
                    plate_no_hash=_hash_plate(plate),
                    vehicle_type=vtype,
                    max_payload_kg=pay,
                    capacity_volume_m3=round(pay / 200.0, 1),
                    max_wading_depth_cm=wad,
                    fuel_consumption_per_100km=fuel,
                    hourly_cost_vnd=hrc,
                    operating_cost_per_km_vnd=12000,
                    current_status="AVAILABLE",
                    current_lat=d_lat,
                    current_lng=d_lng,
                ))

            # 12 B2B orders across 3 windows (all >= 2.5km from Depot)
            for _, node, cust, val, prio, s_h, e_h, dl_h, sla, w_kg, lat, lng in spec["orders"]:
                db.add(LogisticsOrder(
                    dataset_version_id=ver.id,
                    destination_node=node,
                    customer_node_code=cust,
                    order_value_vnd=val,
                    deadline_hour=dl_h,
                    sla_penalty_rate_vnd_per_hour=sla,
                    priority=prio,
                    delivery_lat=lat,
                    delivery_lng=lng,
                    time_window_start_hour=s_h,
                    time_window_end_hour=e_h,
                    weight_kg=w_kg,
                    volume_m3=round(w_kg / 350.0, 2),
                ))
            db.commit()

            # Hydrate real OpenStreetMap arterial road graph for this province!
            print(f"\n=== Hydrating Real OSM Network: {spec['name']} ===")
            osm_stats = osm_svc.hydrate_dataset_osm_network(
                dataset_version_id=ver.id,
                replace_existing=True,
                max_pairs=34,
                max_segments=550,
                allow_network=True,
            )
            print(
                f"  [OSM] status={osm_stats['status']} | segments={osm_stats.get('segments_created')} | "
                f"intersections={osm_stats.get('unique_intersections')} | named_streets={osm_stats.get('named_streets_count')} | "
                f"avg_verts={osm_stats.get('avg_vertices_per_segment')}"
            )
            print(f"  [OSM] streets: {osm_stats.get('sample_streets', [])[:8]}")

            sc_name, rain_mm, tide_m, cap_vnd = spec["scenario"]
            sc = Scenario(
                dataset_version_id=ver.id,
                name=sc_name,
                rainfall_accum_3h_mm=rain_mm,
                peak_tide_level_m=tide_m,
                mitigation_budget_cap_vnd=cap_vnd,
            )
            db.add(sc)
            db.commit()
            db.refresh(sc)

            res = orch.run_full_optimization(FullOptimizationRequest(scenario_id=sc.id), persist_to_db=True)
            led = res.financial_ledger
            act = [r for r in res.routing.routes if r.orders_serviced]
            print(
                f"  [OPT] {rain_mm}mm/+{tide_m}m | Base={led.baseline_teel_vnd:,} | Opt={led.optimized_teel_vnd:,} | "
                f"ROI={led.roi_multiplier} | Pumps={res.resources.total_pumps_deployed}/{res.resources.available_pumps_pool} | "
                f"ActiveVeh={len(act)}/8"
            )
            for r in act[:3]:
                print(
                    f"    -> {r.vehicle_type} ({r.strategy.value}): {r.total_distance_km}km | "
                    f"max_d={r.max_water_depth_cm}cm | poly={len(r.route_geometry or [])} | via={r.bypass_corridor}"
                )

            _export_province_excel(spec)

        # Final clean registry audit
        print("\n=== FINAL CLEAN DATASET REGISTRY (5 CLUSTERS) ===")
        for ds in db.query(Dataset).order_by(Dataset.created_at.asc()).all():
            v = db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id).order_by(desc(DatasetVersion.version_no)).first()
            f_n = db.query(Facility).filter(Facility.dataset_version_id == v.id).count()
            veh_n = db.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == v.id).count()
            ord_n = db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == v.id).count()
            seg_n = db.query(RoadSegment).filter(RoadSegment.dataset_version_id == v.id).count()
            st_n = db.query(EmergencyStation).filter(EmergencyStation.dataset_version_id == v.id).count()
            print(f"  - {ds.name}: {f_n} fac | {veh_n} veh | {ord_n} ord | {seg_n} OSM segs | {st_n} stations")
    finally:
        db.close()


if __name__ == "__main__":
    main()
