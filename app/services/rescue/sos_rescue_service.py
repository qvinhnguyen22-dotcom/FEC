# -*- coding: utf-8 -*-
"""F08 AI Rescue Engine: Triage, LightGBM Flood Sensor Fusion, OSM Safe Routing & OR-Tools MILP Assignment."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional, Tuple
import uuid

from ortools.linear_solver import pywraplp
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.schema import (
    AuditLog,
    Dataset,
    DatasetVersion,
    EmergencyStation,
    Facility,
    FleetVehicle,
    RoadSegment,
    Scenario,
    SosIncident,
)
from app.schemas.flood import ForecastRequest
from app.schemas.sos import (
    SosAiAssignmentSuggestion,
    SosAiPlanResponse,
    SosDashboardResponse,
    SosDispatchConfirmRequest,
    SosIncidentCategory,
    SosIncidentItem,
    SosJsonCreateRequest,
    SosSeverity,
    SosStatus,
    SosUnitType,
    StationCapacityItem,
)
from app.services.flood_intelligence.hydrology_utils import haversine_km
from app.services.flood_intelligence.prediction_manager import FloodPredictionManager
from app.services.road_network.flood_aware_router import FloodAwareRoadGraph


VULNERABLE_KEYWORDS = (
    "trẻ em", "em bé", "cháu nhỏ", "sơ sinh", "người già", "cụ già", "người cao tuổi",
    "bà bầu", "thai phụ", "bệnh nhân", "cấp cứu", "ngất", "khó thở", "chập điện",
    "rò điện", "nước dâng nhanh", "lật thuyền", "mắc kẹt", "kêu cứu",
)

ECONOMIC_CARGO_KEYWORDS = (
    "thủy kích", "chết máy", "xe tải", "container", "hàng y tế", "vaccine",
    "đông lạnh", "linh kiện", "điện tử", "vỡ đê", "tràn kho", "ngập kho",
)

UNIT_WADING_LIMIT_CM = {
    SosUnitType.RESPONSE_TEAM.value: 68.0,  # Xuồng hơi / Xe cứu hộ gầm cao chuyên dụng
    SosUnitType.TOW_TRUCK.value: 55.0,      # Xe cẩu kéo cứu hộ tải nặng
    SosUnitType.MOBILE_PUMP.value: 55.0,    # Tổ xe bơm lưu động công suất lớn
}

UNIT_LABELS_VI = {
    SosUnitType.RESPONSE_TEAM.value: "Đội phản ứng nhanh & Xuồng cứu hộ",
    SosUnitType.TOW_TRUCK.value: "Xe cẩu kéo cứu hộ hàng hóa",
    SosUnitType.MOBILE_PUMP.value: "Tổ máy bơm ứng cứu lưu động",
}


class SosRescueService:
    """Core service for F08 Field SOS & AI Rescue Command."""

    def __init__(self, db: Session):
        self.db = db
        self.pred_mgr = FloodPredictionManager()

    # ------------------------------------------------------------------
    # 1. CLUSTER & HYDROLOGY CONTEXT RESOLUTION
    # ------------------------------------------------------------------
    def resolve_dataset_version_id(
        self,
        explicit_version_id: Optional[str],
        lat: Optional[float] = None,
        lng: Optional[float] = None,
    ) -> Optional[str]:
        """Resolve dataset_version_id explicitly or by nearest geographic cluster centroid."""
        if explicit_version_id:
            ver = self.db.get(DatasetVersion, explicit_version_id)
            if ver:
                return ver.id

        ready_versions = list(
            self.db.scalars(
                select(DatasetVersion)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .where(
                    Dataset.readiness_status == "READY",
                    DatasetVersion.version_no == Dataset.current_version_no,
                )
            ).all()
        )
        if not ready_versions:
            ready_versions = list(self.db.scalars(select(DatasetVersion)).all())
        if not ready_versions:
            return None

        if lat is None or lng is None:
            return ready_versions[0].id

        best_ver_id = ready_versions[0].id
        best_dist = 999999.0
        for ver in ready_versions:
            facs = self.db.scalars(
                select(Facility).where(Facility.dataset_version_id == ver.id)
            ).all()
            if not facs:
                continue
            avg_lat = sum(f.lat for f in facs) / len(facs)
            avg_lng = sum(f.lng for f in facs) / len(facs)
            d = haversine_km(lat, lng, avg_lat, avg_lng)
            if d < best_dist:
                best_dist = d
                best_ver_id = ver.id
        return best_ver_id

    def get_active_scenario(
        self,
        dataset_version_id: Optional[str],
        scenario_id: Optional[str] = None,
    ) -> Optional[Scenario]:
        if scenario_id:
            sc = self.db.get(Scenario, scenario_id)
            if sc:
                return sc
        if dataset_version_id:
            sc = self.db.scalars(
                select(Scenario)
                .where(Scenario.dataset_version_id == dataset_version_id)
                .order_by(Scenario.created_at.desc())
            ).first()
            if sc:
                return sc
        return self.db.scalars(select(Scenario).order_by(Scenario.created_at.desc())).first()

    def build_flood_context(
        self,
        dataset_version_id: Optional[str],
        scenario_id: Optional[str] = None,
    ) -> Tuple[List[RoadSegment], Dict[str, float]]:
        """Load cluster OSM road segments and their LightGBM predicted flood depths (cm)."""
        if dataset_version_id:
            segments = list(
                self.db.scalars(
                    select(RoadSegment).where(RoadSegment.dataset_version_id == dataset_version_id)
                ).all()
            )
        else:
            segments = []
        if not segments:
            segments = list(self.db.scalars(select(RoadSegment)).all())

        sc = self.get_active_scenario(dataset_version_id, scenario_id)
        rain_mm = float(sc.rainfall_accum_3h_mm) if sc else 95.0
        tide_m = float(sc.peak_tide_level_m) if sc else 1.72

        seg_depths: Dict[str, float] = {}
        if segments:
            try:
                nowcast = self.pred_mgr.execute_nowcast(
                    ForecastRequest(
                        scenario_id=None,
                        dataset_version_id=dataset_version_id,
                        rainfall_accum_3h_mm=rain_mm,
                        peak_tide_level_m=tide_m,
                        horizons_min=[90],
                        provider_name="lightgbm",
                    ),
                    self.db,
                )
                for p in nowcast.predictions:
                    if p.horizon_min == 90:
                        seg_depths[p.segment_id] = float(p.predicted_depth_cm)
            except Exception:
                pass
        return segments, seg_depths

    @staticmethod
    def interpolate_local_depth_cm(
        lat: float,
        lng: float,
        segments: List[RoadSegment],
        seg_depths: Dict[str, float],
    ) -> float:
        """Find nearest road segment's LightGBM flood depth at (lat, lng)."""
        best_dist = 999999.0
        best_depth = 0.0
        for seg in segments:
            if not seg.geom:
                continue
            try:
                geom = json.loads(seg.geom)
                coords = geom.get("coordinates", []) if isinstance(geom, dict) else geom
                if not coords:
                    continue
                mid = coords[len(coords) // 2]
                slng, slat = float(mid[0]), float(mid[1])
                d = haversine_km(lat, lng, slat, slng)
                if d < best_dist:
                    best_dist = d
                    best_depth = float(seg_depths.get(seg.id, 0.0))
            except Exception:
                continue
        return round(best_depth, 1) if best_dist <= 5.0 else 0.0

    # ------------------------------------------------------------------
    # 2. AI SEVERITY TRIAGE & UNIT CLASSIFICATION
    # ------------------------------------------------------------------
    @staticmethod
    def select_default_unit_type(category: str) -> str:
        if category == SosIncidentCategory.FLEET_STALL.value:
            return SosUnitType.TOW_TRUCK.value
        if category == SosIncidentCategory.FLOOD_HAZARD.value:
            return SosUnitType.MOBILE_PUMP.value
        return SosUnitType.RESPONSE_TEAM.value

    @classmethod
    def evaluate_ai_triage(
        cls,
        category: str,
        people_count: int,
        has_vulnerable: bool,
        reported_depth_cm: float,
        predicted_depth_cm: float,
        description: str,
    ) -> Tuple[int, str, str, bool]:
        """Compute deterministic explainable AI Triage score (0-100), severity, and note."""
        desc_lower = (description or "").lower()
        detected_vuln = has_vulnerable or any(k in desc_lower for k in VULNERABLE_KEYWORDS)
        detected_cargo = any(k in desc_lower for k in ECONOMIC_CARGO_KEYWORDS)
        eff_depth = max(float(reported_depth_cm or 0.0), float(predicted_depth_cm or 0.0))

        reasons: List[str] = []
        if category == SosIncidentCategory.CITIZEN_RESCUE.value:
            score = 44
            reasons.append("Ứng cứu con người (Ưu tiên nhân mạng #1)")
        elif category == SosIncidentCategory.FLEET_STALL.value:
            score = 36
            reasons.append("Cứu hộ xe hàng chuỗi cung ứng (Bảo vệ TEEL)")
        else:
            score = 26
            reasons.append("Cảnh báo điểm ngập / vật cản hành lang")

        if people_count > 0:
            score += min(18, int(people_count) * 5)
            if people_count >= 2:
                reasons.append(f"{people_count} người tại hiện trường")

        if detected_vuln:
            score += 22
            reasons.append("Có trẻ em / người yếu thế / nguy cơ sinh mạng")

        if detected_cargo:
            score += 10
            reasons.append("Nguy cơ tổn thất hàng hóa / thủy kích cao")

        if eff_depth >= 50.0:
            score += 18
            reasons.append(f"Ngập nguy cấp {eff_depth:.1f} cm")
        elif eff_depth >= 35.0:
            score += 12
            reasons.append(f"Ngập sâu {eff_depth:.1f} cm")
        elif eff_depth >= 20.0:
            score += 6
            reasons.append(f"Mực nước {eff_depth:.1f} cm")

        score = max(15, min(99, int(round(score))))
        if score >= 72 or (detected_vuln and category == SosIncidentCategory.CITIZEN_RESCUE.value):
            score = max(score, 75)
            sev = SosSeverity.CRITICAL.value
            sev_vi = "NGUY CẤP"
        elif score >= 48:
            sev = SosSeverity.HIGH.value
            sev_vi = "KHẨN CẤP CAO"
        else:
            sev = SosSeverity.MEDIUM.value
            sev_vi = "TRUNG BÌNH"

        unit_type = cls.select_default_unit_type(category)
        note = f"[AI Triage {score}/100 • {sev_vi}] " + " • ".join(reasons) + f" → Đề xuất: {UNIT_LABELS_VI[unit_type]}."
        return score, sev, note, detected_vuln

    # ------------------------------------------------------------------
    # 3. STATION CAPACITY & FLOOD-AWARE OSM RESCUE ROUTING
    # ------------------------------------------------------------------
    def get_cluster_stations_with_capacity(
        self,
        dataset_version_id: Optional[str],
    ) -> Tuple[List[EmergencyStation], Dict[str, StationCapacityItem]]:
        """Load cluster emergency stations and compute live available capacities from DISPATCHED SOS rows."""
        stations = []
        if dataset_version_id:
            stations = list(
                self.db.scalars(
                    select(EmergencyStation).where(EmergencyStation.dataset_version_id == dataset_version_id)
                ).all()
            )
        if not stations:
            stations = list(self.db.scalars(select(EmergencyStation)).all())

        active_dispatched = list(
            self.db.scalars(
                select(SosIncident).where(SosIncident.status == SosStatus.DISPATCHED.value)
            ).all()
        )
        busy_counts: Dict[Tuple[str, str], int] = {}
        for inc in active_dispatched:
            if inc.assigned_station_id:
                key = (inc.assigned_station_id, inc.assigned_unit_type)
                busy_counts[key] = busy_counts.get(key, 0) + 1

        cap_map: Dict[str, StationCapacityItem] = {}
        for st in stations:
            rt_busy = busy_counts.get((st.id, SosUnitType.RESPONSE_TEAM.value), 0)
            tt_busy = busy_counts.get((st.id, SosUnitType.TOW_TRUCK.value), 0)
            mp_busy = busy_counts.get((st.id, SosUnitType.MOBILE_PUMP.value), 0)
            cap_map[st.id] = StationCapacityItem(
                station_id=st.id,
                name=st.name,
                lat=st.lat,
                lng=st.lng,
                response_teams_total=st.response_teams_count,
                response_teams_busy=rt_busy,
                response_teams_available=max(0, st.response_teams_count - rt_busy),
                tow_trucks_total=st.tow_trucks_count,
                tow_trucks_busy=tt_busy,
                tow_trucks_available=max(0, st.tow_trucks_count - tt_busy),
                mobile_pumps_total=st.mobile_pumps_count,
                mobile_pumps_busy=mp_busy,
                mobile_pumps_available=max(0, st.mobile_pumps_count - mp_busy),
            )
        return stations, cap_map

    @staticmethod
    def available_units_for_type(cap: StationCapacityItem, unit_type: str) -> int:
        if unit_type == SosUnitType.TOW_TRUCK.value:
            return cap.tow_trucks_available
        if unit_type == SosUnitType.MOBILE_PUMP.value:
            return cap.mobile_pumps_available
        return cap.response_teams_available

    @staticmethod
    def compute_station_to_sos_route(
        station: EmergencyStation,
        dst_lat: float,
        dst_lng: float,
        unit_type: str,
        graph: Optional[FloodAwareRoadGraph],
    ) -> Tuple[float, float, List[List[float]], str]:
        """Compute flood-aware OSM route from `station` to `(dst_lat, dst_lng)`."""
        wading_cm = UNIT_WADING_LIMIT_CM.get(unit_type, 60.0)
        if graph and graph.edge_count >= 3:
            s_node, s_snap = graph.snap_point(station.lat, station.lng)
            e_node, e_snap = graph.snap_point(dst_lat, dst_lng)
            if s_node and e_node and s_snap <= 6.0 and e_snap <= 6.0:
                dist_cost, prev = graph.single_source_dijkstra(
                    start_node=s_node,
                    vehicle_wading_cm=wading_cm,
                )
                leg = graph.reconstruct_leg(
                    src_latlng=(station.lat, station.lng),
                    dst_latlng=(dst_lat, dst_lng),
                    start_node=s_node,
                    end_node=e_node,
                    snap_start_km=s_snap,
                    snap_end_km=e_snap,
                    dist_cost=dist_cost,
                    prev=prev,
                    vehicle_wading_cm=wading_cm,
                    include_geometry=True,
                )
                if leg.reachable and leg.distance_km < 200.0:
                    streets = " → ".join(leg.street_names[:4]) if leg.street_names else "Lộ trình OSM né ngập"
                    return (
                        round(max(0.2, leg.distance_km), 2),
                        round(max(2.0, leg.duration_min), 1),
                        leg.polyline_latlng,
                        streets,
                    )

        # Graceful fallback if off-graph
        dist_km = round(max(0.25, haversine_km(station.lat, station.lng, dst_lat, dst_lng) * 1.28), 2)
        eta_min = round(max(2.5, (dist_km / 30.0) * 60.0), 1)
        poly = [[round(station.lat, 6), round(station.lng, 6)], [round(dst_lat, 6), round(dst_lng, 6)]]
        return dist_km, eta_min, poly, "Tuyến tiếp cận khẩn cấp trực tiếp"

    def find_best_station_for_incident(
        self,
        dst_lat: float,
        dst_lng: float,
        unit_type: str,
        stations: List[EmergencyStation],
        cap_map: Dict[str, StationCapacityItem],
        graph: Optional[FloodAwareRoadGraph],
    ) -> Tuple[Optional[EmergencyStation], float, float, List[List[float]], str]:
        """Select fastest available station (or nearest station if all busy)."""
        if not stations:
            return None, 0.0, 0.0, [], ""

        avail_stations = [
            s for s in stations
            if self.available_units_for_type(cap_map[s.id], unit_type) > 0
        ]
        pool = avail_stations if avail_stations else stations

        best_st = pool[0]
        best_eta = 999999.0
        best_dist = 0.0
        best_poly: List[List[float]] = []
        best_streets = ""

        for st in pool:
            dist_km, eta_min, poly, streets = self.compute_station_to_sos_route(
                station=st,
                dst_lat=dst_lat,
                dst_lng=dst_lng,
                unit_type=unit_type,
                graph=graph,
            )
            if eta_min < best_eta:
                best_eta = eta_min
                best_st = st
                best_dist = dist_km
                best_poly = poly
                best_streets = streets

        return best_st, best_dist, best_eta, best_poly, best_streets

    # ------------------------------------------------------------------
    # 4. CREATE, DISPATCH, RESOLVE & OR-TOOLS MULTI-INCIDENT PLANNER
    # ------------------------------------------------------------------
    def _next_incident_code(self) -> str:
        total = self.db.scalar(select(func.count(SosIncident.id))) or 0
        for offset in range(1, 500):
            code = f"SOS-{total + offset:03d}"
            exists = self.db.scalar(select(SosIncident.id).where(SosIncident.incident_code == code))
            if not exists:
                return code
        return f"SOS-{uuid.uuid4().hex[:6].upper()}"

    def create_sos_report(self, req: SosJsonCreateRequest) -> SosIncidentItem:
        ver_id = self.resolve_dataset_version_id(req.dataset_version_id, req.lat, req.lng)
        segments, seg_depths = self.build_flood_context(ver_id)
        pred_depth = self.interpolate_local_depth_cm(req.lat, req.lng, segments, seg_depths)

        score, sev, triage_note, vuln_detected = self.evaluate_ai_triage(
            category=req.incident_category.value,
            people_count=req.people_count,
            has_vulnerable=req.has_vulnerable,
            reported_depth_cm=req.reported_depth_cm,
            predicted_depth_cm=pred_depth,
            description=req.description or "",
        )
        unit_type = self.select_default_unit_type(req.incident_category.value)
        stations, cap_map = self.get_cluster_stations_with_capacity(ver_id)
        graph = FloodAwareRoadGraph(segments, seg_depths) if segments else None

        best_st, dist_km, eta_min, poly, streets = self.find_best_station_for_incident(
            dst_lat=req.lat,
            dst_lng=req.lng,
            unit_type=unit_type,
            stations=stations,
            cap_map=cap_map,
            graph=graph,
        )

        # Compute FEC 3.0 Rescue Marketplace Quote & Counter-Cyclical Commission Split
        from app.models.schema import ConsumerMembership, EnterpriseTenant
        from app.schemas.business import RescueQuoteRequest
        from app.services.business.rescue_pricing_engine import RescuePricingEngine

        pricing_engine = RescuePricingEngine(self.db)
        quote = pricing_engine.calculate_quote(
            RescueQuoteRequest(
                lat=req.lat,
                lng=req.lng,
                incident_category=req.incident_category.value,
                vehicle_subtype=req.vehicle_subtype or "CAR_OR_TRUCK",
                reported_depth_cm=req.reported_depth_cm,
                requester_phone=req.reporter_phone,
                requester_tier=req.requester_tier,
                tenant_id=req.tenant_id,
                dataset_version_id=ver_id,
            )
        )

        # Consume 1 free voucher if voucher was applied
        if quote.voucher_applied:
            if req.tenant_id:
                t_obj = self.db.get(EnterpriseTenant, req.tenant_id)
                if t_obj and (t_obj.b2b_vouchers_remaining or 0) > 0:
                    t_obj.b2b_vouchers_remaining -= 1
            elif req.reporter_phone:
                m_obj = self.db.scalar(
                    select(ConsumerMembership).where(ConsumerMembership.phone_number == req.reporter_phone.strip())
                )
                if m_obj and (m_obj.vouchers_remaining or 0) > 0:
                    m_obj.vouchers_remaining -= 1

        if quote.requester_tier not in ("FREE", "") and req.incident_category.value != SosIncidentCategory.CITIZEN_RESCUE.value:
            triage_note = f"{triage_note} • [Gói {quote.requester_tier}: Phí {quote.final_user_price_vnd:,}đ | Thu sàn {quote.platform_take_rate_pct:.0f}%]"

        inc = SosIncident(
            incident_code=self._next_incident_code(),
            dataset_version_id=ver_id,
            incident_category=req.incident_category.value,
            reporter_name=req.reporter_name.strip(),
            reporter_phone=req.reporter_phone.strip(),
            lat=round(float(req.lat), 6),
            lng=round(float(req.lng), 6),
            address_hint=(req.address_hint or "").strip() or None,
            people_count=req.people_count,
            has_vulnerable=vuln_detected,
            reported_depth_cm=round(float(req.reported_depth_cm), 1),
            predicted_depth_cm=pred_depth,
            description=(req.description or "").strip(),
            media_url=req.media_url,
            priority_score=score,
            severity_level=sev,
            ai_triage_note=triage_note,
            status=SosStatus.PENDING.value,
            suggested_station_id=best_st.id if best_st else None,
            assigned_unit_type=unit_type,
            eta_minutes=eta_min if best_st else None,
            route_distance_km=dist_km if best_st else None,
            route_geometry_json=json.dumps(poly) if poly else None,
            route_street_summary=streets or None,
            requester_tier=quote.requester_tier,
            tenant_id=req.tenant_id,
            vehicle_subtype=req.vehicle_subtype or "CAR_OR_TRUCK",
            gross_reference_fare_vnd=quote.gross_reference_fare_vnd,
            tier_discount_vnd=quote.tier_discount_vnd,
            final_user_price_vnd=quote.final_user_price_vnd,
            platform_take_rate_pct=quote.platform_take_rate_pct,
            platform_commission_vnd=quote.platform_commission_vnd,
            rescuer_payout_vnd=quote.rescuer_payout_vnd,
            csr_subsidy_vnd=quote.csr_subsidy_vnd,
            pricing_regime=quote.pricing_regime,
        )
        self.db.add(inc)
        self.db.commit()
        self.db.refresh(inc)
        st_name_map = {s.id: s.name for s in stations}
        item = self._to_item(inc, st_name_map)
        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "SOS_CREATED",
            {
                "incident_id": item.id,
                "incident_code": item.incident_code,
                "tenant_id": item.tenant_id,
                "incident_category": item.incident_category,
                "assigned_unit_type": item.assigned_unit_type,
                "dataset_version_id": item.dataset_version_id,
                "severity_level": item.severity_level,
            },
        )
        return item

    def confirm_dispatch(
        self,
        incident_id: str,
        req: SosDispatchConfirmRequest,
        actor_username: str,
    ) -> SosIncidentItem:
        inc = self.db.get(SosIncident, incident_id)
        if not inc:
            raise ValueError("Không tìm thấy hồ sơ yêu cầu SOS.")

        all_stations = list(self.db.scalars(select(EmergencyStation)).all())
        all_st_name_map = {s.id: s.name for s in all_stations}
        all_st_by_id = {s.id: s for s in all_stations}

        stations, cap_map = self.get_cluster_stations_with_capacity(inc.dataset_version_id)
        # Idempotency guard: if already dispatched/resolved and no explicit station reassignment requested, return current state
        if inc.status in (SosStatus.DISPATCHED.value, SosStatus.RESOLVED.value) and not req.station_id:
            return self._to_item(inc, all_st_name_map)
        st_by_id = {s.id: s for s in stations}
        unit_type = req.unit_type.value if req.unit_type else inc.assigned_unit_type

        chosen_st_id = req.station_id or inc.suggested_station_id
        chosen_st = (st_by_id.get(chosen_st_id) or all_st_by_id.get(chosen_st_id)) if chosen_st_id else None
        if not chosen_st and stations:
            chosen_st = stations[0]
        if not chosen_st and all_stations:
            chosen_st = all_stations[0]
        if not chosen_st:
            raise ValueError("Không tìm thấy trạm cứu hộ khả dụng trong khu vực này.")

        cap = cap_map.get(chosen_st.id)
        if inc.status != SosStatus.DISPATCHED.value and cap and self.available_units_for_type(cap, unit_type) <= 0:
            # Try finding another station with available capacity automatically if user didn't force station_id
            if not req.station_id:
                alt = [s for s in stations if self.available_units_for_type(cap_map[s.id], unit_type) > 0]
                if alt:
                    chosen_st = alt[0]
                else:
                    raise ValueError(f"Toàn bộ {UNIT_LABELS_VI[unit_type]} tại các trạm đang bận làm nhiệm vụ. Vui lòng hoàn tất 1 ca trước hoặc chọn loại phương tiện khác.")
            else:
                raise ValueError(f"Trạm '{chosen_st.name}' đã hết {UNIT_LABELS_VI[unit_type]} rảnh.")

        segments, seg_depths = self.build_flood_context(inc.dataset_version_id)
        graph = FloodAwareRoadGraph(segments, seg_depths) if segments else None
        dist_km, eta_min, poly, streets = self.compute_station_to_sos_route(
            station=chosen_st,
            dst_lat=inc.lat,
            dst_lng=inc.lng,
            unit_type=unit_type,
            graph=graph,
        )

        old_state = {"status": inc.status, "assigned_station_id": inc.assigned_station_id}
        inc.status = SosStatus.DISPATCHED.value
        inc.assigned_station_id = chosen_st.id
        inc.suggested_station_id = chosen_st.id
        inc.assigned_unit_type = unit_type
        inc.eta_minutes = eta_min
        inc.route_distance_km = dist_km
        inc.route_geometry_json = json.dumps(poly)
        inc.route_street_summary = streets
        inc.dispatched_by = actor_username
        inc.dispatch_note = req.dispatch_note or f"Đã xuất đội từ {chosen_st.name} theo tuyến né ngập ({streets})."
        inc.dispatched_at = datetime.now(timezone.utc)

        self.db.add(
            AuditLog(
                user_id=actor_username,
                action_type="SOS_RESCUE_DISPATCH",
                old_state_json=json.dumps(old_state, ensure_ascii=False),
                new_state_json=json.dumps(
                    {
                        "incident_code": inc.incident_code,
                        "station": chosen_st.name,
                        "unit_type": unit_type,
                        "eta_minutes": eta_min,
                        "route_distance_km": dist_km,
                    },
                    ensure_ascii=False,
                ),
            )
        )
        from app.models.schema import PlatformMessage
        self.db.add(
            PlatformMessage(
                channel_type="SOS_RESCUE_CHAT",
                incident_code=inc.incident_code,
                tenant_id=getattr(inc, "tenant_id", None),
                sender_role="COMMAND_CENTER",
                sender_name=f"Trung tâm Cứu hộ ({actor_username})",
                message_text=(
                    f"🚑 [ĐÃ XUẤT ĐỘI CỨU HỘ #{inc.incident_code}] Trạm {chosen_st.name} đã xuất phát "
                    f"({UNIT_LABELS_VI.get(unit_type, unit_type)}) theo tuyến né ngập {streets}. "
                    f"Khoảng cách {dist_km} km • Dự kiến tới nơi sau {eta_min} phút!"
                ),
                is_read_by_command=True,
            )
        )
        self.db.commit()
        self.db.refresh(inc)
        item = self._to_item(inc, all_st_name_map)
        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "MISSION_DISPATCHED",
            {
                "incident_id": item.id,
                "incident_code": item.incident_code,
                "tenant_id": item.tenant_id,
                "station_id": item.assigned_station_id,
                "station_name": item.assigned_station_name,
                "assigned_unit_type": item.assigned_unit_type,
                "eta_minutes": item.eta_minutes,
                "dataset_version_id": item.dataset_version_id,
            },
        )
        return item

    def resolve_incident(
        self,
        incident_id: str,
        resolution_note: Optional[str],
        actor_username: str,
    ) -> SosIncidentItem:
        inc = self.db.get(SosIncident, incident_id)
        if not inc:
            raise ValueError("Không tìm thấy hồ sơ yêu cầu SOS.")

        old_status = inc.status
        inc.status = SosStatus.RESOLVED.value
        inc.resolved_at = datetime.now(timezone.utc)
        if resolution_note:
            inc.dispatch_note = resolution_note

        # Credit Mutual-Aid payout to partner EnterpriseTenant if fulfilled by a MUTUAL_AID_B2B station
        if old_status != SosStatus.RESOLVED.value and inc.assigned_station_id:
            st_obj = self.db.get(EmergencyStation, inc.assigned_station_id)
            if st_obj and getattr(st_obj, "partner_tenant_id", None):
                from app.models.schema import EnterpriseTenant
                partner_t = self.db.get(EnterpriseTenant, st_obj.partner_tenant_id)
                if partner_t:
                    partner_t.mutual_aid_earned_vnd = int(partner_t.mutual_aid_earned_vnd or 0) + int(inc.rescuer_payout_vnd or 0)

        self.db.add(
            AuditLog(
                user_id=actor_username,
                action_type="SOS_RESCUE_RESOLVED",
                old_state_json=json.dumps({"status": old_status, "incident_code": inc.incident_code}),
                new_state_json=json.dumps({"status": "RESOLVED", "note": resolution_note or ""}, ensure_ascii=False),
            )
        )
        if old_status != SosStatus.RESOLVED.value:
            from app.models.schema import PlatformMessage
            self.db.add(
                PlatformMessage(
                    channel_type="SOS_RESCUE_CHAT",
                    incident_code=inc.incident_code,
                    tenant_id=getattr(inc, "tenant_id", None),
                    sender_role="COMMAND_CENTER",
                    sender_name=f"Đội Cứu hộ ({actor_username})",
                    message_text=(
                        f"✅ [HOÀN TẤT ỨNG CỨU #{inc.incident_code}] "
                        f"{resolution_note or 'Đội cứu hộ đã tiếp cận và ứng cứu an toàn.'}"
                    ),
                    is_read_by_command=True,
                )
            )
        self.db.commit()
        self.db.refresh(inc)
        all_st_name_map = {s.id: s.name for s in self.db.scalars(select(EmergencyStation)).all()}
        item = self._to_item(inc, all_st_name_map)
        from app.services.realtime_event_bus import event_bus
        event_bus.publish(
            "MISSION_RESOLVED",
            {
                "incident_id": item.id,
                "incident_code": item.incident_code,
                "tenant_id": item.tenant_id,
                "station_id": item.assigned_station_id,
                "dataset_version_id": item.dataset_version_id,
            },
        )
        return item

    def suggest_optimal_assignments(
        self,
        dataset_version_id: Optional[str],
        scenario_id: Optional[str] = None,
    ) -> SosAiPlanResponse:
        """
        Solve multi-incident rescue team allocation via OR-Tools MILP when pending SOS requests
        compete for limited rescue units (Human-in-the-loop: suggests plan, never auto-rejects).
        """
        ver_id = self.resolve_dataset_version_id(dataset_version_id)
        self.ensure_demo_sos_seeded(ver_id)

        pending = list(
            self.db.scalars(
                select(SosIncident)
                .where(
                    SosIncident.dataset_version_id == ver_id,
                    SosIncident.status == SosStatus.PENDING.value,
                )
                .order_by(SosIncident.priority_score.desc(), SosIncident.created_at.asc())
            ).all()
        )
        stations, cap_map = self.get_cluster_stations_with_capacity(ver_id)
        segments, seg_depths = self.build_flood_context(ver_id, scenario_id)
        graph = FloodAwareRoadGraph(segments, seg_depths) if segments else None

        if not pending or not stations:
            return SosAiPlanResponse(
                human_in_the_loop_notice=(
                    "AI chỉ đề xuất phương án tối ưu; Chỉ huy cứu hộ (ROLE_EMERGENCY) có thẩm quyền xác nhận điều động."
                ),
                pending_count=len(pending),
                assigned_in_plan_count=0,
                queued_due_to_capacity_count=0,
                suggestions=[],
            )

        # Precompute route matrix (incident i, station s)
        routes_matrix: Dict[Tuple[int, int], Tuple[float, float, List[List[float]], str]] = {}
        for i, inc in enumerate(pending):
            for s_idx, st in enumerate(stations):
                routes_matrix[(i, s_idx)] = self.compute_station_to_sos_route(
                    station=st,
                    dst_lat=inc.lat,
                    dst_lng=inc.lng,
                    unit_type=inc.assigned_unit_type,
                    graph=graph,
                )

        solver = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
        x: Dict[Tuple[int, int], Any] = {}
        for i, inc in enumerate(pending):
            for s_idx, st in enumerate(stations):
                if self.available_units_for_type(cap_map[st.id], inc.assigned_unit_type) > 0:
                    x[(i, s_idx)] = solver.BoolVar(f"x_{i}_{s_idx}")

        # Each incident gets at most 1 immediate dispatch unit
        for i in range(len(pending)):
            vars_i = [x[(i, s_idx)] for s_idx in range(len(stations)) if (i, s_idx) in x]
            if vars_i:
                solver.Add(sum(vars_i) <= 1)

        # Station capacity per unit type
        for s_idx, st in enumerate(stations):
            cap = cap_map[st.id]
            for u_type in (
                SosUnitType.RESPONSE_TEAM.value,
                SosUnitType.TOW_TRUCK.value,
                SosUnitType.MOBILE_PUMP.value,
            ):
                avail = self.available_units_for_type(cap, u_type)
                vars_su = [
                    x[(i, s_idx)]
                    for i, inc in enumerate(pending)
                    if inc.assigned_unit_type == u_type and (i, s_idx) in x
                ]
                if vars_su:
                    solver.Add(sum(vars_su) <= avail)

        # Non-Archimedean Lexicographic Objective (FEC 3.0 Ethical Firewall):
        # W_{i,s} = 100,000 * 1_{LifeSafety_i} + 120 * TriageScore_i + Delta_Tier(Tier_i) * 1_{~LifeSafety_i} - 5 * ETA_{i,s}
        tier_bonus_map = {
            "FREE": 0.0,
            "PLUS": 400.0,
            "ENT_PLUS": 500.0,
            "PRO": 900.0,
            "ENT_PRO": 1100.0,
            "ULTRA": 1800.0,
            "ENT_ULTRA": 1800.0,
        }
        objective_terms = []
        for (i, s_idx), var in x.items():
            inc = pending[i]
            _, eta_min, _, _ = routes_matrix[(i, s_idx)]
            is_life = inc.incident_category == SosIncidentCategory.CITIZEN_RESCUE.value
            life_shield = 100000.0 if is_life else 0.0
            tier_bonus = 0.0 if is_life else tier_bonus_map.get((inc.requester_tier or "FREE").upper(), 0.0)
            weight = life_shield + float(inc.priority_score) * 120.0 + tier_bonus - float(eta_min) * 5.0
            objective_terms.append(var * max(1.0, weight))

        if objective_terms:
            solver.Maximize(sum(objective_terms))
            solver.Solve()

        suggestions: List[SosAiAssignmentSuggestion] = []
        assigned_count = 0
        for i, inc in enumerate(pending):
            chosen_s_idx: Optional[int] = None
            for s_idx in range(len(stations)):
                var = x.get((i, s_idx))
                if var is not None and var.solution_value() > 0.5:
                    chosen_s_idx = s_idx
                    break

            if chosen_s_idx is not None:
                assigned_count += 1
                st = stations[chosen_s_idx]
                dist_km, eta_min, poly, streets = routes_matrix[(i, chosen_s_idx)]
                # Update suggested station & route on the pending incident for instant 1-click confirmation
                inc.suggested_station_id = st.id
                inc.eta_minutes = eta_min
                inc.route_distance_km = dist_km
                inc.route_geometry_json = json.dumps(poly)
                inc.route_street_summary = streets
                suggestions.append(
                    SosAiAssignmentSuggestion(
                        incident_id=inc.id,
                        incident_code=inc.incident_code,
                        severity_level=inc.severity_level,
                        priority_score=inc.priority_score,
                        recommended_station_id=st.id,
                        recommended_station_name=st.name,
                        unit_type=inc.assigned_unit_type,
                        eta_minutes=eta_min,
                        route_distance_km=dist_km,
                        rationale=(
                            f"Đợt 1 (Tối ưu MILP): Ưu tiên điểm {inc.priority_score}/100, tiếp cận nhanh nhất từ "
                            f"{st.name} ({eta_min} phút • {dist_km} km qua {streets})."
                        ),
                    )
                )

        self.db.commit()
        queued_count = max(0, len(pending) - assigned_count)
        return SosAiPlanResponse(
            human_in_the_loop_notice=(
                "AI chỉ đề xuất phương án tối ưu hóa tiếp cận; Chỉ huy cứu hộ (ROLE_EMERGENCY) bắt buộc xác nhận điều động, tuyệt đối không tự động bỏ qua yêu cầu SOS nào."
            ),
            pending_count=len(pending),
            assigned_in_plan_count=assigned_count,
            queued_due_to_capacity_count=queued_count,
            suggestions=suggestions,
        )

    # ------------------------------------------------------------------
    # 5. DASHBOARD SUMMARY, TRACKING & DEMO SEEDING
    # ------------------------------------------------------------------
    def ensure_demo_sos_seeded(self, dataset_version_id: Optional[str]) -> None:
        """Seed 2 realistic cluster-specific SOS incidents if the cluster currently has none."""
        if not dataset_version_id:
            return
        existing_cnt = self.db.scalar(
            select(func.count(SosIncident.id)).where(SosIncident.dataset_version_id == dataset_version_id)
        )
        if existing_cnt and existing_cnt > 0:
            return

        facs = list(
            self.db.scalars(
                select(Facility).where(Facility.dataset_version_id == dataset_version_id)
            ).all()
        )
        if not facs:
            return

        f0 = facs[0]
        f1 = facs[min(1, len(facs) - 1)]

        samples = [
            SosJsonCreateRequest(
                reporter_name="Chị Nguyễn Thị Lan (Khu trọ công nhân)",
                reporter_phone="0908345112",
                lat=round(f0.lat + 0.0038, 6),
                lng=round(f0.lng - 0.0032, 6),
                incident_category=SosIncidentCategory.CITIZEN_RESCUE,
                address_hint=f"Khu dân cư / nhà trọ gần {f0.name}",
                people_count=3,
                has_vulnerable=True,
                reported_depth_cm=52.0,
                description=f"Nước dâng nhanh ngập qua đầu gối gần {f0.name}, trong phòng có 2 trẻ em và 1 người lớn tuổi cần xuồng hỗ trợ di dời gấp.",
                dataset_version_id=dataset_version_id,
            ),
            SosJsonCreateRequest(
                reporter_name="Tài xế Trần Minh Hoàng (Xe tải lạnh)",
                reporter_phone="0914772890",
                lat=round(f1.lat - 0.0035, 6),
                lng=round(f1.lng + 0.0029, 6),
                incident_category=SosIncidentCategory.FLEET_STALL,
                address_hint=f"Trục đường dẫn vào {f1.name}",
                people_count=1,
                has_vulnerable=False,
                reported_depth_cm=42.0,
                description=f"Xe tải chở lô linh kiện & hàng lạnh giá trị cao gặp vùng ngập sâu sát {f1.name}, nguy cơ thủy kích cần xe kéo cứu hộ khẩn cấp.",
                dataset_version_id=dataset_version_id,
            ),
        ]
        for s_req in samples:
            self.create_sos_report(s_req)

    def _build_cluster_name_map(self) -> Dict[str, str]:
        mapping: Dict[str, str] = {}
        rows = self.db.execute(
            select(DatasetVersion.id, Dataset.name).join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        ).all()
        for vid, dname in rows:
            mapping[vid] = dname
        return mapping

    def get_dashboard_summary(
        self,
        dataset_version_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        scope: str = "cluster",
    ) -> SosDashboardResponse:
        ver_id = self.resolve_dataset_version_id(dataset_version_id)
        self.ensure_demo_sos_seeded(ver_id)

        all_stations = list(self.db.scalars(select(EmergencyStation)).all())
        st_name_map = {s.id: s.name for s in all_stations}
        cluster_name_map = self._build_cluster_name_map()

        if scope == "all":
            stations, cap_map = self.get_cluster_stations_with_capacity(ver_id)
            rows = list(self.db.scalars(select(SosIncident)).all())
        else:
            stations, cap_map = self.get_cluster_stations_with_capacity(ver_id)
            stmt = select(SosIncident)
            if ver_id:
                stmt = stmt.where(SosIncident.dataset_version_id == ver_id)
            rows = list(self.db.scalars(stmt).all())

        # Sort: PENDING first (newest first), then DISPATCHED (latest dispatched first), then RESOLVED (latest resolved first)
        status_rank = {
            SosStatus.PENDING.value: 0,
            SosStatus.DISPATCHED.value: 1,
            SosStatus.RESOLVED.value: 2,
        }

        def _event_ts(r: SosIncident) -> float:
            if r.status == SosStatus.RESOLVED.value:
                dt = r.resolved_at or r.dispatched_at or r.created_at
            elif r.status == SosStatus.DISPATCHED.value:
                dt = r.dispatched_at or r.created_at
            else:
                dt = r.created_at
            return dt.timestamp() if dt else 0.0

        rows.sort(
            key=lambda r: (
                status_rank.get(r.status, 9),
                -_event_ts(r),
                -int(r.priority_score or 0),
            )
        )

        items = [self._to_item(r, st_name_map, cluster_name_map) for r in rows]
        active_rows = [r for r in rows if r.status != SosStatus.RESOLVED.value]
        pending_cnt = sum(1 for r in rows if r.status == SosStatus.PENDING.value)
        dispatched_cnt = sum(1 for r in rows if r.status == SosStatus.DISPATCHED.value)
        critical_active_cnt = sum(
            1 for r in active_rows if r.severity_level == SosSeverity.CRITICAL.value
        )

        total_rt_avail = sum(c.response_teams_available for c in cap_map.values())
        total_rt_all = sum(c.response_teams_total for c in cap_map.values())
        total_tt_avail = sum(c.tow_trucks_available for c in cap_map.values())
        total_tt_all = sum(c.tow_trucks_total for c in cap_map.values())

        return SosDashboardResponse(
            dataset_version_id=ver_id,
            kpis={
                "total_incidents": len(rows),
                "active_incidents": len(active_rows),
                "pending_count": pending_cnt,
                "dispatched_count": dispatched_cnt,
                "critical_active_count": critical_active_cnt,
                "response_teams_available": total_rt_avail,
                "response_teams_total": total_rt_all,
                "tow_trucks_available": total_tt_avail,
                "tow_trucks_total": total_tt_all,
            },
            stations=list(cap_map.values()),
            incidents=items,
        )

    def get_incident_tracking(self, incident_id_or_code: str) -> SosIncidentItem:
        inc = self.db.get(SosIncident, incident_id_or_code)
        if not inc:
            inc = self.db.scalar(
                select(SosIncident).where(SosIncident.incident_code == incident_id_or_code.upper())
            )
        if not inc:
            raise ValueError("Không tìm thấy mã yêu cầu cứu hộ SOS.")
        all_st_name_map = {s.id: s.name for s in self.db.scalars(select(EmergencyStation)).all()}
        return self._to_item(inc, all_st_name_map)

    def get_cluster_presets(self) -> List[Dict[str, Any]]:
        """Return ready-to-tap hotspot coordinates for all 5 nationwide clusters on the /sos mobile portal."""
        presets: List[Dict[str, Any]] = []
        versions = list(
            self.db.scalars(
                select(DatasetVersion)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .where(
                    Dataset.readiness_status == "READY",
                    DatasetVersion.version_no == Dataset.current_version_no,
                )
            ).all()
        )
        if not versions:
            versions = list(self.db.scalars(select(DatasetVersion)).all())
        for ver in versions:
            ds = self.db.get(Dataset, ver.dataset_id) if ver.dataset_id else None
            facs = list(
                self.db.scalars(select(Facility).where(Facility.dataset_version_id == ver.id)).all()
            )
            if not facs:
                continue
            f0 = facs[0]
            presets.append(
                {
                    "dataset_version_id": ver.id,
                    "cluster_name": ds.name if ds else f0.name,
                    "hotspot_label": f"Gần {f0.name}",
                    "lat": round(f0.lat + 0.0024, 6),
                    "lng": round(f0.lng + 0.0021, 6),
                }
            )
        return presets

    @staticmethod
    def _to_item(
        inc: SosIncident,
        st_name_map: Dict[str, str],
        cluster_name_map: Optional[Dict[str, str]] = None,
    ) -> SosIncidentItem:
        poly: List[List[float]] = []
        if inc.route_geometry_json:
            try:
                parsed = json.loads(inc.route_geometry_json)
                if isinstance(parsed, list):
                    poly = parsed
            except Exception:
                poly = []
        eff_depth = max(float(inc.reported_depth_cm or 0.0), float(inc.predicted_depth_cm or 0.0))
        c_name = (cluster_name_map or {}).get(inc.dataset_version_id or "")
        return SosIncidentItem(
            id=inc.id,
            incident_code=inc.incident_code,
            dataset_version_id=inc.dataset_version_id,
            cluster_name=c_name,
            incident_category=inc.incident_category,
            reporter_name=inc.reporter_name,
            reporter_phone=inc.reporter_phone,
            lat=inc.lat,
            lng=inc.lng,
            address_hint=inc.address_hint,
            people_count=inc.people_count,
            has_vulnerable=bool(inc.has_vulnerable),
            reported_depth_cm=round(float(inc.reported_depth_cm or 0.0), 1),
            predicted_depth_cm=round(float(inc.predicted_depth_cm or 0.0), 1),
            effective_depth_cm=round(eff_depth, 1),
            description=inc.description,
            media_url=inc.media_url,
            priority_score=int(inc.priority_score or 50),
            severity_level=inc.severity_level,
            ai_triage_note=inc.ai_triage_note,
            status=inc.status,
            suggested_station_id=inc.suggested_station_id,
            suggested_station_name=st_name_map.get(inc.suggested_station_id or ""),
            assigned_station_id=inc.assigned_station_id,
            assigned_station_name=st_name_map.get(inc.assigned_station_id or ""),
            assigned_unit_type=inc.assigned_unit_type,
            eta_minutes=inc.eta_minutes,
            route_distance_km=inc.route_distance_km,
            route_polyline=poly,
            route_street_summary=inc.route_street_summary,
            dispatched_by=inc.dispatched_by,
            dispatch_note=inc.dispatch_note,
            requester_tier=inc.requester_tier or "FREE",
            tenant_id=inc.tenant_id,
            vehicle_subtype=inc.vehicle_subtype or "CAR_OR_TRUCK",
            gross_reference_fare_vnd=int(inc.gross_reference_fare_vnd or 0),
            tier_discount_vnd=int(inc.tier_discount_vnd or 0),
            final_user_price_vnd=int(inc.final_user_price_vnd or 0),
            platform_take_rate_pct=float(inc.platform_take_rate_pct or 0.0),
            platform_commission_vnd=int(inc.platform_commission_vnd or 0),
            rescuer_payout_vnd=int(inc.rescuer_payout_vnd or 0),
            csr_subsidy_vnd=int(inc.csr_subsidy_vnd or 0),
            pricing_regime=inc.pricing_regime or "HUMANITARIAN_ZERO_FEE",
            created_at=inc.created_at.isoformat() if inc.created_at else "",
            dispatched_at=inc.dispatched_at.isoformat() if inc.dispatched_at else None,
            resolved_at=inc.resolved_at.isoformat() if inc.resolved_at else None,
        )
