# -*- coding: utf-8 -*-
"""
Rescue Pricing & Counter-Cyclical Commission Engine (FEC 3.0 Mechanism Design Core).

Implements the 3 Nobel-grade Platform Economics rules:
1. Ethical Firewall: CITIZEN_RESCUE is strictly 0 VND to citizen, 0% platform commission,
   funded by 350,000 VND CSR payout per mission (2% B2B revenue pool).
2. Counter-Cyclical Take-Rate: Instead of surge-gouging flood victims, FEC lowers its own
   platform commission as flood depth rises (15% -> 12% -> 8% at >=50cm Red Alert) so
   92% of Gross Fare goes directly to Rescue Partners to maximize supply mobilization.
3. Dual-Ledger VIP Clearing: Rescuer payout is always computed on Gross Reference Fare,
   while VIP discounts/vouchers (PLUS/PRO/ULTRA) are absorbed by FEC's Subscription Pool.
"""

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import (
    ConsumerMembership,
    EmergencyStation,
    EnterpriseTenant,
    SosIncident,
)
from app.schemas.business import RescueQuoteRequest, RescueQuoteResponse
from app.schemas.sos import SosIncidentCategory, SosUnitType
from app.services.business.tier_policy_engine import (
    CONSUMER_TIER_SPECS,
    ENTERPRISE_TIER_SPECS,
    TierPolicyEngine,
)
from app.services.rescue.sos_rescue_service import UNIT_LABELS_VI, SosRescueService
from app.services.road_network.flood_aware_router import FloodAwareRoadGraph


BASE_FARES_VND: Dict[str, int] = {
    "MOTORBIKE": 350000,
    "CAR": 900000,
    "CAR_OR_TRUCK": 1200000,
    "LIGHT_TRUCK": 1800000,
    "HOME_SHOP": 1200000,
    "FACTORY_B2B": 3800000,
}


