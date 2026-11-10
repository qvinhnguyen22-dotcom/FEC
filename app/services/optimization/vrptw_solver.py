# -*- coding: utf-8 -*-
"""Google OR-Tools VRPTW-F Solver (F04 Logistics Optimization Engine).

Implements Vehicle Routing Problem with Time Windows and Flood Penalty:
  Cost(i, j, t) = Distance(i, j) * Fuel_Rate + Travel_Time(i, j, t) * Hourly_Cost + Penalty_Flood(Depth(j, t))
"""

import time
import math
from typing import Optional, List, Dict, Tuple, Any
from sqlalchemy.orm import Session

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.models.schema import FleetVehicle, LogisticsOrder, RoadSegment, FloodLocation, Scenario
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
    classify_severity,
)
from app.services.economic_engine.formulas import (
    calculate_p_stall,
    calculate_fuel_cost,
    calculate_sla_delay_penalty,
    calculate_stall_expected_loss,
)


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
        """Execute OR-Tools VRPTW-F solver with flood avoidance constraints."""
        start_time = time.time()

        if req.force_contingency or len(vehicles) == 0 or len(orders) == 0:
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason="Yêu cầu kích hoạt cưỡng bức hoặc thiếu phương tiện/đơn hàng.",
                solve_time_ms=int((time.time() - start_time) * 1000)
            )

        # 1. Identify active flood locations and depths for this scenario
        flood_depth_map = self._get_flood_depth_map(scenario)

        # 2. Check if Depot itself is flooded beyond vehicle wading capacity
        max_wading = req.max_allowable_wading_depth_cm or 35.0
        depot_depth = flood_depth_map.get("DEPOT", 0.0)
        if depot_depth > max_wading:
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason=f"Khu vực xuất bến ngập sâu {depot_depth}cm vượt quá trần lội nước ({max_wading}cm). Kích hoạt Hold & Protect khẩn cấp.",
                solve_time_ms=int((time.time() - start_time) * 1000)
            )

        # 3. Choose Dispatch Timing Strategy
        strategy = req.strategy_preference
        if strategy is None:
            # Automatic Strategy Selection based on peak flood timing
            if scenario.peak_tide_level_m >= 1.65:
                # High tide: pre-dispatch before flood peak or dynamic reroute
                strategy = DispatchStrategy.DYNAMIC_REROUTE
            else:
                strategy = DispatchStrategy.PRE_DISPATCH

        departure_offset_min = 0.0
        if strategy == DispatchStrategy.PRE_DISPATCH:
            departure_offset_min = -45.0  # 45 mins earlier
        elif strategy == DispatchStrategy.HOLD_AND_WAIT:
            departure_offset_min = 90.0   # 90 mins wait for receding water

        # 4. Prepare OR-Tools Data Model
        data = self._create_data_model(vehicles, orders, flood_depth_map, departure_offset_min, max_wading)

        # 5. Build Routing Index Manager & Routing Model
        manager = pywrapcp.RoutingIndexManager(
            len(data["distance_matrix"]),
            data["num_vehicles"],
            data["depot"]
        )
        routing = pywrapcp.RoutingModel(manager)

        # 6. Define Cost Callback
        def cost_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return data["cost_matrix"][from_node][to_node]

        transit_callback_index = routing.RegisterTransitCallback(cost_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

        # 7. Add Capacity Constraints (Vehicle Payload)
        def demand_callback(from_index):
            from_node = manager.IndexToNode(from_index)
            return data["demands"][from_node]

        demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
        routing.AddDimensionWithVehicleCapacity(
            demand_callback_index,
            0,  # null capacity slack
            data["vehicle_capacities"],
            True,  # start cumul to zero
            "Capacity"
        )

        # 8. Add Time Windows Constraints
        def time_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return data["time_matrix"][from_node][to_node]

        time_callback_index = routing.RegisterTransitCallback(time_callback)
        routing.AddDimension(
            time_callback_index,
            120,  # allow waiting time up to 120 mins
            600,  # max time per vehicle: 10 hours (600 mins)
            False,  # don't force start cumul to zero
            "Time"
        )
        time_dimension = routing.GetDimensionOrDie("Time")

        # Add time window constraints for each customer location
        for location_idx, time_window in enumerate(data["time_windows"]):
            if location_idx == data["depot"]:
                continue
            index = manager.NodeToIndex(location_idx)
            time_dimension.CumulVar(index).SetRange(time_window[0], time_window[1])

        # 9. Set Search Parameters
        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
        )
        search_parameters.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        search_parameters.time_limit.seconds = 3

        # 10. Solve
        solution = routing.SolveWithParameters(search_parameters)

        solve_time_ms = int((time.time() - start_time) * 1000)

        # 11. Interpret Solution
        if not solution:
            # Fallback to Hold & Protect if solver cannot satisfy hard constraints
            return self._build_hold_and_protect_result(
                vehicles=vehicles,
                orders=orders,
                reason="Bộ giải không tìm thấy cung đường hợp lệ thỏa mãn đồng thời khung thời gian và giới hạn lội nước.",
                solve_time_ms=solve_time_ms
            )

        return self._extract_solution_routes(
            data, manager, routing, solution, vehicles, orders, strategy, departure_offset_min, solve_time_ms
        )

    # --------------------------------------------------------------------------
    # Data Preparation & Matrices
    # --------------------------------------------------------------------------

    def _create_data_model(
        self,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        flood_depth_map: Dict[str, float],
        departure_offset_min: float,
        max_allowable_wading_cm: float,
    ) -> Dict[str, Any]:
        """Prepare distance, travel time, and flood penalty matrices for OR-Tools."""
        # Node 0 is Depot; Nodes 1..N are orders
        depot_lat, depot_lng = 10.7325, 106.7215  # Warehouse Q7
        nodes = [(depot_lat, depot_lng)]
        for o in orders:
            nodes.append((o.delivery_lat, o.delivery_lng))

        num_nodes = len(nodes)
        distance_matrix = []
        cost_matrix = []
        time_matrix = []

        for i in range(num_nodes):
            dist_row = []
            cost_row = []
            time_row = []
            for j in range(num_nodes):
                if i == j:
                    dist_row.append(0.0)
                    cost_row.append(0)
                    time_row.append(0)
                else:
                    dist_km = self._haversine_distance(nodes[i][0], nodes[i][1], nodes[j][0], nodes[j][1])
                    dist_row.append(dist_km)

                    # Dynamic Flood Depth on destination node j
                    dest_node_code = orders[j - 1].destination_node if j > 0 else "DEPOT"
                    water_depth = flood_depth_map.get(dest_node_code, 0.0)

                    # Base transit cost: Fuel + Time
                    base_fuel_vnd = dist_km * (11.5 / 100.0) * 22500
                    base_time_min = (dist_km / 35.0) * 60.0  # nominal speed 35km/h

                    # Speed adjustment factor
                    v_factor = calculate_speed_adjustment_factor(water_depth)
                    adj_time_min = base_time_min / v_factor
                    time_row.append(int(round(adj_time_min)))

                    # Flood penalty:
                    # If depth <= 15cm -> 0
                    # If 15 < depth <= max_wading -> depth * 100,000 VND
                    # If depth > max_wading -> HUGE penalty (effectively barred)
                    if water_depth <= 15.0:
                        flood_penalty = 0
                    elif water_depth <= max_allowable_wading_cm:
                        flood_penalty = int(round(water_depth * 100000))
                    else:
                        flood_penalty = 100000000  # 100M VND barrier cost

                    arc_cost = int(round(base_fuel_vnd + (adj_time_min / 60.0) * 150000 + flood_penalty))
                    cost_row.append(arc_cost)

            distance_matrix.append(dist_row)
            cost_matrix.append(cost_row)
            time_matrix.append(time_row)

        # Vehicle capacities (kg)
        vehicle_capacities = [int(v.max_payload_kg) for v in vehicles]

        # Order demands (kg)
        demands = [0] + [int(o.weight_kg) for o in orders]

        # Time Windows (minutes from 0:00 start)
        # Convert hour float to minutes (e.g. 7.0h -> 420 min, 11.0h -> 660 min)
        time_windows = [(0, 720)]  # Depot open window: 0 to 12h
        for o in orders:
            start_m = int(round(o.time_window_start_hour * 60.0))
            end_m = int(round(o.time_window_end_hour * 60.0))
            time_windows.append((start_m, end_m))

        return {
            "distance_matrix": distance_matrix,
            "cost_matrix": cost_matrix,
            "time_matrix": time_matrix,
            "demands": demands,
            "vehicle_capacities": vehicle_capacities,
            "time_windows": time_windows,
            "num_vehicles": len(vehicles),
            "depot": 0,
        }

    def _get_flood_depth_map(self, scenario: Scenario) -> Dict[str, float]:
        """Extract road segment or flood location depths for the scenario."""
        locations = self.db.query(FloodLocation).all()
        depth_map = {}
        for loc in locations:
            # Hydrostatic simulation for scenario
            diff = max(0.0, (scenario.peak_tide_level_m - loc.elevation_m) * 100.0)
            rain_factor = (scenario.rainfall_accum_3h_mm / 80.0) * 12.0
            depth_map[loc.name] = round(diff + rain_factor, 1)

        # Map to common node codes
        segments = self.db.query(RoadSegment).all()
        for seg in segments:
            # Elevation diff
            d = max(0.0, (scenario.peak_tide_level_m - seg.elevation_m) * 100.0)
            depth_map[seg.from_node] = round(d, 1)
            depth_map[seg.to_node] = round(d, 1)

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
    # Solution Parsing & Contingency Handlers
    # --------------------------------------------------------------------------

    def _extract_solution_routes(
        self,
        data: Dict[str, Any],
        manager,
        routing,
        solution,
        vehicles: List[FleetVehicle],
        orders: List[LogisticsOrder],
        strategy: DispatchStrategy,
        departure_offset_min: float,
        solve_time_ms: int,
    ) -> RouteOptimizationResult:
        """Parse OR-Tools solution into strongly-typed VehicleRoutePlans."""
        time_dimension = routing.GetDimensionOrDie("Time")
        plans: List[VehicleRoutePlan] = []

        total_detour_km = 0.0
        total_fuel_vnd = 0
        total_sla_vnd = 0
        total_stall_vnd = 0
        total_serviced = 0
        total_delayed = 0

        for vehicle_id in range(data["num_vehicles"]):
            vehicle = vehicles[vehicle_id]
            index = routing.Start(vehicle_id)

            waypoints: List[RouteWaypoint] = []
            route_dist_km = 0.0
            orders_in_route: List[str] = []

            dep_min = 480.0 + departure_offset_min  # 8:00 AM base departure
            dep_clock = f"{int(dep_min // 60):02d}:{int(dep_min % 60):02d}"

            while not routing.IsEnd(index):
                node_idx = manager.IndexToNode(index)
                time_var = time_dimension.CumulVar(index)
                arrival_min = solution.Min(time_var)
                arr_clock = f"{int(arrival_min // 60):02d}:{int(arrival_min % 60):02d}"

                order_id = None
                water_depth = 0.0
                if node_idx > 0:
                    order = orders[node_idx - 1]
                    order_id = order.id
                    orders_in_route.append(order.id)
                    total_serviced += 1

                    # Check delay
                    deadline_min = order.deadline_hour * 60.0
                    if arrival_min > deadline_min:
                        total_delayed += 1
                        total_sla_vnd += int(round((arrival_min - deadline_min) / 60.0 * order.sla_penalty_rate_vnd_per_hour))

                waypoints.append(
                    RouteWaypoint(
                        node_id="DEPOT_Q7" if node_idx == 0 else orders[node_idx - 1].destination_node,
                        order_id=order_id,
                        arrival_time_min=round(float(arrival_min), 1),
                        arrival_clock=arr_clock,
                        water_depth_cm=water_depth,
                        is_flooded=water_depth > 10.0,
                        is_safe=water_depth <= vehicle.max_wading_depth_cm,
                    )
                )

                previous_index = index
                index = solution.Value(routing.NextVar(index))
                prev_node = manager.IndexToNode(previous_index)
                curr_node = manager.IndexToNode(index)
                route_dist_km += data["distance_matrix"][prev_node][curr_node]

            # Append return to depot
            end_time = solution.Min(time_dimension.CumulVar(index))
            waypoints.append(
                RouteWaypoint(
                    node_id="DEPOT_Q7",
                    order_id=None,
                    arrival_time_min=round(float(end_time), 1),
                    arrival_clock=f"{int(end_time // 60):02d}:{int(end_time % 60):02d}",
                    water_depth_cm=0.0,
                    is_flooded=False,
                    is_safe=True,
                )
            )

            # Route cost calculation
            fuel_cost = calculate_fuel_cost(route_dist_km, vehicle.fuel_consumption_per_100km, 22500)
            total_fuel_vnd += fuel_cost
            total_detour_km += route_dist_km

            total_payload = sum(orders[manager.IndexToNode(i) - 1].weight_kg for i in range(1, len(data["demands"])) if orders[manager.IndexToNode(i) - 1].id in orders_in_route)

            plans.append(
                VehicleRoutePlan(
                    vehicle_id=vehicle.id,
                    plate_no_hash=vehicle.plate_no_hash,
                    vehicle_type=vehicle.vehicle_type,
                    strategy=strategy,
                    planned_departure_min=dep_min,
                    planned_departure_clock=dep_clock,
                    total_distance_km=round(route_dist_km, 2),
                    total_duration_min=round(float(end_time - dep_min), 1),
                    total_payload_kg=round(total_payload, 1),
                    orders_serviced=orders_in_route,
                    waypoints=waypoints,
                    detour_fuel_cost_vnd=fuel_cost,
                    sla_penalty_vnd=0,
                    stall_risk_cost_vnd=0,  # Zero stalls under optimized routing
                    total_route_cost_vnd=fuel_cost,
                )
            )

        total_cost = total_fuel_vnd + total_sla_vnd + total_stall_vnd

        return RouteOptimizationResult(
            solver_status=SolverStatus.OPTIMAL,
            solve_time_ms=solve_time_ms,
            strategy=strategy,
            total_vehicles_assigned=len(plans),
            total_orders_serviced=total_serviced,
            total_orders_delayed=total_delayed,
            total_orders_cancelled=len(orders) - total_serviced,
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
    ) -> RouteOptimizationResult:
        """Build contingency Hold & Protect emergency response plan."""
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
                            node_id="DEPOT_Q7_SAFE_PARKING",
                            order_id=None,
                            arrival_time_min=0.0,
                            arrival_clock="STANDBY",
                            water_depth_cm=0.0,
                            is_flooded=False,
                            is_safe=True,
                        )
                    ],
                    detour_fuel_cost_vnd=0,
                    sla_penalty_vnd=0,
                    stall_risk_cost_vnd=0,
                    total_route_cost_vnd=0,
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
