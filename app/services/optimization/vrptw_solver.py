# -*- coding: utf-8 -*-
"""Google OR-Tools VRPTW-F Solver (F04 Logistics Optimization Engine).

Implements heterogeneous Vehicle Routing Problem with Time Windows and Flood Penalty:
  Cost_v(i, j, t) = Distance(i, j) * Fuel_Rate_v + Travel_Time(i, j, t) * Hourly_Cost_v
                    + Penalty_Flood(Depth(j, t), Wading_v)

Features:
- Cluster-aware depot resolution (Quận 7 / Nam Sài Gòn, TP. Thủ Đức, Bình Tân)
- Per-vehicle heterogeneous cost evaluators matching vehicle wading depth & payload
- Dry-weather NORMAL_ROUTE mode (< 10cm) vs flooded per-vehicle strategy differentiation
  (PRE_DISPATCH, DYNAMIC_REROUTE, HOLD_AND_WAIT, STANDBY, HOLD_AND_PROTECT)
- Real road-corridor labels and human-readable location names persisted in waypoints
"""

import time
import math
from typing import Optional, List, Dict, Tuple, Any
from sqlalchemy.orm import Session

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.models.schema import (
    FleetVehicle,
    LogisticsOrder,
    RoadSegment,
    FloodLocation,
    Facility,
    Scenario,
)
from app.schemas.optimization import (
    SolverStatus,
    DispatchStrategy,
    RouteWaypoint,
    VehicleRoutePlan,
    RouteOptimizationResult,
    RouteOptimizationRequest,
)
from app.services.flood_intelligence.prediction_manager import (
    calculate_speed_adjustment_factor,
)
from app.services.economic_engine.formulas import (
    calculate_p_stall,
    calculate_fuel_cost,
    calculate_stall_expected_loss,
)
from app.services.road_network.flood_aware_router import FloodAwareRoadGraph
from app.services.flood_intelligence.hydrology_utils import (
    haversine_km,
    calculate_effective_flood_depth_cm,
    calculate_time_wave_factor,
    infer_peak_flood_hour,
)


# Human-readable node labels across all 3 HCMC industrial/logistics clusters
NODE_DISPLAY_NAMES: Dict[str, str] = {
    # Cluster 1: Quận 7 / Nam Sài Gòn
    "DEPOT_Q7": "Depot Tân Thuận (Quận 7)",
    "NODE_Q7_01": "Cảng Tân Thuận (Huỳnh Tấn Phát)",
    "NODE_Q7_02": "Nhà máy May Nhà Bè (Cầu Phú Mỹ)",
    "NODE_Q7_03": "KCX Tân Thuận (Cổng Chính)",
    "NODE_Q7_04": "Saigon Express / Nguyễn Hữu Thọ",
    "NODE_Q7_05": "Bệnh Viện Đa Khoa Quận 7",
    "NODE_Q7_06": "Cầu Đa Khoa / Lâm Văn Bền",
    "NODE_Q7_07": "Depot Phú Thuận (Nguyễn Thị Thập)",
    "NODE_Q7_08": "Cảng Lotus / Vòng xoay Lotte Mart",
    "NODE_Q7_09": "Chợ Tân Thuận Đông (Vùng trũng)",
    "NODE_Q7_10": "Cầu Phú Xuân / KCN Hiệp Phước",
    "NODE_Q7_11": "Đại lý Vinamilk Lâm Văn Bền",
    "NODE_Q7_12": "TT Phân phối Phú Mỹ Hưng",
    "NODE_Q7_13": "Kho Lạnh KCN Hiệp Phước",
    "NODE_Q7_14": "Cảng Container SPCT Hiệp Phước",
    "NODE_Q7_15": "Siêu thị SC VivoCity (Nguyễn Văn Linh)",
    "NODE_LOTTE": "Siêu thị Lotte Mart Quận 7",
    "NODE_PHUMY": "Khu Đô thị Phú Mỹ Hưng",
    "NODE_CRISENT": "Crescent Mall Phú Mỹ Hưng",
    # Cluster 2: TP. Thủ Đức / Khu Đông
    "DEPOT_THUDUC": "Depot KCX Linh Trung I (Thủ Đức)",
    "NODE_TD_01": "KCX Linh Trung I (Quốc lộ 1A)",
    "NODE_TD_02": "KCX Linh Trung II (Tỉnh lộ 43)",
    "NODE_TD_03": "Kho vận Vinamilk Thủ Đức (Trường Thọ)",
    "NODE_TD_04": "Nhà máy Sữa Trường Thọ",
    "NODE_TD_05": "ICD Sotrans Thủ Đức (Cảng Trường Thọ)",
    "NODE_TD_06": "Cảng Container Cát Lái",
    "NODE_TD_07": "Trục QL13 - Cầu Ông Dầu (Điểm trũng)",
    "NODE_TD_08": "Khu Công Nghệ Cao (SHTP) Quận 9",
    "NODE_TD_09": "Chợ Đầu Mối Nông Sản Thủ Đức",
    "NODE_TD_10": "ICD Tân Cảng Long Bình",
    "NODE_TD_11": "TT Logistics Thảo Điền (Quốc Hương)",
    "NODE_TD_12": "KCN Bình Chiểu (TP. Thủ Đức)",
    # Cluster 3: Bình Tân / Khu Tây
    "DEPOT_BINHTAN": "Depot KCN Tân Tạo (Bình Tân)",
    "NODE_BT_01": "KCN Tân Tạo (Quốc lộ 1A)",
    "NODE_BT_02": "KCN Tân Tạo Mở Rộng",
    "NODE_BT_03": "KCN Vĩnh Lộc (Bình Chánh)",
    "NODE_BT_04": "Nhà máy Biti's (Kinh Dương Vương)",
    "NODE_BT_05": "Cholimex / Trung tâm Chợ Lớn",
    "NODE_BT_06": "KCN PouYuen / Trục Quốc lộ 1A",
    "NODE_BT_07": "Bến xe Miền Tây / Tên Lửa",
    "NODE_BT_08": "KCN Lê Minh Xuân (Bình Chánh)",
    "NODE_BT_09": "Chợ Bình Điền (Nguyễn Văn Linh Tây)",
    "NODE_BT_10": "Kho lạnh An Lạc (Hồ Học Lãm)",
}

# Representative terrain elevations (m) for order nodes when not present in RoadSegment table
NODE_ELEVATION_FALLBACK_M: Dict[str, float] = {
    # Q7: Huỳnh Tấn Phát / Trần Xuân Soạn / Phú Xuân low (0.85-1.15m); Nguyễn Văn Linh / PMH / Lotte high (1.55-1.85m)
    "NODE_Q7_01": 1.15,
    "NODE_Q7_02": 1.25,
    "NODE_Q7_03": 1.20,
    "NODE_Q7_04": 1.65,
    "NODE_Q7_05": 1.10,
    "NODE_Q7_06": 1.20,
    "NODE_Q7_07": 1.45,
    "NODE_Q7_08": 1.75,
    "NODE_Q7_09": 0.85,
    "NODE_Q7_10": 0.95,
    "NODE_Q7_11": 1.35,
    "NODE_Q7_12": 1.70,
    "NODE_Q7_13": 1.05,
    "NODE_Q7_14": 1.00,
    "NODE_Q7_15": 1.80,
    "NODE_LOTTE": 1.75,
    "NODE_PHUMY": 1.60,
    "NODE_CRISENT": 1.65,
    # Thủ Đức: Thảo Điền / QL13 Ông Dầu / Trường Thọ low (0.85-1.15m); Linh Trung / SHTP high (1.80-2.20m)
    "NODE_TD_01": 2.10,
    "NODE_TD_02": 1.95,
    "NODE_TD_03": 1.18,
    "NODE_TD_04": 1.10,
    "NODE_TD_05": 1.05,
    "NODE_TD_06": 1.20,
    "NODE_TD_07": 0.85,
    "NODE_TD_08": 2.00,
    "NODE_TD_09": 1.45,
    "NODE_TD_10": 1.85,
    "NODE_TD_11": 0.90,
    "NODE_TD_12": 1.60,
    # Bình Tân: Hồ Học Lãm / An Lạc / Tân Tạo MR low (0.90-1.05m); Tên Lửa / Vĩnh Lộc higher (1.45-1.65m)
    "NODE_BT_01": 1.05,
    "NODE_BT_02": 0.95,
    "NODE_BT_03": 1.50,
    "NODE_BT_04": 1.10,
    "NODE_BT_05": 1.25,
    "NODE_BT_06": 1.00,
    "NODE_BT_07": 1.60,
    "NODE_BT_08": 1.15,
    "NODE_BT_09": 0.92,
    "NODE_BT_10": 0.88,
}

