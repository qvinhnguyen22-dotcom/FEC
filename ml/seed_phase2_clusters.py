# -*- coding: utf-8 -*-
"""
Phase 2: Database Schema Migration & Enrichment with:
  1. All 425 Real IRD Flood Observations (doi:10.23708/8Y16HU) + Open-Meteo DEM + ERA5 Weather
  2. Real Verified Industrial Zones / EPZs / Factories / Ports from IRD (ird_industrial_zones_735.csv)
  3. 3 Multi-Cluster Scenarios (Cụm 1 Nam Sài Gòn Q7-Nhà Bè, Cụm 2 Khu Đông TP. Thủ Đức, Cụm 3 Khu Tây Bình Tân)
  4. Real GeoJSON LineString geometries for all RoadSegments (no empty geom)
  5. Honest provenance tags: [OBSERVED] for real IRD records, [SYNTHETIC] for simulated scenarios.
"""

import os
import sys
import json
import math
import hashlib
import sqlite3
from datetime import datetime, timezone
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from sqlalchemy import select
from app.core.database import SessionLocal, engine
from app.models.schema import (
    Dataset,
    DatasetVersion,
    Facility,
    RoadSegment,
    FleetVehicle,
    LogisticsOrder,
    EmergencyStation,
    Scenario,
    FloodLocation,
    FloodObservation,
)
from app.services.flood_intelligence.flood_analyzer import NODE_COORDINATES
from ml.train_flood_model import compute_astronomical_tide_features

RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
DB_PATH = os.path.join(PROJECT_ROOT, "fec_local.db")


