# -*- coding: utf-8 -*-
"""
Database Demo Seeding Foundation.
Initializes tables and seeds initial user accounts and scenario metadata safely and idempotently.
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
    Scenario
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

        return results

    finally:
        if close_db_after:
            db.close()


if __name__ == "__main__":
    print("Executing FEC Demo Data Seeding...")
    res = seed_demo_data()
    print(f"Seeding completed successfully: {res}")