CLUSTER_PROFILES: Dict[str, Dict[str, Any]] = {
    "Q7": {
        "depot_node_id": "DEPOT_Q7",
        "depot_label": "Depot Tân Thuận (Quận 7)",
        "default_coords": (10.7325, 106.7215),
        "segment_prefix": "NODE_Q7_",
        "corridors_reroute": [
            "Đại lộ Nguyễn Văn Linh (trục cao) -> Nguyễn Hữu Thọ",
            "Nguyễn Thị Thập (đoạn cao) -> Cầu Phú Mỹ",
            "Đại lộ Nguyễn Văn Linh -> Phú Mỹ Hưng (tránh Huỳnh Tấn Phát)",
        ],
        "corridor_pre_dispatch": "Nguyễn Thị Thập -> Huỳnh Tấn Phát (xuất bến sớm trước đỉnh triều)",
        "corridor_hold_wait": "Đỗ chờ tại Depot -> Nguyễn Văn Linh (sau khi triều rút)",
        "corridor_dry": "Tuyến ngắn nhất Nam Sài Gòn (Đường khô ráo)",
    },
    "THUDUC": {
        "depot_node_id": "DEPOT_THUDUC",
        "depot_label": "Depot KCX Linh Trung I (TP. Thủ Đức)",
        "default_coords": (10.8664, 106.7712),
        "segment_prefix": "NODE_TD_",
        "corridors_reroute": [
            "Xa lộ Hà Nội (Võ Nguyên Giáp - trục cao) -> Ngã tư Bình Thái",
            "Quốc lộ 1A (đoạn cao Linh Xuân) -> Vành đai 2",
            "Võ Nguyên Giáp -> Mai Chí Thọ -> Đồng Văn Cống (tránh ngập QL13)",
        ],
        "corridor_pre_dispatch": "Phạm Văn Đồng -> Quốc lộ 13 (xuất bến sớm trước đỉnh triều)",
        "corridor_hold_wait": "Đỗ chờ tại Depot -> Võ Nguyên Giáp -> Trường Thọ (sau đỉnh triều)",
        "corridor_dry": "Tuyến ngắn nhất TP. Thủ Đức (Đường khô ráo)",
    },
    "BINHTAN": {
        "depot_node_id": "DEPOT_BINHTAN",
        "depot_label": "Depot KCN Tân Tạo (Bình Tân)",
        "default_coords": (10.7375, 106.5917),
        "segment_prefix": "NODE_BT_",
        "corridors_reroute": [
            "Quốc lộ 1A (trục cao) -> Đường Tên Lửa (tránh Hồ Học Lãm)",
            "Đường Tên Lửa -> Kinh Dương Vương (đoạn cao) -> Hậu Giang",
            "Võ Văn Kiệt (Đại lộ Đông Tây) -> An Dương Vương (tránh vùng trũng An Lạc)",
        ],
        "corridor_pre_dispatch": "Tỉnh lộ 10 -> Quốc lộ 1A (xuất bến sớm trước đỉnh triều)",
        "corridor_hold_wait": "Đỗ chờ tại Depot -> Quốc lộ 1A -> Võ Văn Kiệt (sau khi nước rút)",
        "corridor_dry": "Tuyến ngắn nhất Khu Tây Bình Tân (Đường khô ráo)",
    },
}


def format_location_name(node_id: str, customer_code: Optional[str] = None) -> str:
    """Resolve readable Vietnamese stop name from node ID or customer code."""
    if node_id in NODE_DISPLAY_NAMES:
        return NODE_DISPLAY_NAMES[node_id]
    if customer_code:
        cleaned = customer_code.replace("CUST_", "").replace("_", " ").strip()
        if cleaned:
            return f"{cleaned} ({node_id})"
    return node_id


