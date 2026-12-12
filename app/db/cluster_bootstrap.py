# -*- coding: utf-8 -*-
"""
Deterministic 5-Cluster OpenStreetMap GIS Bootstrap for Cloud / Container Deployments (Render / Docker).
Hydrates all 5 regional economic clusters (2,144 real OSM road polylines, 10 B2B enterprises,
29 facilities, 57 vehicles, 67 orders, and regional rescue stations) on fresh SQLite startup
without requiring live external Overpass API calls.
"""

import gzip
import json
import os
from typing import Dict, List
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.db.seed import seed_demo_data
from app.models.schema import (
    ConsumerMembership,
    Dataset,
    DatasetVersion,
    EmergencyStation,
    EnterpriseTenant,
    Facility,
    FleetVehicle,
    LogisticsOrder,
    PlatformMessage,
    RoadSegment,
    Scenario,
)


SNAPSHOT_REL_PATH = os.path.join("data", "seed", "fec_5clusters_osm_snapshot.json.gz")


def bootstrap_5clusters_if_needed(db: Session) -> bool:
    """
    Idempotently hydrate the 5 nationwide GIS clusters if CLUSTER_1_SOUTH_SAIGON_EPZ is missing.
    Returns True if hydration ran, False if clusters already existed.
    """
    existing_c1 = db.scalars(
        select(Dataset).where(Dataset.domain == "CLUSTER_1_SOUTH_SAIGON_EPZ")
    ).first()
    if existing_c1 is not None:
        c1_ver = existing_c1.versions[0] if existing_c1.versions else None
        if c1_ver:
            road_cnt = (
                db.scalar(
                    select(func.count(RoadSegment.id)).where(
                        RoadSegment.dataset_version_id == c1_ver.id,
                        RoadSegment.geom.is_not(None),
                    )
                )
                or 0
            )
            if road_cnt > 50:
                return False

    snap_path = os.path.join(settings.PROJECT_ROOT, SNAPSHOT_REL_PATH)
    if not os.path.isfile(snap_path):
        logger.warning(f"5-cluster OSM snapshot not found at {snap_path}; skipping GIS bootstrap.")
        return False

    # 1. Ensure base RBAC users exist
    seed_demo_data(db)

    with gzip.open(snap_path, "rt", encoding="utf-8") as f:
        payload = json.load(f)

    clusters = payload.get("clusters") or []
    if not clusters:
        return False

    logger.info(f"Hydrating {len(clusters)} regional OSM GIS clusters from {SNAPSHOT_REL_PATH}...")

    tenant_by_code: Dict[str, EnterpriseTenant] = {
        t.tenant_code: t for t in db.scalars(select(EnterpriseTenant)).all()
    }
    created_scenarios: List[Scenario] = []

    for c in clusters:
        dom = c["domain"]
        ds = db.scalars(select(Dataset).where(Dataset.domain == dom)).first()
        if not ds:
            ds = Dataset(
                name=c["name"],
                domain=dom,
                current_version_no=1,
                readiness_status="READY",
            )
            db.add(ds)
            db.flush()

        ver = db.scalars(
            select(DatasetVersion).where(
                DatasetVersion.dataset_id == ds.id,
                DatasetVersion.version_no == 1,
            )
        ).first()
        if not ver:
            ver = DatasetVersion(
                dataset_id=ds.id,
                version_no=1,
                checksum_sha256=c.get("checksum_sha256") or ("0" * 64),
                provenance_json=c.get("provenance_json") or '{"source":"osm_verified"}',
            )
            db.add(ver)
            db.flush()

        for t_spec in c.get("tenants") or []:
            tcode = t_spec["tenant_code"]
            t_obj = tenant_by_code.get(tcode)
            if not t_obj:
                t_obj = EnterpriseTenant(
                    tenant_code=tcode,
                    company_name=t_spec["company_name"],
                    business_type=t_spec["business_type"],
                    tax_code=t_spec["tax_code"],
                    contact_person=t_spec["contact_person"],
                    contact_phone=t_spec["contact_phone"],
                    dataset_version_id=ver.id,
                    subscription_tier=t_spec["subscription_tier"],
                    monthly_fee_vnd=t_spec["monthly_fee_vnd"],
                    b2b_vouchers_remaining=t_spec["b2b_vouchers_remaining"],
                    mutual_aid_enabled=t_spec["mutual_aid_enabled"],
                    shared_pumps_count=t_spec["shared_pumps_count"],
                    shared_tow_trucks_count=t_spec["shared_tow_trucks_count"],
                    mutual_aid_earned_vnd=t_spec["mutual_aid_earned_vnd"],
                    annual_insurance_premium_vnd=t_spec["annual_insurance_premium_vnd"],
                    b2b2c_seats_included=t_spec["b2b2c_seats_included"],
                )
                db.add(t_obj)
                db.flush()
                tenant_by_code[tcode] = t_obj
            else:
                t_obj.dataset_version_id = ver.id

        cur_roads = (
            db.scalar(
                select(func.count(RoadSegment.id)).where(
                    RoadSegment.dataset_version_id == ver.id
                )
            )
            or 0
        )
        if cur_roads == 0:
            db.add_all(
                [
                    RoadSegment(
                        dataset_version_id=ver.id,
                        from_node=r["from_node"],
                        to_node=r["to_node"],
                        road_name=r.get("road_name"),
                        distance_km=r["distance_km"],
                        elevation_m=r["elevation_m"],
                        speed_limit_kmh=r.get("speed_limit_kmh", 40),
                        geom=r["geom"],
                    )
                    for r in c.get("roads") or []
                ]
            )

        cur_facs = (
            db.scalar(
                select(func.count(Facility.id)).where(Facility.dataset_version_id == ver.id)
            )
            or 0
        )
        if cur_facs == 0:
            for f in c.get("facilities") or []:
                t_ref = tenant_by_code.get(f.get("tenant_code") or "")
                db.add(
                    Facility(
                        dataset_version_id=ver.id,
                        tenant_id=t_ref.id if t_ref else None,
                        name=f["name"],
                        facility_type=f["facility_type"],
                        lat=f["lat"],
                        lng=f["lng"],
                        ground_elevation_offset_cm=f["ground_elevation_offset_cm"],
                        inventory_value_vnd=f["inventory_value_vnd"],
                        hourly_downtime_loss_vnd=f["hourly_downtime_loss_vnd"],
                        fixed_pumps=f["fixed_pumps"],
                        mobile_pumps_capacity=f["mobile_pumps_capacity"],
                    )
                )

        cur_vehs = (
            db.scalar(
                select(func.count(FleetVehicle.id)).where(
                    FleetVehicle.dataset_version_id == ver.id
                )
            )
            or 0
        )
        if cur_vehs == 0:
            for v in c.get("vehicles") or []:
                t_ref = tenant_by_code.get(v.get("tenant_code") or "")
                db.add(
                    FleetVehicle(
                        dataset_version_id=ver.id,
                        tenant_id=t_ref.id if t_ref else None,
                        plate_no_hash=v["plate_no_hash"],
                        vehicle_type=v["vehicle_type"],
                        max_payload_kg=v["max_payload_kg"],
                        capacity_volume_m3=v["capacity_volume_m3"],
                        max_wading_depth_cm=v["max_wading_depth_cm"],
                        fuel_consumption_per_100km=v["fuel_consumption_per_100km"],
                        hourly_cost_vnd=v["hourly_cost_vnd"],
                        operating_cost_per_km_vnd=v["operating_cost_per_km_vnd"],
                        current_status=v["current_status"],
                        current_lat=v["current_lat"],
                        current_lng=v["current_lng"],
                    )
                )

        cur_ords = (
            db.scalar(
                select(func.count(LogisticsOrder.id)).where(
                    LogisticsOrder.dataset_version_id == ver.id
                )
            )
            or 0
        )
        if cur_ords == 0:
            for o in c.get("orders") or []:
                t_ref = tenant_by_code.get(o.get("tenant_code") or "")
                db.add(
                    LogisticsOrder(
                        dataset_version_id=ver.id,
                        tenant_id=t_ref.id if t_ref else None,
                        destination_node=o["destination_node"],
                        customer_node_code=o["customer_node_code"],
                        order_value_vnd=o["order_value_vnd"],
                        deadline_hour=o["deadline_hour"],
                        sla_penalty_rate_vnd_per_hour=o["sla_penalty_rate_vnd_per_hour"],
                        priority=o["priority"],
                        delivery_lat=o["delivery_lat"],
                        delivery_lng=o["delivery_lng"],
                        time_window_start_hour=o["time_window_start_hour"],
                        time_window_end_hour=o["time_window_end_hour"],
                        order_status=o["order_status"],
                        weight_kg=o["weight_kg"],
                        volume_m3=o["volume_m3"],
                    )
                )

        for st in c.get("stations") or []:
            exists_st = db.scalars(
                select(EmergencyStation).where(
                    EmergencyStation.dataset_version_id == ver.id,
                    EmergencyStation.name == st["name"],
                )
            ).first()
            if not exists_st:
                db.add(
                    EmergencyStation(
                        dataset_version_id=ver.id,
                        name=st["name"],
                        lat=st["lat"],
                        lng=st["lng"],
                        tow_trucks_count=st["tow_trucks_count"],
                        mobile_pumps_count=st["mobile_pumps_count"],
                        response_teams_count=st["response_teams_count"],
                    )
                )

        sc_spec = c.get("scenario") or {}
        sc = db.scalars(
            select(Scenario).where(Scenario.dataset_version_id == ver.id)
        ).first()
        if not sc:
            sc = Scenario(
                dataset_version_id=ver.id,
                name=sc_spec.get("name", f"Kịch bản chuẩn {c['name']}"),
                rainfall_accum_3h_mm=float(sc_spec.get("rainfall_accum_3h_mm", 95.0)),
                peak_tide_level_m=float(sc_spec.get("peak_tide_level_m", 1.74)),
                mitigation_budget_cap_vnd=int(sc_spec.get("mitigation_budget_cap_vnd", 15000000)),
            )
            db.add(sc)
            db.flush()
            created_scenarios.append(sc)

    # Archive legacy 1-facility sample dataset so Cụm 1..5 lead the Command Dashboard dropdown
    for legacy_ds in db.scalars(
        select(Dataset).where(Dataset.name == "Bộ Dữ Liệu Mẫu Logistics Quận 7")
    ).all():
        legacy_ds.readiness_status = "ARCHIVED_SAMPLE"

    # Seed B2C / B2B2C memberships & welcome chat messages if missing
    t_nidec = tenant_by_code.get("ENT-NIDEC-KCX")
    t_lotte = tenant_by_code.get("ENT-LOTTE-COLD")
    seed_members = [
        ("0908345112", "Chị Nguyễn Thị Lan (Công nhân KCX)", "MOTORBIKE", "PLUS", 29000, 0, t_nidec.id if t_nidec else None),
        ("0914772890", "Tài xế Trần Minh Hoàng", "LIGHT_TRUCK", "PRO", 99000, 0, t_lotte.id if t_lotte else None),
        ("0909998888", "Anh Đặng Quốc Tuấn (Chủ showroom Q7)", "HOME_SHOP", "ULTRA", 249000, 2, None),
        ("0901234567", "Chị Lê Thu Hà (Ô tô cá nhân)", "CAR", "PRO", 99000, 0, None),
    ]
    for ph, mname, vsub, mtier, mfee, mvouch, msponsor in seed_members:
        if not db.scalar(select(ConsumerMembership).where(ConsumerMembership.phone_number == ph)):
            db.add(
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

    from app.services.business.tier_policy_engine import TierPolicyEngine

    for t in tenant_by_code.values():
        has_msg = db.scalar(
            select(func.count(PlatformMessage.id)).where(PlatformMessage.tenant_id == t.id)
        ) or 0
        if has_msg == 0:
            spec = TierPolicyEngine.get_enterprise_spec(t.subscription_tier)
            db.add(
                PlatformMessage(
                    channel_type="ENTERPRISE_SUPPORT",
                    tenant_id=t.id,
                    sender_role="AI_SYSTEM",
                    sender_name="FEC 3.0 Trợ lý AI & Chỉ Huy",
                    message_text=(
                        f"Chào mừng {t.company_name} ({spec['short_label']}). "
                        f"Hệ thống đang giám sát thời gian thực toàn bộ kho/xưởng và đội xe của đơn vị. "
                        f"Bạn có thể nhắn câu hỏi tiếng Việt (VD: 'Tình trạng ngập các kho hiện tại?') hoặc gửi yêu cầu trực tiếp tới Trung tâm Chỉ huy!"
                    ),
                )
            )

    db.commit()

    # Pre-execute primary Cluster 1 synchronously so default /dashboard & /enterprise are ready immediately;
    # warm remaining regional clusters (Cụm 2..5) asynchronously in background so /health responds fast on Render.
    from app.services.scenario_service import ScenarioService

    if created_scenarios:
        try:
            ScenarioService(db).execute_scenario(created_scenarios[0].id, preferred_provider="lightgbm")
        except Exception as exc:
            logger.warning(f"Initial Cluster 1 scenario execution skipped: {exc}")

        remaining_ids = [sc.id for sc in created_scenarios[1:]]
        from app.core.database import engine as primary_engine
        if remaining_ids and db.get_bind() is primary_engine:
            import threading
            from app.core.database import SessionLocal

            def _warm_remaining_clusters(sc_ids: List[str]) -> None:
                try:
                    with SessionLocal() as bg_db:
                        bg_svc = ScenarioService(bg_db)
                        for sid in sc_ids:
                            try:
                                bg_svc.execute_scenario(sid, preferred_provider="lightgbm")
                            except Exception as bg_exc:
                                logger.warning(f"Background cluster warmup skipped for {sid}: {bg_exc}")
                except Exception as outer_exc:
                    logger.warning(f"Background cluster warmup session skipped: {outer_exc}")

            threading.Thread(target=_warm_remaining_clusters, args=(remaining_ids,), daemon=True).start()

    logger.info("5-cluster OSM GIS bootstrap completed successfully.")
    return True
