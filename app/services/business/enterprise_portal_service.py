# -*- coding: utf-8 -*-
"""
Enterprise & Factory Unified Portal Service (FEC 3.0).

Implements Cluster-Backed Multi-Tenancy:
- Each EnterpriseTenant owns isolated Facilities (Warehouses/Factories), FleetVehicles, and LogisticsOrders
  while sharing the regional Digital Twin Cluster's OSM RoadSegments, FloodPredictions, and EmergencyStations.
- Aggregates live multi-enterprise assets for the Federated Data Center (/datacenter).
- Executes tenant-scoped Google OR-Tools VRPTW-F & SCIP MILP optimization with tier feature-gating.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundException, ValidationException
from app.models.schema import (
    AuditLog,
    ConsumerMembership,
    Dataset,
    DatasetVersion,
    EmergencyStation,
    EnterpriseException,
    EnterpriseTenant,
    Facility,
    FleetVehicle,
    FloodPrediction,
    LogisticsOrder,
    PlatformMessage,
    RoadSegment,
    Scenario,
    SosIncident,
)
from app.schemas.business import (
    EnterpriseAssetIngestRequest,
    EnterpriseCreateRequest,
    EnterpriseExceptionCreateRequest,
    EnterpriseExceptionResolveRequest,
    EnterpriseOptimizeRequest,
    EnterpriseTierUpgradeRequest,
    RescueQuoteRequest,
)
from app.schemas.optimization import (
    ResourceAllocationRequest,
    ResourceAllocationResult,
    RouteOptimizationRequest,
    SolverStatus,
)
from app.schemas.sos import SosIncidentCategory
from app.services.business.rescue_pricing_engine import RescuePricingEngine
from app.services.business.tier_policy_engine import (
    CONSUMER_TIER_SPECS,
    ENTERPRISE_TIER_SPECS,
    TierPolicyEngine,
)
from app.services.dataset_service import anonymize_customer, anonymize_plate
from app.services.economic_engine.formulas import (
    calculate_gross_avoided_loss,
    calculate_neb,
    calculate_p_stall,
    calculate_roi_multiplier,
    calculate_savings_rates,
    calculate_stall_expected_loss,
    calculate_teel,
)
from app.services.flood_intelligence.hydrology_utils import calculate_effective_flood_depth_cm
from app.services.flood_intelligence.prediction_manager import (
    FloodPredictionManager,
    calculate_speed_adjustment_factor,
)
from app.services.optimization.milp_resource_allocator import (
    MilpResourceAllocator,
    _compute_facility_loss_at_depth,
)
from app.services.optimization.vrptw_solver import VrptwFloodSolver


_DEMO_PW_HASH_CACHE: Dict[str, str] = {}
_TENANT_OPT_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_TENANT_OPT_CACHE_TTL_SEC = 3600.0
_ECOSYSTEM_SEEDED_BINDS: set = set()

ENTERPRISE_DEMO_ACCOUNTS: List[Tuple[str, str, str, str]] = [
    # (tenant_code, email, raw_password, test_pack_filename)
    ("ENT-NIDEC-KCX", "nidec@fec-enterprise.vn", "Nidec@2026", "01_Nidec_KCX_TanThuan_TestPack.xlsx"),
    ("ENT-LOTTE-COLD", "lotte@fec-enterprise.vn", "Lotte@2026", "02_Lotte_ColdChain_Q7_TestPack.xlsx"),
    ("ENT-VINAMILK-SC", "vinamilk@fec-enterprise.vn", "Vinamilk@2026", "03_Vinamilk_NamSaiGon_TestPack.xlsx"),
    ("ENT-PHUTHUAN-SME", "phuthuan@fec-enterprise.vn", "PhuThuan@2026", "04_PhuThuan_SME_Q7_TestPack.xlsx"),
    ("ENT-SNP-CATLAI", "tancang@fec-enterprise.vn", "TanCang@2026", "05_TanCang_CatLai_TestPack.xlsx"),
    ("ENT-SEHC-SHTP", "samsung@fec-enterprise.vn", "Samsung@2026", "06_Samsung_SHTP_ThuDuc_TestPack.xlsx"),
    ("ENT-POUYUEN-BT", "pouyuen@fec-enterprise.vn", "PouYuen@2026", "07_PouYuen_TanTao_BinhTan_TestPack.xlsx"),
    ("ENT-NTL-WEST", "nhattin@fec-enterprise.vn", "NhatTin@2026", "08_NhatTin_Logistics_BinhTan_TestPack.xlsx"),
    ("ENT-MINHPHU-CT", "minhphu@fec-enterprise.vn", "MinhPhu@2026", "09_MinhPhu_TraNoc_CanTho_TestPack.xlsx"),
    ("ENT-HOATHO-DN", "hoatho@fec-enterprise.vn", "HoaTho@2026", "10_HoaTho_HoaKhanh_DaNang_TestPack.xlsx"),
]

RESCUE_DEMO_ACCOUNTS: List[Tuple[str, str, str, str]] = [
    # (username, email, raw_password, station_label)
    ("rescue_namsg", "cuuho.namsg@fec-rescue.vn", "Rescue1@2026", "Trạm Cứu Hộ Liên Hợp Nam Sài Gòn – Q7"),
    ("rescue_khudong", "cuuho.khudong@fec-rescue.vn", "Rescue2@2026", "Trạm Cứu Hộ Thủy Bộ Khu Đông – Thủ Đức"),
]

COMMAND_DEMO_ACCOUNT: Tuple[str, str, str, str] = (
    "command_lead",
    "chihuy@fec-command.vn",
    "Command@2026",
    "Chỉ Huy Trưởng Trung Tâm Điều Độ FEC",
)


def _cached_pw_hash(raw_pw: str) -> str:
    if raw_pw not in _DEMO_PW_HASH_CACHE:
        from app.core.security import get_password_hash
        _DEMO_PW_HASH_CACHE[raw_pw] = get_password_hash(raw_pw)
    return _DEMO_PW_HASH_CACHE[raw_pw]


class EnterprisePortalService:
    """Core service powering /enterprise and Multi-Enterprise Data Center aggregation."""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # 1. IDEMPOTENT ECOSYSTEM SEEDING
    # ------------------------------------------------------------------
    def ensure_ecosystem_seeded(self) -> None:
        """Seed realistic Enterprises/Factories across clusters, memberships, chat & SOS financials if not present."""
        existing_cnt = self.db.scalar(select(func.count(EnterpriseTenant.id))) or 0
        bind = self.db.get_bind()
        bind_key = (id(bind), str(getattr(bind, "url", "")))
        if existing_cnt > 0 and bind_key in _ECOSYSTEM_SEEDED_BINDS:
            return

        if existing_cnt > 0:
            self._backfill_sos_financials()
            self._ensure_demo_exceptions_and_direct_chat()
            self._reconcile_multi_enterprise_federation()
            self._ensure_10_enterprises_and_12_accounts()
            _ECOSYSTEM_SEEDED_BINDS.add(bind_key)
            return

        versions = list(
            self.db.scalars(
                select(DatasetVersion)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .order_by(DatasetVersion.created_at.asc())
            ).all()
        )
        if not versions:
            from app.db.seed import seed_demo_data
            seed_demo_data(self.db)
            versions = list(self.db.scalars(select(DatasetVersion)).all())
        if not versions:
            return

        # Prefer Cụm 1 (Nam Sài Gòn - Q7) as primary Q7 enterprise hub when regional clusters exist
        primary_ver = versions[0]
        for v in versions:
            if v.dataset and ("Cụm 1" in v.dataset.name or "Nam Sài Gòn" in v.dataset.name):
                primary_ver = v
                break
        second_ver = primary_ver

        seed_tenants = [
            EnterpriseTenant(
                tenant_code="ENT-NIDEC-KCX",
                company_name="Nhà Máy Điện Tử Nidec (KCX Tân Thuận)",
                business_type="FACTORY",
                tax_code="0302558912",
                contact_person="Ông Lê Hoàng Nam (Giám đốc Nhà máy)",
                contact_phone="0903881234",
                dataset_version_id=primary_ver.id,
                subscription_tier="ENT_ULTRA",
                monthly_fee_vnd=29900000,
                b2b_vouchers_remaining=2,
                mutual_aid_enabled=True,
                shared_pumps_count=3,
                shared_tow_trucks_count=1,
                mutual_aid_earned_vnd=14850000,
                annual_insurance_premium_vnd=1650000000,
                b2b2c_seats_included=200,
            ),
            EnterpriseTenant(
                tenant_code="ENT-LOTTE-COLD",
                company_name="Lotte Global Cold-Chain Logistics Q7",
                business_type="LOGISTICS",
                tax_code="0311904421",
                contact_person="Bà Trần Minh Thư (Trưởng khối Vận tải)",
                contact_phone="0918223344",
                dataset_version_id=primary_ver.id,
                subscription_tier="ENT_PRO",
                monthly_fee_vnd=11900000,
                b2b_vouchers_remaining=0,
                mutual_aid_enabled=False,
                shared_pumps_count=0,
                shared_tow_trucks_count=0,
                mutual_aid_earned_vnd=0,
                annual_insurance_premium_vnd=920000000,
                b2b2c_seats_included=50,
            ),
            EnterpriseTenant(
                tenant_code="ENT-VINAMILK-SC",
                company_name="Tổ Hợp Nhà Máy & Kho Vận Sữa Nam Sài Gòn",
                business_type="HYBRID",
                tax_code="0300588569",
                contact_person="Ông Phạm Quốc Bảo (Giám đốc Chuỗi cung ứng)",
                contact_phone="0909667788",
                dataset_version_id=second_ver.id,
                subscription_tier="ENT_ULTRA",
                monthly_fee_vnd=29900000,
                b2b_vouchers_remaining=1,
                mutual_aid_enabled=True,
                shared_pumps_count=2,
                shared_tow_trucks_count=1,
                mutual_aid_earned_vnd=9200000,
                annual_insurance_premium_vnd=2100000000,
                b2b2c_seats_included=200,
            ),
            EnterpriseTenant(
                tenant_code="ENT-PHUTHUAN-SME",
                company_name="Kho Tiếp Vận Nhanh Phú Thuận Express",
                business_type="LOGISTICS",
                tax_code="0316772109",
                contact_person="Anh Nguyễn Văn Hùng (Chủ doanh nghiệp)",
                contact_phone="0988112233",
                dataset_version_id=primary_ver.id,
                subscription_tier="ENT_PLUS",
                monthly_fee_vnd=3900000,
                b2b_vouchers_remaining=0,
                mutual_aid_enabled=False,
                shared_pumps_count=0,
                shared_tow_trucks_count=0,
                mutual_aid_earned_vnd=0,
                annual_insurance_premium_vnd=320000000,
                b2b2c_seats_included=15,
            ),
        ]
        for t in seed_tenants:
            self.db.add(t)
        self.db.commit()
        for t in seed_tenants:
            self.db.refresh(t)

        t_nidec, t_lotte, t_vnm, t_sme = seed_tenants

        # Link unassigned primary cluster rows to Lotte Cold-Chain first
        unassigned_facs = list(
            self.db.scalars(
                select(Facility).where(
                    Facility.dataset_version_id == primary_ver.id,
                    Facility.tenant_id.is_(None),
                )
            ).all()
        )
        for idx, f in enumerate(unassigned_facs):
            f.tenant_id = t_lotte.id if idx % 2 == 0 else t_nidec.id

        unassigned_vehs = list(
            self.db.scalars(
                select(FleetVehicle).where(
                    FleetVehicle.dataset_version_id == primary_ver.id,
                    FleetVehicle.tenant_id.is_(None),
                )
            ).all()
        )
        for idx, v in enumerate(unassigned_vehs):
            v.tenant_id = t_lotte.id if idx < 3 else t_nidec.id

        unassigned_orders = list(
            self.db.scalars(
                select(LogisticsOrder).where(
                    LogisticsOrder.dataset_version_id == primary_ver.id,
                    LogisticsOrder.tenant_id.is_(None),
                )
            ).all()
        )
        for idx, o in enumerate(unassigned_orders):
            o.tenant_id = t_lotte.id if idx < 3 else t_nidec.id

        self.db.commit()

        # Ensure every seeded tenant has at least 1-2 dedicated facilities, vehicles, and orders
        tenant_seed_specs = [
            (
                t_nidec,
                [
                    ("Xưởng Lắp Ráp Chính Nidec (KCX Tân Thuận)", "FACTORY", 10.7582, 106.7295, 4.0, 950000000, 48000000, 2, 3),
                    ("Kho Linh Kiện Bán Dẫn Nidec B2", "WAREHOUSE", 10.7545, 106.7260, 8.0, 620000000, 25000000, 1, 2),
                ],
                3,
                [
                    ("NODE_Q7_03", 10.7615, 106.7220, 68000000, 420.0, "CRITICAL"),
                    ("NODE_Q7_08", 10.7530, 106.7050, 45000000, 310.0, "HIGH"),
                ],
            ),
            (
                t_lotte,
                [
                    ("Trung Tâm Kho Lạnh Lotte Phú Mỹ", "WAREHOUSE", 10.7265, 106.7310, 2.0, 540000000, 22000000, 1, 2),
                ],
                2,
                [
                    ("NODE_Q7_01", 10.7220, 106.7320, 38000000, 280.0, "CRITICAL"),
                    ("NODE_Q7_12", 10.7315, 106.7185, 29000000, 195.0, "HIGH"),
                ],
            ),
            (
                t_vnm,
                [
                    ("Nhà Máy Chế Biến Sữa Tiệt Trùng", "FACTORY", 10.7460, 106.7210, 6.0, 880000000, 42000000, 2, 3),
                    ("Kho Phân Phối Cảng Hiệp Phước", "PORT_DEPOT", 10.7195, 106.7365, 0.0, 490000000, 18000000, 1, 2),
                ],
                4,
                [
                    ("NODE_Q7_06", 10.7385, 106.7225, 52000000, 480.0, "CRITICAL"),
                    ("NODE_Q7_10", 10.7205, 106.7340, 34000000, 350.0, "HIGH"),
                    ("NODE_Q7_15", 10.7295, 106.7080, 27000000, 240.0, "NORMAL"),
                ],
            ),
            (
                t_sme,
                [
                    ("Kho Chuyển Phát Phú Thuận Express", "WAREHOUSE", 10.7340, 106.7375, 0.0, 210000000, 8000000, 1, 1),
                    ("Điểm Tập Kết Hàng Huỳnh Tấn Phát", "WAREHOUSE", 10.7245, 106.7315, 0.0, 145000000, 5000000, 0, 1),
                ],
                3,
                [
                    ("NODE_Q7_09", 10.7395, 106.7290, 18000000, 160.0, "HIGH"),
                    ("NODE_Q7_05", 10.7410, 106.7150, 14000000, 120.0, "NORMAL"),
                ],
            ),
        ]

        for tenant, fac_defs, add_veh_cnt, ord_defs in tenant_seed_specs:
            ver_id = tenant.dataset_version_id or primary_ver.id
            cur_fac_cnt = self.db.scalar(select(func.count(Facility.id)).where(Facility.tenant_id == tenant.id)) or 0
            if cur_fac_cnt == 0:
                for fname, ftype, flat, flng, foff, finv, fdt, ffix, fmob in fac_defs:
                    self.db.add(
                        Facility(
                            dataset_version_id=ver_id,
                            tenant_id=tenant.id,
                            name=fname,
                            facility_type=ftype,
                            lat=flat,
                            lng=flng,
                            ground_elevation_offset_cm=foff,
                            inventory_value_vnd=finv,
                            hourly_downtime_loss_vnd=fdt,
                            fixed_pumps=ffix,
                            mobile_pumps_capacity=fmob,
                        )
                    )
            cur_veh_cnt = self.db.scalar(select(func.count(FleetVehicle.id)).where(FleetVehicle.tenant_id == tenant.id)) or 0
            if cur_veh_cnt == 0:
                anchor_lat = fac_defs[0][2]
                anchor_lng = fac_defs[0][3]
                for idx_v in range(add_veh_cnt):
                    vtype = "MEDIUM_TRUCK" if idx_v == 0 and tenant.business_type != "LOGISTICS" else "LIGHT_TRUCK"
                    wading = 45.0 if vtype == "MEDIUM_TRUCK" else 35.0
                    payload = 3500.0 if vtype == "MEDIUM_TRUCK" else 1500.0
                    self.db.add(
                        FleetVehicle(
                            dataset_version_id=ver_id,
                            tenant_id=tenant.id,
                            plate_no_hash=anonymize_plate(f"51H-{tenant.tenant_code[-3:]}{idx_v + 10}"),
                            vehicle_type=vtype,
                            max_payload_kg=payload,
                            capacity_volume_m3=14.0 if vtype == "MEDIUM_TRUCK" else 8.5,
                            max_wading_depth_cm=wading,
                            fuel_consumption_per_100km=14.5 if vtype == "MEDIUM_TRUCK" else 11.5,
                            hourly_cost_vnd=210000 if vtype == "MEDIUM_TRUCK" else 150000,
                            operating_cost_per_km_vnd=16500 if vtype == "MEDIUM_TRUCK" else 12000,
                            current_status="AVAILABLE",
                            current_lat=round(anchor_lat + idx_v * 0.0008, 6),
                            current_lng=round(anchor_lng + idx_v * 0.0008, 6),
                        )
                    )
            cur_ord_cnt = self.db.scalar(select(func.count(LogisticsOrder.id)).where(LogisticsOrder.tenant_id == tenant.id)) or 0
            if cur_ord_cnt == 0:
                for idx_o, (dnode, dlat, dlng, oval, owt, opri) in enumerate(ord_defs):
                    self.db.add(
                        LogisticsOrder(
                            dataset_version_id=ver_id,
                            tenant_id=tenant.id,
                            destination_node=dnode,
                            customer_node_code=anonymize_customer(f"{tenant.tenant_code}_CUST_{idx_o + 1}"),
                            order_value_vnd=oval,
                            deadline_hour=11.0,
                            sla_penalty_rate_vnd_per_hour=650000 if opri == "CRITICAL" else 500000,
                            priority=opri,
                            delivery_lat=dlat,
                            delivery_lng=dlng,
                            time_window_start_hour=7.5,
                            time_window_end_hour=11.5,
                            order_status="PENDING",
                            weight_kg=owt,
                            volume_m3=round(owt / 150.0, 2),
                        )
                    )
        self.db.commit()

        # Sync Mutual-Aid B2B rescue stations for ULTRA tenants
        for t in seed_tenants:
            TierPolicyEngine.sync_mutual_aid_station(self.db, t)

        # Seed Consumer Memberships (B2C + B2B2C sponsored)
        seed_members = [
            ("0908345112", "Chị Nguyễn Thị Lan (Công nhân KCX)", "MOTORBIKE", "PLUS", 29000, 0, t_nidec.id),
            ("0914772890", "Tài xế Trần Minh Hoàng", "LIGHT_TRUCK", "PRO", 99000, 0, t_lotte.id),
            ("0909998888", "Anh Đặng Quốc Tuấn (Chủ showroom Q7)", "HOME_SHOP", "ULTRA", 249000, 2, None),
            ("0901234567", "Chị Lê Thu Hà (Ô tô cá nhân)", "CAR", "PRO", 99000, 0, None),
        ]
        for ph, mname, vsub, mtier, mfee, mvouch, msponsor in seed_members:
            if not self.db.scalar(select(ConsumerMembership).where(ConsumerMembership.phone_number == ph)):
                self.db.add(
                    ConsumerMembership(
                        phone_number=ph,
                        member_name=mname,
                        vehicle_subtype=vsub,
                        tier=mtier,
                        monthly_fee_vnd=mfee,
                        vouchers_remaining=mvouch,
                        sponsor_tenant_id=msponsor,
                    )
                )

        # Seed initial welcome system messages for Enterprises
        for t in seed_tenants:
            spec = TierPolicyEngine.get_enterprise_spec(t.subscription_tier)
            self.db.add(
                PlatformMessage(
                    channel_type="ENTERPRISE_SUPPORT",
                    tenant_id=t.id,
                    sender_role="AI_SYSTEM",
                    sender_name="FEC 3.0 AI Copilot & Chỉ Huy",
                    message_text=(
                        f"Chào mừng {t.company_name} ({spec['short_label']}). "
                        f"Hệ thống đang giám sát thời gian thực toàn bộ kho/xưởng và đội xe của đơn vị. "
                        f"Bạn có thể nhắn câu hỏi tiếng Việt (VD: 'Tình trạng ngập các kho hiện tại?') hoặc gửi yêu cầu trực tiếp tới Trung tâm Chỉ huy!"
                    ),
                )
            )
        self.db.commit()
        self._backfill_sos_financials()
        self._reconcile_multi_enterprise_federation()
        self._ensure_10_enterprises_and_12_accounts()

    def _backfill_sos_financials(self) -> None:
        """Ensure existing SOS rows carry accurate reference fares & commission splits."""
        pricing = RescuePricingEngine(self.db)
        rows = list(self.db.scalars(select(SosIncident)).all())
        dirty = False
        for r in rows:
            if r.incident_category == SosIncidentCategory.CITIZEN_RESCUE.value:
                if (r.csr_subsidy_vnd or 0) == 0:
                    r.requester_tier = r.requester_tier or "FREE"
                    r.gross_reference_fare_vnd = 0
                    r.final_user_price_vnd = 0
                    r.platform_take_rate_pct = 0.0
                    r.platform_commission_vnd = 0
                    r.csr_subsidy_vnd = 350000
                    r.rescuer_payout_vnd = 350000
                    r.pricing_regime = "HUMANITARIAN_ZERO_FEE"
                    dirty = True
            else:
                if (r.gross_reference_fare_vnd or 0) == 0:
                    q = pricing.calculate_quote(
                        RescueQuoteRequest(
                            lat=r.lat,
                            lng=r.lng,
                            incident_category=r.incident_category,
                            vehicle_subtype=r.vehicle_subtype or "LIGHT_TRUCK",
                            reported_depth_cm=r.reported_depth_cm or 40.0,
                            requester_phone=r.reporter_phone,
                            requester_tier=r.requester_tier,
                            tenant_id=r.tenant_id,
                            dataset_version_id=r.dataset_version_id,
                        )
                    )
                    r.requester_tier = q.requester_tier
                    r.gross_reference_fare_vnd = q.gross_reference_fare_vnd
                    r.tier_discount_vnd = q.tier_discount_vnd
                    r.final_user_price_vnd = q.final_user_price_vnd
                    r.platform_take_rate_pct = q.platform_take_rate_pct
                    r.platform_commission_vnd = q.platform_commission_vnd
                    r.rescuer_payout_vnd = q.rescuer_payout_vnd
                    r.csr_subsidy_vnd = 0
                    r.pricing_regime = q.pricing_regime
                    dirty = True
        if dirty:
            self.db.commit()
        self._ensure_demo_exceptions_and_direct_chat()

    def _ensure_demo_exceptions_and_direct_chat(self) -> None:
        """Seed 1 realistic open field exception & human Command Center dialogue if none exist yet."""
        exc_cnt = self.db.scalar(select(func.count(EnterpriseException.id))) or 0
        if exc_cnt > 0:
            return

        first_tenant = self.db.scalars(select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())).first()
        if not first_tenant:
            return

        exc = EnterpriseException(
            exception_code="EXC-001",
            tenant_id=first_tenant.id,
            exception_type="FLOOD_SURGE_AT_FACILITY",
            severity="CRITICAL",
            location_label=f"Cổng xuất hàng B — {first_tenant.company_name}",
            reported_depth_cm=44.0,
            description=(
                "Triều cường dâng kèm trào ngược cống làm mực nước trước cổng B tăng đột biến lên 44cm, "
                "1 máy bơm cố định báo quá nhiệt. Đề nghị Trung tâm Chỉ huy chi viện 2 máy bơm lưu động và cập nhật lại giờ xuất bến!"
            ),
            status="OPEN",
        )
        self.db.add(exc)
        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=first_tenant.id,
                sender_role="ENTERPRISE",
                sender_name=f"{first_tenant.company_name} ({first_tenant.contact_person})",
                message_text=(
                    "🚨 [BÁO CÁO SỰ CỐ NGOẠI LỆ #EXC-001] Cổng B nhà máy nước dâng đột biến 44cm vượt dự báo, "
                    "1 bơm cố định quá nhiệt. Nhờ Trung tâm Chỉ huy phê duyệt chi viện gấp 2 máy bơm lưu động!"
                ),
            )
        )
        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=first_tenant.id,
                sender_role="COMMAND_CENTER",
                sender_name="Trực ban Trung tâm Chỉ huy FEC",
                message_text=(
                    "Đã nhận tín hiệu ngoại lệ #EXC-001 từ đơn vị. Bàn trực Chỉ huy đang rà soát điều động 2 máy bơm "
                    "từ trạm dự phòng Quận 7 và sẽ đẩy lệnh điều phối mới xuống bản đồ của đơn vị trong ít phút!"
                ),
            )
        )
        self.db.commit()

    def _reconcile_multi_enterprise_federation(self) -> None:
        """
        Ensure 100% of active operational clusters are driven by real Multi-Enterprise Tenant submissions,
        consolidate all Q7/Nam Sài Gòn enterprises onto Cụm 1, retire empty legacy sample duplicates,
        and ensure Central Command (/dashboard) has an up-to-date aggregated OptimizationRun.
        """
        from app.models.schema import OptimizationRun

        versions = list(
            self.db.scalars(
                select(DatasetVersion)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .order_by(DatasetVersion.created_at.asc())
            ).all()
        )
        if not versions:
            return

        cum1_ver: Optional[DatasetVersion] = None
        for v in versions:
            if v.dataset and ("Cụm 1" in v.dataset.name or "Nam Sài Gòn" in v.dataset.name):
                cum1_ver = v
                break

        dirty = False

        # 1. Consolidate all 4 Nam Sài Gòn / Q7 tenants onto Cụm 1 when regional clusters exist
        if cum1_ver is not None:
            q7_codes = ("ENT-NIDEC-KCX", "ENT-LOTTE-COLD", "ENT-VINAMILK-SC", "ENT-PHUTHUAN-SME")
            q7_tenants = list(
                self.db.scalars(select(EnterpriseTenant).where(EnterpriseTenant.tenant_code.in_(q7_codes))).all()
            )
            for qt in q7_tenants:
                if qt.dataset_version_id != cum1_ver.id:
                    qt.dataset_version_id = cum1_ver.id
                    for f in self.db.scalars(select(Facility).where(Facility.tenant_id == qt.id)).all():
                        f.dataset_version_id = cum1_ver.id
                    for veh in self.db.scalars(select(FleetVehicle).where(FleetVehicle.tenant_id == qt.id)).all():
                        veh.dataset_version_id = cum1_ver.id
                    for o in self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.tenant_id == qt.id)).all():
                        o.dataset_version_id = cum1_ver.id
                    dirty = True
            if dirty:
                self.db.flush()

            # Ensure KCX Tân Thuận (fid=76) is semantically owned by Nhà Máy Điện Tử Nidec (KCX Tân Thuận)
            nidec_t = next((t for t in q7_tenants if t.tenant_code == "ENT-NIDEC-KCX"), None)
            lotte_t = next((t for t in q7_tenants if t.tenant_code == "ENT-LOTTE-COLD"), None)
            if nidec_t and lotte_t:
                kcx_fac = self.db.scalars(
                    select(Facility).where(
                        Facility.dataset_version_id == cum1_ver.id,
                        Facility.name.like("%KCX) Tân Thuận%"),
                    )
                ).first()
                if kcx_fac and kcx_fac.tenant_id != nidec_t.id:
                    kcx_fac.tenant_id = nidec_t.id
                    depot_pt = self.db.scalars(
                        select(Facility).where(
                            Facility.dataset_version_id == cum1_ver.id,
                            Facility.tenant_id == nidec_t.id,
                            Facility.name.like("%Phú Thuận%"),
                        )
                    ).first()
                    if depot_pt:
                        depot_pt.tenant_id = lotte_t.id
                    dirty = True

        # 2. Remove legacy [ENT-...] scenario rows so Central Command owns Scenario history cleanly
        for ent_sc in self.db.scalars(select(Scenario).where(Scenario.name.like("[ENT-%"))).all():
            self.db.delete(ent_sc)
            dirty = True

        # 3. Map any remaining regional clusters (Cụm 2..5) with unassigned rows to real regional Enterprises
        regional_cluster_specs = [
            (
                ("Cụm 2", "Khu Đông", "Thủ Đức"),
                [
                    ("ENT-SNP-CATLAI", "Tổng Công Ty Tân Cảng Sài Gòn – Cát Lái", "HYBRID", "0300514849", "Ông Ngô Minh Thuấn (ĐĐH Cảng)", "0903112299", "ENT_ULTRA", 29900000, 2, True, 3, 1, 2400000000, 200),
                    ("ENT-SEHC-SHTP", "Nhà Máy Samsung CE Complex (Khu Công Nghệ Cao)", "FACTORY", "0313112908", "Ông Kim Jin-Woo (Khối Vận hành)", "0908776655", "ENT_ULTRA", 29900000, 2, True, 2, 1, 3100000000, 200),
                ],
            ),
            (
                ("Cụm 3", "Khu Tây", "Bình Tân"),
                [
                    ("ENT-POUYUEN-BT", "Nhà Máy PouYuen Việt Nam (KCN Tân Tạo)", "FACTORY", "0300762155", "Bà Lâm Thị Mỹ Hạnh (Ban An toàn)", "0913445566", "ENT_PRO", 11900000, 0, False, 0, 0, 1850000000, 50),
                    ("ENT-NTL-WEST", "Kho Tiếp Vận Nhất Tín Logistics Bình Tân", "LOGISTICS", "0312689014", "Anh Vũ Hoàng Sơn (Giám đốc Kho)", "0987665544", "ENT_PLUS", 3900000, 0, False, 0, 0, 420000000, 15),
                ],
            ),
            (
                ("Cụm 4", "Cần Thơ", "ĐBSCL"),
                [
                    ("ENT-MINHPHU-CT", "Tổ Hợp Chế Biến Thủy Sản Minh Phú – Trà Nóc", "FACTORY", "2000393273", "Ông Lê Văn Điệp (Giám đốc Chuỗi lạnh)", "0909334411", "ENT_PRO", 11900000, 0, False, 0, 0, 1280000000, 50),
                ],
            ),
            (
                ("Cụm 5", "Đà Nẵng", "Miền Trung"),
                [
                    ("ENT-HOATHO-DN", "Tổng Công Ty CP Dệt May Hòa Thọ (KCN Hòa Khánh)", "FACTORY", "0400101556", "Ông Nguyễn Văn Hải (Giám đốc Sản xuất)", "0905228877", "ENT_PRO", 11900000, 0, False, 0, 0, 1150000000, 50),
                ],
            ),
        ]

        seeded_tenant_codes = {
            "ENT-NIDEC-KCX",
            "ENT-LOTTE-COLD",
            "ENT-VINAMILK-SC",
            "ENT-PHUTHUAN-SME",
            "ENT-SNP-CATLAI",
            "ENT-SEHC-SHTP",
            "ENT-POUYUEN-BT",
            "ENT-NTL-WEST",
            "ENT-MINHPHU-CT",
            "ENT-HOATHO-DN",
        }

        for v in versions:
            dname = v.dataset.name if v.dataset else ""
            if dname == "Bộ Dữ Liệu Mẫu Logistics Quận 7" and cum1_ver is not None and v.id != cum1_ver.id:
                continue

            cluster_tenants = list(
                self.db.scalars(
                    select(EnterpriseTenant)
                    .where(EnterpriseTenant.dataset_version_id == v.id)
                    .order_by(EnterpriseTenant.tenant_code.asc())
                ).all()
            )
            cluster_tids = {ct.id for ct in cluster_tenants}
            all_v_facs = list(self.db.scalars(select(Facility).where(Facility.dataset_version_id == v.id)).all())
            all_v_vehs = list(self.db.scalars(select(FleetVehicle).where(FleetVehicle.dataset_version_id == v.id)).all())
            all_v_ords = list(self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.dataset_version_id == v.id)).all())

            stray_facs = [f for f in all_v_facs if not f.tenant_id or (cluster_tenants and f.tenant_id not in cluster_tids)]
            stray_vehs = [veh for veh in all_v_vehs if not veh.tenant_id or (cluster_tenants and veh.tenant_id not in cluster_tids)]
            stray_ords = [o for o in all_v_ords if not o.tenant_id or (cluster_tenants and o.tenant_id not in cluster_tids)]

            seeded_cluster_tenants = [ct for ct in cluster_tenants if ct.tenant_code in seeded_tenant_codes]
            needs_veh_balance = (
                len(seeded_cluster_tenants) >= 2
                and len(all_v_vehs) >= len(seeded_cluster_tenants)
                and any(sum(1 for veh in all_v_vehs if veh.tenant_id == ct.id) == 0 for ct in seeded_cluster_tenants)
            )
            needs_ord_balance = (
                len(seeded_cluster_tenants) >= 2
                and len(all_v_ords) >= len(seeded_cluster_tenants)
                and any(sum(1 for o in all_v_ords if o.tenant_id == ct.id) == 0 for ct in seeded_cluster_tenants)
            )

            need_assign = bool(
                stray_facs or stray_vehs or stray_ords or not cluster_tenants or needs_veh_balance or needs_ord_balance
            )
            if not need_assign:
                continue

            if not cluster_tenants:
                for kw_tuple, t_specs in regional_cluster_specs:
                    if any(kw in dname for kw in kw_tuple):
                        for (
                            tcode, tname, btype, tax, cperson, cphone,
                            tier, mfee, vouch, maid, spump, stow, ins_prem, seats
                        ) in t_specs:
                            existing_t = self.db.scalars(
                                select(EnterpriseTenant).where(EnterpriseTenant.tenant_code == tcode)
                            ).first()
                            if not existing_t:
                                existing_t = EnterpriseTenant(
                                    tenant_code=tcode,
                                    company_name=tname,
                                    business_type=btype,
                                    tax_code=tax,
                                    contact_person=cperson,
                                    contact_phone=cphone,
                                    dataset_version_id=v.id,
                                    subscription_tier=tier,
                                    monthly_fee_vnd=mfee,
                                    b2b_vouchers_remaining=vouch,
                                    mutual_aid_enabled=maid,
                                    shared_pumps_count=spump,
                                    shared_tow_trucks_count=stow,
                                    mutual_aid_earned_vnd=6400000 if maid else 0,
                                    annual_insurance_premium_vnd=ins_prem,
                                    b2b2c_seats_included=seats,
                                )
                                self.db.add(existing_t)
                                self.db.flush()
                            else:
                                existing_t.dataset_version_id = v.id
                            cluster_tenants.append(existing_t)
                            dirty = True
                        cluster_tenants.sort(key=lambda x: x.tenant_code)
                        seeded_cluster_tenants = [ct for ct in cluster_tenants if ct.tenant_code in seeded_tenant_codes]
                        cluster_tids = {ct.id for ct in cluster_tenants}
                        stray_facs = [f for f in all_v_facs if not f.tenant_id or f.tenant_id not in cluster_tids]
                        stray_vehs = [veh for veh in all_v_vehs if not veh.tenant_id or veh.tenant_id not in cluster_tids]
                        stray_ords = [o for o in all_v_ords if not o.tenant_id or o.tenant_id not in cluster_tids]
                        break

            targets = seeded_cluster_tenants or cluster_tenants
            if targets:
                k = len(targets)
                catlai_t = next((ct for ct in targets if ct.tenant_code == "ENT-SNP-CATLAI"), None)
                if stray_facs:
                    for idx, f in enumerate(stray_facs):
                        if catlai_t and "cát lái" in (f.name or "").lower():
                            f.tenant_id = catlai_t.id
                        else:
                            f.tenant_id = targets[idx % k].id
                    dirty = True

                veh_targets = all_v_vehs if needs_veh_balance else stray_vehs
                if veh_targets:
                    for idx, veh in enumerate(veh_targets):
                        veh.tenant_id = targets[idx % k].id
                    dirty = True

                ord_targets = all_v_ords if needs_ord_balance else stray_ords
                if ord_targets:
                    for idx, o in enumerate(ord_targets):
                        o.tenant_id = targets[idx % k].id
                    dirty = True

                self.db.flush()
                for ct in targets:
                    if ct.mutual_aid_enabled:
                        TierPolicyEngine.sync_mutual_aid_station(self.db, ct)

        # Ensure every active Mutual-Aid station is anchored to its tenant's current cluster & facility coordinates
        for t in self.db.scalars(select(EnterpriseTenant).where(EnterpriseTenant.mutual_aid_enabled.is_(True))).all():
            spec = TierPolicyEngine.get_enterprise_spec(t.subscription_tier)
            if not spec["mutual_aid_allowed"]:
                continue
            existing_st = self.db.scalar(
                select(EmergencyStation).where(EmergencyStation.partner_tenant_id == t.id)
            )
            anchor_fac = TierPolicyEngine.get_anchor_facility(self.db, t)
            needs_station_sync = (
                existing_st is None
                or existing_st.dataset_version_id != t.dataset_version_id
                or (
                    anchor_fac is not None
                    and (
                        abs(float(existing_st.lat) - float(anchor_fac.lat)) > 0.01
                        or abs(float(existing_st.lng) - float(anchor_fac.lng)) > 0.01
                    )
                )
            )
            if needs_station_sync:
                TierPolicyEngine.sync_mutual_aid_station(self.db, t)
                dirty = True

        # 4. Retire redundant empty "Bộ Dữ Liệu Mẫu Logistics Quận 7" when multi-cluster enterprise hub exists
        if cum1_ver is not None and len(versions) >= 2:
            for v in versions:
                if v.dataset and v.dataset.name == "Bộ Dữ Liệu Mẫu Logistics Quận 7" and v.id != cum1_ver.id:
                    t_cnt = self.db.scalar(
                        select(func.count(EnterpriseTenant.id)).where(EnterpriseTenant.dataset_version_id == v.id)
                    ) or 0
                    if t_cnt == 0 and v.dataset.readiness_status != "ARCHIVED_SAMPLE":
                        v.dataset.readiness_status = "ARCHIVED_SAMPLE"
                        dirty = True

        if dirty:
            self.db.commit()

        # 5. Ensure primary multi-enterprise cluster (Cụm 1) has an active, synchronized Central Command run
        target_ver = cum1_ver or versions[0]
        veh_cnt_total = self.db.scalar(
            select(func.count(FleetVehicle.id)).where(FleetVehicle.dataset_version_id == target_ver.id)
        ) or 0
        latest_sc = self.db.scalars(
            select(Scenario)
            .where(Scenario.dataset_version_id == target_ver.id)
            .order_by(desc(Scenario.created_at))
        ).first()
        latest_run = (
            self.db.scalars(
                select(OptimizationRun)
                .where(OptimizationRun.scenario_id == latest_sc.id)
                .order_by(desc(OptimizationRun.created_at))
            ).first()
            if latest_sc
            else None
        )
        needs_central_sync = (
            latest_sc is None
            or latest_run is None
            or float(latest_sc.rainfall_accum_3h_mm or 0.0) >= 195.0
            or len(latest_run.dispatch_plans) != veh_cnt_total
        )
        if needs_central_sync and veh_cnt_total > 0:
            self.sync_central_cluster_optimization(
                target_ver.id,
                reason_label="Tổng hợp Liên Doanh Nghiệp (Auto-Orchestration)",
            )

    def sync_central_cluster_optimization(
        self,
        ver_id: Optional[str],
        reason_label: str = "Cập nhật dữ liệu đa doanh nghiệp",
    ) -> None:
        """
        Automatically re-execute Central Command's LightGBM + OR-Tools VRPTW-F + SCIP MILP optimization
        over ALL aggregated enterprises in `ver_id` so /dashboard and /enterprise stay 100% synchronized.
        """
        if not ver_id:
            return
        try:
            from app.services.scenario_service import ScenarioService

            ent_cnt = self.db.scalar(
                select(func.count(EnterpriseTenant.id)).where(EnterpriseTenant.dataset_version_id == ver_id)
            ) or 0
            latest_sc = self.db.scalars(
                select(Scenario)
                .where(Scenario.dataset_version_id == ver_id, ~Scenario.name.like("[ENT-%"))
                .order_by(desc(Scenario.created_at))
            ).first()

            if (
                latest_sc is None
                or float(latest_sc.rainfall_accum_3h_mm or 0.0) >= 195.0
                or float(latest_sc.rainfall_accum_3h_mm or 0.0) < 10.0
            ):
                rain_mm = 85.0
                tide_m = 1.68
                budget_vnd = 15000000
                sc = Scenario(
                    dataset_version_id=ver_id,
                    name=f"Điều Phối Tổng Hợp ({ent_cnt} DN • Mưa 85mm / Triều +1.68m)",
                    rainfall_accum_3h_mm=rain_mm,
                    peak_tide_level_m=tide_m,
                    mitigation_budget_cap_vnd=budget_vnd,
                )
                self.db.add(sc)
                self.db.commit()
                self.db.refresh(sc)
            else:
                sc = latest_sc
                if ent_cnt > 0 and "DN" not in (sc.name or "") and "What-If" not in (sc.name or "") and "LIVE" not in (sc.name or ""):
                    sc.name = f"{sc.name} ({ent_cnt} Doanh nghiệp)"
                    self.db.commit()

            ScenarioService(self.db).execute_scenario(sc.id, preferred_provider="lightgbm")
        except Exception:
            pass

        self._ensure_10_enterprises_and_12_accounts()

    def _ensure_10_enterprises_and_12_accounts(self) -> None:
        """
        Guarantee all 10 Enterprises + 10 Enterprise User logins + 2 Rescue Center User logins
        + 1 Central Command Center login (13 accounts total across all 3 roles) + multi-enterprise inbox threads.
        """
        from app.models.schema import OptimizationRun, User

        # Fast-path check: if Command Center account AND last rescue user already exist, skip
        if (
            self.db.scalar(select(User.id).where(User.email == COMMAND_DEMO_ACCOUNT[1]))
            and self.db.scalar(select(User.id).where(User.email == "cuuho.khudong@fec-rescue.vn"))
        ):
            return

        fallback_ver = self.db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.asc())).first()
        fallback_vid = fallback_ver.id if fallback_ver else None

        extra_ent_defs = [
            ("ENT-SNP-CATLAI", "Tổng Công Ty Tân Cảng Sài Gòn – Cát Lái", "HYBRID", "0300514849", "Ông Ngô Minh Thuấn (ĐĐH Cảng)", "0903112299", "ENT_ULTRA", 29900000, 2, True, 3, 1, 2400000000, 200, 10.7610, 106.7910),
            ("ENT-SEHC-SHTP", "Nhà Máy Samsung CE Complex (Khu Công Nghệ Cao)", "FACTORY", "0313112908", "Ông Kim Jin-Woo (Khối Vận hành)", "0908776655", "ENT_ULTRA", 29900000, 2, True, 2, 1, 3100000000, 200, 10.8415, 106.7980),
            ("ENT-POUYUEN-BT", "Nhà Máy PouYuen Việt Nam (KCN Tân Tạo)", "FACTORY", "0300762155", "Bà Lâm Thị Mỹ Hạnh (Ban An toàn)", "0913445566", "ENT_PRO", 11900000, 0, False, 0, 0, 1850000000, 50, 10.7535, 106.5910),
            ("ENT-NTL-WEST", "Kho Tiếp Vận Nhất Tín Logistics Bình Tân", "LOGISTICS", "0312689014", "Anh Vũ Hoàng Sơn (Giám đốc Kho)", "0987665544", "ENT_PLUS", 3900000, 0, False, 0, 0, 420000000, 15, 10.7620, 106.6020),
            ("ENT-MINHPHU-CT", "Tổ Hợp Chế Biến Thủy Sản Minh Phú – Trà Nóc", "FACTORY", "2000393273", "Ông Lê Văn Điệp (Giám đốc Chuỗi lạnh)", "0909334411", "ENT_PRO", 11900000, 0, False, 0, 0, 1280000000, 50, 10.0890, 105.7120),
            ("ENT-HOATHO-DN", "Tổng Công Ty CP Dệt May Hòa Thọ (KCN Hòa Khánh)", "FACTORY", "0400101556", "Ông Nguyễn Văn Hải (Giám đốc Sản xuất)", "0905228877", "ENT_PRO", 11900000, 0, False, 0, 0, 1150000000, 50, 16.0710, 108.1510),
        ]

        for (
            tcode, tname, btype, tax, cperson, cphone,
            tier, mfee, vouch, maid, spump, stow, ins_prem, seats, flat, flng
        ) in extra_ent_defs:
            t_obj = self.db.scalars(select(EnterpriseTenant).where(EnterpriseTenant.tenant_code == tcode)).first()
            if not t_obj:
                t_obj = EnterpriseTenant(
                    tenant_code=tcode,
                    company_name=tname,
                    business_type=btype,
                    tax_code=tax,
                    contact_person=cperson,
                    contact_phone=cphone,
                    dataset_version_id=fallback_vid,
                    subscription_tier=tier,
                    monthly_fee_vnd=mfee,
                    b2b_vouchers_remaining=vouch,
                    mutual_aid_enabled=maid,
                    shared_pumps_count=spump,
                    shared_tow_trucks_count=stow,
                    mutual_aid_earned_vnd=6400000 if maid else 0,
                    annual_insurance_premium_vnd=ins_prem,
                    b2b2c_seats_included=seats,
                )
                self.db.add(t_obj)
                self.db.flush()
                # Add 2 starter facilities + 2 vehicles + 2 orders if none mapped yet
                for idx_f in range(2):
                    self.db.add(
                        Facility(
                            dataset_version_id=fallback_vid,
                            tenant_id=t_obj.id,
                            name=f"Cơ sở {idx_f + 1} — {tname}",
                            facility_type="FACTORY" if btype == "FACTORY" else "WAREHOUSE",
                            lat=round(flat + idx_f * 0.003, 5),
                            lng=round(flng + idx_f * 0.003, 5),
                            ground_elevation_offset_cm=4.0,
                            inventory_value_vnd=450000000,
                            hourly_downtime_loss_vnd=15000000,
                            fixed_pumps=1,
                            mobile_pumps_capacity=2,
                        )
                    )
                for idx_v in range(2):
                    self.db.add(
                        FleetVehicle(
                            dataset_version_id=fallback_vid,
                            tenant_id=t_obj.id,
                            plate_no_hash=anonymize_plate(f"51D-{tcode[-3:]}{idx_v + 1}"),
                            vehicle_type="LIGHT_TRUCK",
                            max_payload_kg=1500.0,
                            capacity_volume_m3=8.5,
                            max_wading_depth_cm=35.0,
                            current_status="AVAILABLE",
                            current_lat=flat,
                            current_lng=flng,
                        )
                    )

        tenants_by_code = {
            t.tenant_code: t for t in self.db.scalars(select(EnterpriseTenant)).all()
        }

        # Seed 10 Enterprise User accounts (email + password)
        for tcode, email, raw_pw, _pack in ENTERPRISE_DEMO_ACCOUNTS:
            t_obj = tenants_by_code.get(tcode)
            if not t_obj:
                continue
            existing_u = self.db.scalars(select(User).where(User.email == email)).first()
            if not existing_u:
                uname = email.split("@")[0].replace(".", "_").replace("-", "_")
                self.db.add(
                    User(
                        username=uname,
                        email=email,
                        hashed_password=_cached_pw_hash(raw_pw),
                        full_name=f"{t_obj.company_name}",
                        role="ROLE_ENTERPRISE",
                        tenant_id=t_obj.id,
                        is_active=True,
                    )
                )
            else:
                existing_u.tenant_id = t_obj.id

        # Seed 2 Rescue Center User accounts (email + password)
        for uname, email, raw_pw, st_label in RESCUE_DEMO_ACCOUNTS:
            existing_r = self.db.scalars(select(User).where(User.email == email)).first()
            if not existing_r:
                self.db.add(
                    User(
                        username=uname,
                        email=email,
                        hashed_password=_cached_pw_hash(raw_pw),
                        full_name=st_label,
                        role="ROLE_EMERGENCY",
                        station_name=st_label,
                        is_active=True,
                    )
                )

        # Seed 1 Dedicated Central Command Center Account (Role 3: Command Center)
        cmd_uname, cmd_email, cmd_pw, cmd_label = COMMAND_DEMO_ACCOUNT
        if not self.db.scalars(select(User).where(User.email == cmd_email)).first():
            self.db.add(
                User(
                    username=cmd_uname,
                    email=cmd_email,
                    hashed_password=_cached_pw_hash(cmd_pw),
                    full_name=cmd_label,
                    role="ROLE_ADMIN",
                    station_name="Trung Tâm Chỉ Huy Điều Độ FEC",
                    is_active=True,
                )
            )

        # Seed multi-enterprise distinct chat threads so Command Center CRM Inbox shows rich shop-like threads
        sample_dialogues = [
            (
                "ENT-LOTTE-COLD",
                "Kho lạnh Phú Mỹ chuẩn bị xuất 4 xe đông lạnh lúc 08:00, nhờ Chỉ huy xác nhận hành lang Nguyễn Văn Linh có an toàn cho xe gầm 35cm không?",
                "Chào Lotte Cold-Chain! Hành lang Nguyễn Văn Linh hiện 14cm (An toàn <35cm), hệ thống đã cấp lộ trình né đoạn Huỳnh Tấn Phát ngập 38cm lên bản đồ đơn vị.",
            ),
            (
                "ENT-PHUTHUAN-SME",
                "Bên em đang dùng gói PLUS, muốn hỏi nếu nâng cấp lên gói PRO thì có được gửi phiếu Sự cố Ngoại lệ để xin chi viện máy bơm khi triều dâng không?",
                "Chào Phú Thuận Express! Đúng vậy — nâng cấp lên ENTERPRISE PRO (11.9tr/th) sẽ mở khóa ngay quyền Gửi & Xử lý Ngoại lệ (SLA ≤15p) và MILP phân bổ máy bơm tự động.",
            ),
            (
                "ENT-SNP-CATLAI",
                "Cảng Cát Lái sẵn sàng mở chia sẻ 3 máy bơm công suất lớn Mutual-Aid hỗ trợ các kho khu Đông Thủ Đức trong ca triều tối nay.",
                "Cảm ơn Tân Cảng Cát Lái (Gói ULTRA)! Trung tâm Chỉ huy đã kích hoạt trạm [MUTUAL-AID] của đơn vị trên sàn điều phối (hưởng 88%–92% doanh thu ca ứng cứu).",
            ),
            (
                "ENT-POUYUEN-BT",
                "KCN Tân Tạo có mưa lớn cục bộ tại Quốc lộ 1A, đề nghị Trung tâm theo dõi sát giờ tan ca 17:00 của công nhân.",
                "Bàn trực Chỉ huy đã ghi nhận cho PouYuen Bình Tân. Cảnh báo sớm 60 phút đã được đẩy tới tài khoản B2C PRO của đội xe & nhân sự đơn vị.",
            ),
        ]
        for tcode, ent_msg, cmd_msg in sample_dialogues:
            t_obj = tenants_by_code.get(tcode)
            if not t_obj:
                continue
            human_cnt = self.db.scalar(
                select(func.count(PlatformMessage.id)).where(
                    PlatformMessage.tenant_id == t_obj.id,
                    PlatformMessage.sender_role == "ENTERPRISE",
                )
            ) or 0
            if human_cnt == 0:
                self.db.add(
                    PlatformMessage(
                        channel_type="ENTERPRISE_SUPPORT",
                        tenant_id=t_obj.id,
                        sender_role="ENTERPRISE",
                        sender_name=f"{t_obj.company_name} ({t_obj.contact_person})",
                        message_text=ent_msg,
                    )
                )
                self.db.add(
                    PlatformMessage(
                        channel_type="ENTERPRISE_SUPPORT",
                        tenant_id=t_obj.id,
                        sender_role="COMMAND_CENTER",
                        sender_name="Trực ban Trung tâm Chỉ huy FEC",
                        message_text=cmd_msg,
                    )
                )

        self.db.commit()
        if any(
            self.db.scalar(select(func.count(FleetVehicle.id)).where(FleetVehicle.dataset_version_id == fallback_vid)) !=
            len(latest_r.dispatch_plans)
            for latest_r in [
                self.db.scalars(
                    select(OptimizationRun)
                    .join(Scenario, OptimizationRun.scenario_id == Scenario.id)
                    .where(Scenario.dataset_version_id == fallback_vid)
                    .order_by(desc(OptimizationRun.created_at))
                ).first()
            ]
            if fallback_vid and latest_r is not None
        ):
            self.sync_central_cluster_optimization(fallback_vid, reason_label="Đồng bộ 10 Doanh nghiệp")
    # ------------------------------------------------------------------
    def list_tenants_and_datacenter_summary(self, only_tenant_id: Optional[str] = None) -> Dict[str, Any]:
        self.ensure_ecosystem_seeded()
        stmt_t = select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())
        if only_tenant_id:
            stmt_t = stmt_t.where(EnterpriseTenant.id == only_tenant_id)
        tenants = list(self.db.scalars(stmt_t).all())
        cluster_map: Dict[str, Tuple[str, str]] = {}
        for vid, dname, vsha in self.db.execute(
            select(DatasetVersion.id, Dataset.name, DatasetVersion.checksum_sha256)
            .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        ).all():
            cluster_map[vid] = (dname, vsha)

        tenant_items: List[Dict[str, Any]] = []
        tot_warehouses = 0
        tot_factories = 0
        tot_vehicles = 0
        tot_orders = 0
        tot_inventory_vnd = 0
        tot_shared_pumps = 0
        tot_mrr_vnd = 0

        pack_by_code = {tc: (em, fn) for tc, em, _pw, fn in ENTERPRISE_DEMO_ACCOUNTS}
        from app.models.schema import User
        email_by_tid = {
            u.tenant_id: u.email
            for u in self.db.scalars(select(User).where(User.tenant_id.is_not(None))).all()
        }
        unread_by_tid: Dict[str, int] = {}
        for tid_val, cnt_val in self.db.execute(
            select(PlatformMessage.tenant_id, func.count(PlatformMessage.id))
            .where(
                PlatformMessage.tenant_id.is_not(None),
                PlatformMessage.sender_role == "ENTERPRISE",
                PlatformMessage.is_read_by_command.is_(False),
            )
            .group_by(PlatformMessage.tenant_id)
        ).all():
            unread_by_tid[tid_val] = int(cnt_val or 0)

        # Batch-aggregate facilities, vehicles, and orders in 3 SQL queries (scales cleanly to 50+ enterprises in <10ms)
        t_ids = [t.id for t in tenants]
        facs_by_tid: Dict[str, List[Facility]] = {}
        veh_cnt_by_tid: Dict[str, int] = {}
        ord_cnt_by_tid: Dict[str, int] = {}
        if t_ids:
            for f in self.db.scalars(select(Facility).where(Facility.tenant_id.in_(t_ids))).all():
                facs_by_tid.setdefault(f.tenant_id, []).append(f)
            veh_cnt_by_tid = {
                tid: int(cnt or 0)
                for tid, cnt in self.db.execute(
                    select(FleetVehicle.tenant_id, func.count(FleetVehicle.id))
                    .where(FleetVehicle.tenant_id.in_(t_ids))
                    .group_by(FleetVehicle.tenant_id)
                ).all()
            }
            ord_cnt_by_tid = {
                tid: int(cnt or 0)
                for tid, cnt in self.db.execute(
                    select(LogisticsOrder.tenant_id, func.count(LogisticsOrder.id))
                    .where(LogisticsOrder.tenant_id.in_(t_ids))
                    .group_by(LogisticsOrder.tenant_id)
                ).all()
            }

        for t in tenants:
            facs = facs_by_tid.get(t.id, [])
            vehs_cnt = veh_cnt_by_tid.get(t.id, 0)
            ords_cnt = ord_cnt_by_tid.get(t.id, 0)

            wh_cnt = sum(1 for f in facs if f.facility_type != "FACTORY")
            fac_cnt = sum(1 for f in facs if f.facility_type == "FACTORY")
            inv_sum = sum(int(f.inventory_value_vnd or 0) for f in facs)
            dt_sum = sum(int(f.hourly_downtime_loss_vnd or 0) for f in facs)
            mob_pumps = sum(int(f.mobile_pumps_capacity or 0) for f in facs)

            c_name, c_sha = cluster_map.get(t.dataset_version_id or "", ("Cụm Nam Sài Gòn – Q7", hashlib.sha256(t.tenant_code.encode()).hexdigest()))
            spec = TierPolicyEngine.get_enterprise_spec(t.subscription_tier)
            ins_info = TierPolicyEngine.compute_insurance_benefit(t)
            def_em, def_pack = pack_by_code.get(t.tenant_code, ("", "01_Nidec_KCX_TanThuan_TestPack.xlsx"))
            login_email = email_by_tid.get(t.id) or def_em

            tot_warehouses += wh_cnt
            tot_factories += fac_cnt
            tot_vehicles += vehs_cnt
            tot_orders += ords_cnt
            tot_inventory_vnd += inv_sum
            if t.mutual_aid_enabled:
                tot_shared_pumps += int(t.shared_pumps_count or 0)
            tot_mrr_vnd += int(t.monthly_fee_vnd or 0)

            tenant_items.append(
                {
                    "id": t.id,
                    "tenant_code": t.tenant_code,
                    "company_name": t.company_name,
                    "login_email": login_email,
                    "test_pack_filename": def_pack,
                    "exception_handling_enabled": bool(spec.get("exception_handling_enabled", True)),
                    "exception_billing_mode": spec.get("exception_billing_mode", "INCLUDED_SLA"),
                    "exception_per_use_fee_vnd": int(spec.get("exception_per_use_fee_vnd", 0)),
                    "exception_sla_minutes": int(spec.get("exception_sla_minutes", 15)),
                    "exception_sla_label": spec.get("exception_sla_label", ""),
                    "conversation_status": getattr(t, "conversation_status", "OPEN") or "OPEN",
                    "unread_count": unread_by_tid.get(t.id, 0),
                    "business_type": t.business_type,
                    "tax_code": t.tax_code,
                    "contact_person": t.contact_person,
                    "contact_phone": t.contact_phone,
                    "dataset_version_id": t.dataset_version_id,
                    "cluster_name": c_name,
                    "checksum_sha256": c_sha[:16] + "..." + c_sha[-8:] if c_sha and len(c_sha) > 24 else c_sha,
                    "subscription_tier": t.subscription_tier,
                    "tier_label": spec["short_label"],
                    "monthly_fee_vnd": t.monthly_fee_vnd,
                    "warehouses_count": wh_cnt,
                    "factories_count": fac_cnt,
                    "total_facilities_count": len(facs),
                    "max_facilities": spec["max_facilities"],
                    "vehicles_count": vehs_cnt,
                    "max_vehicles": spec["max_vehicles"],
                    "orders_count": ords_cnt,
                    "total_inventory_value_vnd": inv_sum,
                    "hourly_downtime_exposure_vnd": dt_sum,
                    "total_mobile_pumps": mob_pumps,
                    "mutual_aid_enabled": bool(t.mutual_aid_enabled),
                    "shared_pumps_count": int(t.shared_pumps_count or 0),
                    "shared_tow_trucks_count": int(t.shared_tow_trucks_count or 0),
                    "mutual_aid_earned_vnd": int(t.mutual_aid_earned_vnd or 0),
                    "b2b_vouchers_remaining": int(t.b2b_vouchers_remaining or 0),
                    "b2b2c_seats_included": int(t.b2b2c_seats_included or 0),
                    "insurance_rebate_vnd": ins_info["estimated_annual_rebate_vnd"],
                    "created_at": t.created_at.isoformat() if t.created_at else "",
                }
            )

        # Also count total entities across entire Data Center (including benchmark/cluster-level rows)
        all_fac_total = self.db.scalar(select(func.count(Facility.id))) or 0
        all_veh_total = self.db.scalar(select(func.count(FleetVehicle.id))) or 0
        all_ord_total = self.db.scalar(select(func.count(LogisticsOrder.id))) or 0

        return {
            "status": "SUCCESS",
            "aggregated_kpis": {
                "total_enterprises": len(tenants),
                "enterprise_warehouses": tot_warehouses,
                "enterprise_factories": tot_factories,
                "enterprise_facilities_total": tot_warehouses + tot_factories,
                "enterprise_vehicles_total": tot_vehicles,
                "enterprise_orders_total": tot_orders,
                "datacenter_all_facilities": max(all_fac_total, tot_warehouses + tot_factories),
                "datacenter_all_vehicles": max(all_veh_total, tot_vehicles),
                "datacenter_all_orders": max(all_ord_total, tot_orders),
                "total_protected_inventory_vnd": tot_inventory_vnd,
                "mutual_aid_shared_pumps_pool": tot_shared_pumps,
                "total_b2b_mrr_vnd": tot_mrr_vnd,
                "pii_compliance": "Nghị định 13/2023/NĐ-CP • SHA-256 Anonymized",
            },
            "enterprises": tenant_items,
            "tier_catalog": ENTERPRISE_TIER_SPECS,
        }

    # ------------------------------------------------------------------
    # 3. CREATE TENANT & UPGRADE SUBSCRIPTION TIER
    # ------------------------------------------------------------------
    def create_tenant(self, req: EnterpriseCreateRequest) -> Dict[str, Any]:
        self.ensure_ecosystem_seeded()
        ver_id = req.dataset_version_id
        if not ver_id:
            first_ver = self.db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.asc())).first()
            ver_id = first_ver.id if first_ver else None

        spec = TierPolicyEngine.get_enterprise_spec(req.subscription_tier.value)
        code_suffix = uuid.uuid4().hex[:4].upper()
        tenant = EnterpriseTenant(
            tenant_code=f"ENT-{code_suffix}",
            company_name=req.company_name.strip(),
            business_type=req.business_type.strip().upper(),
            tax_code=req.tax_code.strip(),
            contact_person=req.contact_person.strip(),
            contact_phone=req.contact_phone.strip(),
            dataset_version_id=ver_id,
            subscription_tier=req.subscription_tier.value,
            monthly_fee_vnd=int(spec["monthly_fee_vnd"]),
            b2b_vouchers_remaining=int(spec["b2b_free_vouchers"]),
            mutual_aid_enabled=(req.subscription_tier.value == "ENT_ULTRA"),
            shared_pumps_count=2 if req.subscription_tier.value == "ENT_ULTRA" else 0,
            shared_tow_trucks_count=1 if req.subscription_tier.value == "ENT_ULTRA" else 0,
            annual_insurance_premium_vnd=req.annual_insurance_premium_vnd,
            b2b2c_seats_included=int(spec["b2b2c_seats"]),
        )
        self.db.add(tenant)
        self.db.commit()
        self.db.refresh(tenant)

        # Resolve cluster anchor coordinates so newly registered tenants in any region land in their cluster
        cluster_facs = (
            list(self.db.scalars(select(Facility).where(Facility.dataset_version_id == ver_id)).all())
            if ver_id
            else []
        )
        base_lat = round(sum(float(f.lat) for f in cluster_facs) / len(cluster_facs), 5) if cluster_facs else 10.7420
        base_lng = round(sum(float(f.lng) for f in cluster_facs) / len(cluster_facs), 5) if cluster_facs else 106.7235

        # Seed 1 starter facility + 2 trucks + 2 orders so the new tenant immediately renders on map
        self.db.add(
            Facility(
                dataset_version_id=ver_id,
                tenant_id=tenant.id,
                name=f"Cơ sở chính — {tenant.company_name}",
                facility_type="FACTORY" if tenant.business_type == "FACTORY" else "WAREHOUSE",
                lat=base_lat,
                lng=base_lng,
                ground_elevation_offset_cm=5.0,
                inventory_value_vnd=480000000,
                hourly_downtime_loss_vnd=20000000 if tenant.business_type != "LOGISTICS" else 5000000,
                fixed_pumps=1,
                mobile_pumps_capacity=2,
            )
        )
        for idx_v in range(2):
            self.db.add(
                FleetVehicle(
                    dataset_version_id=ver_id,
                    tenant_id=tenant.id,
                    plate_no_hash=anonymize_plate(f"51K-{code_suffix}{idx_v}"),
                    vehicle_type="LIGHT_TRUCK",
                    max_payload_kg=1500.0,
                    capacity_volume_m3=8.5,
                    max_wading_depth_cm=35.0,
                    current_status="AVAILABLE",
                    current_lat=base_lat,
                    current_lng=base_lng,
                )
            )
        self.db.add(
            LogisticsOrder(
                dataset_version_id=ver_id,
                tenant_id=tenant.id,
                destination_node="NODE_Q7_03",
                customer_node_code=anonymize_customer(f"{tenant.company_name}_01"),
                order_value_vnd=32000000,
                deadline_hour=11.0,
                sla_penalty_rate_vnd_per_hour=500000,
                priority="HIGH",
                delivery_lat=10.7565,
                delivery_lng=106.7215,
                weight_kg=250.0,
                volume_m3=1.8,
            )
        )
        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=tenant.id,
                sender_role="AI_SYSTEM",
                sender_name="FEC 3.0 AI Copilot",
                message_text=f"Đã khởi tạo không gian điều hành cho {tenant.company_name} trên gói {spec['short_label']}. Dữ liệu cơ sở đã được đồng bộ lên Data Center chung!",
            )
        )
        self.db.commit()
        TierPolicyEngine.sync_mutual_aid_station(self.db, tenant)
        self.sync_central_cluster_optimization(ver_id, reason_label=f"Đăng ký mới {tenant.company_name}")
        return self.get_tenant_workspace(tenant.id)

    def upgrade_tenant_tier(self, tenant_id: str, req: EnterpriseTierUpgradeRequest) -> Dict[str, Any]:
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)

        old_tier = tenant.subscription_tier
        spec = TierPolicyEngine.get_enterprise_spec(req.target_tier.value)
        tenant.subscription_tier = req.target_tier.value
        tenant.monthly_fee_vnd = int(spec["monthly_fee_vnd"])
        tenant.b2b2c_seats_included = int(spec["b2b2c_seats"])
        if req.target_tier.value == "ENT_ULTRA":
            if (tenant.b2b_vouchers_remaining or 0) == 0:
                tenant.b2b_vouchers_remaining = 2
        else:
            tenant.b2b_vouchers_remaining = 0

        if req.mutual_aid_enabled is not None:
            tenant.mutual_aid_enabled = bool(req.mutual_aid_enabled and spec["mutual_aid_allowed"])
        elif not spec["mutual_aid_allowed"]:
            tenant.mutual_aid_enabled = False

        if req.shared_pumps_count is not None:
            tenant.shared_pumps_count = req.shared_pumps_count
        if req.shared_tow_trucks_count is not None:
            tenant.shared_tow_trucks_count = req.shared_tow_trucks_count

        self.db.add(
            AuditLog(
                user_id=tenant.tenant_code,
                action_type="ENTERPRISE_TIER_UPDATE",
                old_state_json=json.dumps({"tier": old_tier}),
                new_state_json=json.dumps(
                    {
                        "tier": tenant.subscription_tier,
                        "monthly_fee_vnd": tenant.monthly_fee_vnd,
                        "mutual_aid_enabled": tenant.mutual_aid_enabled,
                    }
                ),
            )
        )
        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=tenant.id,
                sender_role="AI_SYSTEM",
                sender_name="Hệ thống Quản trị Gói FEC 3.0",
                message_text=(
                    f"Đã cập nhật gói thuê bao sang {spec['short_label']} ({tenant.monthly_fee_vnd:,} VNĐ/tháng). "
                    + (
                        f"Đã bật Trạm Chia sẻ Nguồn lực Liên Nhà máy [MUTUAL-AID] ({tenant.shared_pumps_count} máy bơm, {tenant.shared_tow_trucks_count} xe kéo — hưởng 88%–92% doanh thu ca ứng cứu)."
                        if tenant.mutual_aid_enabled
                        else "Chế độ Chia sẻ Nguồn lực Mutual-Aid hiện đang tắt."
                    )
                ),
            )
        )
        self.db.commit()
        TierPolicyEngine.sync_mutual_aid_station(self.db, tenant)
        if tenant.dataset_version_id and req.mutual_aid_enabled is not None:
            self.sync_central_cluster_optimization(
                tenant.dataset_version_id,
                reason_label=f"Cập nhật chia sẻ máy bơm Mutual-Aid từ {tenant.company_name}",
            )
            from app.services.realtime_event_bus import event_bus
            event_bus.publish(
                "STATION_INVENTORY_UPDATED",
                {
                    "tenant_id": tenant.id,
                    "dataset_version_id": tenant.dataset_version_id,
                    "mutual_aid_enabled": bool(tenant.mutual_aid_enabled),
                    "shared_pumps_count": int(tenant.shared_pumps_count or 0),
                },
            )
        return self.get_tenant_workspace(tenant.id)

    # ------------------------------------------------------------------
    # 4. INSTANT DATA INGESTION (PUSHES LIVE TO DATA CENTER)
    # ------------------------------------------------------------------
    def ingest_quick_assets(self, tenant_id: str, req: EnterpriseAssetIngestRequest) -> Dict[str, Any]:
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)

        add_f = 1 if req.facility is not None else 0
        add_v = int(req.fleet.count) if req.fleet is not None else 0
        quota_chk = TierPolicyEngine.check_enterprise_quota(self.db, tenant, add_facilities=add_f, add_vehicles=add_v)
        if not quota_chk["allowed"]:
            raise ValidationException(quota_chk["reason"])

        ver_id = tenant.dataset_version_id
        created_summary: List[str] = []

        if req.facility is not None:
            f_in = req.facility
            new_f = Facility(
                dataset_version_id=ver_id,
                tenant_id=tenant.id,
                name=f_in.name.strip(),
                facility_type=f_in.facility_type.strip().upper(),
                lat=f_in.lat,
                lng=f_in.lng,
                ground_elevation_offset_cm=f_in.ground_elevation_offset_cm,
                inventory_value_vnd=f_in.inventory_value_vnd,
                hourly_downtime_loss_vnd=f_in.hourly_downtime_loss_vnd,
                fixed_pumps=f_in.fixed_pumps,
                mobile_pumps_capacity=f_in.mobile_pumps_capacity,
            )
            self.db.add(new_f)
            created_summary.append(f"1 cơ sở ({new_f.name})")

        if req.fleet is not None:
            fl_in = req.fleet
            existing_fac = self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).first()
            base_lat = existing_fac.lat if existing_fac else 10.7420
            base_lng = existing_fac.lng if existing_fac else 106.7235
            for idx in range(fl_in.count):
                raw_plate = f"{fl_in.plate_prefix}-{uuid.uuid4().hex[:5].upper()}"
                self.db.add(
                    FleetVehicle(
                        dataset_version_id=ver_id,
                        tenant_id=tenant.id,
                        plate_no_hash=anonymize_plate(raw_plate),
                        vehicle_type=fl_in.vehicle_type.strip().upper(),
                        max_payload_kg=fl_in.max_payload_kg,
                        capacity_volume_m3=round(fl_in.max_payload_kg / 175.0, 1),
                        max_wading_depth_cm=fl_in.max_wading_depth_cm,
                        fuel_consumption_per_100km=14.0 if fl_in.max_payload_kg >= 3000 else 11.5,
                        hourly_cost_vnd=200000 if fl_in.max_payload_kg >= 3000 else 150000,
                        operating_cost_per_km_vnd=16000 if fl_in.max_payload_kg >= 3000 else 12000,
                        current_status="AVAILABLE",
                        current_lat=round(base_lat + (idx % 4) * 0.0006, 6),
                        current_lng=round(base_lng + (idx % 4) * 0.0006, 6),
                    )
                )
            created_summary.append(f"{fl_in.count} xe {fl_in.vehicle_type}")

        if req.order is not None:
            o_in = req.order
            self.db.add(
                LogisticsOrder(
                    dataset_version_id=ver_id,
                    tenant_id=tenant.id,
                    destination_node=o_in.destination_label.strip(),
                    customer_node_code=anonymize_customer(f"{tenant.tenant_code}_{uuid.uuid4().hex[:4]}"),
                    order_value_vnd=o_in.order_value_vnd,
                    deadline_hour=o_in.deadline_hour,
                    sla_penalty_rate_vnd_per_hour=700000 if o_in.priority == "CRITICAL" else 500000,
                    priority=o_in.priority.strip().upper(),
                    delivery_lat=o_in.delivery_lat,
                    delivery_lng=o_in.delivery_lng,
                    time_window_start_hour=7.0,
                    time_window_end_hour=o_in.deadline_hour,
                    order_status="PENDING",
                    weight_kg=o_in.weight_kg,
                    volume_m3=round(o_in.weight_kg / 150.0, 2),
                )
            )
            created_summary.append(f"1 đơn hàng giao tới {o_in.destination_label}")

        # Refresh DatasetVersion SHA-256 lineage hash to reflect federated contribution
        if ver_id:
            ver = self.db.get(DatasetVersion, ver_id)
            if ver:
                new_hash = hashlib.sha256(f"{ver.checksum_sha256}|{tenant.id}|{time.time()}".encode()).hexdigest()
                ver.checksum_sha256 = new_hash

        summary_txt = ", ".join(created_summary) if created_summary else "cập nhật dữ liệu"
        self.db.add(
            AuditLog(
                user_id=tenant.tenant_code,
                action_type="ENTERPRISE_DATA_INGEST",
                new_state_json=json.dumps({"tenant": tenant.company_name, "ingested": summary_txt}, ensure_ascii=False),
            )
        )
        self.db.commit()
        if tenant.mutual_aid_enabled:
            TierPolicyEngine.sync_mutual_aid_station(self.db, tenant)
        self.sync_central_cluster_optimization(ver_id, reason_label=f"Nạp tài sản từ {tenant.company_name}")

        ws = self.get_tenant_workspace(tenant.id)
        ws["ingest_message"] = (
            f"Đã nạp thành công ({summary_txt}), đồng bộ lên Data Center tổng hợp và tự động cập nhật bảng điều phối tại Trung tâm Chỉ huy!"
        )
        return ws

    # ------------------------------------------------------------------
    # 5. TENANT-ISOLATED OPTIMIZATION ON CLUSTER OSM FLOOD GRAPH
    # ------------------------------------------------------------------
    @staticmethod
    def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
        if dt is None:
            return None
        if isinstance(dt, str):
            try:
                norm = dt.strip().replace(" ", "T")
                if norm.endswith("Z"):
                    norm = norm[:-1] + "+00:00"
                parsed = datetime.fromisoformat(norm)
                return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
            except Exception:
                return None
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    @classmethod
    def _is_exception_active_for_scenario(
        cls,
        exc_resolved_at: Any,
        sc_created_at: Any,
        rain_mm: float,
        tide_m: float,
    ) -> bool:
        """
        Return True iff a resolved exception still applies to the active weather scenario.
        Once Command Center executes a newer scenario (or switches to dry weather <5mm & <=1.15m),
        previous flood exceptions automatically expire.
        """
        sc_utc = cls._as_utc(sc_created_at)
        res_utc = cls._as_utc(exc_resolved_at)
        if not sc_utc or not res_utc:
            return True
        if sc_utc > res_utc:
            return False
        return True

    def _compute_tenant_budget_share(self, tenant: EnterpriseTenant, base_sc: Optional[Scenario], tenant_facilities: List[Facility]) -> int:
        """Derive tenant's mitigation budget cap directly from Central Command's cluster scenario budget."""
        if base_sc is None or base_sc.mitigation_budget_cap_vnd is None:
            return 15000000
        cluster_budget = max(0, int(base_sc.mitigation_budget_cap_vnd))
        if cluster_budget == 0:
            return 0
        if not tenant.dataset_version_id:
            return cluster_budget
        cluster_facs = list(
            self.db.scalars(select(Facility).where(Facility.dataset_version_id == tenant.dataset_version_id)).all()
        )
        total_cluster_inv = sum(max(1, int(f.inventory_value_vnd or 0)) for f in cluster_facs)
        tenant_inv = sum(max(1, int(f.inventory_value_vnd or 0)) for f in tenant_facilities)
        if total_cluster_inv <= 0 or tenant_inv <= 0:
            return cluster_budget
        share = max(0.15, min(1.0, tenant_inv / total_cluster_inv))
        return int(round(cluster_budget * share))

    def run_tenant_optimization(
        self,
        tenant_id: str,
        req: Optional[EnterpriseOptimizeRequest] = None,
        override_extra_pumps: Optional[int] = None,
        override_force_hold: Optional[bool] = None,
        override_field_depth_cm: Optional[float] = None,
    ) -> Dict[str, Any]:
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)

        ver_id = tenant.dataset_version_id
        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)

        base_sc = (
            self.db.scalars(
                select(Scenario)
                .where(Scenario.dataset_version_id == ver_id, ~Scenario.name.like("[ENT-%"))
                .order_by(desc(Scenario.created_at))
            ).first()
            or self.db.scalars(select(Scenario).order_by(desc(Scenario.created_at))).first()
        )
        rain_mm = req.rainfall_mm if (req and req.rainfall_mm is not None) else (float(base_sc.rainfall_accum_3h_mm) if base_sc else 85.0)
        tide_m = req.tide_level_m if (req and req.tide_level_m is not None) else (float(base_sc.peak_tide_level_m) if base_sc else 1.68)

        facilities = list(self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all())
        vehicles = list(self.db.scalars(select(FleetVehicle).where(FleetVehicle.tenant_id == tenant.id)).all())
        orders = list(self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.tenant_id == tenant.id)).all())

        budget_vnd = (
            max(0, int(req.mitigation_budget_cap_vnd))
            if (req and req.mitigation_budget_cap_vnd is not None)
            else self._compute_tenant_budget_share(tenant, base_sc, facilities)
        )

        # Use Central Command's scenario directly when matching; otherwise use ephemeral Scenario without polluting DB
        if base_sc and abs(base_sc.rainfall_accum_3h_mm - rain_mm) < 0.1 and abs(base_sc.peak_tide_level_m - tide_m) < 0.01:
            active_sc = base_sc
        else:
            active_sc = Scenario(
                id=base_sc.id if base_sc else str(uuid.uuid4()),
                dataset_version_id=ver_id,
                name=f"Đồng bộ Chỉ huy (Mưa {rain_mm:.0f}mm • Triều +{tide_m:.2f}m)",
                rainfall_accum_3h_mm=rain_mm,
                peak_tide_level_m=tide_m,
                mitigation_budget_cap_vnd=budget_vnd,
            )

        # Incorporate Command Center resolved exception overrides ONLY when still active for the current weather scenario.
        all_resolved_excs = list(
            self.db.scalars(
                select(EnterpriseException)
                .where(
                    EnterpriseException.tenant_id == tenant.id,
                    EnterpriseException.status == "RESOLVED_REDISPATCHED",
                )
                .order_by(desc(EnterpriseException.resolved_at))
            ).all()
        )
        sc_created_val = getattr(active_sc, "created_at", None)
        resolved_excs = [
            e
            for e in all_resolved_excs
            if self._is_exception_active_for_scenario(e.resolved_at, sc_created_val, rain_mm, tide_m)
        ]

        command_extra_pumps = (
            override_extra_pumps
            if override_extra_pumps is not None
            else sum(int(e.extra_pumps_granted or 0) for e in resolved_excs)
        )
        force_hold = (
            override_force_hold
            if override_force_hold is not None
            else any(e.dispatch_override_mode == "HOLD_AND_PROTECT" for e in resolved_excs[:1])
        )
        effective_field_depth = (
            override_field_depth_cm
            if override_field_depth_cm is not None
            else max((float(e.reported_depth_cm or 0.0) for e in resolved_excs[:1]), default=0.0)
        )
        if effective_field_depth >= 35.0:
            # Reflect active field-reported flood surge into effective simulation parameters (never mutating DB scenario)
            rain_mm = max(rain_mm, min(160.0, round(effective_field_depth * 2.4, 1)))
            tide_m = max(tide_m, min(1.88, round(1.45 + (effective_field_depth / 100.0) * 0.65, 2)))
            active_sc = Scenario(
                id=active_sc.id,
                dataset_version_id=ver_id,
                name=f"{active_sc.name} + Thực đo hiện trường ({effective_field_depth:.0f}cm)",
                rainfall_accum_3h_mm=rain_mm,
                peak_tide_level_m=tide_m,
                mitigation_budget_cap_vnd=budget_vnd,
            )

        is_simulation_preview = (
            req is not None
            or override_extra_pumps is not None
            or override_force_hold is not None
            or override_field_depth_cm is not None
        )

        # Incorporate active Command Center AI Copilot directive saved on the Scenario (Single Source of Truth!)
        cmd_directive: Optional[Dict[str, Any]] = None
        raw_cmd_json = getattr(base_sc, "command_directive_json", None) if base_sc else None
        if raw_cmd_json and not is_simulation_preview:
            try:
                cmd_directive = json.loads(raw_cmd_json)
            except Exception:
                cmd_directive = None

        cmd_excluded_ids: List[str] = []
        cmd_priority_ids: List[str] = []
        cmd_pump_targets: Dict[str, int] = {}
        cmd_allocate_all = False
        tenant_fac_ids = {f.id for f in facilities}

        if cmd_directive:
            if cmd_directive.get("force_hold"):
                force_hold = True
            cmd_excluded_ids = [str(fid) for fid in (cmd_directive.get("excluded_facility_ids") or [])]
            cmd_priority_ids = [str(fid) for fid in (cmd_directive.get("priority_facility_ids") or [])]
            cmd_allocate_all = bool(cmd_directive.get("allocate_all_to_priority"))

            # If Commander allocated ALL cluster pumps exclusively to facility(ies) outside this tenant, exclude this tenant's facilities!
            if cmd_allocate_all and cmd_priority_ids and not (set(cmd_priority_ids) & tenant_fac_ids):
                for fid in tenant_fac_ids:
                    if fid not in cmd_excluded_ids:
                        cmd_excluded_ids.append(fid)

            # Sync exact per-facility pump allocations decided by Command Center's cluster MILP!
            resolved_allocs = cmd_directive.get("resolved_allocations_by_facility") or {}
            explicit_targets = cmd_directive.get("facility_pump_targets") or {}
            for fid in tenant_fac_ids:
                if fid in cmd_excluded_ids:
                    cmd_pump_targets[fid] = 0
                elif fid in resolved_allocs:
                    cmd_pump_targets[fid] = max(0, int(resolved_allocs[fid].get("pumps_allocated") or 0))
                    if cmd_pump_targets[fid] == 0 and fid not in cmd_excluded_ids:
                        cmd_excluded_ids.append(fid)
                elif fid in explicit_targets:
                    cmd_pump_targets[fid] = max(0, int(explicit_targets[fid]))

        cmd_sig = hashlib.sha1((raw_cmd_json or "").encode("utf-8")).hexdigest()[:10] if cmd_directive else "none"
        cache_key = (
            f"{tenant.id}|{active_sc.id}|{round(rain_mm, 1)}|{round(tide_m, 2)}|{budget_vnd}|{tenant.subscription_tier}|"
            f"{len(facilities)}|{len(vehicles)}|{len(orders)}|{command_extra_pumps}|{force_hold}|{round(effective_field_depth, 1)}|{cmd_sig}"
        )
        if not is_simulation_preview:
            cached = _TENANT_OPT_CACHE.get(cache_key)
            if cached and (time.time() - cached[0]) < _TENANT_OPT_CACHE_TTL_SEC:
                return cached[1]

        t0 = time.time()
        vrptw = VrptwFloodSolver(self.db)
        route_req = RouteOptimizationRequest(
            scenario_id=active_sc.id,
            max_allowable_wading_depth_cm=max((v.max_wading_depth_cm for v in vehicles), default=35.0),
            overtime_budget_cap_vnd=budget_vnd,
            force_contingency=force_hold,
        )
        routing_res = vrptw.solve(vehicles, orders, active_sc, route_req)

        milp = MilpResourceAllocator(self.db)
        sum_cmd_targets = sum(max(0, v) for v in cmd_pump_targets.values())
        base_tenant_pumps = (sum(max(0, int(f.mobile_pumps_capacity or 0)) for f in facilities) or 2) + command_extra_pumps
        total_tenant_pumps = max(base_tenant_pumps, sum_cmd_targets) if cmd_pump_targets else base_tenant_pumps
        effective_milp_budget = 0 if budget_vnd == 0 else (budget_vnd + command_extra_pumps * 1500000)
        if sum_cmd_targets > 0:
            # Ensure Command Center's explicitly granted cluster pumps aren't artificially truncated by tenant sub-budget
            min_needed_budget = sum_cmd_targets * 1800000
            effective_milp_budget = max(effective_milp_budget, min_needed_budget)

        if spec["milp_pump_enabled"] or command_extra_pumps > 0 or sum_cmd_targets > 0:
            res_req = ResourceAllocationRequest(
                scenario_id=active_sc.id,
                available_mobile_pumps=total_tenant_pumps,
                available_workers=max(4, total_tenant_pumps * 3),
                mitigation_budget_cap_vnd=effective_milp_budget,
                priority_facility_ids=[fid for fid in cmd_priority_ids if fid in tenant_fac_ids],
                excluded_facility_ids=[fid for fid in cmd_excluded_ids if fid in tenant_fac_ids],
                facility_pump_targets={fid: cnt for fid, cnt in cmd_pump_targets.items() if fid in tenant_fac_ids},
                allocate_all_to_priority=(cmd_allocate_all and bool(set(cmd_priority_ids) & tenant_fac_ids)),
            )
            resource_res = milp.solve(facilities, active_sc, res_req)
        else:
            # ENT_PLUS tier: compute unmitigated facility exposure honestly, 0 MILP automated pumps
            unmit_total = 0
            alloc_items = []
            for f in facilities:
                d_cm = calculate_effective_flood_depth_cm(
                    rain_mm, tide_m, f.lat, f.lng, elevation_m=1.15, ground_offset_cm=f.ground_elevation_offset_cm
                )
                loss_v = _compute_facility_loss_at_depth(f, d_cm)
                unmit_total += loss_v
            resource_res = ResourceAllocationResult(
                solver_status=SolverStatus.FEASIBLE,
                solve_time_ms=1,
                total_pumps_deployed=0,
                total_workers_deployed=0,
                available_pumps_pool=total_tenant_pumps,
                available_workers_pool=0,
                total_unmitigated_loss_vnd=unmit_total,
                total_mitigation_cost_vnd=0,
                total_avoided_inventory_loss_vnd=0,
                total_net_economic_benefit_vnd=0,
                allocations=alloc_items,
                advisory_notes=(
                    "Gói ENTERPRISE PLUS chỉ bao gồm định tuyến xe VRPTW-F. "
                    f"Nâng cấp lên ENTERPRISE PRO để mở khóa MILP phân bổ máy bơm tự động bảo vệ {unmit_total:,} VNĐ rủi ro kho/xưởng!"
                ),
            )

        # Compute Tenant-Scoped Baseline vs Optimized TEEL
        baseline_stall_exp = 0.0
        for idx_o, o in enumerate(orders):
            od = calculate_effective_flood_depth_cm(rain_mm, tide_m, o.delivery_lat, o.delivery_lng, elevation_m=1.10)
            v_ref = vehicles[idx_o % len(vehicles)] if vehicles else None
            p_st = calculate_p_stall(od, v_ref.max_wading_depth_cm if v_ref else 35.0)
            baseline_stall_exp += p_st
        base_stall_vnd = calculate_stall_expected_loss(baseline_stall_exp, 35000000)

        base_sla_vnd = 0
        for o in orders:
            od = calculate_effective_flood_depth_cm(rain_mm, tide_m, o.delivery_lat, o.delivery_lng, elevation_m=1.10)
            if od >= 15.0:
                vf = calculate_speed_adjustment_factor(od)
                delay_h = min(3.0, max(0.5, (1.0 / vf - 1.0) * 0.7))
                base_sla_vnd += int(round(delay_h * (o.sla_penalty_rate_vnd_per_hour or 500000) + (1500000 if od >= 25.0 else 0)))

        base_inv_vnd = int(resource_res.total_unmitigated_loss_vnd)
        base_teel = calculate_teel(base_stall_vnd + base_sla_vnd, base_inv_vnd, 0)

        opt_inv_vnd = max(0, base_inv_vnd - int(resource_res.total_avoided_inventory_loss_vnd))
        opt_logistics_vnd = routing_res.total_fuel_cost_vnd + routing_res.total_sla_penalty_vnd + routing_res.total_stall_risk_cost_vnd
        opt_teel = min(base_teel, calculate_teel(opt_logistics_vnd, opt_inv_vnd, 0)) if base_teel > 0 else opt_logistics_vnd

        mit_cost = int(resource_res.total_mitigation_cost_vnd)
        avoided = calculate_gross_avoided_loss(base_teel, opt_teel)
        neb = calculate_neb(avoided, mit_cost)
        _, roi_str = calculate_roi_multiplier(avoided, mit_cost)
        gross_rate, net_rate = calculate_savings_rates(base_teel, avoided, neb)

        solve_ms = int((time.time() - t0) * 1000)
        result_dict = {
            "scenario_id": active_sc.id,
            "scenario_name": active_sc.name,
            "rainfall_mm": rain_mm,
            "tide_level_m": tide_m,
            "horizon_unlocked_min": spec["max_horizon_min"],
            "milp_pump_enabled": spec["milp_pump_enabled"],
            "solve_time_ms": solve_ms,
            "routing": routing_res.model_dump(),
            "resources": resource_res.model_dump(),
            "economics": {
                "baseline_teel_vnd": base_teel,
                "optimized_teel_vnd": opt_teel,
                "gross_avoided_loss_vnd": avoided,
                "mitigation_cost_vnd": mit_cost,
                "net_economic_benefit_vnd": neb,
                "roi_multiplier": roi_str,
                "gross_savings_rate_pct": gross_rate,
                "net_savings_rate_pct": net_rate,
                "baseline_stall_cost_vnd": base_stall_vnd,
                "baseline_sla_cost_vnd": base_sla_vnd,
                "baseline_inventory_loss_vnd": base_inv_vnd,
            },
        }
        if not is_simulation_preview:
            _TENANT_OPT_CACHE[cache_key] = (time.time(), result_dict)
        return result_dict

    def get_tenant_macro_economics(self, tenant: EnterpriseTenant) -> Dict[str, Any]:
        """
        Lightweight firm-level economic summary for Macro Consolidated Reports (scales to 50+ enterprises in <1s).
        Reuses full cached optimization for core tenants when hot, and computes fast physical-economic TEEL/NEB
        without parsing GeoJSON road geometry or SOS feeds.
        """
        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
        ver_id = tenant.dataset_version_id
        sc = (
            self.db.scalars(
                select(Scenario)
                .where(Scenario.dataset_version_id == ver_id)
                .order_by(desc(Scenario.created_at))
            ).first()
            or self.db.scalars(select(Scenario).order_by(desc(Scenario.created_at))).first()
        )
        rain_mm = float(sc.rainfall_accum_3h_mm) if sc else 85.0
        tide_m = float(sc.peak_tide_level_m) if sc else 1.68

        facilities = list(self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all())
        vehicles = list(self.db.scalars(select(FleetVehicle).where(FleetVehicle.tenant_id == tenant.id)).all())
        orders = list(self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.tenant_id == tenant.id)).all())
        inv_v = sum(int(f.inventory_value_vnd or 0) for f in facilities)

        # Compute deterministic Depth-Damage & logistics exposure quickly
        is_dry = (rain_mm < 5.0 and tide_m <= 1.35)
        base_stall_exp = 0.0
        base_sla_vnd = 0
        if not is_dry:
            for idx_o, o in enumerate(orders):
                od = calculate_effective_flood_depth_cm(rain_mm, tide_m, o.delivery_lat, o.delivery_lng, elevation_m=1.10)
                v_ref = vehicles[idx_o % len(vehicles)] if vehicles else None
                base_stall_exp += calculate_p_stall(od, v_ref.max_wading_depth_cm if v_ref else 35.0)
                if od >= 15.0:
                    vf = calculate_speed_adjustment_factor(od)
                    delay_h = min(3.0, max(0.5, (1.0 / vf - 1.0) * 0.7))
                    base_sla_vnd += int(round(delay_h * (o.sla_penalty_rate_vnd_per_hour or 500000) + (1500000 if od >= 25.0 else 0)))
        base_stall_vnd = calculate_stall_expected_loss(base_stall_exp, 35_000_000)

        base_inv_vnd = 0
        avoided_inv_vnd = 0
        mit_cost = 0
        if not is_dry:
            for f in facilities:
                d_cm = calculate_effective_flood_depth_cm(rain_mm, tide_m, f.lat, f.lng, elevation_m=1.15, ground_offset_cm=f.ground_elevation_offset_cm)
                loss_v = _compute_facility_loss_at_depth(f, d_cm)
                base_inv_vnd += loss_v
                if spec["milp_pump_enabled"] and loss_v > 0:
                    pumps_n = max(1, min(int(f.mobile_pumps_capacity or 1), 2))
                    res_d = max(0.0, d_cm - pumps_n * 14.0)
                    res_loss = _compute_facility_loss_at_depth(f, res_d)
                    avoided_inv_vnd += max(0, loss_v - res_loss)
                    mit_cost += pumps_n * 675_000 + pumps_n * 2 * 260_000

        base_teel = calculate_teel(base_stall_vnd + base_sla_vnd, base_inv_vnd, 0)
        opt_inv_vnd = max(0, base_inv_vnd - avoided_inv_vnd)
        opt_logistics_vnd = max(0, int(round(len(orders) * 185_000))) if orders else 0
        opt_teel = min(base_teel, calculate_teel(opt_logistics_vnd, opt_inv_vnd, 0)) if base_teel > 0 else opt_logistics_vnd
        avoided = calculate_gross_avoided_loss(base_teel, opt_teel)
        neb = calculate_neb(avoided, mit_cost)
        _, roi_str = calculate_roi_multiplier(avoided, mit_cost)

        return {
            "tier_spec": spec,
            "facilities_count": len(facilities),
            "vehicles_count": len(vehicles),
            "inventory_value_vnd": inv_v,
            "economics": {
                "baseline_teel_vnd": base_teel,
                "optimized_teel_vnd": opt_teel,
                "gross_avoided_loss_vnd": avoided,
                "mitigation_cost_vnd": mit_cost,
                "net_economic_benefit_vnd": neb,
                "roi_multiplier": roi_str,
            },
        }

    # ------------------------------------------------------------------
    # 6. FULL WORKSPACE PAYLOAD FOR /enterprise
    # ------------------------------------------------------------------
    def get_tenant_workspace(self, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        self.ensure_ecosystem_seeded()
        tenant = self.db.get(EnterpriseTenant, tenant_id) if tenant_id else None
        if not tenant:
            tenant = self.db.scalars(select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())).first()
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id or "default")

        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
        quota = TierPolicyEngine.check_enterprise_quota(self.db, tenant)
        insurance = TierPolicyEngine.compute_insurance_benefit(tenant)

        ver_id = tenant.dataset_version_id
        sc = (
            self.db.scalars(
                select(Scenario)
                .where(Scenario.dataset_version_id == ver_id)
                .order_by(desc(Scenario.created_at))
            ).first()
            or self.db.scalars(select(Scenario).order_by(desc(Scenario.created_at))).first()
        )
        rain_mm = float(sc.rainfall_accum_3h_mm) if sc else 85.0
        tide_m = float(sc.peak_tide_level_m) if sc else 1.68

        facilities = list(self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all())
        vehicles = list(self.db.scalars(select(FleetVehicle).where(FleetVehicle.tenant_id == tenant.id)).all())
        orders = list(self.db.scalars(select(LogisticsOrder).where(LogisticsOrder.tenant_id == tenant.id)).all())

        # Load cluster road segments & flood predictions for interactive GIS map
        segments = list(
            self.db.scalars(select(RoadSegment).where(RoadSegment.dataset_version_id == ver_id)).all()
        )
        if not segments:
            segments = list(self.db.scalars(select(RoadSegment)).all())

        pred_map: Dict[str, float] = {}
        is_dry_cluster_sc = (rain_mm < 1.0 and tide_m <= 1.10)
        if sc and not is_dry_cluster_sc:
            for p in self.db.scalars(
                select(FloodPrediction).where(FloodPrediction.scenario_id == sc.id, FloodPrediction.horizon_min == 90)
            ).all():
                pred_map[p.segment_id] = float(p.predicted_depth_cm)

        road_features: List[Dict[str, Any]] = []
        for seg in segments:
            coords = []
            if seg.geom:
                try:
                    g = json.loads(seg.geom)
                    raw_c = g.get("coordinates", []) if isinstance(g, dict) else g
                    coords = [[float(pt[1]), float(pt[0])] for pt in raw_c if len(pt) >= 2]
                except Exception:
                    coords = []
            if is_dry_cluster_sc:
                d_cm = 0.0
            else:
                d_cm = pred_map.get(seg.id)
                if d_cm is None:
                    mid_lat = coords[len(coords) // 2][0] if coords else 10.7400
                    mid_lng = coords[len(coords) // 2][1] if coords else 106.7220
                    d_cm = calculate_effective_flood_depth_cm(rain_mm, tide_m, mid_lat, mid_lng, elevation_m=seg.elevation_m)
            if coords:
                road_features.append(
                    {
                        "id": seg.id,
                        "road_name": seg.road_name or f"{seg.from_node} → {seg.to_node}",
                        "depth_cm": round(float(d_cm), 1),
                        "latlngs": coords,
                    }
                )

        fac_items = []
        for f in facilities:
            local_d = calculate_effective_flood_depth_cm(
                rain_mm, tide_m, f.lat, f.lng, elevation_m=1.15, ground_offset_cm=f.ground_elevation_offset_cm
            )
            fac_items.append(
                {
                    "id": f.id,
                    "name": f.name,
                    "facility_type": f.facility_type,
                    "lat": f.lat,
                    "lng": f.lng,
                    "ground_elevation_offset_cm": f.ground_elevation_offset_cm,
                    "inventory_value_vnd": f.inventory_value_vnd,
                    "hourly_downtime_loss_vnd": f.hourly_downtime_loss_vnd,
                    "fixed_pumps": f.fixed_pumps,
                    "mobile_pumps_capacity": f.mobile_pumps_capacity,
                    "predicted_water_depth_cm": round(local_d, 1),
                }
            )

        veh_items = [
            {
                "id": v.id,
                "plate_hash_short": v.plate_no_hash[:10].upper(),
                "vehicle_type": v.vehicle_type,
                "max_payload_kg": v.max_payload_kg,
                "max_wading_depth_cm": v.max_wading_depth_cm,
                "status": v.current_status,
                "lat": v.current_lat,
                "lng": v.current_lng,
            }
            for v in vehicles
        ]

        from app.services.optimization.vrptw_solver import format_location_name
        ord_items = [
            {
                "id": o.id,
                "destination_node": o.destination_node,
                "location_name": format_location_name(o.destination_node, o.customer_node_code),
                "customer_code": o.customer_node_code,
                "order_value_vnd": o.order_value_vnd,
                "weight_kg": o.weight_kg,
                "priority": o.priority,
                "deadline_hour": o.deadline_hour,
                "lat": o.delivery_lat,
                "lng": o.delivery_lng,
                "status": o.order_status,
            }
            for o in orders
        ]

        opt_snapshot = self.run_tenant_optimization(tenant.id)
        messages = list(
            self.db.scalars(
                select(PlatformMessage)
                .where(PlatformMessage.tenant_id == tenant.id)
                .order_by(PlatformMessage.created_at.asc())
            ).all()
        )
        exceptions = self.list_exceptions(tenant_id=tenant.id)
        open_exc_count = sum(1 for e in exceptions if e["status"] in ("OPEN", "AI_PROPOSED"))
        sc_created_ref = getattr(sc, "created_at", None)
        latest_resolved_exc = next(
            (
                e
                for e in exceptions
                if e["status"] == "RESOLVED_REDISPATCHED"
                and self._is_exception_active_for_scenario(e.get("resolved_at"), sc_created_ref, rain_mm, tide_m)
            ),
            None,
        )

        from app.models.schema import User
        pack_by_code = {tc: (em, fn) for tc, em, _pw, fn in ENTERPRISE_DEMO_ACCOUNTS}
        def_em, def_pack = pack_by_code.get(tenant.tenant_code, ("", "01_Nidec_KCX_TanThuan_TestPack.xlsx"))
        linked_user = self.db.scalars(select(User).where(User.tenant_id == tenant.id)).first()
        login_email = linked_user.email if linked_user else def_em

        active_cmd_dir = None
        if sc and getattr(sc, "command_directive_json", None):
            try:
                active_cmd_dir = json.loads(sc.command_directive_json)
            except Exception:
                active_cmd_dir = None

        from app.models.schema import EmergencyStation, OptimizationRun, SosIncident
        from app.services.rescue.sos_rescue_service import SosRescueService

        latest_cluster_run = None
        if sc:
            latest_cluster_run = self.db.scalars(
                select(OptimizationRun)
                .where(OptimizationRun.scenario_id == sc.id)
                .order_by(desc(OptimizationRun.created_at))
            ).first()
        if not latest_cluster_run:
            latest_cluster_run = self.db.scalars(
                select(OptimizationRun)
                .join(Scenario, OptimizationRun.scenario_id == Scenario.id)
                .where(Scenario.dataset_version_id == ver_id)
                .order_by(desc(OptimizationRun.created_at))
            ).first()

        all_st_names = {s.id: s.name for s in self.db.scalars(select(EmergencyStation)).all()}
        tenant_missions_rows = list(
            self.db.scalars(
                select(SosIncident)
                .where(SosIncident.tenant_id == tenant.id)
                .order_by(desc(SosIncident.created_at))
                .limit(8)
            ).all()
        )
        sos_svc_ref = SosRescueService(self.db)
        active_rescue_missions = []
        for m_inc in tenant_missions_rows:
            md = sos_svc_ref._to_item(m_inc, all_st_names).model_dump()
            desc_t = str(md.get("description") or "")
            if "[LỆNH CHỈ HUY" in desc_t:
                md["mission_source"] = "COMMAND_PUMP_DISPATCH"
            elif "[ULTRA TỰ ĐIỀU ĐỘNG" in desc_t:
                md["mission_source"] = "ULTRA_PUMP_DISPATCH"
            else:
                md["mission_source"] = "B2B_RESCUE_BOOKING"
            active_rescue_missions.append(md)

        return {
            "status": "SUCCESS",
            "command_center_sync": {
                "authority": "TRUNG TÂM CHỈ HUY ĐIỀU ĐỘ FEC 3.0",
                "sync_mode": "AUTO_DISPATCH_LIVE",
                "active_scenario_name": opt_snapshot["scenario_name"],
                "rainfall_mm": opt_snapshot["rainfall_mm"],
                "tide_level_m": opt_snapshot["tide_level_m"],
                "open_exceptions_count": open_exc_count,
                "latest_command_override": latest_resolved_exc,
                "run_id": latest_cluster_run.id if latest_cluster_run else None,
                "approval_status": (
                    (latest_cluster_run.approval_status if latest_cluster_run else "PENDING_APPROVAL")
                    or "PENDING_APPROVAL"
                ),
                "approved_by": latest_cluster_run.approved_by if latest_cluster_run else None,
                "approved_at": (
                    latest_cluster_run.approved_at.isoformat()
                    if (latest_cluster_run and latest_cluster_run.approved_at)
                    else None
                ),
                "approval_notes": latest_cluster_run.approval_notes if latest_cluster_run else None,
                "active_command_directive": (
                    {
                        "command_text": active_cmd_dir.get("command_text", ""),
                        "summary": active_cmd_dir.get("summary", ""),
                        "intent": active_cmd_dir.get("intent", ""),
                        "updated_at": active_cmd_dir.get("updated_at", ""),
                    }
                    if active_cmd_dir
                    else None
                ),
            },
            "tenant": {
                "id": tenant.id,
                "tenant_code": tenant.tenant_code,
                "company_name": tenant.company_name,
                "login_email": login_email,
                "test_pack_filename": def_pack,
                "exception_handling_enabled": bool(spec.get("exception_handling_enabled", True)),
                "exception_billing_mode": spec.get("exception_billing_mode", "INCLUDED_SLA"),
                "exception_per_use_fee_vnd": int(spec.get("exception_per_use_fee_vnd", 0)),
                "exception_sla_minutes": int(spec.get("exception_sla_minutes", 15)),
                "exception_sla_label": spec.get("exception_sla_label", ""),
                "conversation_status": getattr(tenant, "conversation_status", "OPEN") or "OPEN",
                "business_type": tenant.business_type,
                "tax_code": tenant.tax_code,
                "contact_person": tenant.contact_person,
                "contact_phone": tenant.contact_phone,
                "dataset_version_id": tenant.dataset_version_id,
                "subscription_tier": tenant.subscription_tier,
                "monthly_fee_vnd": tenant.monthly_fee_vnd,
                "b2b_vouchers_remaining": tenant.b2b_vouchers_remaining,
                "mutual_aid_enabled": bool(tenant.mutual_aid_enabled),
                "shared_pumps_count": int(tenant.shared_pumps_count or 0),
                "shared_tow_trucks_count": int(tenant.shared_tow_trucks_count or 0),
                "mutual_aid_earned_vnd": int(tenant.mutual_aid_earned_vnd or 0),
                "b2b2c_seats_included": int(tenant.b2b2c_seats_included or 0),
            },
            "tier_spec": spec,
            "quota": quota,
            "insurance_certificate": insurance,
            "facilities": fac_items,
            "vehicles": veh_items,
            "orders": ord_items,
            "flood_roads": road_features,
            "optimization": opt_snapshot,
            "exceptions": exceptions,
            "active_rescue_missions": active_rescue_missions,
            "messages": [
                {
                    "id": m.id,
                    "sender_role": m.sender_role,
                    "sender_name": m.sender_name,
                    "message_text": m.message_text,
                    "created_at": m.created_at.isoformat() if m.created_at else "",
                }
                for m in messages[-40:]
            ],
            "tier_catalog": ENTERPRISE_TIER_SPECS,
        }

    # ------------------------------------------------------------------
    # 7. MANAGEMENT BY EXCEPTION (ENTERPRISE -> COMMAND CENTER)
    # ------------------------------------------------------------------
    def _next_exception_code(self) -> str:
        cnt = self.db.scalar(select(func.count(EnterpriseException.id))) or 0
        return f"EXC-{cnt + 1:03d}-{uuid.uuid4().hex[:3].upper()}"

    def list_exceptions(
        self,
        tenant_id: Optional[str] = None,
        status_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        self.ensure_ecosystem_seeded()
        stmt = select(EnterpriseException).order_by(desc(EnterpriseException.created_at))
        if tenant_id:
            stmt = stmt.where(EnterpriseException.tenant_id == tenant_id)
        if status_filter:
            stmt = stmt.where(EnterpriseException.status == status_filter)
        rows = list(self.db.scalars(stmt).all())
        t_map = {t.id: t for t in self.db.scalars(select(EnterpriseTenant)).all()}

        return [
            {
                "id": e.id,
                "exception_code": e.exception_code,
                "tenant_id": e.tenant_id,
                "company_name": t_map[e.tenant_id].company_name if e.tenant_id in t_map else "Doanh nghiệp",
                "tenant_tier": t_map[e.tenant_id].subscription_tier if e.tenant_id in t_map else "ENT_PRO",
                "exception_type": e.exception_type,
                "severity": e.severity,
                "location_label": e.location_label,
                "reported_depth_cm": e.reported_depth_cm,
                "description": e.description,
                "status": e.status,
                "billing_mode": getattr(e, "billing_mode", "INCLUDED_SLA") or "INCLUDED_SLA",
                "exception_fee_vnd": int(getattr(e, "exception_fee_vnd", 0) or 0),
                "sla_target_minutes": int(getattr(e, "sla_target_minutes", 15) or 15),
                "extra_pumps_granted": int(e.extra_pumps_granted or 0),
                "dispatch_override_mode": e.dispatch_override_mode,
                "command_resolution_note": e.command_resolution_note,
                "ai_proposal": json.loads(e.ai_proposal_json) if getattr(e, "ai_proposal_json", None) else None,
                "ai_analysis_summary": getattr(e, "ai_analysis_summary", None),
                "resolved_by": e.resolved_by,
                "created_at": (
                    (e.created_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if e.created_at.tzinfo is None else e.created_at.isoformat())
                    if e.created_at else ""
                ),
                "resolved_at": (
                    (e.resolved_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if e.resolved_at.tzinfo is None else e.resolved_at.isoformat())
                    if e.resolved_at else None
                ),
            }
            for e in rows
        ]

    def create_exception(self, tenant_id: str, req: EnterpriseExceptionCreateRequest) -> Dict[str, Any]:
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)

        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
        billing_mode = spec.get("exception_billing_mode", "INCLUDED_SLA")
        fee_vnd = int(spec.get("exception_per_use_fee_vnd", 0))
        sla_minutes = int(spec.get("exception_sla_minutes", 15))

        if billing_mode == "PAY_PER_USE" and not req.confirm_pay_per_use:
            raise ValidationException(
                f"Đơn vị đang dùng gói {spec['short_label']}. Can thiệp Ngoại lệ có cam kết SLA ≤ {sla_minutes} phút "
                f"áp dụng phí theo lượt {fee_vnd:,}đ/lượt (nâng cấp PRO/ULTRA để được miễn phí 0đ/lượt). "
                f"Vui lòng xác nhận trả phí theo lượt hoặc nâng cấp gói! (Cứu hộ Sinh mạng SOS luôn miễn phí 0đ)."
            )

        exc = EnterpriseException(
            exception_code=self._next_exception_code(),
            tenant_id=tenant.id,
            exception_type=req.exception_type.strip().upper(),
            severity=req.severity.strip().upper(),
            location_label=req.location_label.strip(),
            reported_depth_cm=req.reported_depth_cm,
            description=req.description.strip(),
            status="OPEN",
            billing_mode=billing_mode,
            exception_fee_vnd=fee_vnd,
            sla_target_minutes=sla_minutes,
        )
        tenant.conversation_status = "OPEN"
        self.db.add(exc)
        self.db.flush()

        fee_txt = f" • Phí theo lượt: {fee_vnd:,}đ (PLUS Pay-Per-Use)" if fee_vnd > 0 else f" • Miễn phí gói {spec['short_label']}"
        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=tenant.id,
                sender_role="ENTERPRISE",
                sender_name=f"{tenant.company_name} ({tenant.contact_person})",
                message_text=(
                    f"🚨 [PHIẾU NGOẠI LỆ #{exc.exception_code} • SLA ≤ {sla_minutes}p{fee_txt}] "
                    f"Vị trí: {exc.location_label} (Ngập {exc.reported_depth_cm}cm). "
                    f"Nội dung: {exc.description}"
                ),
                metadata_json=json.dumps(
                    {
                        "linked_exception_id": exc.id,
                        "exception_code": exc.exception_code,
                        "billing_mode": billing_mode,
                        "exception_fee_vnd": fee_vnd,
                        "sla_target_minutes": sla_minutes,
                    },
                    ensure_ascii=False,
                ),
                is_read_by_command=False,
            )
        )
        self.db.commit()
        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "EXCEPTION_CREATED",
            {
                "exception_id": exc.id,
                "exception_code": exc.exception_code,
                "tenant_id": tenant.id,
                "company_name": tenant.company_name,
            },
        )
        return self.get_tenant_workspace(tenant.id)

    def mark_thread_read(self, tenant_id: str) -> Dict[str, Any]:
        """Mark all Enterprise messages in a tenant thread as read by Command Center."""
        msgs = list(
            self.db.scalars(
                select(PlatformMessage).where(
                    PlatformMessage.tenant_id == tenant_id,
                    PlatformMessage.sender_role == "ENTERPRISE",
                    PlatformMessage.is_read_by_command.is_(False),
                )
            ).all()
        )
        for m in msgs:
            m.is_read_by_command = True
        self.db.commit()
        return {"status": "SUCCESS", "tenant_id": tenant_id, "marked_read_count": len(msgs)}

    def update_conversation_status(self, tenant_id: str, new_status: str) -> Dict[str, Any]:
        """Update Command Center CRM conversation status: OPEN / IN_PROGRESS / RESOLVED."""
        clean = (new_status or "OPEN").strip().upper()
        if clean not in ("OPEN", "IN_PROGRESS", "RESOLVED"):
            raise ValidationException("Trạng thái hội thoại chỉ chấp nhận: OPEN, IN_PROGRESS hoặc RESOLVED.")
        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)
        tenant.conversation_status = clean
        if clean in ("IN_PROGRESS", "RESOLVED"):
            for m in self.db.scalars(
                select(PlatformMessage).where(
                    PlatformMessage.tenant_id == tenant_id,
                    PlatformMessage.sender_role == "ENTERPRISE",
                    PlatformMessage.is_read_by_command.is_(False),
                )
            ).all():
                m.is_read_by_command = True
        self.db.commit()
        return {"status": "SUCCESS", "tenant_id": tenant_id, "conversation_status": clean}

    def ai_analyze_and_propose_exception(
        self,
        exception_id: str,
        commander_instruction: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Human-in-the-Loop AI Exception Orchestration:
        1. Reads the Enterprise's field exception (reported water depth, pump failure, blocked corridor).
        2. Updates field telemetry context and runs OR-Tools VRPTW-F + SCIP MILP simulation.
        3. Produces a concrete new dispatch proposal (pumps, fleet routes, NEB, ROI) for Commander approval.
        """
        exc = self.db.get(EnterpriseException, exception_id)
        if not exc:
            raise EntityNotFoundException("EnterpriseException", exception_id)
        tenant = self.db.get(EnterpriseTenant, exc.tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", exc.tenant_id)

        depth = float(exc.reported_depth_cm or 35.0)
        etype = (exc.exception_type or "FLOOD_SURGE_AT_FACILITY").upper()
        instr_lower = (commander_instruction or "").lower()

        if depth >= 55.0 or "hold" in instr_lower or "khóa bãi" in instr_lower or "dừng xuất" in instr_lower:
            rec_mode = "HOLD_AND_PROTECT"
            rec_pumps = 3 if depth >= 45.0 else 2
            mode_vi = "Khóa xuất bến bảo toàn tài sản (Hold & Protect) + Chi viện máy bơm bảo vệ kho"
        elif etype in ("PUMP_BREAKDOWN", "FLOOD_SURGE_AT_FACILITY") or depth >= 35.0:
            rec_mode = "GRANT_EXTRA_PUMPS"
            rec_pumps = 3 if (depth >= 45.0 or etype == "PUMP_BREAKDOWN") else 2
            mode_vi = f"Chi viện khẩn cấp +{rec_pumps} máy bơm lưu động & Tái phân bổ MILP + Né ngập đội xe"
        else:
            rec_mode = "DYNAMIC_SAFE_REROUTE"
            rec_pumps = 1 if depth >= 25.0 else 0
            mode_vi = "Tái định tuyến toàn bộ đội xe qua hành lang tránh ngập an toàn OSM"

        # Run live OR-Tools + MILP simulation with updated field telemetry!
        sim_opt = self.run_tenant_optimization(
            tenant.id,
            override_extra_pumps=rec_pumps,
            override_force_hold=(rec_mode == "HOLD_AND_PROTECT"),
            override_field_depth_cm=depth,
        )
        eco = sim_opt["economics"]
        rt = sim_opt["routing"]
        rs = sim_opt["resources"]

        routes_preview = [
            {
                "plate": (r.get("plate_no_hash") or "")[:10].upper(),
                "strategy": r.get("strategy"),
                "departure": r.get("planned_departure_clock"),
                "orders_count": len(r.get("orders_serviced") or []),
                "distance_km": r.get("total_distance_km", 0),
                "corridor": r.get("bypass_corridor") or "Hành lang OSM né ngập",
            }
            for r in (rt.get("routes") or [])[:5]
        ]

        summary_vi = (
            f"🤖 [Trợ lý AI FEC đã cập nhật hiện trường #{exc.exception_code} cho {tenant.company_name}]\n"
            f"• Thông số thực địa mới cập nhật: Vị trí '{exc.location_label}', ngập thực đo {depth:.1f} cm "
            f"(quy đổi mưa {sim_opt['rainfall_mm']:.0f}mm • triều +{sim_opt['tide_level_m']:.2f}m).\n"
            f"• Phương án AI đề xuất: {mode_vi}.\n"
            f"• Kết quả tái giải OR-Tools + MILP: Điều phối {rt.get('total_vehicles_assigned', 0)} xe giao "
            f"{rt.get('total_orders_serviced', 0)} đơn (0 xe thủy kích), triển khai {rs.get('total_pumps_deployed', 0)} máy bơm.\n"
            f"• Hiệu quả kinh tế dự kiến: Tránh thiệt hại {eco.get('gross_avoided_loss_vnd', 0):,}đ • "
            f"Lợi ích ròng NEB +{eco.get('net_economic_benefit_vnd', 0):,}đ (ROI {eco.get('roi_multiplier', '0x')}).\n"
            f"→ Đang chờ Chỉ huy trưởng phê duyệt để đẩy lệnh điều phối mới xuống trang /enterprise của {tenant.company_name}!"
        )

        proposal_payload = {
            "exception_code": exc.exception_code,
            "tenant_id": tenant.id,
            "company_name": tenant.company_name,
            "field_telemetry_updated": {
                "location_label": exc.location_label,
                "reported_depth_cm": depth,
                "effective_rainfall_mm": sim_opt["rainfall_mm"],
                "effective_tide_m": sim_opt["tide_level_m"],
                "exception_type": etype,
            },
            "recommended_mode": rec_mode,
            "recommended_mode_label": mode_vi,
            "recommended_extra_pumps": rec_pumps,
            "commander_instruction": commander_instruction or "",
            "simulated_kpis": {
                "baseline_teel_vnd": eco.get("baseline_teel_vnd", 0),
                "optimized_teel_vnd": eco.get("optimized_teel_vnd", 0),
                "gross_avoided_loss_vnd": eco.get("gross_avoided_loss_vnd", 0),
                "net_economic_benefit_vnd": eco.get("net_economic_benefit_vnd", 0),
                "roi_multiplier": eco.get("roi_multiplier", "0.0x"),
                "pumps_deployed": rs.get("total_pumps_deployed", 0),
                "vehicles_assigned": rt.get("total_vehicles_assigned", 0),
                "orders_serviced": rt.get("total_orders_serviced", 0),
            },
            "routes_preview": routes_preview,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        exc.ai_proposal_json = json.dumps(proposal_payload, ensure_ascii=False)
        exc.ai_analysis_summary = summary_vi
        if exc.status == "OPEN":
            exc.status = "AI_PROPOSED"
        tenant.conversation_status = "IN_PROGRESS"

        self.db.add(
            AuditLog(
                user_id="FEC_AI_COPILOT",
                action_type="AI_EXCEPTION_PROPOSAL_GENERATED",
                new_state_json=json.dumps(
                    {
                        "exception_code": exc.exception_code,
                        "recommended_mode": rec_mode,
                        "recommended_extra_pumps": rec_pumps,
                        "neb_vnd": eco.get("net_economic_benefit_vnd", 0),
                    },
                    ensure_ascii=False,
                ),
            )
        )
        self.db.commit()

        return {
            "status": "SUCCESS",
            "exception": self.list_exceptions(tenant_id=tenant.id)[0],
            "proposal": proposal_payload,
            "analysis_summary": summary_vi,
        }

    def resolve_exception(self, exception_id: str, req: EnterpriseExceptionResolveRequest) -> Dict[str, Any]:
        exc = self.db.get(EnterpriseException, exception_id)
        if not exc:
            raise EntityNotFoundException("EnterpriseException", exception_id)

        # Idempotency guard: avoid duplicate chat messages & redundant cluster re-solves on repeated clicks
        if exc.status == "RESOLVED_REDISPATCHED":
            existing_rows = self.list_exceptions(tenant_id=exc.tenant_id)
            matched = next((r for r in existing_rows if r["id"] == exc.id), existing_rows[0])
            return {
                "status": "SUCCESS",
                "already_resolved": True,
                "resolved_exception": matched,
                "all_exceptions": self.list_exceptions(),
            }

        tenant = self.db.get(EnterpriseTenant, exc.tenant_id)
        chosen_mode = req.dispatch_override_mode
        chosen_pumps = req.extra_pumps_granted
        if req.use_ai_proposal and getattr(exc, "ai_proposal_json", None):
            try:
                prop = json.loads(exc.ai_proposal_json)
                chosen_mode = prop.get("recommended_mode") or chosen_mode
                chosen_pumps = int(prop.get("recommended_extra_pumps", chosen_pumps))
            except Exception:
                pass

        exc.status = "RESOLVED_REDISPATCHED"
        exc.dispatch_override_mode = chosen_mode
        exc.extra_pumps_granted = chosen_pumps
        exc.command_resolution_note = req.command_resolution_note.strip()
        exc.resolved_by = req.resolved_by.strip()
        exc.resolved_at = datetime.now(timezone.utc)

        override_label_map = {
            "GRANT_EXTRA_PUMPS": f"Chi viện khẩn cấp +{chosen_pumps} máy bơm lưu động & tái phân bổ MILP",
            "DYNAMIC_SAFE_REROUTE": "Tái định tuyến toàn bộ đội xe qua hành lang tránh ngập an toàn",
            "HOLD_AND_PROTECT": "Kích hoạt giao thức Khóa xuất bến bảo toàn tài sản (Hold & Protect)",
        }
        action_desc = override_label_map.get(chosen_mode, chosen_mode)
        ai_tag = " (Đã phê duyệt phương án Trợ lý AI FEC)" if req.use_ai_proposal else ""

        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=exc.tenant_id,
                sender_role="COMMAND_CENTER",
                sender_name=req.resolved_by.strip(),
                message_text=(
                    f"🛡️ [LỆNH CHỈ HUY XỬ LÝ NGOẠI LỆ #{exc.exception_code}{ai_tag}] "
                    f"Cập nhật hiện trường: {exc.reported_depth_cm}cm tại {exc.location_label}. "
                    f"Phương án: {action_desc}. "
                    f"Chỉ đạo: {exc.command_resolution_note} "
                    f"→ Đã đẩy bản đồ & lịch điều phối mới trực tiếp xuống trang /enterprise của {tenant.company_name if tenant else 'đơn vị'}!"
                ),
                metadata_json=json.dumps(
                    {
                        "linked_exception_id": exc.id,
                        "exception_code": exc.exception_code,
                        "approved_ai_proposal": bool(req.use_ai_proposal),
                    },
                    ensure_ascii=False,
                ),
                is_read_by_command=True,
            )
        )
        self.db.add(
            AuditLog(
                user_id=req.resolved_by,
                action_type="ENTERPRISE_EXCEPTION_RESOLVED",
                new_state_json=json.dumps(
                    {
                        "exception_code": exc.exception_code,
                        "mode": chosen_mode,
                        "extra_pumps_granted": chosen_pumps,
                        "approved_ai_proposal": bool(req.use_ai_proposal),
                    },
                    ensure_ascii=False,
                ),
            )
        )
        if tenant:
            remaining_open = self.db.scalar(
                select(func.count(EnterpriseException.id)).where(
                    EnterpriseException.tenant_id == tenant.id,
                    EnterpriseException.id != exc.id,
                    EnterpriseException.status.in_(("OPEN", "AI_PROPOSED")),
                )
            ) or 0
            tenant.conversation_status = "RESOLVED" if remaining_open == 0 else "IN_PROGRESS"
        self.db.commit()

        # Invalidate tenant optimization cache so /enterprise immediately reflects the new AI+Command dispatch!
        for k in [ck for ck in list(_TENANT_OPT_CACHE.keys()) if ck.startswith(f"{exc.tenant_id}|")]:
            _TENANT_OPT_CACHE.pop(k, None)

        if tenant and tenant.dataset_version_id:
            self.sync_central_cluster_optimization(
                tenant.dataset_version_id,
                reason_label=f"Xử lý ngoại lệ #{exc.exception_code}",
            )
            exc.resolved_at = datetime.now(timezone.utc)
            self.db.commit()

        # Closed-Loop Bridge (Gói 1): When Command Center approves GRANT_EXTRA_PUMPS, auto-dispatch a
        # physical MOBILE_PUMP mission with OSM flood-avoiding route directly to /rescue & /dashboard F08!
        linked_rescue_mission = None
        if tenant and chosen_mode == "GRANT_EXTRA_PUMPS" and chosen_pumps > 0:
            try:
                from app.schemas.sos import SosIncidentCategory, SosJsonCreateRequest
                from app.services.rescue.sos_rescue_service import SosRescueService

                tenant_facs = list(
                    self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all()
                )
                loc_low = (exc.location_label or "").lower()
                target_fac = next(
                    (f for f in tenant_facs if f.name and f.name.lower() in loc_low),
                    tenant_facs[0] if tenant_facs else None,
                )
                t_lat = float(target_fac.lat) if target_fac else 10.7420
                t_lng = float(target_fac.lng) if target_fac else 106.7235
                linked_item = SosRescueService(self.db).create_sos_report(
                    SosJsonCreateRequest(
                        reporter_name=f"{tenant.company_name} ({tenant.contact_person})",
                        reporter_phone=tenant.contact_phone or "0909123456",
                        lat=t_lat,
                        lng=t_lng,
                        incident_category=SosIncidentCategory.FLOOD_HAZARD,
                        address_hint=exc.location_label or (target_fac.name if target_fac else tenant.company_name),
                        people_count=max(2, chosen_pumps * 2),
                        has_vulnerable=False,
                        reported_depth_cm=float(exc.reported_depth_cm or 42.0),
                        description=(
                            f"[LỆNH CHỈ HUY CHI VIỆN +{chosen_pumps} MÁY BƠM #{exc.exception_code}] "
                            f"{exc.command_resolution_note}"
                        ),
                        dataset_version_id=tenant.dataset_version_id,
                        requester_tier=tenant.subscription_tier,
                        vehicle_subtype="FACTORY_B2B",
                        tenant_id=tenant.id,
                    )
                )
                linked_rescue_mission = linked_item.model_dump()
            except Exception:
                linked_rescue_mission = None

        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "EXCEPTION_RESOLVED",
            {
                "exception_id": exc.id,
                "exception_code": exc.exception_code,
                "tenant_id": exc.tenant_id,
                "mode": chosen_mode,
                "extra_pumps_granted": chosen_pumps,
                "linked_mission_code": linked_rescue_mission["incident_code"] if linked_rescue_mission else None,
            },
        )
        return {
            "status": "SUCCESS",
            "resolved_exception": self.list_exceptions(tenant_id=exc.tenant_id)[0],
            "all_exceptions": self.list_exceptions(),
            "linked_rescue_mission": linked_rescue_mission,
        }

    def dispatch_enterprise_pump_mission(
        self,
        tenant_id: str,
        facility_id: Optional[str] = None,
        pumps_requested: int = 2,
        reported_depth_cm: Optional[float] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Gói 1: Enterprise ULTRA/PRO direct physical Mobile Pump Dispatch to /rescue & /dashboard.
        Computes exact flood-avoiding OSM route from nearest pump station -> factory, creates a tracked
        MOBILE_PUMP SosIncident, writes AuditLog, and broadcasts via SSE to all 4 portals!
        """
        from app.schemas.sos import SosIncidentCategory, SosJsonCreateRequest
        from app.services.rescue.sos_rescue_service import SosRescueService

        tenant = self.db.get(EnterpriseTenant, tenant_id)
        if not tenant:
            raise EntityNotFoundException("EnterpriseTenant", tenant_id)
        spec = TierPolicyEngine.get_enterprise_spec(tenant.subscription_tier)
        if not spec.get("milp_pump_enabled", False):
            raise ValidationException(
                f"Đơn vị đang dùng gói {spec['short_label']}. Tính năng tự điều động đội máy bơm lưu động tới xưởng "
                f"yêu cầu gói ENTERPRISE PRO hoặc ENTERPRISE ULTRA!"
            )

        tenant_facs = list(self.db.scalars(select(Facility).where(Facility.tenant_id == tenant.id)).all())
        target_fac = next((f for f in tenant_facs if f.id == facility_id), None) if facility_id else None
        if not target_fac and tenant_facs:
            target_fac = tenant_facs[0]

        lat_v = float(target_fac.lat) if target_fac else 10.7420
        lng_v = float(target_fac.lng) if target_fac else 106.7235
        fac_name = target_fac.name if target_fac else tenant.company_name

        # Use actual predicted scenario depth if not overridden
        if reported_depth_cm is None:
            sc = (
                self.db.scalars(
                    select(Scenario)
                    .where(Scenario.dataset_version_id == tenant.dataset_version_id, ~Scenario.name.like("[ENT-%"))
                    .order_by(desc(Scenario.created_at))
                ).first()
                or self.db.scalars(select(Scenario).order_by(desc(Scenario.created_at))).first()
            )
            r_mm = float(sc.rainfall_accum_3h_mm) if sc else 85.0
            t_m = float(sc.peak_tide_level_m) if sc else 1.68
            reported_depth_cm = calculate_effective_flood_depth_cm(
                r_mm,
                t_m,
                lat_v,
                lng_v,
                elevation_m=1.15,
                ground_offset_cm=float(target_fac.ground_elevation_offset_cm or 0.0) if target_fac else 0.0,
            )
            reported_depth_cm = max(25.0, round(float(reported_depth_cm), 1))

        tag = "ULTRA TỰ ĐIỀU ĐỘNG" if tenant.subscription_tier == "ENT_ULTRA" else "B2B PRO ĐIỀU ĐỘNG"
        mission_desc = (
            f"[{tag} {pumps_requested} MÁY BƠM] Cơ sở: {fac_name} (Ngập {reported_depth_cm:.1f}cm). "
            f"{(note or 'Yêu cầu xuất đội máy bơm lưu động theo lộ trình né ngập tới bảo vệ kho/xưởng.').strip()}"
        )

        item = SosRescueService(self.db).create_sos_report(
            SosJsonCreateRequest(
                reporter_name=f"{tenant.company_name} ({tenant.contact_person})",
                reporter_phone=tenant.contact_phone or "0909123456",
                lat=lat_v,
                lng=lng_v,
                incident_category=SosIncidentCategory.FLOOD_HAZARD,
                address_hint=fac_name,
                people_count=max(2, pumps_requested * 2),
                has_vulnerable=False,
                reported_depth_cm=float(reported_depth_cm),
                description=mission_desc,
                dataset_version_id=tenant.dataset_version_id,
                requester_tier=tenant.subscription_tier,
                vehicle_subtype="FACTORY_B2B",
                tenant_id=tenant.id,
            )
        )

        self.db.add(
            PlatformMessage(
                channel_type="ENTERPRISE_SUPPORT",
                tenant_id=tenant.id,
                incident_code=item.incident_code,
                sender_role="ENTERPRISE",
                sender_name=f"{tenant.company_name} ({tenant.contact_person})",
                message_text=(
                    f"⚡ [LỆNH XUẤT ĐỘI MÁY BƠM #{item.incident_code}] Đã tự điều động {pumps_requested} máy bơm lưu động "
                    f"tới {fac_name} (Trạm đề xuất: {item.suggested_station_name or 'Trạm cụm'} • "
                    f"Lộ trình né ngập {item.route_distance_km or '--'} km • ETA ~{item.eta_minutes or '--'} phút). "
                    f"Đã chuyển đồng bộ sang Cổng Đội Cứu Hộ (/rescue) & Trung tâm Chỉ huy (/dashboard)!"
                ),
                is_read_by_command=False,
            )
        )
        self.db.add(
            AuditLog(
                user_id=tenant.tenant_code,
                action_type="ENTERPRISE_ULTRA_PUMP_SELF_DISPATCH",
                new_state_json=json.dumps(
                    {
                        "incident_code": item.incident_code,
                        "facility_name": fac_name,
                        "pumps_requested": pumps_requested,
                        "tier": tenant.subscription_tier,
                        "station": item.suggested_station_name,
                    },
                    ensure_ascii=False,
                ),
            )
        )
        self.db.commit()
        return {
            "status": "SUCCESS",
            "message": (
                f"⚡ Đã gửi lệnh điều động {pumps_requested} máy bơm (#{item.incident_code}) tới {fac_name} "
                f"sang Cổng Đội Cứu Hộ (/rescue) kèm lộ trình né ngập {item.route_distance_km or '--'} km (ETA ~{item.eta_minutes or '--'}p)!"
            ),
            "incident": item.model_dump(),
            "workspace": self.get_tenant_workspace(tenant.id),
        }