class RescuePricingEngine:
    """Computes real-time OSM-grounded rescue quotes and aggregates Platform Revenue Ledgers."""

    def __init__(self, db: Session):
        self.db = db
        self.sos_service = SosRescueService(db)

    @staticmethod
    def compute_depth_hazard_surcharge(depth_cm: float) -> int:
        if depth_cm <= 25.0:
            return 0
        if depth_cm <= 45.0:
            return 250000
        return 550000

    @staticmethod
    def compute_counter_cyclical_take_rate(unit_type: str, eff_depth_cm: float, is_life_sos: bool) -> Tuple[float, str]:
        if is_life_sos:
            return 0.0, "HUMANITARIAN_ZERO_FEE"
        if eff_depth_cm >= 50.0:
            return 8.0, "RED_ALERT_RELIEF_8PCT"
        if eff_depth_cm >= 35.0:
            if unit_type == SosUnitType.MOBILE_PUMP.value:
                return 10.0, "SEVERE_FLOOD_PUMP_10PCT"
            return 12.0, "SEVERE_FLOOD_TOW_12PCT"
        if unit_type == SosUnitType.MOBILE_PUMP.value:
            return 12.0, "STANDARD_B2B_PUMP_12PCT"
        return 15.0, "STANDARD_RESCUE_15PCT"

    def resolve_effective_tier(
        self,
        requester_tier: Optional[str],
        requester_phone: Optional[str],
        tenant_id: Optional[str],
    ) -> Tuple[str, Dict[str, Any], Optional[ConsumerMembership], Optional[EnterpriseTenant]]:
        if tenant_id:
            tenant = self.db.get(EnterpriseTenant, tenant_id)
            if tenant:
                t_code = tenant.subscription_tier
                spec = TierPolicyEngine.get_enterprise_spec(t_code)
                return t_code, spec, None, tenant

        mem: Optional[ConsumerMembership] = None
        if requester_phone:
            mem = self.db.scalar(
                select(ConsumerMembership).where(ConsumerMembership.phone_number == requester_phone.strip())
            )

        explicit_code = (requester_tier or "").strip().upper()
        if explicit_code in ENTERPRISE_TIER_SPECS:
            return explicit_code, ENTERPRISE_TIER_SPECS[explicit_code], mem, None
        if explicit_code in CONSUMER_TIER_SPECS:
            return explicit_code, CONSUMER_TIER_SPECS[explicit_code], mem, None
        if mem and mem.tier in CONSUMER_TIER_SPECS:
            return mem.tier, CONSUMER_TIER_SPECS[mem.tier], mem, None

        return "FREE", CONSUMER_TIER_SPECS["FREE"], mem, None

    def calculate_quote(self, req: RescueQuoteRequest) -> RescueQuoteResponse:
        ver_id = self.sos_service.resolve_dataset_version_id(req.dataset_version_id, req.lat, req.lng)
        segments, seg_depths = self.sos_service.build_flood_context(ver_id)
        pred_depth = self.sos_service.interpolate_local_depth_cm(req.lat, req.lng, segments, seg_depths)
        eff_depth = round(max(float(req.reported_depth_cm or 0.0), float(pred_depth or 0.0)), 1)

        cat = (req.incident_category or SosIncidentCategory.FLEET_STALL.value).strip().upper()
        if cat not in (
            SosIncidentCategory.CITIZEN_RESCUE.value,
            SosIncidentCategory.FLEET_STALL.value,
            SosIncidentCategory.FLOOD_HAZARD.value,
        ):
            cat = SosIncidentCategory.FLEET_STALL.value

        unit_type = self.sos_service.select_default_unit_type(cat)
        stations, cap_map = self.sos_service.get_cluster_stations_with_capacity(ver_id)
        graph = FloodAwareRoadGraph(segments, seg_depths) if segments else None

        best_st, dist_km, eta_min, poly, streets = self.sos_service.find_best_station_for_incident(
            dst_lat=req.lat,
            dst_lng=req.lng,
            unit_type=unit_type,
            stations=stations,
            cap_map=cap_map,
            graph=graph,
        )
        dist_km = round(max(0.5, float(dist_km or 2.2)), 2)
        eta_min = round(max(3.0, float(eta_min or 7.5)), 1)

        tier_code, spec, mem, tenant = self.resolve_effective_tier(
            req.requester_tier, req.requester_phone, req.tenant_id
        )
        is_b2b = tier_code.startswith("ENT_") or bool(tenant)
        is_life_sos = cat == SosIncidentCategory.CITIZEN_RESCUE.value

        if is_life_sos:
            csr_payout = 350000
            return RescueQuoteResponse(
                incident_category=cat,
                unit_type=unit_type,
                unit_label_vi=UNIT_LABELS_VI.get(unit_type, "Đội phản ứng nhanh"),
                requester_tier=tier_code,
                tier_badge_label="ƯU TIÊN SINH MẠNG TỐI CAO #1",
                recommended_station_id=best_st.id if best_st else None,
                recommended_station_name=best_st.name if best_st else "Trạm Cứu Hộ Khu Vực",
                station_kind=getattr(best_st, "station_kind", "PUBLIC_PARTNER") if best_st else "PUBLIC_PARTNER",
                distance_km=dist_km,
                eta_minutes=eta_min,
                effective_depth_cm=eff_depth,
                route_street_summary=streets or "Lộ trình ưu tiên cứu nạn khẩn cấp",
                route_polyline=poly,
                base_fare_vnd=0,
                distance_fare_vnd=0,
                depth_hazard_surcharge_vnd=0,
                surge_waived_by_tier=True,
                gross_reference_fare_vnd=0,
                tier_discount_vnd=0,
                voucher_applied=False,
                final_user_price_vnd=0,
                platform_take_rate_pct=0.0,
                platform_commission_vnd=0,
                rescuer_payout_vnd=csr_payout,
                csr_subsidy_vnd=csr_payout,
                priority_bonus_weight=100000,
                lexicographic_life_shield=True,
                pricing_regime="HUMANITARIAN_ZERO_FEE",
                economic_explanation_vi=(
                    "Tường lửa Đạo đức FEC: Cứu hộ con người miễn phí 100% (0% hoa hồng). "
                    "Đội xuồng nhận 350.000đ trợ giá nhiên liệu từ Quỹ CSR (trích 2% doanh thu B2B)."
                ),
            )

        # Commercial Asset / Vehicle / Pump Pricing
        subtype = (req.vehicle_subtype or ("FACTORY_B2B" if is_b2b else "CAR")).strip().upper()
        if unit_type == SosUnitType.MOBILE_PUMP.value and subtype not in ("HOME_SHOP", "FACTORY_B2B"):
            subtype = "FACTORY_B2B" if is_b2b else "HOME_SHOP"

        base_fare = BASE_FARES_VND.get(subtype, 900000)
        per_km = 40000 if unit_type == SosUnitType.MOBILE_PUMP.value else 35000
        distance_fare = int(round(dist_km * per_km))
        raw_surge = self.compute_depth_hazard_surcharge(eff_depth)

        waive_surge = bool(spec.get("waive_depth_surge", True if is_b2b else False))
        effective_surge_for_user = 0 if waive_surge else raw_surge
        # Reference Gross Fare always includes physical hazard value so Rescuers are compensated fairly
        gross_ref_fare = base_fare + distance_fare + raw_surge

        discount_rate = float(spec.get("b2b_rescue_discount_rate" if is_b2b else "discount_rate", 0.0))
        priority_delta = int(spec.get("priority_delta", 0))
        badge_label = str(spec.get("short_label") or spec.get("badge") or tier_code)

        # Check free voucher eligibility (< 10km for B2C ULTRA, or B2B ENT_ULTRA industrial voucher)
        vouchers_avail = 0
        if tenant is not None:
            vouchers_avail = int(tenant.b2b_vouchers_remaining or 0)
        elif mem is not None:
            vouchers_avail = int(mem.vouchers_remaining or 0)
        elif tier_code == "ULTRA":
            vouchers_avail = 2
        elif tier_code == "ENT_ULTRA":
            vouchers_avail = 2

        voucher_applied = False
        if vouchers_avail > 0 and (dist_km <= 12.0 or is_b2b):
            voucher_applied = True
            final_user_price = 0
            tier_discount = gross_ref_fare
        else:
            user_subtotal = base_fare + distance_fare + effective_surge_for_user
            rate_discount = int(round((base_fare + distance_fare) * discount_rate))
            surge_saved = raw_surge - effective_surge_for_user
            tier_discount = rate_discount + surge_saved
            final_user_price = max(0, user_subtotal - rate_discount)

        take_rate_pct, regime = self.compute_counter_cyclical_take_rate(unit_type, eff_depth, is_life_sos=False)
        platform_commission = int(round(gross_ref_fare * (take_rate_pct / 100.0)))
        rescuer_payout = gross_ref_fare - platform_commission

        if regime == "RED_ALERT_RELIEF_8PCT":
            expl = (
                f"Ngập sâu nguy cấp ({eff_depth}cm ≥ 50cm): Kích hoạt Hoa hồng Nghịch chu kỳ — "
                f"FEC tự động hạ phí sàn xuống 8% để chuyển 92% ({rescuer_payout:,}đ) cho đội cứu hộ xuất kích!"
            )
        else:
            expl = (
                f"Định giá chuẩn OSM ({dist_km}km • {eta_min} phút). Trung tâm cứu hộ thực nhận "
                f"{rescuer_payout:,}đ ({100.0 - take_rate_pct:.0f}%), phí nền tảng FEC {platform_commission:,}đ ({take_rate_pct:.0f}%)."
            )

        return RescueQuoteResponse(
            incident_category=cat,
            unit_type=unit_type,
            unit_label_vi=UNIT_LABELS_VI.get(unit_type, "Phương tiện cứu hộ"),
            requester_tier=tier_code,
            tier_badge_label=badge_label,
            recommended_station_id=best_st.id if best_st else None,
            recommended_station_name=best_st.name if best_st else "Trạm Cứu Hộ Đối Tác",
            station_kind=getattr(best_st, "station_kind", "PUBLIC_PARTNER") if best_st else "PUBLIC_PARTNER",
            distance_km=dist_km,
            eta_minutes=eta_min,
            effective_depth_cm=eff_depth,
            route_street_summary=streets or "Lộ trình OSM né ngập an toàn",
            route_polyline=poly,
            base_fare_vnd=base_fare,
            distance_fare_vnd=distance_fare,
            depth_hazard_surcharge_vnd=raw_surge,
            surge_waived_by_tier=waive_surge and raw_surge > 0,
            gross_reference_fare_vnd=gross_ref_fare,
            tier_discount_vnd=tier_discount,
            voucher_applied=voucher_applied,
            final_user_price_vnd=final_user_price,
            platform_take_rate_pct=take_rate_pct,
            platform_commission_vnd=platform_commission,
            rescuer_payout_vnd=rescuer_payout,
            csr_subsidy_vnd=0,
            priority_bonus_weight=priority_delta,
            lexicographic_life_shield=False,
            pricing_regime=regime,
            economic_explanation_vi=expl,
        )

    def get_platform_revenue_ledger(self, dataset_version_id: Optional[str] = None) -> Dict[str, Any]:
        """Compute live Tri-Sided Platform Unit Economics & Commission Ledger for /dashboard."""
        tenants = list(self.db.scalars(select(EnterpriseTenant)).all())
        memberships = list(self.db.scalars(select(ConsumerMembership)).all())

        stmt = select(SosIncident).order_by(SosIncident.created_at.desc())
        if dataset_version_id:
            stmt = stmt.where(SosIncident.dataset_version_id == dataset_version_id)
        incidents = list(self.db.scalars(stmt).all())
        if not incidents and dataset_version_id:
            incidents = list(self.db.scalars(select(SosIncident).order_by(SosIncident.created_at.desc())).all())

        stations = {s.id: s for s in self.db.scalars(select(EmergencyStation)).all()}

        b2b_mrr_vnd = sum(int(t.monthly_fee_vnd or 0) for t in tenants)
        b2c_paid_members = [m for m in memberships if m.tier != "FREE"]
        b2c_mrr_vnd = sum(int(m.monthly_fee_vnd or 0) for m in b2c_paid_members)
        csr_pool_monthly_vnd = int(round(b2b_mrr_vnd * 0.02))  # 2% B2B revenue dedicated to humanitarian SOS

        total_gmv_vnd = 0
        total_commission_vnd = 0
        total_rescuer_payout_vnd = 0
        total_csr_disbursed_vnd = 0
        total_vip_subsidy_vnd = 0
        commercial_missions = 0
        humanitarian_missions = 0
        red_alert_relief_missions = 0

        recent_ledger_rows: List[Dict[str, Any]] = []
        for inc in incidents:
            gross = int(inc.gross_reference_fare_vnd or 0)
            comm = int(inc.platform_commission_vnd or 0)
            payout = int(inc.rescuer_payout_vnd or 0)
            csr = int(inc.csr_subsidy_vnd or 0)
            disc = int(inc.tier_discount_vnd or 0)
            user_paid = int(inc.final_user_price_vnd or 0)
            regime = inc.pricing_regime or "HUMANITARIAN_ZERO_FEE"

            if inc.incident_category == SosIncidentCategory.CITIZEN_RESCUE.value:
                humanitarian_missions += 1
                total_csr_disbursed_vnd += csr
                total_rescuer_payout_vnd += payout
            else:
                commercial_missions += 1
                total_gmv_vnd += gross
                total_commission_vnd += comm
                total_rescuer_payout_vnd += payout
                total_vip_subsidy_vnd += disc
                if regime == "RED_ALERT_RELIEF_8PCT":
                    red_alert_relief_missions += 1

            st_obj = stations.get(inc.assigned_station_id or inc.suggested_station_id or "")
            recent_ledger_rows.append(
                {
                    "incident_code": inc.incident_code,
                    "category": inc.incident_category,
                    "status": inc.status,
                    "requester_name": inc.reporter_name,
                    "requester_tier": inc.requester_tier or "FREE",
                    "station_name": st_obj.name if st_obj else "Đang ghép trạm",
                    "station_kind": getattr(st_obj, "station_kind", "PUBLIC_PARTNER") if st_obj else "PUBLIC_PARTNER",
                    "effective_depth_cm": round(max(float(inc.reported_depth_cm or 0.0), float(inc.predicted_depth_cm or 0.0)), 1),
                    "gross_reference_fare_vnd": gross,
                    "tier_discount_vnd": disc,
                    "final_user_price_vnd": user_paid,
                    "platform_take_rate_pct": float(inc.platform_take_rate_pct or 0.0),
                    "platform_commission_vnd": comm,
                    "rescuer_payout_vnd": payout,
                    "csr_subsidy_vnd": csr,
                    "pricing_regime": regime,
                    "created_at": inc.created_at.isoformat() if inc.created_at else "",
                }
            )

        blended_take_rate = round((total_commission_vnd / float(total_gmv_vnd)) * 100.0, 2) if total_gmv_vnd > 0 else 13.5
        mutual_aid_total_earned = sum(int(t.mutual_aid_earned_vnd or 0) for t in tenants)
        total_monthly_platform_rev = b2b_mrr_vnd + b2c_mrr_vnd + total_commission_vnd

        return {
            "status": "SUCCESS",
            "kpis": {
                "b2b_active_tenants": len(tenants),
                "b2b_mrr_vnd": b2b_mrr_vnd,
                "b2b_arr_vnd": b2b_mrr_vnd * 12,
                "b2c_paid_subscribers": len(b2c_paid_members),
                "b2c_mrr_vnd": b2c_mrr_vnd,
                "rescue_gmv_vnd": total_gmv_vnd,
                "platform_commission_revenue_vnd": total_commission_vnd,
                "rescuer_partner_payout_vnd": total_rescuer_payout_vnd,
                "blended_take_rate_pct": blended_take_rate,
                "csr_pool_monthly_budget_vnd": csr_pool_monthly_vnd,
                "csr_humanitarian_disbursed_vnd": total_csr_disbursed_vnd,
                "vip_subscription_subsidy_vnd": total_vip_subsidy_vnd,
                "mutual_aid_b2b_earned_vnd": mutual_aid_total_earned,
                "total_monthly_revenue_run_rate_vnd": total_monthly_platform_rev,
                "commercial_missions_count": commercial_missions,
                "humanitarian_missions_count": humanitarian_missions,
                "red_alert_relief_missions_count": red_alert_relief_missions,
            },
            "tier_breakdown": {
                "ENT_PLUS": sum(1 for t in tenants if t.subscription_tier == "ENT_PLUS"),
                "ENT_PRO": sum(1 for t in tenants if t.subscription_tier == "ENT_PRO"),
                "ENT_ULTRA": sum(1 for t in tenants if t.subscription_tier == "ENT_ULTRA"),
                "B2C_PLUS": sum(1 for m in memberships if m.tier == "PLUS"),
                "B2C_PRO": sum(1 for m in memberships if m.tier == "PRO"),
                "B2C_ULTRA": sum(1 for m in memberships if m.tier == "ULTRA"),
            },
            "transactions": recent_ledger_rows[:25],
        }
