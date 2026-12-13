# -*- coding: utf-8 -*-
"""
High-Performance Ecosystem Scale Service (FEC 3.0):
- Scales the live SQLite/SQL database cleanly to 50 B2B Enterprises & 1,000 real RBAC Users
  distributed evenly across all 5 nationwide GIS clusters (10 Enterprises / Cluster) in < 0.5s.
- Uses cached password hash + bulk_save_objects so seeding never blocks CPU.
- Provides server-side SQL pagination, search, role/cluster filters, and exact query latency telemetry.
- Supports 1-click safe rollback back to the core 10 flagship Enterprises without touching core data.
"""

from datetime import datetime, timezone
import hashlib
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.models.schema import (
    ConsumerMembership,
    Dataset,
    DatasetVersion,
    EnterpriseTenant,
    Facility,
    FleetVehicle,
    LogisticsOrder,
    User,
)
from app.services.business.enterprise_portal_service import (
    EnterprisePortalService,
    _cached_pw_hash,
)
from app.services.business.tier_policy_engine import TierPolicyEngine
from app.services.dataset_service import anonymize_customer, anonymize_plate


# 40 realistic Vietnamese B2B industrial/logistics enterprises (added on top of 10 core flagships = 50 total)
# Evenly balances all 5 clusters to EXACTLY 10 Enterprises per cluster:
#   Cụm 1 Nam Sài Gòn (+6 -> 10), Cụm 2 Thủ Đức (+8 -> 10), Cụm 3 Bình Tân (+8 -> 10),
#   Cụm 4 Cần Thơ (+9 -> 10), Cụm 5 Đà Nẵng (+9 -> 10).
SCALE_ENTERPRISE_CATALOG: List[Tuple[str, str, str, str, str, float, float, int]] = [
    # (cluster_domain, company_name, business_type, tier, fac_type, base_lat, base_lng, inv_vnd)
    # --- CỤM 1: NAM SÀI GÒN (+6 -> tổng 10 DN) ---
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Công Ty TNHH Điện Tử Furukawa Automotive (KCX Tân Thuận)", "FACTORY", "ENT_ULTRA", "FACTORY", 10.7568, 106.7342, 780_000_000),
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Tổng Kho Vận Gemadept Nam Sài Gòn", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 10.7318, 106.7385, 420_000_000),
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Nhà Máy Cơ Khí Chính Xác Mitutoyo Tân Thuận", "FACTORY", "ENT_PRO", "FACTORY", 10.7612, 106.7318, 510_000_000),
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Trung Tâm Phân Phối Cold-Chain KCN Hiệp Phước", "HYBRID", "ENT_PRO", "WAREHOUSE", 10.6410, 106.7485, 390_000_000),
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Công Ty Vận Tải Container Cảng SPCT Nhà Bè", "LOGISTICS", "ENT_PLUS", "PORT_DEPOT", 10.6540, 106.7420, 260_000_000),
    ("CLUSTER_1_SOUTH_SAIGON_EPZ", "Kho Hàng Thương Mại Điện Tử Phú Mỹ Hưng Express", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 10.7285, 106.7165, 195_000_000),

    # --- CỤM 2: KHU ĐÔNG THỦ ĐỨC (+8 -> tổng 10 DN) ---
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Nhà Máy Vi Mạch Intel Products Việt Nam (SHTP)", "FACTORY", "ENT_ULTRA", "FACTORY", 10.8515, 106.7945, 920_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Công Ty TNHH Điện Tử Jabil Việt Nam (Khu CNC)", "FACTORY", "ENT_ULTRA", "FACTORY", 10.8468, 106.7892, 810_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Trung Tâm Kho Lạnh Transimex TP. Thủ Đức", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 10.8275, 106.7620, 480_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Công Ty CP Dệt May Phong Phú (Tăng Nhơn Phú)", "FACTORY", "ENT_PRO", "FACTORY", 10.8342, 106.7745, 440_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Tổng Kho Vận ICD Tân Cảng Long Bình", "HYBRID", "ENT_PRO", "PORT_DEPOT", 10.8580, 106.8090, 560_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Nhà Máy Dược Phẩm Sanofi Khu Công Nghệ Cao", "FACTORY", "ENT_PRO", "FACTORY", 10.8390, 106.7995, 620_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Kho Trung Chuyển Giao Hàng Nhanh Linh Trung II", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 10.8710, 106.7650, 230_000_000),
    ("CLUSTER_2_THUDUC_EAST_EPZ", "Đội Xe Vận Tải Container Cảng Trường Thọ", "LOGISTICS", "ENT_PLUS", "PORT_DEPOT", 10.8245, 106.7595, 210_000_000),

    # --- CỤM 3: KHU TÂY BÌNH TÂN (+8 -> tổng 10 DN) ---
    ("CLUSTER_3_WEST_SAIGON_IZ", "Nhà Máy Thực Phẩm Acecook Việt Nam (KCN Tân Bình)", "FACTORY", "ENT_ULTRA", "FACTORY", 10.8125, 106.6180, 740_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Công Ty CP Nhựa Duy Tân (KCN Tân Tạo)", "FACTORY", "ENT_PRO", "FACTORY", 10.7412, 106.5965, 530_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Tổ Hợp Chế Biến Thực Phẩm Vissan – Khu Tây", "HYBRID", "ENT_PRO", "FACTORY", 10.7520, 106.6250, 490_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Kho Phân Phối Nông Sản Chợ Bình Điền", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 10.7065, 106.6050, 360_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Nhà Máy Bao Bì Giấy Liksin (KCN Vĩnh Lộc)", "FACTORY", "ENT_PRO", "FACTORY", 10.8195, 106.5880, 380_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Trung Tâm Tiếp Vận Viettel Post Bình Tân", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 10.7490, 106.6085, 310_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Kho Hàng Tiêu Dùng Nhanh Tên Lửa Express", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 10.7445, 106.6140, 185_000_000),
    ("CLUSTER_3_WEST_SAIGON_IZ", "Xưởng Cơ Khí & Kho Vật Tư KCN Lê Minh Xuân", "FACTORY", "ENT_PLUS", "FACTORY", 10.7460, 106.5585, 220_000_000),

    # --- CỤM 4: ĐBSCL CẦN THƠ (+9 -> tổng 10 DN) ---
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Công Ty CP Dược Hậu Giang (Nhà Máy Cần Thơ)", "FACTORY", "ENT_ULTRA", "FACTORY", 10.0445, 105.7755, 860_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Tổng Công Ty Lương Thực Miền Nam – Kho Cái Cui", "HYBRID", "ENT_ULTRA", "PORT_DEPOT", 10.0085, 105.8165, 690_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Nhà Máy Chế Biến Thủy Sản Nam Việt (Trà Nóc 1)", "FACTORY", "ENT_PRO", "FACTORY", 10.0885, 105.7060, 520_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Công Ty CP Nông Nghiệp Công Nghệ Cao Trung An", "HYBRID", "ENT_PRO", "WAREHOUSE", 10.0920, 105.6945, 450_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Trung Tâm Kho Lạnh Thủy Sản Hưng Phú", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 10.0175, 105.7890, 410_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Nhà Máy Thức Ăn Chăn Nuôi C.P. Cần Thơ", "FACTORY", "ENT_PRO", "FACTORY", 10.0825, 105.6980, 470_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Công Ty Vận Tải Đường Thủy & Bộ Mekong Logistics", "LOGISTICS", "ENT_PLUS", "PORT_DEPOT", 10.0255, 105.7920, 240_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Kho Phân Phối Trái Cây Xuất Khẩu Cái Răng", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 10.0045, 105.7490, 205_000_000),
    ("CLUSTER_4_CANTHO_MEKONG_HUB", "Nhà Máy Bia & Nước Giải Khát Tây Đô", "FACTORY", "ENT_PLUS", "FACTORY", 10.0680, 105.7240, 295_000_000),

    # --- CỤM 5: MIỀN TRUNG ĐÀ NẴNG (+9 -> tổng 10 DN) ---
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Công Ty CP Cao Su Đà Nẵng (DRC – Liên Chiểu)", "FACTORY", "ENT_ULTRA", "FACTORY", 16.0845, 108.1445, 830_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Công Ty CP Cảng Đà Nẵng – Xí Nghiệp Cảng Tiên Sa", "HYBRID", "ENT_ULTRA", "PORT_DEPOT", 16.1125, 108.2190, 910_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Nhà Máy Linh Kiện Hàng Không UAC (Khu CNC Đà Nẵng)", "FACTORY", "ENT_PRO", "FACTORY", 16.0910, 108.1225, 670_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Công Ty CP Thủy Sản Seaprodex Đà Nẵng (Thọ Quang)", "HYBRID", "ENT_PRO", "FACTORY", 16.0995, 108.2365, 490_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Trung Tâm Logistics Hàng Không Sân Bay Đà Nẵng", "LOGISTICS", "ENT_PRO", "WAREHOUSE", 16.0510, 108.1995, 430_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Nhà Máy Điện Tử Mabuchi Motor Đà Nẵng (Hòa Khánh)", "FACTORY", "ENT_PRO", "FACTORY", 16.0740, 108.1525, 580_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Kho Phân Phối Vật Tư KCN An Đồn – Sơn Trà", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 16.0725, 108.2310, 250_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Công Ty Vận Tải Bắc Nam Miền Trung – Hòa Cầm", "LOGISTICS", "ENT_PLUS", "WAREHOUSE", 16.0155, 108.1850, 235_000_000),
    ("CLUSTER_5_DANANG_CENTRAL_PORT", "Nhà Máy Dược Phẩm Danapha – Liên Chiểu", "FACTORY", "ENT_PLUS", "FACTORY", 16.0695, 108.1635, 315_000_000),
]

