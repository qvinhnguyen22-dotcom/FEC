# -*- coding: utf-8 -*-
"""
Database Demo Seeding Foundation.
Initializes tables and seeds initial user accounts, scenarios, road segments, and flood monitoring stations.
"""

from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models.schema import (
    User,
    Dataset,
    DatasetVersion,
    Scenario,
    RoadSegment,
    FloodLocation,
    FloodObservation
)
from app.schemas.auth import UserRole


def seed_demo_data(db: Session = None) -> dict:
    """
    Seed initial data into database.
    Can be run multiple times safely without duplicate key violations.
    """
    close_db_after = False
    if db is None:
        db = SessionLocal()
        close_db_after = True

    results = {
        "users_created": 0,
        "datasets_created": 0,
        "versions_created": 0,
        "scenarios_created": 0,
        "segments_created": 0,
        "locations_created": 0,
        "observations_created": 0,
    }

    try:
        # 1. Ensure all tables are created
        Base.metadata.create_all(bind=engine)

        # 2. Seed default users across all 5 standard roles
        demo_users = [
            {
                "username": "admin",
                "email": "admin@fec.local",
                "password": "Admin@2026",
                "full_name": "System Administrator",
                "role": UserRole.ADMIN.value
            },
            {
                "username": "dispatcher_q7",
                "email": "dispatcher@fec.local",
                "password": "Dispatcher@2026",
                "full_name": "Điều Vận Viên Quận 7",
                "role": UserRole.DISPATCHER.value
            },
            {
                "username": "cfo_lead",
                "email": "cfo@fec.local",
                "password": "Cfo@2026",
                "full_name": "Giám Đốc Tài Chính (CFO)",
                "role": UserRole.CFO.value
            },
            {
                "username": "wh_mgr_q7",
                "email": "whmgr@fec.local",
                "password": "Warehouse@2026",
                "full_name": "Quản Lý Kho Huỳnh Tấn Phát",
                "role": UserRole.WH_MGR.value
            },
            {
                "username": "emergency_op",
                "email": "emergency@fec.local",
                "password": "Emergency@2026",
                "full_name": "Chỉ Huy Cứu Hộ Khẩn Cấp",
                "role": UserRole.EMERGENCY.value
            }
        ]

        for u in demo_users:
            stmt = select(User).where(User.username == u["username"])
            existing_user = db.scalars(stmt).first()
            if not existing_user:
                new_user = User(
                    username=u["username"],
                    email=u["email"],
                    hashed_password=get_password_hash(u["password"]),
                    full_name=u["full_name"],
                    role=u["role"],
                    is_active=True
                )
                db.add(new_user)
                results["users_created"] += 1

        db.commit()

        # 3. Seed initial demo Dataset
        dataset_name = "Bộ Dữ Liệu Mẫu Logistics Quận 7"
        stmt = select(Dataset).where(Dataset.name == dataset_name)
        dataset = db.scalars(stmt).first()
        if not dataset:
            dataset = Dataset(
                name=dataset_name,
                domain="LOGISTICS_Q7",
                current_version_no=1,
                readiness_status="READY"
            )
            db.add(dataset)
            db.commit()
            db.refresh(dataset)
            results["datasets_created"] += 1

        # 4. Seed initial Dataset Version
        stmt = select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset.id,
            DatasetVersion.version_no == 1
        )
        version = db.scalars(stmt).first()
        if not version:
            version = DatasetVersion(
                dataset_id=dataset.id,
                version_no=1,
                checksum_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                provenance_json='{"source": "demo_synthetic", "tag": "[SYNTHETIC]"}'
            )
            db.add(version)
            db.commit()
            db.refresh(version)
            results["versions_created"] += 1

        # 5. Seed default Scenario
        scenario_name = "Triều Cường Q7 - 20/10/2023"
        stmt = select(Scenario).where(Scenario.name == scenario_name)
        scenario = db.scalars(stmt).first()
        if not scenario:
            scenario = Scenario(
                dataset_version_id=version.id,
                name=scenario_name,
                rainfall_accum_3h_mm=85.0,
                peak_tide_level_m=1.68,
                mitigation_budget_cap_vnd=10000000
            )
            db.add(scenario)
            db.commit()
            db.refresh(scenario)
            results["scenarios_created"] += 1

        # 6. Seed core Road Segments for District 7 if empty
        demo_segments = [
            {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_02", "distance_km": 1.8, "elevation_m": 1.3, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_03", "distance_km": 2.2, "elevation_m": 1.1, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_07", "distance_km": 1.2, "elevation_m": 1.4, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_03", "to_node": "NODE_Q7_09", "distance_km": 1.0, "elevation_m": 0.8, "speed_limit_kmh": 30},
            {"from_node": "NODE_Q7_07", "to_node": "NODE_Q7_05", "distance_km": 1.5, "elevation_m": 1.0, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_05", "to_node": "NODE_Q7_06", "distance_km": 0.9, "elevation_m": 1.2, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_04", "to_node": "NODE_Q7_08", "distance_km": 1.4, "elevation_m": 1.7, "speed_limit_kmh": 50},
            {"from_node": "NODE_Q7_08", "to_node": "NODE_Q7_07", "distance_km": 2.0, "elevation_m": 1.5, "speed_limit_kmh": 40},
            {"from_node": "NODE_Q7_06", "to_node": "NODE_Q7_10", "distance_km": 2.5, "elevation_m": 0.9, "speed_limit_kmh": 40}
        ]
        created_segments = []
        for s_data in demo_segments:
            stmt = select(RoadSegment).where(
                RoadSegment.from_node == s_data["from_node"],
                RoadSegment.to_node == s_data["to_node"]
            )
            seg = db.scalars(stmt).first()
            if not seg:
                seg = RoadSegment(**s_data)
                db.add(seg)
                db.commit()
                db.refresh(seg)
                results["segments_created"] += 1
            created_segments.append(seg)

        # 7. Seed District 7 Flood Monitoring Locations
        demo_locations = [
            {
                "name": "Đường Huỳnh Tấn Phát (Đoạn Cầu Phú Xuân)",
                "lat": 10.7215,
                "lng": 106.7325,
                "elevation_m": 0.9,
                "district": "Quận 7",
                "ward": "Phú Mỹ",
                "critical_threshold_cm": 35.0
            },
            {
                "name": "Đường Trần Xuân Soạn (Dọc Kênh Tẻ)",
                "lat": 10.7585,
                "lng": 106.7120,
                "elevation_m": 0.8,
                "district": "Quận 7",
                "ward": "Tân Hưng",
                "critical_threshold_cm": 30.0
            },
            {
                "name": "Đường Lê Văn Lương (Chân Cầu Rạch Đỉa)",
                "lat": 10.7290,
                "lng": 106.7050,
                "elevation_m": 1.0,
                "district": "Quận 7",
                "ward": "Tân Phong",
                "critical_threshold_cm": 32.0
            },
            {
                "name": "Đường Nguyễn Thị Thập (Giao Lâm Văn Bền)",
                "lat": 10.7440,
                "lng": 106.7190,
                "elevation_m": 1.4,
                "district": "Quận 7",
                "ward": "Tân Quy",
                "critical_threshold_cm": 38.0
            },
            {
                "name": "Khu Chế Xuất Tân Thuận (Cổng 1)",
                "lat": 10.7620,
                "lng": 106.7210,
                "elevation_m": 1.3,
                "district": "Quận 7",
                "ward": "Tân Thuận Đông",
                "critical_threshold_cm": 35.0
            },
            {
                "name": "Đường Lâm Văn Bền (Gần Cầu Đa Khoa)",
                "lat": 10.7385,
                "lng": 106.7225,
                "elevation_m": 1.1,
                "district": "Quận 7",
                "ward": "Bình Thuận",
                "critical_threshold_cm": 32.0
            },
            {
                "name": "Đường Đào Trí (Đoạn Ven Sông Sài Gòn)",
                "lat": 10.7350,
                "lng": 106.7410,
                "elevation_m": 0.85,
                "district": "Quận 7",
                "ward": "Phú Thuận",
                "critical_threshold_cm": 30.0
            },
            {
                "name": "Đường Gò Ô Môi (Phường Phú Thuận)",
                "lat": 10.7310,
                "lng": 106.7360,
                "elevation_m": 0.95,
                "district": "Quận 7",
                "ward": "Phú Thuận",
                "critical_threshold_cm": 32.0
            },
            {
                "name": "Vòng Xoay Siêu Thị Lotte Mart Q7",
                "lat": 10.7530,
                "lng": 106.7050,
                "elevation_m": 1.8,
                "district": "Quận 7",
                "ward": "Tân Hưng",
                "critical_threshold_cm": 45.0
            },
            {
                "name": "Khu Vực Trước Bệnh Viện Quận 7",
                "lat": 10.7410,
                "lng": 106.7150,
                "elevation_m": 1.2,
                "district": "Quận 7",
                "ward": "Tân Phú",
                "critical_threshold_cm": 35.0
            }
        ]

        for i, loc_data in enumerate(demo_locations):
            stmt = select(FloodLocation).where(FloodLocation.name == loc_data["name"])
            existing_loc = db.scalars(stmt).first()
            if not existing_loc:
                assigned_seg = created_segments[i % len(created_segments)] if created_segments else None
                new_loc = FloodLocation(
                    segment_id=assigned_seg.id if assigned_seg else None,
                    **loc_data
                )
                db.add(new_loc)
                db.commit()
                db.refresh(new_loc)
                results["locations_created"] += 1

                # 8. Seed baseline observation for this location
                # Historical tide 20/10/2023: tide 1.68m, rainfall 85mm
                diff = max(0.0, (1.68 - new_loc.elevation_m) * 100.0)
                rain_factor = (85.0 / 80.0) * 12.0
                depth = round(diff + rain_factor, 1)

                if depth >= 35.0:
                    sev = "RED_CRITICAL"
                elif depth >= 25.0:
                    sev = "ORANGE_ALERT"
                elif depth >= 10.0:
                    sev = "YELLOW_WARN"
                else:
                    sev = "GREEN_SAFE"

                obs = FloodObservation(
                    location_id=new_loc.id,
                    timestamp=datetime(2023, 10, 20, 17, 15, tzinfo=timezone.utc),
                    rainfall_accum_1h_mm=35.0,
                    rainfall_accum_3h_mm=85.0,
                    tide_level_m=1.68,
                    water_depth_cm=depth,
                    severity_level=sev,
                    source_type="OBSERVED"
                )
                db.add(obs)
                db.commit()
                results["observations_created"] += 1

        return results

    finally:
        if close_db_after:
            db.close()


if __name__ == "__main__":
    print("Executing FEC Demo Data Seeding...")
    res = seed_demo_data()
    print(f"Seeding completed successfully: {res}")