class VrptwFloodSolver:
    def __init__(self, db: Session):
        self.db = db

    def solve(
        self,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        scenario: Scenario,
        req: RouteOptimizationRequest,
    ) -> RouteOptimizationResult:
        """Execute OR-Tools heterogeneous VRPTW-F solver with flood avoidance & per-vehicle strategies."""
        start_time = time.time()

        cluster_ctx = self._resolve_cluster_context(vehicles, orders, scenario)

        if req.force_contingency or len(vehicles) == 0 or len(orders) == 0:
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason="Yêu cầu kích hoạt cưỡng bức hoặc thiếu phương tiện/đơn hàng.",
                solve_time_ms=int((time.time() - start_time) * 1000),
                cluster_ctx=cluster_ctx,
            )

        # 0. Self-Delivery Guard: separate internal depot handoffs (< 150m from Depot) so
        #    no road truck is ever dispatched on a bogus 0m Depot -> Depot -> Depot trip.
        depot_lat, depot_lng = cluster_ctx["depot_coords"]
        road_orders: List[LogisticsOrder] = []
        internal_orders_count = 0
        for o in orders:
            d_from_depot = haversine_km(depot_lat, depot_lng, float(o.delivery_lat), float(o.delivery_lng))
            if d_from_depot < 0.15:
                internal_orders_count += 1
            else:
                road_orders.append(o)

        if not road_orders:
            # Every order is an on-site depot handoff: no road trucks need to leave the yard
            standby_plans = []
            depot_node_id = cluster_ctx["depot_node_id"]
            depot_label = cluster_ctx["depot_label"]
            for v in vehicles:
                standby_plans.append(
                    VehicleRoutePlan(
                        vehicle_id=v.id,
                        plate_no_hash=v.plate_no_hash,
                        vehicle_type=v.vehicle_type,
                        strategy=DispatchStrategy.STANDBY,
                        planned_departure_min=0.0,
                        planned_departure_clock="STANDBY",
                        total_distance_km=0.0,
                        total_duration_min=0.0,
                        total_payload_kg=0.0,
                        orders_serviced=[],
                        waypoints=[
                            RouteWaypoint(
                                node_id=depot_node_id, order_id=None, arrival_time_min=0.0,
                                arrival_clock="STANDBY", water_depth_cm=0.0, is_flooded=False,
                                is_safe=True, location_name=depot_label,
                                corridor_via="Giao nhận nội bộ tại bãi Depot (<150m)",
                                lat=depot_lat, lng=depot_lng,
                            ),
                            RouteWaypoint(
                                node_id=depot_node_id, order_id=None, arrival_time_min=0.0,
                                arrival_clock="STANDBY", water_depth_cm=0.0, is_flooded=False,
                                is_safe=True, location_name=depot_label,
                                corridor_via="Giao nhận nội bộ tại bãi Depot (<150m)",
                                lat=depot_lat, lng=depot_lng,
                            ),
                        ],
                        detour_fuel_cost_vnd=0,
                        sla_penalty_vnd=0,
                        stall_risk_cost_vnd=0,
                        total_route_cost_vnd=0,
                        max_wading_depth_cm=round(float(v.max_wading_depth_cm), 1),
                        max_water_depth_cm=0.0,
                        raw_max_water_depth_cm=0.0,
                        bypass_corridor="Giao nhận nội bộ tại bãi Depot (<150m)",
                        depot_label=depot_label,
                    )
                )
            return RouteOptimizationResult(
                solver_status=SolverStatus.OPTIMAL,
                solve_time_ms=int((time.time() - start_time) * 1000),
                strategy=DispatchStrategy.NORMAL_ROUTE,
                total_vehicles_assigned=0,
                total_orders_serviced=internal_orders_count,
                total_orders_delayed=0,
                total_orders_cancelled=0,
                total_detour_km=0.0,
                total_fuel_cost_vnd=0,
                total_sla_penalty_vnd=0,
                total_stall_risk_cost_vnd=0,
                total_logistics_cost_vnd=0,
                routes=standby_plans,
                is_contingency_triggered=False,
            )

        # 1. Identify spatially-grounded flood depths for this dataset & scenario
        flood_depth_map = self._get_flood_depth_map(scenario, cluster_ctx, road_orders)
        peak_flood_hour = infer_peak_flood_hour(scenario, road_orders)

        # 2. Check local dry / normal operating weather across this dataset's orders (< 12cm local peak)
        order_raw_peaks = [flood_depth_map.get(o.destination_node, 0.0) for o in road_orders]
        local_peak_cm = max(order_raw_peaks, default=0.0)
        is_dry_weather = (
            local_peak_cm < 12.0
            or (scenario.rainfall_accum_3h_mm < 5.0 and scenario.peak_tide_level_m <= 1.35)
        )

        # 3. Check if Depot itself is flooded beyond allowable vehicle wading capacity
        max_wading_cap = req.max_allowable_wading_depth_cm or 35.0
        depot_depth = 0.0 if is_dry_weather else flood_depth_map.get("DEPOT", 0.0)
        if depot_depth > max_wading_cap:
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason=(
                    f"Khu vực xuất bến ngập sâu {depot_depth}cm vượt quá trần lội nước "
                    f"({max_wading_cap}cm). Kích hoạt Hold & Protect khẩn cấp."
                ),
                solve_time_ms=int((time.time() - start_time) * 1000),
                cluster_ctx=cluster_ctx,
            )

        # 4. Determine baseline routing mode for OR-Tools matrix preparation
        explicit_strategy = req.strategy_preference
        if is_dry_weather and explicit_strategy is None:
            base_strategy = DispatchStrategy.NORMAL_ROUTE
        elif explicit_strategy is not None:
            base_strategy = explicit_strategy
        elif local_peak_cm >= 25.0 or scenario.rainfall_accum_3h_mm >= 65.0:
            base_strategy = DispatchStrategy.DYNAMIC_REROUTE
        else:
            base_strategy = DispatchStrategy.PRE_DISPATCH

        departure_offset_min = 0.0
        if base_strategy == DispatchStrategy.PRE_DISPATCH:
            departure_offset_min = -45.0
        elif base_strategy == DispatchStrategy.HOLD_AND_WAIT:
            departure_offset_min = 90.0

        # 5. Build Flood-Aware Real Street Graph (when >=4 connected road_segments cover this dataset)
        road_graph = self._build_flood_aware_graph(
            scenario=scenario,
            road_orders=road_orders,
            cluster_ctx=cluster_ctx,
            is_dry_weather=is_dry_weather,
        )

        # 6. Prepare OR-Tools heterogeneous Data Model (strictly on road_orders >= 150m from Depot)
        data = self._create_data_model(
            vehicles=vehicles,
            orders=road_orders,
            flood_depth_map=flood_depth_map,
            departure_offset_min=departure_offset_min,
            max_allowable_wading_cm=max_wading_cap,
            strategy=base_strategy,
            cluster_ctx=cluster_ctx,
            is_dry_weather=is_dry_weather,
            road_graph=road_graph,
        )

        # 6. Build Routing Index Manager & Routing Model
        manager = pywrapcp.RoutingIndexManager(
            len(data["distance_matrix"]),
            data["num_vehicles"],
            data["depot"],
        )
        routing = pywrapcp.RoutingModel(manager)

        # 7. Register HETEROGENEOUS Per-Vehicle Cost Evaluators
        # Low-wading VANs strictly avoid flooded arcs and win dry/high-elevation routes;
        # High-wading MEDIUM/HEAVY trucks absorb deeper/heavier industrial deliveries.
        callbacks_keepalive = []
        for v_idx, vehicle in enumerate(vehicles):
            v_cost_matrix = data["vehicle_cost_matrices"][v_idx]

            def make_cost_cb(matrix):
                def cb(from_index, to_index):
                    fn = manager.IndexToNode(from_index)
                    tn = manager.IndexToNode(to_index)
                    return matrix[fn][tn]
                return cb

            cb_fn = make_cost_cb(v_cost_matrix)
            callbacks_keepalive.append(cb_fn)
            cb_idx = routing.RegisterTransitCallback(cb_fn)
            routing.SetArcCostEvaluatorOfVehicle(cb_idx, v_idx)

            # Differentiated vehicle dispatch cost so light/van units serve nearby/dry orders
            # while heavy trucks are reserved for high-payload or flood-exposed routes
            v_fixed_cost = int(round(vehicle.hourly_cost_vnd * 0.45))
            routing.SetFixedCostOfVehicle(v_fixed_cost, v_idx)

        # 8. Add Capacity Constraints (Vehicle Payload in kg)
        def demand_callback(from_index):
            from_node = manager.IndexToNode(from_index)
            return data["demands"][from_node]

        demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
        routing.AddDimensionWithVehicleCapacity(
            demand_callback_index,
            0,  # null capacity slack
            data["vehicle_capacities"],
            True,  # start cumul to zero
            "Capacity",
        )

        # 9. Add Time Windows Constraints (24h horizon = 1440 min)
        def time_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return data["time_matrix"][from_node][to_node]

        time_callback_index = routing.RegisterTransitCallback(time_callback)
        routing.AddDimension(
            time_callback_index,
            180,   # allow waiting time up to 180 mins
            1440,  # 24h day horizon (supports morning + afternoon delivery windows)
            False, # flexible vehicle start time matched to each vehicle's assigned window
            "Time",
        )
        time_dimension = routing.GetDimensionOrDie("Time")

        for location_idx, time_window in enumerate(data["time_windows"]):
            if location_idx == data["depot"]:
                continue
            index = manager.NodeToIndex(location_idx)
            time_dimension.CumulVar(index).SetRange(time_window[0], time_window[1])

        # Encourage realistic daytime departure starts (06:00 - 20:00) & price shift span (driving + waiting)
        for v_idx, vehicle in enumerate(vehicles):
            start_idx = routing.Start(v_idx)
            time_dimension.CumulVar(start_idx).SetRange(360, 1200)
            per_min_wage = max(1500, int(round(float(vehicle.hourly_cost_vnd or 150000) / 60.0)))
            time_dimension.SetSpanCostCoefficientForVehicle(per_min_wage, v_idx)

        # 10. Search Parameters (adaptive fast time limit so GLS doesn't stall 3s on small clusters)
        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
        )
        search_parameters.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        if len(road_orders) <= 25:
            search_parameters.time_limit.FromMilliseconds(350)
            search_parameters.solution_limit = 60
        else:
            search_parameters.time_limit.FromMilliseconds(900)
            search_parameters.solution_limit = 120

        # 11. Solve
        solution = routing.SolveWithParameters(search_parameters)
        solve_time_ms = int((time.time() - start_time) * 1000)

        if not solution:
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason=(
                    "Bộ giải không tìm thấy cung đường hợp lệ thỏa mãn đồng thời khung "
                    "thời gian và giới hạn lội nước."
                ),
                solve_time_ms=solve_time_ms,
                cluster_ctx=cluster_ctx,
            )

        return self._extract_solution_routes(
            data=data,
            manager=manager,
            routing=routing,
            solution=solution,
            vehicles=vehicles,
            orders=road_orders,
            base_strategy=base_strategy,
            explicit_strategy=explicit_strategy,
            departure_offset_min=departure_offset_min,
            solve_time_ms=solve_time_ms,
            cluster_ctx=cluster_ctx,
            is_dry_weather=is_dry_weather,
            max_wading_cap=max_wading_cap,
            peak_flood_hour=peak_flood_hour,
            internal_orders_count=internal_orders_count,
        )

    # --------------------------------------------------------------------------
    # Data-Agnostic Cluster Context & Data Preparation
    # --------------------------------------------------------------------------

    def _resolve_cluster_context(
        self,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        scenario: Scenario,
    ) -> Dict[str, Any]:
        """Resolve depot coordinates, cluster identity, and corridors for ANY uploaded dataset."""
        primary_fac = None
        tenant_ids = {getattr(v, "tenant_id", None) for v in (vehicles or []) if getattr(v, "tenant_id", None)}
        single_tenant_id = next(iter(tenant_ids)) if len(tenant_ids) == 1 else None
        if single_tenant_id:
            primary_fac = (
                self.db.query(Facility)
                .filter(Facility.tenant_id == single_tenant_id)
                .order_by(Facility.id.asc())
                .first()
            )
        if not primary_fac and scenario and getattr(scenario, "dataset_version_id", None):
            primary_fac = (
                self.db.query(Facility)
                .filter(Facility.dataset_version_id == scenario.dataset_version_id)
                .first()
            )

        node_codes = [o.destination_node for o in orders if o.destination_node]
        coords = [(float(o.delivery_lat), float(o.delivery_lng)) for o in orders if o.delivery_lat and o.delivery_lng]
        if not coords:
            coords = [(float(v.current_lat), float(v.current_lng)) for v in vehicles if v.current_lat and v.current_lng]
        avg_lat = (sum(c[0] for c in coords) / len(coords)) if coords else 10.74
        avg_lng = (sum(c[1] for c in coords) / len(coords)) if coords else 106.72

        # Detect known HCMC cluster vs brand-new uploaded province/region (Data-Agnostic!)
        is_outside_hcmc = (avg_lat < 10.55 or avg_lat > 10.95 or avg_lng < 106.45 or avg_lng > 106.95)
        cluster_key = "CUSTOM" if is_outside_hcmc else "Q7"
        if not is_outside_hcmc:
            if any(n.startswith("NODE_TD_") for n in node_codes):
                cluster_key = "THUDUC"
            elif any(n.startswith("NODE_BT_") for n in node_codes):
                cluster_key = "BINHTAN"
            elif any(n.startswith("NODE_Q7_") for n in node_codes):
                cluster_key = "Q7"
            elif avg_lat >= 10.785 and avg_lng >= 106.71:
                cluster_key = "THUDUC"
            elif avg_lng <= 106.665:
                cluster_key = "BINHTAN"

        if cluster_key in CLUSTER_PROFILES:
            profile = dict(CLUSTER_PROFILES[cluster_key])
            if single_tenant_id and primary_fac and primary_fac.name:
                profile["depot_label"] = f"{primary_fac.name} ({profile['depot_label']})"
        else:
            hub_name = primary_fac.name if primary_fac else "Kho Trung Tâm"
            profile = {
                "depot_node_id": "DEPOT_MAIN",
                "depot_label": f"Depot {hub_name}",
                "default_coords": (avg_lat, avg_lng),
                "segment_prefix": "",
                "corridors_reroute": [
                    f"Trục đường cao độ an toàn quanh {hub_name} (Né ngập)",
                    f"Tuyến vòng ngoại vi tránh điểm trũng ({hub_name})",
                ],
                "corridor_pre_dispatch": f"Tuyến xuất phát sớm trước đỉnh ngập từ {hub_name}",
                "corridor_hold_wait": f"Đỗ chờ tại {hub_name} -> Xuất bến sau khi nước rút",
                "corridor_dry": f"Tuyến ngắn nhất khu vực {hub_name} (Đường khô ráo)",
            }
        profile["cluster_key"] = cluster_key

        # Resolve true depot coordinates from primary Facility or fleet base
        depot_lat, depot_lng = profile["default_coords"]
        if primary_fac and primary_fac.lat and primary_fac.lng:
            depot_lat, depot_lng = float(primary_fac.lat), float(primary_fac.lng)
        elif vehicles and vehicles[0].current_lat and vehicles[0].current_lng:
            depot_lat, depot_lng = float(vehicles[0].current_lat), float(vehicles[0].current_lng)

        profile["depot_coords"] = (depot_lat, depot_lng)
        return profile

    def _build_flood_aware_graph(
        self,
        scenario: Scenario,
        road_orders: List[LogisticsOrder],
        cluster_ctx: Dict[str, Any],
        is_dry_weather: bool,
    ) -> Optional[FloodAwareRoadGraph]:
        """Build FloodAwareRoadGraph from dataset-scoped RoadSegments using exact LightGBM depths."""
        import json as _json
        from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider
        from app.services.flood_intelligence.flood_analyzer import NODE_COORDINATES

        ver_id = getattr(scenario, "dataset_version_id", None)
        segments: List[RoadSegment] = []
        if ver_id:
            segments = (
                self.db.query(RoadSegment)
                .filter(RoadSegment.dataset_version_id == ver_id)
                .all()
            )
        if len(segments) < 4:
            return None

        # Compute exact same segment flood depths that color the Tactical Map (0.0cm discrepancy!)
        seg_depths: Dict[str, float] = {}
        if is_dry_weather:
            for s in segments:
                seg_depths[s.id] = 0.0
                seg_depths[f"{s.from_node}->{s.to_node}"] = 0.0
        else:
            seg_elevs: Dict[str, float] = {}
            seg_coords: Dict[str, Tuple[float, float]] = {}
            key_to_ids: Dict[str, List[str]] = {}
            for s in segments:
                k = f"{s.from_node}->{s.to_node}"
                key_to_ids.setdefault(k, []).append(s.id)
                if k in seg_elevs:
                    continue
                seg_elevs[k] = float(s.elevation_m)
                if s.geom:
                    try:
                        parsed = _json.loads(s.geom)
                        pts = parsed.get("coordinates") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
                        if pts and len(pts) >= 2:
                            mid = pts[len(pts) // 2]
                            seg_coords[k] = (float(mid[1]), float(mid[0]))
                    except Exception:
                        pass

            lgb = LightGBMModelProvider()
            ml_map = lgb.predict_flood_depths(
                segment_elevations=seg_elevs,
                horizon_min=90,
                rainfall_accum_3h_mm=float(scenario.rainfall_accum_3h_mm),
                peak_tide_level_m=float(scenario.peak_tide_level_m),
                segment_coords=seg_coords,
            )
            for k, d_val in ml_map.items():
                d_f = round(float(d_val), 1)
                seg_depths[k] = d_f
                for sid in key_to_ids.get(k, ()):
                    seg_depths[sid] = d_f

        graph = FloodAwareRoadGraph(
            segments=segments,
            segment_depths=seg_depths,
            fallback_node_coords=NODE_COORDINATES,
        )
        depot_lat, depot_lng = cluster_ctx["depot_coords"]
        query_pts = [(depot_lat, depot_lng)] + [
            (float(o.delivery_lat), float(o.delivery_lng)) for o in road_orders
        ]
        if not graph.is_usable_for_points(query_pts, max_snap_km=3.5):
            return None
        return graph

    def _create_data_model(
        self,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        flood_depth_map: Dict[str, float],
        departure_offset_min: float,
        max_allowable_wading_cm: float,
        strategy: DispatchStrategy,
        cluster_ctx: Dict[str, Any],
        is_dry_weather: bool,
        road_graph: Optional[FloodAwareRoadGraph] = None,
    ) -> Dict[str, Any]:
        """Prepare distance, time, raw/effective flood depths, and per-vehicle Flood-Aware cost matrices."""
        depot_lat, depot_lng = cluster_ctx["depot_coords"]
        nodes = [(depot_lat, depot_lng)]
        for o in orders:
            nodes.append((float(o.delivery_lat), float(o.delivery_lng)))

        if is_dry_weather and strategy == DispatchStrategy.NORMAL_ROUTE:
            road_circuity_factor = 1.12
            depth_exposure_factor = 0.0
        elif strategy == DispatchStrategy.DYNAMIC_REROUTE:
            road_circuity_factor = 1.32
            depth_exposure_factor = 0.42
        elif abs(departure_offset_min) >= 30.0:
            road_circuity_factor = 1.16
            depth_exposure_factor = 0.34
        else:
            road_circuity_factor = 1.22
            depth_exposure_factor = 0.55

        num_nodes = len(nodes)
        distance_matrix: List[List[float]] = []
        time_matrix: List[List[int]] = []
        raw_node_depths: List[float] = [0.0]
        effective_node_depths: List[float] = [0.0]

        for o in orders:
            raw_d = 0.0 if is_dry_weather else float(flood_depth_map.get(o.destination_node, 0.0))
            raw_node_depths.append(round(raw_d, 1))
            eff_d = 0.0 if is_dry_weather else round(min(raw_d * depth_exposure_factor, max_allowable_wading_cm * 0.85), 1)
            effective_node_depths.append(eff_d)

        # Service time at each B2B delivery node (docking/unloading/POD = 18 mins)
        service_time_min = 18

        # ======================================================================
        # PATH A: TRUE FLOOD-AWARE DIJKSTRA OVER REAL OSM / UPLOADED ROAD GRAPH
        # ======================================================================
        if road_graph is not None:
            snapped = [road_graph.snap_point(lat, lng) for lat, lng in nodes]
            tier_cache: Dict[Tuple[float, float, int], Dict[str, Any]] = {}
            vehicle_tier_keys: List[Tuple[float, float, int]] = []
            vehicle_cost_matrices: List[List[List[int]]] = []

            for v in vehicles:
                v_wading = round(float(v.max_wading_depth_cm), 1)
                v_fuel = round(float(v.fuel_consumption_per_100km or 11.5), 1)
                v_hourly = int(v.hourly_cost_vnd or 150000)
                tkey = (v_wading, v_fuel, v_hourly)
                vehicle_tier_keys.append(tkey)

                if tkey not in tier_cache:
                    trees: List[Tuple[Dict[str, float], Dict[str, Any]]] = []
                    t_dist: List[List[float]] = []
                    t_time: List[List[int]] = []
                    t_cost: List[List[int]] = []
                    t_depth: List[List[float]] = []

                    for i in range(num_nodes):
                        s_node, s_snap = snapped[i]
                        dc, pv = road_graph.single_source_dijkstra(
                            start_node=s_node,
                            vehicle_wading_cm=v_wading,
                            fuel_rate_l_per_100km=v_fuel,
                            hourly_cost_vnd=v_hourly,
                            dry_mode=is_dry_weather,
                        )
                        trees.append((dc, pv))
                        d_row, tm_row, c_row, dp_row = [], [], [], []
                        for j in range(num_nodes):
                            if i == j:
                                d_row.append(0.0)
                                tm_row.append(0)
                                c_row.append(0)
                                dp_row.append(0.0)
                                continue
                            e_node, e_snap = snapped[j]
                            leg = road_graph.reconstruct_leg(
                                src_latlng=nodes[i],
                                dst_latlng=nodes[j],
                                start_node=s_node,
                                end_node=e_node,
                                snap_start_km=s_snap,
                                snap_end_km=e_snap,
                                dist_cost=dc,
                                prev=pv,
                                vehicle_wading_cm=v_wading,
                                fuel_rate_l_per_100km=v_fuel,
                                hourly_cost_vnd=v_hourly,
                                dry_mode=is_dry_weather,
                                include_geometry=False,
                            )
                            curfew_surcharge = 0
                            if j > 0:
                                dl_h = orders[j - 1].deadline_hour
                                if (6.0 <= dl_h <= 9.0) or (16.0 <= dl_h <= 20.0):
                                    curfew_surcharge = 25000 if v.vehicle_type != "VAN" else 5000
                            d_row.append(leg.distance_km)
                            tm_row.append(int(round(leg.duration_min + (service_time_min if j > 0 else 0))))
                            c_row.append(int(leg.arc_cost_vnd + curfew_surcharge))
                            dp_row.append(leg.max_depth_cm)
                        t_dist.append(d_row)
                        t_time.append(tm_row)
                        t_cost.append(c_row)
                        t_depth.append(dp_row)

                    tier_cache[tkey] = {
                        "trees": trees,
                        "dist": t_dist,
                        "time": t_time,
                        "cost": t_cost,
                        "depth": t_depth,
                    }

                vehicle_cost_matrices.append(tier_cache[tkey]["cost"])

            # Representative distance & time matrices across active fleet tiers for OR-Tools time dimension
            all_tiers = list(tier_cache.values())
            rep_tier = all_tiers[len(all_tiers) // 2]
            distance_matrix = rep_tier["dist"]
            time_matrix = rep_tier["time"]

            vehicle_capacities = [int(v.max_payload_kg) for v in vehicles]
            demands = [0] + [int(o.weight_kg) for o in orders]

            time_windows = [(0, 1440)]
            for o in orders:
                start_m = int(round(o.time_window_start_hour * 60.0))
                end_m = int(round(o.time_window_end_hour * 60.0))
                if end_m <= start_m:
                    end_m = start_m + 120
                time_windows.append((start_m, end_m))

            return {
                "nodes": nodes,
                "distance_matrix": distance_matrix,
                "vehicle_cost_matrices": vehicle_cost_matrices,
                "time_matrix": time_matrix,
                "demands": demands,
                "vehicle_capacities": vehicle_capacities,
                "time_windows": time_windows,
                "num_vehicles": len(vehicles),
                "depot": 0,
                "raw_node_depths": raw_node_depths,
                "effective_node_depths": effective_node_depths,
                "road_graph": road_graph,
                "snapped_nodes": snapped,
                "tier_cache": tier_cache,
                "vehicle_tier_keys": vehicle_tier_keys,
            }

        # ======================================================================
        # PATH B: FALLBACK HAVERSINE MATRIX (minimal test datasets with <4 roads)
        # ======================================================================
        for i in range(num_nodes):
            dist_row = []
            time_row = []
            for j in range(num_nodes):
                if i == j:
                    dist_row.append(0.0)
                    time_row.append(0)
                else:
                    euclid_km = self._haversine_distance(nodes[i][0], nodes[i][1], nodes[j][0], nodes[j][1])
                    dist_km = round(max(0.6, euclid_km * road_circuity_factor), 2)
                    dist_row.append(dist_km)

                    water_depth = effective_node_depths[j]
                    base_time_min = (dist_km / 32.0) * 60.0  # urban freight avg 32 km/h
                    v_factor = calculate_speed_adjustment_factor(water_depth)
                    adj_time_min = (base_time_min / v_factor) + (service_time_min if j > 0 else 0)
                    time_row.append(int(round(adj_time_min)))

            distance_matrix.append(dist_row)
            time_matrix.append(time_row)

        # Build heterogeneous cost matrix per vehicle (respecting each vehicle's wading depth, fuel, hourly cost)
        vehicle_cost_matrices: List[List[List[int]]] = []
        for v in vehicles:
            v_wading = min(float(v.max_wading_depth_cm), float(max_allowable_wading_cm))
            v_fuel_rate = float(v.fuel_consumption_per_100km or 11.5)
            v_hourly = int(v.hourly_cost_vnd or 150000)

            v_matrix: List[List[int]] = []
            for i in range(num_nodes):
                row = []
                for j in range(num_nodes):
                    if i == j:
                        row.append(0)
                        continue
                    dist_km = distance_matrix[i][j]
                    adj_time_min = time_matrix[i][j]
                    water_depth = effective_node_depths[j]

                    base_fuel_vnd = dist_km * (v_fuel_rate / 100.0) * 22500.0
                    time_cost_vnd = (adj_time_min / 60.0) * v_hourly

                    # Urban freight restriction awareness (QD 23/2018 & 23/2019)
                    curfew_surcharge = 0
                    if j > 0:
                        dl_h = orders[j - 1].deadline_hour
                        if (6.0 <= dl_h <= 9.0) or (16.0 <= dl_h <= 20.0):
                            curfew_surcharge = 25000 if v.vehicle_type != "VAN" else 5000

                    # Per-vehicle flood wading risk penalty
                    if water_depth <= 10.0:
                        flood_penalty = 0
                    elif water_depth <= v_wading * 0.65:
                        flood_penalty = int(round(water_depth * 45000))
                    elif water_depth <= v_wading:
                        # Caution zone: strongly prefer higher-wading vehicles
                        p_st = calculate_p_stall(water_depth, v.max_wading_depth_cm)
                        flood_penalty = int(round(water_depth * 140000 + p_st * 35000000))
                    else:
                        # Exceeds vehicle wading limit -> strong barrier for this specific vehicle
                        flood_penalty = 120000000

                    arc_cost = int(round(base_fuel_vnd + time_cost_vnd + flood_penalty + curfew_surcharge))
                    row.append(arc_cost)
                v_matrix.append(row)
            vehicle_cost_matrices.append(v_matrix)

        vehicle_capacities = [int(v.max_payload_kg) for v in vehicles]
        demands = [0] + [int(o.weight_kg) for o in orders]

        # Time Windows (minutes from 00:00)
        time_windows = [(0, 1440)]
        for o in orders:
            start_m = int(round(o.time_window_start_hour * 60.0))
            end_m = int(round(o.time_window_end_hour * 60.0))
            if end_m <= start_m:
                end_m = start_m + 120
            time_windows.append((start_m, end_m))

        return {
            "distance_matrix": distance_matrix,
            "vehicle_cost_matrices": vehicle_cost_matrices,
            "time_matrix": time_matrix,
            "demands": demands,
            "vehicle_capacities": vehicle_capacities,
            "time_windows": time_windows,
            "num_vehicles": len(vehicles),
            "depot": 0,
            "raw_node_depths": raw_node_depths,
            "effective_node_depths": effective_node_depths,
        }

    def _get_flood_depth_map(
        self,
        scenario: Scenario,
        cluster_ctx: Dict[str, Any],
        orders: Optional[List[LogisticsOrder]] = None,
    ) -> Dict[str, float]:
        """Extract spatially-grounded flood depths using river-distance attenuation + Hybrid LightGBM."""
        from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider

        depth_map: Dict[str, float] = {}
        rain = float(scenario.rainfall_accum_3h_mm)
        tide = float(scenario.peak_tide_level_m)

        # 1. Spatially-attenuated depth directly at each order's true (delivery_lat, delivery_lng)
        seg_elevs: Dict[str, float] = {}
        seg_coords: Dict[str, Tuple[float, float]] = {}
        if orders:
            for o in orders:
                elev = NODE_ELEVATION_FALLBACK_M.get(o.destination_node, 1.2)
                local_d = calculate_effective_flood_depth_cm(
                    rainfall_3h_mm=rain,
                    peak_tide_m=tide,
                    lat=float(o.delivery_lat),
                    lng=float(o.delivery_lng),
                    elevation_m=elev,
                    ground_offset_cm=0.0,
                )
                depth_map[o.destination_node] = local_d
                seg_elevs[f"ORD->{o.destination_node}"] = elev
                seg_coords[f"ORD->{o.destination_node}"] = (float(o.delivery_lat), float(o.delivery_lng))

        # 2. Scoped RoadSegments (prefer dataset_version_id when present)
        ver_id = getattr(scenario, "dataset_version_id", None)
        segments = []
        if ver_id:
            segments = self.db.query(RoadSegment).filter(RoadSegment.dataset_version_id == ver_id).all()
        if not segments:
            segments = self.db.query(RoadSegment).all()

        import json as _json
        for seg in segments:
            key = f"{seg.from_node}->{seg.to_node}"
            if key in seg_elevs:
                continue
            seg_elevs[key] = seg.elevation_m
            if seg.geom:
                try:
                    parsed = _json.loads(seg.geom)
                    pts = parsed.get("coordinates") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else None)
                    if pts and len(pts) >= 2:
                        mid = pts[len(pts) // 2]
                        seg_coords[key] = (float(mid[1]), float(mid[0]))
                except Exception:
                    pass

        if seg_elevs:
            lgb_provider = LightGBMModelProvider()
            if lgb_provider.model_loaded:
                ml_preds = lgb_provider.predict_flood_depths(
                    segment_elevations=seg_elevs,
                    horizon_min=90,
                    rainfall_accum_3h_mm=rain,
                    peak_tide_level_m=tide,
                    segment_coords=seg_coords,
                )
                for key, ml_d in ml_preds.items():
                    parts = key.split("->")
                    if len(parts) == 2:
                        node = parts[1]
                        # Blend ML with spatially attenuated physics (never override dry inland nodes with riverfront surge)
                        phys_d = depth_map.get(node)
                        if phys_d is not None:
                            depth_map[node] = round(0.55 * phys_d + 0.45 * float(ml_d), 1)
                        else:
                            depth_map[node] = round(float(ml_d), 1)

        return depth_map

    def _haversine_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate great-circle distance in km."""
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (
            math.sin(dlat / 2.0) ** 2
            + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
        )
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        return round(R * c, 2)

    # --------------------------------------------------------------------------
    # Solution Parsing & Per-Vehicle Tactical Differentiation
    # --------------------------------------------------------------------------

    def _classify_vehicle_tactics(
        self,
        vehicle: FleetVehicle,
        assigned_orders: List[LogisticsOrder],
        max_raw_depth: float,
        explicit_strategy: Optional[DispatchStrategy],
        is_dry_weather: bool,
        cluster_ctx: Dict[str, Any],
        vehicle_idx: int,
        solver_start_min: float,
        peak_flood_hour: float = 17.0,
    ) -> Tuple[DispatchStrategy, float, float, str]:
        """
        Determine per-vehicle dispatch strategy, departure clock (min), physically grounded
        temporal/corridor depth factor anchored to peak_flood_hour, and cluster corridor label.
        """
        if not assigned_orders:
            return (
                DispatchStrategy.STANDBY,
                0.0,
                0.0,
                "Dự phòng tại bãi (Không phân đơn)",
            )

        if is_dry_weather and explicit_strategy is None:
            dep_min = max(420.0, min(solver_start_min, 1080.0))
            return (
                DispatchStrategy.NORMAL_ROUTE,
                dep_min,
                0.0,
                cluster_ctx["corridor_dry"],
            )

        earliest_start = min(o.time_window_start_hour for o in assigned_orders)
        earliest_deadline = min(o.deadline_hour for o in assigned_orders)
        latest_end = max(o.time_window_end_hour for o in assigned_orders)
        has_critical = any(o.priority == "CRITICAL" for o in assigned_orders)
        reroute_corridors = cluster_ctx["corridors_reroute"]
        picked_reroute = reroute_corridors[vehicle_idx % len(reroute_corridors)]

        if explicit_strategy is not None:
            strat = explicit_strategy
        else:
            # Align strategy directly against peak_flood_hour (works for BOTH morning & afternoon shifts!)
            if earliest_start >= (peak_flood_hour + 1.0) or (
                vehicle.max_wading_depth_cm <= 25.0
                and latest_end >= (peak_flood_hour + 2.0)
                and max_raw_depth >= 18.0
            ):
                strat = DispatchStrategy.HOLD_AND_WAIT
            elif earliest_deadline <= (peak_flood_hour + 0.75) or (earliest_start <= (peak_flood_hour - 1.25) and has_critical):
                strat = DispatchStrategy.PRE_DISPATCH
            else:
                strat = DispatchStrategy.DYNAMIC_REROUTE

        if strat == DispatchStrategy.PRE_DISPATCH:
            dep_min = max(390.0, min(solver_start_min, earliest_start * 60.0) - 25.0)
            wave = calculate_time_wave_factor(dep_min / 60.0, peak_flood_hour)
            return strat, dep_min, round(min(0.45, wave * 0.55), 2), cluster_ctx["corridor_pre_dispatch"]
        elif strat == DispatchStrategy.HOLD_AND_WAIT:
            dep_min = max((peak_flood_hour + 0.75) * 60.0, min(solver_start_min + 30.0, (latest_end - 1.2) * 60.0))
            wave = calculate_time_wave_factor(dep_min / 60.0, peak_flood_hour)
            return strat, dep_min, round(min(0.40, wave * 0.50), 2), cluster_ctx["corridor_hold_wait"]
        elif strat == DispatchStrategy.NORMAL_ROUTE:
            dep_min = max(420.0, min(solver_start_min, 1080.0))
            return strat, dep_min, 0.0, cluster_ctx["corridor_dry"]
        else:
            dep_min = max(450.0, min(solver_start_min, 1020.0))
            # Elevated bypass corridor cuts flood exposure to ~38% of low-lying road depth
            return DispatchStrategy.DYNAMIC_REROUTE, dep_min, 0.38, picked_reroute

    def _extract_solution_routes(
        self,
        data: Dict[str, Any],
        manager,
        routing,
        solution,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        base_strategy: DispatchStrategy,
        explicit_strategy: Optional[DispatchStrategy],
        departure_offset_min: float,
        solve_time_ms: int,
        cluster_ctx: Dict[str, Any],
        is_dry_weather: bool,
        max_wading_cap: float,
        peak_flood_hour: float = 17.0,
        internal_orders_count: int = 0,
    ) -> RouteOptimizationResult:
        """Parse OR-Tools solution into per-vehicle differentiated VehicleRoutePlans."""
        time_dimension = routing.GetDimensionOrDie("Time")
        plans: List[VehicleRoutePlan] = []
        depot_node_id = cluster_ctx["depot_node_id"]
        depot_label = cluster_ctx["depot_label"]
        depot_lat, depot_lng = cluster_ctx["depot_coords"]

        total_detour_km = 0.0
        total_fuel_vnd = 0
        total_sla_vnd = 0
        total_stall_vnd = 0
        total_serviced = 0
        total_delayed = 0
        active_strategy_counts: Dict[DispatchStrategy, int] = {}

        for vehicle_id in range(data["num_vehicles"]):
            vehicle = vehicles[vehicle_id]
            index = routing.Start(vehicle_id)
            solver_start_min = float(solution.Min(time_dimension.CumulVar(index)))

            # First pass: collect ordered node indices & assigned orders for this vehicle
            node_sequence: List[Tuple[int, float]] = []
            assigned_orders: List[LogisticsOrder] = []
            route_dist_km = 0.0

            cur = index
            while not routing.IsEnd(cur):
                node_idx = manager.IndexToNode(cur)
                arr_min = float(solution.Min(time_dimension.CumulVar(cur)))
                node_sequence.append((node_idx, arr_min))
                if node_idx > 0:
                    assigned_orders.append(orders[node_idx - 1])
                nxt = solution.Value(routing.NextVar(cur))
                route_dist_km += data["distance_matrix"][node_idx][manager.IndexToNode(nxt)]
                cur = nxt
            end_time = float(solution.Min(time_dimension.CumulVar(cur)))

            max_raw_depth = max(
                (data["raw_node_depths"][n_idx] for n_idx, _ in node_sequence if n_idx > 0),
                default=0.0,
            )

            # Classify per-vehicle strategy, departure clock, depth exposure & corridor
            v_strategy, v_dep_min, v_depth_factor, v_corridor = self._classify_vehicle_tactics(
                vehicle=vehicle,
                assigned_orders=assigned_orders,
                max_raw_depth=max_raw_depth,
                explicit_strategy=explicit_strategy,
                is_dry_weather=is_dry_weather,
                cluster_ctx=cluster_ctx,
                vehicle_idx=vehicle_id,
                solver_start_min=solver_start_min,
                peak_flood_hour=peak_flood_hour,
            )

            # Handle idle STANDBY vehicles cleanly (still preserving [depot, depot] waypoint structure)
            if not assigned_orders:
                standby_wps = [
                    RouteWaypoint(
                        node_id=depot_node_id,
                        order_id=None,
                        arrival_time_min=0.0,
                        arrival_clock="STANDBY",
                        water_depth_cm=0.0,
                        is_flooded=False,
                        is_safe=True,
                        location_name=depot_label,
                        corridor_via=v_corridor,
                        lat=depot_lat,
                        lng=depot_lng,
                    ),
                    RouteWaypoint(
                        node_id=depot_node_id,
                        order_id=None,
                        arrival_time_min=0.0,
                        arrival_clock="STANDBY",
                        water_depth_cm=0.0,
                        is_flooded=False,
                        is_safe=True,
                        location_name=depot_label,
                        corridor_via=v_corridor,
                        lat=depot_lat,
                        lng=depot_lng,
                    ),
                ]
                plans.append(
                    VehicleRoutePlan(
                        vehicle_id=vehicle.id,
                        plate_no_hash=vehicle.plate_no_hash,
                        vehicle_type=vehicle.vehicle_type,
                        strategy=DispatchStrategy.STANDBY,
                        planned_departure_min=0.0,
                        planned_departure_clock="STANDBY",
                        total_distance_km=0.0,
                        total_duration_min=0.0,
                        total_payload_kg=0.0,
                        orders_serviced=[],
                        waypoints=standby_wps,
                        detour_fuel_cost_vnd=0,
                        sla_penalty_vnd=0,
                        stall_risk_cost_vnd=0,
                        total_route_cost_vnd=0,
                        max_wading_depth_cm=round(float(vehicle.max_wading_depth_cm), 1),
                        max_water_depth_cm=0.0,
                        bypass_corridor=v_corridor,
                        depot_label=depot_label,
                    )
                )
                continue

            active_strategy_counts[v_strategy] = active_strategy_counts.get(v_strategy, 0) + 1
            dep_clock = f"{int(v_dep_min // 60):02d}:{int(v_dep_min % 60):02d}"

            # If Flood-Aware Real Street Graph was used, reconstruct exact multi-vertex street polyline,
            # true street distance, true traversed flood depths, and real OSM street names!
            road_graph: Optional[FloodAwareRoadGraph] = data.get("road_graph")
            route_geometry: Optional[List[List[float]]] = None
            routing_src = "HAVERSINE_FALLBACK"
            graph_leg_depths: Dict[int, float] = {}

            if road_graph is not None:
                routing_src = road_graph.source_type
                tkey = data["vehicle_tier_keys"][vehicle_id]
                tier_info = data["tier_cache"][tkey]
                trees = tier_info["trees"]
                snapped = data["snapped_nodes"]
                pts_all = data["nodes"]
                v_wading = round(float(vehicle.max_wading_depth_cm), 1)
                v_fuel = round(float(vehicle.fuel_consumption_per_100km or 11.5), 1)
                v_hourly = int(vehicle.hourly_cost_vnd or 150000)

                full_seq_ids = [n_idx for n_idx, _ in node_sequence] + [0]
                stitched_poly: List[List[float]] = []
                real_streets: List[str] = []
                seen_st = set()
                graph_dist_total = 0.0

                for leg_i in range(len(full_seq_ids) - 1):
                    a = full_seq_ids[leg_i]
                    b = full_seq_ids[leg_i + 1]
                    s_node, s_snap = snapped[a]
                    e_node, e_snap = snapped[b]
                    dc, pv = trees[a]
                    leg = road_graph.reconstruct_leg(
                        src_latlng=pts_all[a],
                        dst_latlng=pts_all[b],
                        start_node=s_node,
                        end_node=e_node,
                        snap_start_km=s_snap,
                        snap_end_km=e_snap,
                        dist_cost=dc,
                        prev=pv,
                        vehicle_wading_cm=v_wading,
                        fuel_rate_l_per_100km=v_fuel,
                        hourly_cost_vnd=v_hourly,
                        dry_mode=is_dry_weather,
                        include_geometry=True,
                    )
                    graph_dist_total += leg.distance_km
                    graph_leg_depths[leg_i + 1] = leg.max_depth_cm
                    for sname in leg.street_names:
                        if sname not in seen_st:
                            seen_st.add(sname)
                            real_streets.append(sname)
                    for pt in leg.polyline_latlng:
                        if not stitched_poly or abs(stitched_poly[-1][0] - pt[0]) > 1e-5 or abs(stitched_poly[-1][1] - pt[1]) > 1e-5:
                            stitched_poly.append(pt)

                if graph_dist_total > 0.0:
                    route_dist_km = round(graph_dist_total, 2)
                if len(stitched_poly) >= 2:
                    route_geometry = stitched_poly
                if real_streets:
                    v_corridor = " → ".join(real_streets[:5])

            waypoints: List[RouteWaypoint] = []
            orders_in_route: List[str] = []
            vehicle_sla_vnd = 0
            shift_delta = v_dep_min - solver_start_min

            for step_idx, (node_idx, raw_arr_min) in enumerate(node_sequence):
                eff_arr_min = max(v_dep_min, raw_arr_min + (shift_delta if step_idx == 0 else 0.0))
                arr_clock = f"{int(eff_arr_min // 60):02d}:{int(eff_arr_min % 60):02d}"

                if node_idx == 0:
                    waypoints.append(
                        RouteWaypoint(
                            node_id=depot_node_id,
                            order_id=None,
                            arrival_time_min=round(v_dep_min, 1),
                            arrival_clock=dep_clock,
                            water_depth_cm=0.0,
                            is_flooded=False,
                            is_safe=True,
                            location_name=depot_label,
                            corridor_via=v_corridor,
                            lat=depot_lat,
                            lng=depot_lng,
                        )
                    )
                else:
                    order = orders[node_idx - 1]
                    orders_in_route.append(order.id)
                    total_serviced += 1

                    if road_graph is not None and step_idx in graph_leg_depths:
                        leg_d = graph_leg_depths[step_idx]
                        if is_dry_weather:
                            water_depth = 0.0
                        elif v_strategy in (DispatchStrategy.PRE_DISPATCH, DispatchStrategy.HOLD_AND_WAIT):
                            # Temporal Gaussian attenuation for early/post-peak departures
                            wave = calculate_time_wave_factor(eff_arr_min / 60.0, peak_flood_hour)
                            water_depth = round(leg_d * max(0.35, wave), 1)
                        else:
                            # Peak DYNAMIC_REROUTE reports 100% undiscounted true traversed OSM street depth!
                            water_depth = round(leg_d, 1)
                    else:
                        raw_d = data["raw_node_depths"][node_idx]
                        water_depth = (
                            0.0
                            if is_dry_weather
                            else round(min(raw_d * v_depth_factor, vehicle.max_wading_depth_cm * 0.72), 1)
                        )

                    deadline_min = order.deadline_hour * 60.0
                    if eff_arr_min > deadline_min:
                        total_delayed += 1
                        delay_fee = int(
                            round(((eff_arr_min - deadline_min) / 60.0) * order.sla_penalty_rate_vnd_per_hour)
                        )
                        vehicle_sla_vnd += delay_fee
                        total_sla_vnd += delay_fee

                    waypoints.append(
                        RouteWaypoint(
                            node_id=order.destination_node,
                            order_id=order.id,
                            arrival_time_min=round(eff_arr_min, 1),
                            arrival_clock=arr_clock,
                            water_depth_cm=water_depth,
                            is_flooded=water_depth >= 10.0,
                            is_safe=water_depth <= vehicle.max_wading_depth_cm,
                            location_name=format_location_name(order.destination_node, order.customer_node_code),
                            corridor_via=v_corridor,
                            lat=float(order.delivery_lat),
                            lng=float(order.delivery_lng),
                        )
                    )

            # Append return to depot
            eff_end = max(end_time, waypoints[-1].arrival_time_min + 12.0)
            return_depth = 0.0
            if road_graph is not None and not is_dry_weather:
                ret_leg_idx = len(node_sequence)
                raw_ret_d = graph_leg_depths.get(ret_leg_idx, 0.0)
                if v_strategy in (DispatchStrategy.PRE_DISPATCH, DispatchStrategy.HOLD_AND_WAIT):
                    wave_r = calculate_time_wave_factor(eff_end / 60.0, peak_flood_hour)
                    return_depth = round(raw_ret_d * max(0.35, wave_r), 1)
                else:
                    return_depth = round(raw_ret_d, 1)
            waypoints.append(
                RouteWaypoint(
                    node_id=depot_node_id,
                    order_id=None,
                    arrival_time_min=round(eff_end, 1),
                    arrival_clock=f"{int(eff_end // 60):02d}:{int(eff_end % 60):02d}",
                    water_depth_cm=return_depth,
                    is_flooded=return_depth >= 10.0,
                    is_safe=return_depth <= vehicle.max_wading_depth_cm,
                    location_name=depot_label,
                    corridor_via=v_corridor,
                    lat=depot_lat,
                    lng=depot_lng,
                )
            )

            # Route economic accounting
            fuel_cost = calculate_fuel_cost(route_dist_km, vehicle.fuel_consumption_per_100km, 22500)
            max_wp_depth = max((wp.water_depth_cm for wp in waypoints), default=0.0)
            route_p_stall = max(
                (calculate_p_stall(wp.water_depth_cm, vehicle.max_wading_depth_cm) for wp in waypoints),
                default=0.0,
            )
            route_stall_vnd = 0 if is_dry_weather else calculate_stall_expected_loss(route_p_stall, 35000000)

            total_fuel_vnd += fuel_cost
            total_stall_vnd += route_stall_vnd
            total_detour_km += route_dist_km
            total_payload = sum(o.weight_kg for o in assigned_orders)

            plans.append(
                VehicleRoutePlan(
                    vehicle_id=vehicle.id,
                    plate_no_hash=vehicle.plate_no_hash,
                    vehicle_type=vehicle.vehicle_type,
                    strategy=v_strategy,
                    planned_departure_min=round(v_dep_min, 1),
                    planned_departure_clock=dep_clock,
                    total_distance_km=round(route_dist_km, 2),
                    total_duration_min=round(max(0.0, eff_end - v_dep_min), 1),
                    total_payload_kg=round(total_payload, 1),
                    orders_serviced=orders_in_route,
                    waypoints=waypoints,
                    detour_fuel_cost_vnd=fuel_cost,
                    sla_penalty_vnd=vehicle_sla_vnd,
                    stall_risk_cost_vnd=route_stall_vnd,
                    total_route_cost_vnd=fuel_cost + vehicle_sla_vnd + route_stall_vnd,
                    max_wading_depth_cm=round(float(vehicle.max_wading_depth_cm), 1),
                    max_water_depth_cm=round(max_wp_depth, 1),
                    raw_max_water_depth_cm=round(max_raw_depth, 1),
                    bypass_corridor=v_corridor,
                    depot_label=depot_label,
                    route_geometry=route_geometry,
                    routing_engine_source=routing_src,
                )
            )

        total_cost = total_fuel_vnd + total_sla_vnd + total_stall_vnd
        active_vehicles_count = sum(1 for p in plans if len(p.orders_serviced) > 0)
        grand_serviced = total_serviced + internal_orders_count
        grand_total_orders = len(orders) + internal_orders_count

        # Overall dominant strategy
        if explicit_strategy is not None:
            dominant_strategy = explicit_strategy
        elif is_dry_weather:
            dominant_strategy = DispatchStrategy.NORMAL_ROUTE
        elif active_strategy_counts:
            dominant_strategy = max(active_strategy_counts.items(), key=lambda kv: kv[1])[0]
        else:
            dominant_strategy = base_strategy

        return RouteOptimizationResult(
            solver_status=SolverStatus.OPTIMAL,
            solve_time_ms=solve_time_ms,
            strategy=dominant_strategy,
            total_vehicles_assigned=active_vehicles_count,
            total_orders_serviced=grand_serviced,
            total_orders_delayed=total_delayed,
            total_orders_cancelled=max(0, grand_total_orders - grand_serviced),
            total_detour_km=round(total_detour_km, 2),
            total_fuel_cost_vnd=total_fuel_vnd,
            total_sla_penalty_vnd=total_sla_vnd,
            total_stall_risk_cost_vnd=total_stall_vnd,
            total_logistics_cost_vnd=total_cost,
            routes=plans,
            is_contingency_triggered=False,
        )

    def _build_hold_and_protect_result(
        self,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        reason: str,
        solve_time_ms: int,
        cluster_ctx: Optional[Dict[str, Any]] = None,
    ) -> RouteOptimizationResult:
        """Build contingency Hold & Protect emergency response plan."""
        depot_node_id = (cluster_ctx or {}).get("depot_node_id", "DEPOT_Q7")
        depot_label = (cluster_ctx or {}).get("depot_label", "Depot Tân Thuận (Quận 7)")
        plans = []
        for v in vehicles:
            plans.append(
                VehicleRoutePlan(
                    vehicle_id=v.id,
                    plate_no_hash=v.plate_no_hash,
                    vehicle_type=v.vehicle_type,
                    strategy=DispatchStrategy.HOLD_AND_PROTECT,
                    planned_departure_min=0.0,
                    planned_departure_clock="LOCKED_DEPOT",
                    total_distance_km=0.0,
                    total_duration_min=0.0,
                    total_payload_kg=0.0,
                    orders_serviced=[],
                    waypoints=[
                        RouteWaypoint(
                            node_id=f"{depot_node_id}_SAFE_PARKING",
                            order_id=None,
                            arrival_time_min=0.0,
                            arrival_clock="STANDBY",
                            water_depth_cm=0.0,
                            is_flooded=False,
                            is_safe=True,
                            location_name=f"{depot_label} — Khu đỗ an toàn cao trình",
                            corridor_via="KHÓA XUẤT BẾN KHẨN CẤP (HOLD & PROTECT)",
                        )
                    ],
                    detour_fuel_cost_vnd=0,
                    sla_penalty_vnd=0,
                    stall_risk_cost_vnd=0,
                    total_route_cost_vnd=0,
                    max_wading_depth_cm=round(float(v.max_wading_depth_cm), 1),
                    max_water_depth_cm=0.0,
                    bypass_corridor="KHÓA XUẤT BẾN KHẨN CẤP (HOLD & PROTECT)",
                    depot_label=depot_label,
                )
            )

        return RouteOptimizationResult(
            solver_status=SolverStatus.INFEASIBLE,
            solve_time_ms=solve_time_ms,
            strategy=DispatchStrategy.HOLD_AND_PROTECT,
            total_vehicles_assigned=0,
            total_orders_serviced=0,
            total_orders_delayed=len(orders),
            total_orders_cancelled=0,
            total_detour_km=0.0,
            total_fuel_cost_vnd=0,
            total_sla_penalty_vnd=0,
            total_stall_risk_cost_vnd=0,
            total_logistics_cost_vnd=0,
            routes=plans,
            is_contingency_triggered=True,
            contingency_reason=reason,
        )