VN_LAST_NAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý"]
VN_MID_NAMES = ["Văn", "Thị", "Minh", "Hoàng", "Quốc", "Thanh", "Ngọc", "Hữu", "Đức", "Thu", "Anh", "Gia"]
VN_FIRST_NAMES = ["Hùng", "Lan", "Tuấn", "Hương", "Dũng", "Trang", "Nam", "Linh", "Khoa", "Vy", "Phúc", "Thảo", "Bình", "Quân", "Nhi", "Tâm", "Hải", "Phương"]
CITIZEN_ROLES_LABEL = ["Công nhân KCX", "Tài xế xe tải", "Điều phối kho", "Hộ kinh doanh", "Cư dân ven kênh", "Tài xế giao nhận"]


class ScaleDemoService:
    """Fast, safe, reversible 50-Enterprise / 1,000-User scale demonstration engine."""

    def __init__(self, db: Session):
        self.db = db

    def _cluster_versions_by_domain(self) -> Dict[str, DatasetVersion]:
        rows = self.db.execute(
            select(Dataset.domain, DatasetVersion)
            .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
            .where(Dataset.readiness_status != "ARCHIVED_SAMPLE")
            .order_by(DatasetVersion.created_at.asc())
        ).all()
        out: Dict[str, DatasetVersion] = {}
        for dom, ver in rows:
            if dom and dom not in out:
                out[dom] = ver
        return out

    def activate_scale_demo(
        self,
        target_enterprises: int = 50,
        target_users: int = 1000,
    ) -> Dict[str, Any]:
        """Scale DB idempotently to 50 Enterprises & 1,000 Users in < 0.5s."""
        t0 = time.perf_counter()
        portal = EnterprisePortalService(self.db)
        portal.ensure_ecosystem_seeded()

        ver_by_domain = self._cluster_versions_by_domain()
        fallback_ver = next(iter(ver_by_domain.values()), None)
        if fallback_ver is None:
            fallback_ver = self.db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.asc())).first()
        if fallback_ver is None:
            raise ValueError("Chưa có bộ dữ liệu nào trong cơ sở dữ liệu.")

        pw_hash = _cached_pw_hash("Scale@2026")
        existing_tenants = list(self.db.scalars(select(EnterpriseTenant)).all())
        existing_codes = {t.tenant_code for t in existing_tenants}
        existing_emails = {e for e in self.db.scalars(select(User.email)).all()}
        existing_usernames = {u for u in self.db.scalars(select(User.username)).all()}

        # 1. Scale Enterprises up to target_enterprises (50)
        ent_created = 0
        new_tenants: List[EnterpriseTenant] = []
        new_facs: List[Facility] = []
        new_vehs: List[FleetVehicle] = []
        new_ords: List[LogisticsOrder] = []
        new_users: List[User] = []

        needed_ents = max(0, target_enterprises - len(existing_tenants))
        seq = 11
        for spec in SCALE_ENTERPRISE_CATALOG:
            if ent_created >= needed_ents:
                break
            while f"ENT-SCALE-{seq:03d}" in existing_codes:
                seq += 1
            tcode = f"ENT-SCALE-{seq:03d}"
            dom, cname, btype, tier, ftype, lat, lng, inv_vnd = spec
            ver = ver_by_domain.get(dom, fallback_ver)
            tier_spec = TierPolicyEngine.get_enterprise_spec(tier)

            tid = str(uuid.uuid4())
            is_ultra = tier == "ENT_ULTRA"
            contact = f"Ông/Bà {VN_LAST_NAMES[seq % len(VN_LAST_NAMES)]} {VN_MID_NAMES[seq % len(VN_MID_NAMES)]} {VN_FIRST_NAMES[seq % len(VN_FIRST_NAMES)]}"
            t_obj = EnterpriseTenant(
                id=tid,
                tenant_code=tcode,
                company_name=cname,
                business_type=btype,
                tax_code=f"03{seq:08d}",
                contact_person=f"{contact} (GĐ Vận hành)",
                contact_phone=f"090{seq:07d}",
                dataset_version_id=ver.id,
                subscription_tier=tier,
                monthly_fee_vnd=int(tier_spec["monthly_fee_vnd"]),
                b2b_vouchers_remaining=2 if is_ultra else 0,
                mutual_aid_enabled=is_ultra,
                shared_pumps_count=2 if is_ultra else 0,
                shared_tow_trucks_count=1 if is_ultra else 0,
                mutual_aid_earned_vnd=4_800_000 if is_ultra else 0,
                annual_insurance_premium_vnd=int(inv_vnd * 2.1),
                b2b2c_seats_included=int(tier_spec.get("b2b2c_seats_included") or tier_spec.get("b2b2c_seats") or (200 if is_ultra else (50 if tier == "ENT_PRO" else 15))),
            )
            new_tenants.append(t_obj)
            existing_codes.add(tcode)

            # 1 facility + 1 light/medium vehicle + 1 realistic order per scale enterprise
            new_facs.append(
                Facility(
                    id=str(uuid.uuid4()),
                    dataset_version_id=ver.id,
                    tenant_id=tid,
                    name=f"Cơ Sở Chính — {cname[:64]}",
                    facility_type=ftype,
                    lat=lat,
                    lng=lng,
                    ground_elevation_offset_cm=4.0 if ftype == "FACTORY" else 2.0,
                    inventory_value_vnd=inv_vnd,
                    hourly_downtime_loss_vnd=int(inv_vnd * 0.04),
                    fixed_pumps=1 if inv_vnd >= 400_000_000 else 0,
                    mobile_pumps_capacity=2 if is_ultra else 1,
                )
            )
            vtype = "MEDIUM_TRUCK" if inv_vnd >= 500_000_000 else "LIGHT_TRUCK"
            new_vehs.append(
                FleetVehicle(
                    id=str(uuid.uuid4()),
                    dataset_version_id=ver.id,
                    tenant_id=tid,
                    plate_no_hash=anonymize_plate(f"51C-SC{seq:03d}"),
                    vehicle_type=vtype,
                    max_payload_kg=3200.0 if vtype == "MEDIUM_TRUCK" else 1600.0,
                    capacity_volume_m3=14.0 if vtype == "MEDIUM_TRUCK" else 8.5,
                    max_wading_depth_cm=42.0 if vtype == "MEDIUM_TRUCK" else 35.0,
                    fuel_consumption_per_100km=14.0 if vtype == "MEDIUM_TRUCK" else 11.5,
                    hourly_cost_vnd=195_000 if vtype == "MEDIUM_TRUCK" else 150_000,
                    operating_cost_per_km_vnd=15_000 if vtype == "MEDIUM_TRUCK" else 12_000,
                    current_status="AVAILABLE",
                    current_lat=lat,
                    current_lng=lng,
                )
            )
            dlat = round(lat + (0.008 if seq % 2 == 0 else -0.007), 5)
            dlng = round(lng + (0.006 if seq % 3 == 0 else -0.006), 5)
            new_ords.append(
                LogisticsOrder(
                    id=str(uuid.uuid4()),
                    dataset_version_id=ver.id,
                    tenant_id=tid,
                    destination_node=f"NODE_SC_{seq:03d}",
                    customer_node_code=anonymize_customer(f"SCALE_CUST_{seq:03d}"),
                    order_value_vnd=38_000_000 if is_ultra else 24_000_000,
                    deadline_hour=10.5 + (seq % 3) * 0.5,
                    sla_penalty_rate_vnd_per_hour=600_000 if is_ultra else 450_000,
                    priority="CRITICAL" if is_ultra else ("HIGH" if tier == "ENT_PRO" else "NORMAL"),
                    delivery_lat=dlat,
                    delivery_lng=dlng,
                    time_window_start_hour=7.5,
                    time_window_end_hour=11.5,
                    order_status="PENDING",
                    weight_kg=450.0 if is_ultra else 280.0,
                    volume_m3=2.5,
                )
            )

            # Dedicated RBAC Enterprise Login for each scale enterprise
            u_name = f"ent_scale_{seq:03d}"
            u_email = f"dn{seq:03d}@fec-enterprise.vn"
            if u_email not in existing_emails and u_name not in existing_usernames:
                new_users.append(
                    User(
                        id=str(uuid.uuid4()),
                        username=u_name,
                        email=u_email,
                        hashed_password=pw_hash,
                        full_name=f"Quản Trị {cname[:80]}",
                        role="ROLE_ENTERPRISE",
                        tenant_id=tid,
                        is_active=True,
                    )
                )
                existing_emails.add(u_email)
                existing_usernames.add(u_name)

            ent_created += 1
            seq += 1

        if new_tenants:
            self.db.bulk_save_objects(new_tenants)
            self.db.bulk_save_objects(new_facs)
            self.db.bulk_save_objects(new_vehs)
            self.db.bulk_save_objects(new_ords)

        # 2. Scale Rescue Partner Accounts up to 14 total
        rescue_stations = [
            "Đội Xuồng Cứu Hộ KCX Tân Thuận – Q7",
            "Đội Cứu Hộ Cơ Động Huỳnh Tấn Phát – Nhà Bè",
            "Đội Cứu Hộ Cảng Cát Lái – TP. Thủ Đức",
            "Đội Ứng Cứu Ngập QL13 – Hiệp Bình Chánh",
            "Đội Phản Ứng Nhanh Khu CNC SHTP",
            "Đội Cứu Hộ KCN Tân Tạo – Bình Tân",
            "Đội Cứu Hộ An Lạc – Võ Văn Kiệt",
            "Đội Xuồng Ứng Cứu KCN Vĩnh Lộc",
            "Đội Cứu Hộ Cảng Cái Cui – Cần Thơ",
            "Đội Ứng Cứu KCN Trà Nóc – Cần Thơ",
            "Đội Cứu Hộ Cảng Tiên Sa – Đà Nẵng",
            "Đội Ứng Cứu KCN Hòa Khánh – Đà Nẵng",
        ]
        for idx_r, st_label in enumerate(rescue_stations, start=3):
            r_user = f"rescue_scale_{idx_r:02d}"
            r_email = f"cuuho.doi{idx_r:02d}@fec-rescue.vn"
            if r_email not in existing_emails and r_user not in existing_usernames:
                new_users.append(
                    User(
                        id=str(uuid.uuid4()),
                        username=r_user,
                        email=r_email,
                        hashed_password=pw_hash,
                        full_name=f"Đội Trưởng {st_label}",
                        role="ROLE_RESCUE",
                        station_name=st_label,
                        is_active=True,
                    )
                )
                existing_emails.add(r_email)
                existing_usernames.add(r_user)

        # 3. Scale Citizen / Driver / Worker Users cleanly to reach exact target_users (1,000)
        current_user_count = (self.db.scalar(select(func.count(User.id))) or 0) + len(new_users)
        citizens_needed = max(0, target_users - current_user_count)

        all_tenant_ids = [t.id for t in existing_tenants] + [t.id for t in new_tenants]
        existing_phones = {ph for ph in self.db.scalars(select(ConsumerMembership.phone_number)).all()}
        new_memberships: List[ConsumerMembership] = []
        v_subtypes = ["MOTORBIKE", "CAR", "LIGHT_TRUCK", "HOME_SHOP"]
        c_tiers = [("FREE", 0, 0), ("PLUS", 29_000, 0), ("PRO", 99_000, 0), ("ULTRA", 249_000, 2)]

        cit_idx = 1
        created_cit = 0
        while created_cit < citizens_needed:
            c_uname = f"citizen_{cit_idx:04d}"
            c_email = f"user{cit_idx:04d}@fec-citizen.vn"
            if c_email in existing_emails or c_uname in existing_usernames:
                cit_idx += 1
                continue
            fname = (
                f"{VN_LAST_NAMES[cit_idx % len(VN_LAST_NAMES)]} "
                f"{VN_MID_NAMES[(cit_idx // 3) % len(VN_MID_NAMES)]} "
                f"{VN_FIRST_NAMES[(cit_idx // 2) % len(VN_FIRST_NAMES)]} "
                f"({CITIZEN_ROLES_LABEL[cit_idx % len(CITIZEN_ROLES_LABEL)]})"
            )
            new_users.append(
                User(
                    id=str(uuid.uuid4()),
                    username=c_uname,
                    email=c_email,
                    hashed_password=pw_hash,
                    full_name=fname,
                    role="ROLE_CITIZEN",
                    is_active=True,
                )
            )
            existing_emails.add(c_email)
            existing_usernames.add(c_uname)

            # Seed realistic B2C / B2B2C Rescue Pass membership for first 250 scaled users (keeps MRR realistic)
            if created_cit < 250:
                ph = f"097{cit_idx:07d}"
                if ph not in existing_phones:
                    tier_code, mfee, mvouch = c_tiers[cit_idx % len(c_tiers)]
                    sponsor_id = all_tenant_ids[cit_idx % len(all_tenant_ids)] if (cit_idx % 3 == 0 and all_tenant_ids) else None
                    new_memberships.append(
                        ConsumerMembership(
                            id=str(uuid.uuid4()),
                            phone_number=ph,
                            member_name=fname[:120],
                            vehicle_subtype=v_subtypes[cit_idx % len(v_subtypes)],
                            tier=tier_code,
                            monthly_fee_vnd=mfee,
                            vouchers_remaining=mvouch,
                            sponsor_tenant_id=sponsor_id,
                        )
                    )
                    existing_phones.add(ph)

            created_cit += 1
            cit_idx += 1

        if new_users:
            self.db.bulk_save_objects(new_users)
        if new_memberships:
            self.db.bulk_save_objects(new_memberships)

        self.db.commit()
        elapsed_ms = int(round((time.perf_counter() - t0) * 1000))

        overview = self.get_scale_overview(page=1, page_size=10)
        overview["activation_telemetry"] = {
            "enterprises_added": ent_created,
            "users_added": len(new_users),
            "memberships_added": len(new_memberships),
            "elapsed_ms": elapsed_ms,
        }
        return overview

    def reset_scale_demo(self) -> Dict[str, Any]:
        """Safely remove ONLY scale-demo rows, restoring exact core 10 Enterprises & 18 Users."""
        t0 = time.perf_counter()
        scale_tids = list(
            self.db.scalars(
                select(EnterpriseTenant.id).where(EnterpriseTenant.tenant_code.like("ENT-SCALE-%"))
            ).all()
        )
        if scale_tids:
            self.db.query(LogisticsOrder).filter(LogisticsOrder.tenant_id.in_(scale_tids)).delete(synchronize_session=False)
            self.db.query(FleetVehicle).filter(FleetVehicle.tenant_id.in_(scale_tids)).delete(synchronize_session=False)
            self.db.query(Facility).filter(Facility.tenant_id.in_(scale_tids)).delete(synchronize_session=False)
            self.db.query(User).filter(User.tenant_id.in_(scale_tids)).delete(synchronize_session=False)
            self.db.query(EnterpriseTenant).filter(EnterpriseTenant.id.in_(scale_tids)).delete(synchronize_session=False)

        self.db.query(User).filter(
            or_(
                User.username.like("citizen_%"),
                User.username.like("rescue_scale_%"),
                User.username.like("ent_scale_%"),
            )
        ).delete(synchronize_session=False)

        self.db.query(ConsumerMembership).filter(
            ConsumerMembership.phone_number.like("097%")
        ).delete(synchronize_session=False)

        self.db.commit()
        elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
        overview = self.get_scale_overview(page=1, page_size=10)
        overview["reset_elapsed_ms"] = elapsed_ms
        return overview

    def get_scale_overview(
        self,
        page: int = 1,
        page_size: int = 12,
        search: str = "",
        role: str = "",
        tier: str = "",
        cluster_version_id: str = "",
        user_page: int = 1,
        user_page_size: int = 15,
        user_search: str = "",
    ) -> Dict[str, Any]:
        """Fast SQL-aggregated ecosystem metrics + paginated 50-Enterprise & 1,000-User directories."""
        t0 = time.perf_counter()
        portal = EnterprisePortalService(self.db)
        portal.ensure_ecosystem_seeded()

        total_users = int(self.db.scalar(select(func.count(User.id))) or 0)
        total_enterprises = int(self.db.scalar(select(func.count(EnterpriseTenant.id))) or 0)
        total_facilities = int(self.db.scalar(select(func.count(Facility.id))) or 0)
        total_vehicles = int(self.db.scalar(select(func.count(FleetVehicle.id))) or 0)
        total_orders = int(self.db.scalar(select(func.count(LogisticsOrder.id))) or 0)
        total_inventory_vnd = int(self.db.scalar(select(func.coalesce(func.sum(Facility.inventory_value_vnd), 0))) or 0)
        total_b2b_mrr_vnd = int(self.db.scalar(select(func.coalesce(func.sum(EnterpriseTenant.monthly_fee_vnd), 0))) or 0)
        total_b2c_mrr_vnd = int(self.db.scalar(select(func.coalesce(func.sum(ConsumerMembership.monthly_fee_vnd), 0))) or 0)
        total_memberships = int(self.db.scalar(select(func.count(ConsumerMembership.id))) or 0)

        # Role distribution via SQL GROUP BY
        raw_roles: Dict[str, int] = {}
        for r_val, cnt in self.db.execute(select(User.role, func.count(User.id)).group_by(User.role)).all():
            raw_roles[str(r_val)] = int(cnt or 0)

        command_roles_cnt = sum(
            v for k, v in raw_roles.items() if k not in ("ROLE_ENTERPRISE", "ROLE_RESCUE", "ROLE_CITIZEN")
        )
        role_summary = {
            "COMMAND_STAFF": command_roles_cnt,
            "ROLE_RESCUE": raw_roles.get("ROLE_RESCUE", 0),
            "ROLE_ENTERPRISE": raw_roles.get("ROLE_ENTERPRISE", 0),
            "ROLE_CITIZEN": raw_roles.get("ROLE_CITIZEN", 0),
            "raw": raw_roles,
        }

        # Tier distribution via SQL GROUP BY
        tier_summary: Dict[str, int] = {"ENT_ULTRA": 0, "ENT_PRO": 0, "ENT_PLUS": 0}
        for t_val, cnt in self.db.execute(
            select(EnterpriseTenant.subscription_tier, func.count(EnterpriseTenant.id))
            .group_by(EnterpriseTenant.subscription_tier)
        ).all():
            tier_summary[str(t_val)] = int(cnt or 0)

        # Cluster breakdown via SQL GROUP BY
        cluster_rows = self.db.execute(
            select(DatasetVersion.id, Dataset.name, Dataset.domain)
            .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
            .where(Dataset.readiness_status != "ARCHIVED_SAMPLE")
            .order_by(Dataset.name.asc())
        ).all()
        ent_by_ver = dict(
            self.db.execute(
                select(EnterpriseTenant.dataset_version_id, func.count(EnterpriseTenant.id))
                .group_by(EnterpriseTenant.dataset_version_id)
            ).all()
        )
        fac_by_ver = dict(
            self.db.execute(
                select(Facility.dataset_version_id, func.count(Facility.id))
                .group_by(Facility.dataset_version_id)
            ).all()
        )
        veh_by_ver = dict(
            self.db.execute(
                select(FleetVehicle.dataset_version_id, func.count(FleetVehicle.id))
                .group_by(FleetVehicle.dataset_version_id)
            ).all()
        )
        ord_by_ver = dict(
            self.db.execute(
                select(LogisticsOrder.dataset_version_id, func.count(LogisticsOrder.id))
                .group_by(LogisticsOrder.dataset_version_id)
            ).all()
        )
        ver_name_map = {vid: dname for vid, dname, _ in cluster_rows}
        cluster_breakdown = [
            {
                "dataset_version_id": vid,
                "cluster_name": dname,
                "domain": dom,
                "enterprises_count": int(ent_by_ver.get(vid, 0)),
                "facilities_count": int(fac_by_ver.get(vid, 0)),
                "vehicles_count": int(veh_by_ver.get(vid, 0)),
                "orders_count": int(ord_by_ver.get(vid, 0)),
            }
            for vid, dname, dom in cluster_rows
        ]

        # Paginated Enterprises Directory
        ent_q = select(EnterpriseTenant)
        if search.strip():
            kw = f"%{search.strip()}%"
            ent_q = ent_q.where(
                or_(
                    EnterpriseTenant.company_name.ilike(kw),
                    EnterpriseTenant.tenant_code.ilike(kw),
                    EnterpriseTenant.tax_code.ilike(kw),
                )
            )
        if tier.strip():
            ent_q = ent_q.where(EnterpriseTenant.subscription_tier == tier.strip().upper())
        if cluster_version_id.strip():
            ent_q = ent_q.where(EnterpriseTenant.dataset_version_id == cluster_version_id.strip())

        ent_total_filtered = int(
            self.db.scalar(select(func.count()).select_from(ent_q.subquery())) or 0
        )
        page = max(1, int(page))
        page_size = max(5, min(50, int(page_size)))
        ent_total_pages = max(1, (ent_total_filtered + page_size - 1) // page_size)
        page = min(page, ent_total_pages)
        page_tenants = list(
            self.db.scalars(
                ent_q.order_by(EnterpriseTenant.created_at.asc(), EnterpriseTenant.tenant_code.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        page_tids = [t.id for t in page_tenants]
        fac_stats_by_tid: Dict[str, Tuple[int, int]] = {}
        veh_cnt_by_tid: Dict[str, int] = {}
        ord_cnt_by_tid: Dict[str, int] = {}
        email_by_tid: Dict[str, str] = {}
        if page_tids:
            for tid, fcnt, isum in self.db.execute(
                select(Facility.tenant_id, func.count(Facility.id), func.coalesce(func.sum(Facility.inventory_value_vnd), 0))
                .where(Facility.tenant_id.in_(page_tids))
                .group_by(Facility.tenant_id)
            ).all():
                fac_stats_by_tid[tid] = (int(fcnt or 0), int(isum or 0))
            veh_cnt_by_tid = {
                tid: int(cnt or 0)
                for tid, cnt in self.db.execute(
                    select(FleetVehicle.tenant_id, func.count(FleetVehicle.id))
                    .where(FleetVehicle.tenant_id.in_(page_tids))
                    .group_by(FleetVehicle.tenant_id)
                ).all()
            }
            ord_cnt_by_tid = {
                tid: int(cnt or 0)
                for tid, cnt in self.db.execute(
                    select(LogisticsOrder.tenant_id, func.count(LogisticsOrder.id))
                    .where(LogisticsOrder.tenant_id.in_(page_tids))
                    .group_by(LogisticsOrder.tenant_id)
                ).all()
            }
            for tid, em in self.db.execute(
                select(User.tenant_id, User.email).where(User.tenant_id.in_(page_tids))
            ).all():
                if tid and tid not in email_by_tid:
                    email_by_tid[tid] = em

        ent_items = []
        for t in page_tenants:
            fcnt, inv_s = fac_stats_by_tid.get(t.id, (0, 0))
            spec = TierPolicyEngine.get_enterprise_spec(t.subscription_tier)
            ent_items.append(
                {
                    "id": t.id,
                    "tenant_code": t.tenant_code,
                    "company_name": t.company_name,
                    "business_type": t.business_type,
                    "subscription_tier": t.subscription_tier,
                    "tier_label": spec["short_label"],
                    "monthly_fee_vnd": int(t.monthly_fee_vnd or 0),
                    "cluster_name": ver_name_map.get(t.dataset_version_id or "", "Cụm Nam Sài Gòn"),
                    "facilities_count": fcnt,
                    "vehicles_count": veh_cnt_by_tid.get(t.id, 0),
                    "orders_count": ord_cnt_by_tid.get(t.id, 0),
                    "inventory_value_vnd": inv_s,
                    "login_email": email_by_tid.get(t.id, ""),
                    "mutual_aid_enabled": bool(t.mutual_aid_enabled),
                    "is_scale_demo": str(t.tenant_code or "").startswith("ENT-SCALE-"),
                }
            )

        # Paginated Users Directory (supports 1,000+ users effortlessly)
        usr_q = select(User)
        if user_search.strip():
            ukw = f"%{user_search.strip()}%"
            usr_q = usr_q.where(
                or_(
                    User.full_name.ilike(ukw),
                    User.email.ilike(ukw),
                    User.username.ilike(ukw),
                )
            )
        if role.strip():
            r_up = role.strip().upper()
            if r_up == "COMMAND_STAFF":
                usr_q = usr_q.where(User.role.notin_(["ROLE_ENTERPRISE", "ROLE_RESCUE", "ROLE_CITIZEN"]))
            else:
                usr_q = usr_q.where(User.role == r_up)

        usr_total_filtered = int(
            self.db.scalar(select(func.count()).select_from(usr_q.subquery())) or 0
        )
        user_page = max(1, int(user_page))
        user_page_size = max(5, min(50, int(user_page_size)))
        usr_total_pages = max(1, (usr_total_filtered + user_page_size - 1) // user_page_size)
        user_page = min(user_page, usr_total_pages)

        page_users = list(
            self.db.scalars(
                usr_q.order_by(User.created_at.asc(), User.username.asc())
                .offset((user_page - 1) * user_page_size)
                .limit(user_page_size)
            ).all()
        )
        user_items = [
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "station_name": u.station_name,
                "tenant_id": u.tenant_id,
                "is_active": bool(u.is_active),
            }
            for u in page_users
        ]

        query_ms = round((time.perf_counter() - t0) * 1000, 1)
        is_scale_active = total_enterprises >= 50 and total_users >= 1000

        return {
            "status": "SUCCESS",
            "is_scale_active": is_scale_active,
            "query_latency_ms": query_ms,
            "summary": {
                "total_users": total_users,
                "total_enterprises": total_enterprises,
                "total_clusters": len(cluster_breakdown),
                "total_facilities": total_facilities,
                "total_vehicles": total_vehicles,
                "total_orders": total_orders,
                "total_inventory_vnd": total_inventory_vnd,
                "total_b2b_mrr_vnd": total_b2b_mrr_vnd,
                "total_b2c_mrr_vnd": total_b2c_mrr_vnd,
                "total_mrr_vnd": total_b2b_mrr_vnd + total_b2c_mrr_vnd,
                "total_memberships": total_memberships,
            },
            "role_breakdown": role_summary,
            "tier_breakdown": tier_summary,
            "cluster_breakdown": cluster_breakdown,
            "enterprises_directory": {
                "items": ent_items,
                "total": ent_total_filtered,
                "page": page,
                "page_size": page_size,
                "total_pages": ent_total_pages,
            },
            "users_directory": {
                "items": user_items,
                "total": usr_total_filtered,
                "page": user_page,
                "page_size": user_page_size,
                "total_pages": usr_total_pages,
            },
        }