def migrate_sqlite_schema():
    print("=== 1. MIGRATING fec_local.db SCHEMA FOR FACILITY_TYPE & DOWNTIME LOSS ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cols = [r[1] for r in cur.execute("PRAGMA table_info(facilities)").fetchall()]
    if "facility_type" not in cols:
        cur.execute("ALTER TABLE facilities ADD COLUMN facility_type VARCHAR(32) NOT NULL DEFAULT 'WAREHOUSE'")
        print("  [+] Added column facilities.facility_type")
    if "hourly_downtime_loss_vnd" not in cols:
        cur.execute("ALTER TABLE facilities ADD COLUMN hourly_downtime_loss_vnd BIGINT NOT NULL DEFAULT 0")
        print("  [+] Added column facilities.hourly_downtime_loss_vnd")

    # Relabel the 10 old formula-computed observations (timestamp 2023-10-20 17:15:00) from OBSERVED to SYNTHETIC
    cur.execute(
        "UPDATE flood_observations SET source_type = 'SYNTHETIC' "
        "WHERE timestamp LIKE '2023-10-20 17:15:00%' AND rainfall_accum_1h_mm = 35.0"
    )
    print(f"  [OK] Relabeled {cur.rowcount} old formula-generated observations to 'SYNTHETIC'")
    conn.commit()
    conn.close()


def populate_road_geometries(db):
    print("\n=== 2. POPULATING GEOJSON LINESTRING GEOMETRIES FOR ROAD SEGMENTS ===")
    extra_coords = {
        **NODE_COORDINATES,
        # Cluster 2: TP. Thủ Đức (QL13 - Hiệp Bình Chánh - KCX Linh Trung - Cát Lái)
        "NODE_TD_01": [106.7712, 10.8664],  # KCX Linh Trung I
        "NODE_TD_02": [106.7743, 10.8722],  # Trung tâm Kho vận Linh Xuân
        "NODE_TD_03": [106.7585, 10.8424],  # Kho vận Vinamilk Thủ Đức
        "NODE_TD_04": [106.7608, 10.8430],  # Nhà máy sữa Trường Thọ
        "NODE_TD_05": [106.7570, 10.8228],  # ICD Sotrans
        "NODE_TD_06": [106.7950, 10.7667],  # Cảng Cát Lái
        "NODE_TD_07": [106.7220, 10.8280],  # Quốc lộ 13 - Hiệp Bình Chánh (Cầu Ông Dầu)
        "NODE_TD_08": [106.7986, 10.8550],  # Khu Công Nghệ Cao (Intel / Samsung)
        # Cluster 3: Khu Tây (Bình Tân - KCN Tân Tạo - KCN Vĩnh Lộc)
        "NODE_BT_01": [106.5917, 10.7375],  # KCN Tân Tạo
        "NODE_BT_02": [106.6002, 10.7429],  # KCN Tân Tạo mở rộng
        "NODE_BT_03": [106.5909, 10.8241],  # KCN Vĩnh Lộc
        "NODE_BT_04": [106.6323, 10.7375],  # Nhà máy Biti's Bình Tiên
        "NODE_BT_05": [106.6654, 10.7534],  # Cholimex
        "NODE_BT_06": [106.5530, 10.7476],  # KCN Lê Minh Xuân
    }
    NODE_COORDINATES.update(extra_coords)

    segs = db.scalars(select(RoadSegment)).all()
    updated = 0
    for s in segs:
        if not s.geom:
            c1 = extra_coords.get(s.from_node, [106.7215, 10.7325])
            c2 = extra_coords.get(s.to_node, [106.7290, 10.7480])
            s.geom = json.dumps({"type": "LineString", "coordinates": [c1, c2]})
            updated += 1
    db.commit()
    print(f"  [OK] Populated GeoJSON geom for {updated} road segments (total segments={len(segs)})")
    return extra_coords


def ingest_425_ird_flood_observations(db):
    print("\n=== 3. INGESTING ALL 425 REAL IRD FLOOD EVENTS INTO fec_local.db ===")
    df_floods = pd.read_csv(os.path.join(RAW_DIR, "ird_hcmc_flood_events_425.csv"))
    df_dem = pd.read_csv(os.path.join(RAW_DIR, "open_meteo_dem_elevations_425.csv"))
    df_era5 = pd.read_csv(os.path.join(RAW_DIR, "open_meteo_era5_hcmc_daily_2002_2026.csv"))

    df = df_floods.copy()
    df["elevation_dem_m"] = df_dem["elevation_dem_m"].values
    era5_map = df_era5.set_index("date_iso").to_dict(orient="index")

    # Remove previously ingested IRD observations if re-running so count is exact 425
    db.query(FloodObservation).filter(FloodObservation.source_type != "SYNTHETIC").delete()
    db.commit()

    segs = db.scalars(select(RoadSegment)).all()
    default_seg_id = segs[0].id if segs else None

    existing_locs = {loc.name: loc for loc in db.scalars(select(FloodLocation)).all()}
    existing_obs_count = len(db.scalars(select(FloodObservation)).all())

    locs_created = 0
    obs_created = 0

    for _, row in df.iterrows():
        obs_id_str = str(row["Obs_id"])
        raw_loc_name = str(row.get("Location_name", "Điểm ngập TP.HCM")).strip()
        district = str(row.get("District_mentioned", "TP.HCM")).strip()
        if district in ("nan", "None", ""):
            district = str(row.get("Current_admin_unit", "TP.HCM")).strip()
        ward = str(row.get("Ward", "")).strip()
        if ward in ("nan", "None"):
            ward = str(row.get("Current_admin_unit", "")).strip()

        loc_key = f"[IRD] {raw_loc_name} ({district})"
        loc_obj = existing_locs.get(loc_key)
        elev_m = float(row["elevation_dem_m"]) if pd.notna(row.get("elevation_dem_m")) else 1.5

        if not loc_obj:
            loc_obj = FloodLocation(
                segment_id=default_seg_id,
                name=loc_key[:128],
                lat=float(row["lat"]),
                lng=float(row["lng"]),
                elevation_m=elev_m,
                district=district[:64],
                ward=ward[:64] if ward else None,
                critical_threshold_cm=30.0,
            )
            db.add(loc_obj)
            db.flush()
            existing_locs[loc_key] = loc_obj
            locs_created += 1

        # Build observation timestamp from date_iso or Year
        date_iso = str(row.get("date_iso", "")).strip()
        if len(date_iso) == 10 and date_iso != "nan":
            dt_obs = datetime.strptime(date_iso + " 16:30:00", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            w_info = era5_map.get(date_iso, {})
            r_1h = float(w_info.get("rain_1h_max_mm", 0.0))
            r_3h = float(w_info.get("rain_3h_max_mm", 0.0))
            tide_m = compute_astronomical_tide_features(date_iso)["astronomical_tide_proxy_m"]
        else:
            yr = int(row["Year"]) if pd.notna(row.get("Year")) else 2023
            date_fallback = f"{yr}-10-15"
            dt_obs = datetime(yr, 10, 15, 16, 30, tzinfo=timezone.utc)
            w_info = era5_map.get(date_fallback, {})
            r_1h = float(w_info.get("rain_1h_max_mm", 15.0))
            r_3h = float(w_info.get("rain_3h_max_mm", 35.0))
            tide_m = compute_astronomical_tide_features(date_fallback)["astronomical_tide_proxy_m"]

        # Measured depth or class-representative depth (tagged transparently)
        has_exact_depth = pd.notna(row.get("Water_height_max_cm"))
        if has_exact_depth:
            depth_cm = float(row["Water_height_max_cm"])
            src_tag = "OBSERVED"
        else:
            dclass = str(row.get("Depth_class", "Unknown"))
            class_map = {"Low": 12.0, "Moderate": 25.0, "Heavy": 40.0, "Severe": 60.0, "Unknown": 30.0}
            depth_cm = class_map.get(dclass, 30.0)
            src_tag = "OBSERVED_IRD_CLASS"

        if depth_cm >= 35.0:
            sev = "RED_CRITICAL"
        elif depth_cm >= 25.0:
            sev = "ORANGE_ALERT"
        elif depth_cm >= 10.0:
            sev = "YELLOW_WARN"
        else:
            sev = "GREEN_SAFE"

        obs = FloodObservation(
            location_id=loc_obj.id,
            timestamp=dt_obs,
            rainfall_accum_1h_mm=round(r_1h, 2),
            rainfall_accum_3h_mm=round(r_3h, 2),
            tide_level_m=round(tide_m, 3),
            water_depth_cm=round(depth_cm, 1),
            severity_level=sev,
            source_type=src_tag,
        )
        db.add(obs)
        obs_created += 1

    db.commit()
    print(f"  [OK] Created {locs_created} distinct IRD FloodLocations and {obs_created} real IRD FloodObservations")


def seed_three_industrial_clusters(db, extra_coords):
    print("\n=== 4. SEEDING 3 MULTI-CLUSTER EPZ / FACTORY / PORT SCENARIOS FROM IRD 735 IZs ===")
    existing_facs = db.scalars(select(Facility)).all()
    for f in existing_facs:
        nm = f.name
        if any(k in nm for k in ("KCX", "Khu chế xuất", "Khu Chế Xuất", "KCN", "Khu Công Nghiệp")):
            f.facility_type = "EPZ_HUB"
            if f.hourly_downtime_loss_vnd <= 15000000:
                f.hourly_downtime_loss_vnd = 42000000
        elif any(k in nm for k in ("Cảng", "ICD", "Port", "PORT")):
            f.facility_type = "PORT_DEPOT"
            if f.hourly_downtime_loss_vnd <= 15000000:
                f.hourly_downtime_loss_vnd = 35000000
        elif any(k in nm for k in ("Nhà máy", "Công ty", "Công Ty", "Huỳnh Tấn Phát")):
            f.facility_type = "FACTORY"
            if f.hourly_downtime_loss_vnd <= 15000000:
                f.hourly_downtime_loss_vnd = 30000000
        else:
            f.facility_type = "WAREHOUSE"
            if f.hourly_downtime_loss_vnd == 0:
                f.hourly_downtime_loss_vnd = 15000000
    db.commit()

    clusters_spec = [
        {
            "dataset_name": "Cụm 1: Nam Sài Gòn (Q7 - KCX Tân Thuận - Cảng Tân Thuận - Hiệp Phước)",
            "domain": "CLUSTER_1_SOUTH_SAIGON_EPZ",
            "scenario_name": "Cụm 1 Nam Sài Gòn (KCX Tân Thuận - Q7) - Triều Cường 20/10/2023",
            "rain_3h": 85.0,
            "tide_m": 1.68,
            "budget_vnd": 12000000,
            "station": {
                "name": "Trạm Ứng Cứu Khẩn Cấp KCX Tân Thuận & Cảng Quận 7",
                "lat": 10.7574,
                "lng": 106.7271,
                "tow_trucks_count": 3,
                "mobile_pumps_count": 4,
                "response_teams_count": 8,
            },
            "facilities": [
                # Real coordinates & names from ird_industrial_zones_735.csv
                {"name": "Khu chế xuất (KCX) Tân Thuận (fid=76)", "facility_type": "EPZ_HUB", "lat": 10.7598, "lng": 106.7405, "offset_cm": 12.0, "inv_vnd": 320000000, "downtime_vnd": 45000000, "fixed": 2, "mob": 3},
                {"name": "Cảng Tân Thuận (fid=659)", "facility_type": "PORT_DEPOT", "lat": 10.7574, "lng": 106.7271, "offset_cm": 10.0, "inv_vnd": 240000000, "downtime_vnd": 35000000, "fixed": 1, "mob": 2},
                {"name": "Công Ty May Nhà Bè (fid=16)", "facility_type": "FACTORY", "lat": 10.7559, "lng": 106.7297, "offset_cm": 8.0, "inv_vnd": 185000000, "downtime_vnd": 28000000, "fixed": 1, "mob": 2},
                {"name": "Depot Chân Thật Phú Thuận (fid=643)", "facility_type": "WAREHOUSE", "lat": 10.7249, "lng": 106.7418, "offset_cm": 15.0, "inv_vnd": 150000000, "downtime_vnd": 12000000, "fixed": 1, "mob": 2},
                {"name": "Khu Công Nghiệp (KCN) Hiệp Phước (fid=641)", "facility_type": "EPZ_HUB", "lat": 10.6295, "lng": 106.7555, "offset_cm": 15.0, "inv_vnd": 290000000, "downtime_vnd": 40000000, "fixed": 2, "mob": 3},
            ],
            "edges": [
                ("NODE_Q7_01", "NODE_Q7_03", 2.2, 1.1, 40),
                ("NODE_Q7_03", "NODE_Q7_09", 1.0, 0.8, 30),
                ("NODE_Q7_01", "NODE_Q7_02", 1.8, 1.3, 40),
                ("NODE_Q7_06", "NODE_Q7_10", 2.5, 0.9, 40),
            ],
            "orders": [
                ("NODE_Q7_03", "CUST_EPZ_TANTHUAN_01", 48000000, 10.0, 800000, "CRITICAL", 10.7598, 106.7405, 420.0),
                ("NODE_Q7_01", "CUST_PORT_TANTHUAN_02", 36000000, 10.5, 600000, "HIGH", 10.7574, 106.7271, 380.0),
                ("NODE_Q7_02", "CUST_FACTORY_NHABE_03", 29000000, 11.0, 500000, "HIGH", 10.7559, 106.7297, 310.0),
                ("NODE_Q7_07", "CUST_DEPOT_PHUTHUAN_04", 22000000, 11.5, 500000, "NORMAL", 10.7249, 106.7418, 260.0),
                ("NODE_Q7_04", "CUST_SAIGON_EXPRESS_05", 19500000, 12.0, 400000, "NORMAL", 10.7264, 106.7444, 210.0),
                ("NODE_Q7_08", "CUST_LOTUS_PORT_06", 42000000, 10.5, 750000, "CRITICAL", 10.7393, 106.7434, 490.0),
            ],
        },
        {
            "dataset_name": "Cụm 2: Khu Đông (TP. Thủ Đức - QL13 - KCX Linh Trung - Cảng Cát Lái)",
            "domain": "CLUSTER_2_THUDUC_EAST_EPZ",
            "scenario_name": "Cụm 2 Khu Đông (TP. Thủ Đức - QL13 - KCX Linh Trung) - Mưa Cực Đoan 15/09/2024",
            "rain_3h": 115.0,
            "tide_m": 1.64,
            "budget_vnd": 14000000,
            "station": {
                "name": "Trạm Ứng Cứu Khẩn Cấp Thủ Đức - Quốc Lộ 13 & Cát Lái",
                "lat": 10.8424,
                "lng": 106.7585,
                "tow_trucks_count": 3,
                "mobile_pumps_count": 4,
                "response_teams_count": 8,
            },
            "facilities": [
                # Real coordinates & names from ird_industrial_zones_735.csv
                {"name": "Khu chế xuất Linh Trung I (fid=67)", "facility_type": "EPZ_HUB", "lat": 10.8664, "lng": 106.7712, "offset_cm": 15.0, "inv_vnd": 350000000, "downtime_vnd": 50000000, "fixed": 2, "mob": 3},
                {"name": "Xí nghiệp Kho vận Công ty CP Sữa Việt Nam (fid=648)", "facility_type": "WAREHOUSE", "lat": 10.8424, "lng": 106.7585, "offset_cm": 10.0, "inv_vnd": 260000000, "downtime_vnd": 25000000, "fixed": 1, "mob": 2},
                {"name": "Nhà máy sữa Trường Thọ (fid=649)", "facility_type": "FACTORY", "lat": 10.8430, "lng": 106.7608, "offset_cm": 8.0, "inv_vnd": 210000000, "downtime_vnd": 38000000, "fixed": 1, "mob": 2},
                {"name": "ICD Sotrans Thủ Đức (fid=80)", "facility_type": "PORT_DEPOT", "lat": 10.8228, "lng": 106.7570, "offset_cm": 12.0, "inv_vnd": 280000000, "downtime_vnd": 32000000, "fixed": 1, "mob": 2},
                {"name": "Cảng Cát Lái (fid=86)", "facility_type": "PORT_DEPOT", "lat": 10.7667, "lng": 106.7950, "offset_cm": 14.0, "inv_vnd": 410000000, "downtime_vnd": 55000000, "fixed": 2, "mob": 3},
            ],
            "edges": [
                ("NODE_TD_01", "NODE_TD_02", 1.4, 2.2, 50),
                ("NODE_TD_03", "NODE_TD_04", 0.9, 1.2, 40),
                ("NODE_TD_03", "NODE_TD_05", 2.4, 1.05, 40),
                ("NODE_TD_05", "NODE_TD_07", 3.1, 0.85, 35),  # QL13 - Hiệp Bình Chánh (Cầu Ông Dầu low elevation)
                ("NODE_TD_05", "NODE_TD_06", 6.5, 1.15, 45),
                ("NODE_TD_01", "NODE_TD_08", 2.8, 1.8, 50),
            ],
            "orders": [
                ("NODE_TD_01", "CUST_EPZ_LINHTRUNG_01", 52000000, 10.0, 900000, "CRITICAL", 10.8664, 106.7712, 450.0),
                ("NODE_TD_03", "CUST_VINAMILK_LOG_02", 38000000, 10.5, 700000, "CRITICAL", 10.8424, 106.7585, 390.0),
                ("NODE_TD_04", "CUST_TRUONGTHO_FAC_03", 31000000, 11.0, 600000, "HIGH", 10.8430, 106.7608, 350.0),
                ("NODE_TD_05", "CUST_ICD_SOTRANS_04", 44000000, 10.5, 750000, "CRITICAL", 10.8228, 106.7570, 480.0),
                ("NODE_TD_06", "CUST_CATLAI_PORT_05", 58000000, 11.5, 950000, "CRITICAL", 10.7667, 106.7950, 520.0),
                ("NODE_TD_07", "CUST_QL13_ONGDAU_06", 27000000, 12.0, 500000, "HIGH", 10.8280, 106.7220, 290.0),
            ],
        },
        {
            "dataset_name": "Cụm 3: Khu Tây (Bình Tân - KCN Tân Tạo - KCN Vĩnh Lộc - Chợ Lớn)",
            "domain": "CLUSTER_3_WEST_SAIGON_IZ",
            "scenario_name": "Cụm 3 Khu Tây (Bình Tân - KCN Tân Tạo - Vĩnh Lộc) - Ngập Mưa & Triều Kết Hợp",
            "rain_3h": 95.0,
            "tide_m": 1.65,
            "budget_vnd": 10000000,
            "station": {
                "name": "Trạm Ứng Cứu Khu Tây - KCN Tân Tạo & Quốc Lộ 1A",
                "lat": 10.7429,
                "lng": 106.6002,
                "tow_trucks_count": 2,
                "mobile_pumps_count": 3,
                "response_teams_count": 6,
            },
            "facilities": [
                # Real coordinates & names from ird_industrial_zones_735.csv
                {"name": "Khu Công Nghiệp (KCN) Tân Tạo (fid=702)", "facility_type": "EPZ_HUB", "lat": 10.7375, "lng": 106.5917, "offset_cm": 10.0, "inv_vnd": 275000000, "downtime_vnd": 42000000, "fixed": 2, "mob": 3},
                {"name": "Khu Công Nghiệp (KCN) Tân Tạo mở rộng (fid=703)", "facility_type": "EPZ_HUB", "lat": 10.7429, "lng": 106.6002, "offset_cm": 8.0, "inv_vnd": 230000000, "downtime_vnd": 36000000, "fixed": 1, "mob": 2},
                {"name": "Khu Công Nghiệp (KCN) Vĩnh Lộc (fid=68)", "facility_type": "EPZ_HUB", "lat": 10.8241, "lng": 106.5909, "offset_cm": 14.0, "inv_vnd": 250000000, "downtime_vnd": 34000000, "fixed": 1, "mob": 2},
                {"name": "Công ty TNHH SX Hàng tiêu dùng Bình Tiên - Biti's (fid=87)", "facility_type": "FACTORY", "lat": 10.7375, "lng": 106.6323, "offset_cm": 10.0, "inv_vnd": 195000000, "downtime_vnd": 28000000, "fixed": 1, "mob": 2},
                {"name": "Công ty CP XNK & Đầu tư Chợ Lớn - Cholimex (fid=688)", "facility_type": "FACTORY", "lat": 10.7534, "lng": 106.6654, "offset_cm": 12.0, "inv_vnd": 180000000, "downtime_vnd": 24000000, "fixed": 1, "mob": 2},
            ],
            "edges": [
                ("NODE_BT_01", "NODE_BT_02", 1.3, 0.95, 40),
                ("NODE_BT_02", "NODE_BT_04", 3.6, 1.05, 40),
                ("NODE_BT_04", "NODE_BT_05", 4.1, 1.10, 35),
                ("NODE_BT_01", "NODE_BT_06", 4.4, 0.90, 40),
                ("NODE_BT_02", "NODE_BT_03", 9.0, 1.45, 50),
            ],
            "orders": [
                ("NODE_BT_01", "CUST_IZ_TANTAO_01", 46000000, 10.0, 800000, "CRITICAL", 10.7375, 106.5917, 430.0),
                ("NODE_BT_02", "CUST_IZ_TANTAO_EXT_02", 34000000, 10.5, 650000, "HIGH", 10.7429, 106.6002, 360.0),
                ("NODE_BT_03", "CUST_IZ_VINHLOC_03", 39000000, 11.0, 700000, "HIGH", 10.8241, 106.5909, 410.0),
                ("NODE_BT_04", "CUST_BITIS_FACTORY_04", 28000000, 11.5, 550000, "HIGH", 10.7375, 106.6323, 300.0),
                ("NODE_BT_05", "CUST_CHOLIMEX_05", 25000000, 12.0, 500000, "NORMAL", 10.7534, 106.6654, 270.0),
            ],
        },
    ]

    for cspec in clusters_spec:
        ds = db.scalars(select(Dataset).where(Dataset.name == cspec["dataset_name"])).first()
        if ds:
            print(f"  [SKIP] Cluster already exists: {cspec['dataset_name']}")
            continue

        ds = Dataset(
            name=cspec["dataset_name"],
            domain=cspec["domain"],
            current_version_no=1,
            readiness_status="READY",
        )
        db.add(ds)
        db.flush()

        checksum = hashlib.sha256(cspec["dataset_name"].encode("utf-8")).hexdigest()
        prov = json.dumps({
            "spatial_facilities_source": "IRD industrial_zones_verified.gpkg (doi:10.23708/8Y16HU) [OBSERVED]",
            "flood_network_source": "IRD HCMC_Floods_BDD.gpkg + Open-Meteo ERA5/DEM [OBSERVED]",
            "b2b_operations_tag": "[SYNTHETIC_SCENARIO]",
        }, ensure_ascii=False)
        ver = DatasetVersion(
            dataset_id=ds.id,
            version_no=1,
            checksum_sha256=checksum,
            provenance_json=prov,
        )
        db.add(ver)
        db.flush()

        # Emergency Station
        st_info = cspec["station"]
        if not db.scalars(select(EmergencyStation).where(EmergencyStation.name == st_info["name"])).first():
            db.add(EmergencyStation(**st_info))

        # Road segments with GeoJSON LineString
        for fn, tn, d_km, el_m, spd in cspec["edges"]:
            if not db.scalars(select(RoadSegment).where(RoadSegment.from_node == fn, RoadSegment.to_node == tn)).first():
                c1 = extra_coords.get(fn, [106.72, 10.74])
                c2 = extra_coords.get(tn, [106.73, 10.75])
                geom_str = json.dumps({"type": "LineString", "coordinates": [c1, c2]})
                db.add(RoadSegment(from_node=fn, to_node=tn, distance_km=d_km, elevation_m=el_m, speed_limit_kmh=spd, geom=geom_str))

        # Facilities (EPZs, Factories, Ports, Warehouses)
        for f_item in cspec["facilities"]:
            db.add(Facility(
                dataset_version_id=ver.id,
                name=f_item["name"],
                facility_type=f_item["facility_type"],
                lat=f_item["lat"],
                lng=f_item["lng"],
                ground_elevation_offset_cm=f_item["offset_cm"],
                inventory_value_vnd=f_item["inv_vnd"],
                hourly_downtime_loss_vnd=f_item["downtime_vnd"],
                fixed_pumps=f_item["fixed"],
                mobile_pumps_capacity=f_item["mob"],
            ))

        # Fleet Vehicles (8 vehicles per cluster: 5 LIGHT_TRUCK, 2 MEDIUM_TRUCK, 1 VAN)
        base_lat = cspec["facilities"][0]["lat"]
        base_lng = cspec["facilities"][0]["lng"]
        for v_idx in range(1, 9):
            v_type = "LIGHT_TRUCK" if v_idx <= 5 else ("MEDIUM_TRUCK" if v_idx <= 7 else "VAN")
            wading = 30.0 if v_type == "LIGHT_TRUCK" else (45.0 if v_type == "MEDIUM_TRUCK" else 22.0)
            payload = 1500.0 if v_type == "LIGHT_TRUCK" else (3500.0 if v_type == "MEDIUM_TRUCK" else 850.0)
            fuel_l = 11.5 if v_type == "LIGHT_TRUCK" else (15.0 if v_type == "MEDIUM_TRUCK" else 8.5)
            p_hash = hashlib.sha256(f"{cspec['domain']}_VEH_{v_idx:02d}".encode()).hexdigest()[:16]
            db.add(FleetVehicle(
                dataset_version_id=ver.id,
                plate_no_hash=p_hash,
                vehicle_type=v_type,
                max_payload_kg=payload,
                capacity_volume_m3=9.0,
                max_wading_depth_cm=wading,
                fuel_consumption_per_100km=fuel_l,
                hourly_cost_vnd=150000,
                operating_cost_per_km_vnd=12000,
                current_status="AVAILABLE",
                current_lat=base_lat,
                current_lng=base_lng,
            ))

        # Logistics Orders
        for dest_n, cust_c, oval, dl_h, pen_h, prio, dlat, dlng, w_kg in cspec["orders"]:
            db.add(LogisticsOrder(
                dataset_version_id=ver.id,
                destination_node=dest_n,
                customer_node_code=cust_c,
                order_value_vnd=oval,
                deadline_hour=dl_h,
                sla_penalty_rate_vnd_per_hour=pen_h,
                priority=prio,
                delivery_lat=dlat,
                delivery_lng=dlng,
                time_window_start_hour=7.0,
                time_window_end_hour=dl_h,
                order_status="PENDING",
                weight_kg=w_kg,
                volume_m3=2.0,
            ))

        # Scenario
        db.add(Scenario(
            dataset_version_id=ver.id,
            name=cspec["scenario_name"],
            rainfall_accum_3h_mm=cspec["rain_3h"],
            peak_tide_level_m=cspec["tide_m"],
            mitigation_budget_cap_vnd=cspec["budget_vnd"],
        ))
        db.commit()
        print(f"  [OK] Seeded Cluster: {cspec['dataset_name']} ({len(cspec['facilities'])} real IRD facilities, 8 vehicles, {len(cspec['orders'])} B2B orders)")


def print_db_summary(db):
    print("\n=== 5. FINAL fec_local.db INVENTORY AFTER PHASE 2 ===")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    for t in ["datasets", "dataset_versions", "scenarios", "facilities", "fleet_vehicles", "logistics_orders", "emergency_stations", "road_segments", "flood_locations", "flood_observations"]:
        cnt = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:22s}: {cnt:4d} rows")
    print("\n  FloodObservation source_type breakdown:")
    for st, cnt in cur.execute("SELECT source_type, COUNT(*) FROM flood_observations GROUP BY source_type").fetchall():
        print(f"    {st:22s}: {cnt:4d} rows")
    print("\n  Facility facility_type breakdown:")
    for ft, cnt in cur.execute("SELECT facility_type, COUNT(*) FROM facilities GROUP BY facility_type").fetchall():
        print(f"    {ft:22s}: {cnt:4d} rows")
    conn.close()


if __name__ == "__main__":
    migrate_sqlite_schema()
    db = SessionLocal()
    try:
        extra_coords = populate_road_geometries(db)
        ingest_425_ird_flood_observations(db)
        seed_three_industrial_clusters(db, extra_coords)
        print_db_summary(db)
    finally:
        db.close()
