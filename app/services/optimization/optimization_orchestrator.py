# -*- coding: utf-8 -*-
"""Optimization Orchestrator (Coordinates VRPTW-F, MILP EROE, and Economic Engine F03)."""

import json
import math
import time
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.models.schema import (
    Scenario,
    FleetVehicle,
    LogisticsOrder,
    Facility,
    FloodPrediction,
    OptimizationRun,
    DispatchPlan,
    EconomicLedger,
)
from app.schemas.optimization import (
    RouteOptimizationRequest,
    ResourceAllocationRequest,
    FullOptimizationRequest,
    FullOptimizationRunResponse,
    OptimizationComparisonSummary,
    SolverStatus,
    DispatchStrategy,
)
from app.services.optimization.vrptw_solver import VrptwFloodSolver
from app.services.optimization.milp_resource_allocator import MilpResourceAllocator
from app.services.economic_engine.economic_service import EconomicEngineService
from app.services.economic_engine.formulas import (
    calculate_p_stall,
    calculate_stall_expected_loss,
    calculate_sla_delay_penalty,
    calculate_teel,
    calculate_gross_avoided_loss,
    calculate_neb,
    calculate_roi_multiplier,
    calculate_savings_rates,
)
from app.services.flood_intelligence.hydrology_utils import (
    calculate_effective_flood_depth_cm,
    infer_peak_flood_hour,
)
from app.services.flood_intelligence.prediction_manager import calculate_speed_adjustment_factor


class OptimizationOrchestrator:
    def __init__(self, db: Session):
        self.db = db
        self.vrptw_solver = VrptwFloodSolver(db)
        self.milp_allocator = MilpResourceAllocator(db)
        self.economic_service = EconomicEngineService(db)

    def run_full_optimization(
        self,
        req: FullOptimizationRequest,
        persist_to_db: bool = True,
    ) -> FullOptimizationRunResponse:
        """Execute coordinated optimization, calculate baseline vs optimized financial ledgers, and persist."""
        start_time = time.time()

        # 1. Fetch Scenario and associated dataset version
        scenario = self.db.query(Scenario).filter(Scenario.id == req.scenario_id).first()
        if not scenario:
            raise ValueError(f"Không tìm thấy kịch bản với ID '{req.scenario_id}'.")

        version_id = scenario.dataset_version_id

        # 2. Fetch fleet vehicles, orders, facilities
        vehicles = self.db.query(FleetVehicle).filter(FleetVehicle.dataset_version_id == version_id).all()
        orders = self.db.query(LogisticsOrder).filter(LogisticsOrder.dataset_version_id == version_id).all()
        facilities = self.db.query(Facility).filter(Facility.dataset_version_id == version_id).all()

        route_req = req.route_params or RouteOptimizationRequest(scenario_id=scenario.id)
        resource_req = req.resource_params or ResourceAllocationRequest(scenario_id=scenario.id)

        # 3. Execute VRPTW-F Routing Solver
        routing_result = self.vrptw_solver.solve(vehicles, orders, scenario, route_req)

        # 4. Execute MILP EROE Resource Response Solver
        resource_result = self.milp_allocator.solve(facilities, scenario, resource_req)

        # 5. Calculate Spatially-Grounded & Strictly Invariant Baseline vs Optimized Ledger
        # --------------------------------------------------------------------------
        preds_for_sc = (
            self.db.query(FloodPrediction)
            .filter(FloodPrediction.scenario_id == scenario.id)
            .all()
        )
        ml_peak_cm = max((p.predicted_depth_cm for p in preds_for_sc), default=0.0)

        # Evaluate true local water depths across this dataset's facilities & orders
        # 5. Compute UNIFIED Hybrid LightGBM + River-Distance Baseline TEEL (100% same engine as Map & MILP!)
        from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider

        fac_local_depths = [float(a.water_depth_cm) for a in resource_result.allocations]
        order_local_depths: List[float] = []
        lgb_ord_map: Dict[str, float] = {}
        try:
            lgb_p = LightGBMModelProvider()
            if lgb_p.model_loaded and orders:
                o_elevs = {o.id: 1.10 for o in orders}
                o_coords = {o.id: (float(o.delivery_lat), float(o.delivery_lng)) for o in orders}
                lgb_ord_map = lgb_p.predict_flood_depths(
                    segment_elevations=o_elevs,
                    horizon_min=90,
                    rainfall_accum_3h_mm=float(scenario.rainfall_accum_3h_mm),
                    peak_tide_level_m=float(scenario.peak_tide_level_m),
                    segment_coords=o_coords,
                )
        except Exception:
            lgb_ord_map = {}

        for o in orders:
            if o.id in lgb_ord_map:
                if float(scenario.rainfall_accum_3h_mm) < 5.0 and float(scenario.peak_tide_level_m) <= 1.35:
                    order_local_depths.append(0.0)
                else:
                    order_local_depths.append(round(float(lgb_ord_map[o.id]), 1))
            else:
                order_local_depths.append(
                    calculate_effective_flood_depth_cm(
                        scenario.rainfall_accum_3h_mm,
                        scenario.peak_tide_level_m,
                        float(o.delivery_lat),
                        float(o.delivery_lng),
                        elevation_m=1.10,
                        ground_offset_cm=0.0,
                    )
                )

        spatial_peak_cm = max(fac_local_depths + order_local_depths + [0.0])
        peak_flood_hour = infer_peak_flood_hour(scenario, orders)

        is_normal_weather = (
            (spatial_peak_cm < 12.0 or (scenario.rainfall_accum_3h_mm < 5.0 and scenario.peak_tide_level_m <= 1.35))
            and resource_result.total_unmitigated_loss_vnd == 0
            and not routing_result.is_contingency_triggered
        )

        if is_normal_weather:
            # Dry / Normal Operating Mode: zero flood damage, zero emergency pump dispatch
            peak_flood_cm = round(0.0 if (scenario.rainfall_accum_3h_mm <= 0.5 and scenario.peak_tide_level_m <= 1.20) else min(spatial_peak_cm, 9.5), 1)
            base_teel = routing_result.total_fuel_cost_vnd
            opt_teel = routing_result.total_fuel_cost_vnd
            total_mit_cost = 0
            avoided_loss = 0
            neb = 0
            roi_str = "0.0x"
            gross_rate, net_rate = 0.0, 0.0
            operating_mode = "NORMAL_OPERATIONS"
            baseline_breakdown = {
                "stall_cost_vnd": 0,
                "stalls_count": 0,
                "sla_cost_vnd": 0,
                "delayed_count": 0,
                "inventory_loss_vnd": 0,
                "fuel_cost_vnd": routing_result.total_fuel_cost_vnd,
            }
            optimized_breakdown = {
                "stall_cost_vnd": 0,
                "stalls_count": 0,
                "sla_cost_vnd": routing_result.total_sla_penalty_vnd,
                "delayed_count": routing_result.total_orders_delayed,
                "inventory_loss_vnd": 0,
                "fuel_cost_vnd": routing_result.total_fuel_cost_vnd,
            }
            narrative = (
                f"TRẠNG THÁI VẬN HÀNH BÌNH THƯỜNG (KHÔNG NGẬP): Đỉnh ngập cục bộ dự báo {peak_flood_cm:.1f} cm "
                f"(< 12 cm, cấp độ GREEN_SAFE). Toàn bộ đội xe ({routing_result.total_vehicles_assigned} xe / "
                f"{routing_result.total_orders_serviced} đơn hàng) vận hành lộ trình tiêu chuẩn, "
                f"0 nguy cơ thủy kích, không cần triển khai máy bơm hay nhân lực cứu hộ."
            )
        else:
            # ----------------------------------------------------------------------
            # A. STRICTLY INVARIANT Baseline Simulation (Passive direct operations)
            #    Depends ONLY on (scenario, facilities, vehicles, orders) — NEVER on
            #    which mitigation strategy or pump concentration was chosen!
            # ----------------------------------------------------------------------
            peak_flood_cm = round(max(12.0, spatial_peak_cm), 1)

            # A1. Passive Fleet Hydro-lock Expected Loss (only active passive vehicles on their actual order depths)
            baseline_stall_expected_count = 0.0
            baseline_stalls_high_risk = 0
            if vehicles and orders:
                total_w_kg = sum(float(o.weight_kg or 100.0) for o in orders)
                avg_cap = sum(float(v.max_payload_kg or 1500.0) for v in vehicles) / len(vehicles)
                passive_veh_needed = min(len(vehicles), max(1, int(math.ceil(total_w_kg / max(500.0, avg_cap * 0.80)))))
                # Deterministic round-robin assignment of orders to passive fleet
                veh_sorted = sorted(vehicles, key=lambda v: v.id)
                for idx_v in range(passive_veh_needed):
                    v = veh_sorted[idx_v]
                    v_order_depths = [
                        order_local_depths[idx_o]
                        for idx_o in range(len(orders))
                        if idx_o % passive_veh_needed == idx_v
                    ]
                    v_route_raw_d = max(v_order_depths, default=0.0)
                    p_st = calculate_p_stall(v_route_raw_d, v.max_wading_depth_cm)
                    baseline_stall_expected_count += p_st
                    if p_st >= 0.50:
                        baseline_stalls_high_risk += 1
            baseline_stall_cost = calculate_stall_expected_loss(baseline_stall_expected_count, 35000000)

            # A2. Passive SLA Delay Penalty (driven by real speed slowdown on flooded order corridors)
            baseline_delayed_count = 0
            baseline_sla_cost = 0
            for idx_o, o in enumerate(orders):
                od = order_local_depths[idx_o]
                if od >= 15.0:
                    baseline_delayed_count += 1
                    vf = calculate_speed_adjustment_factor(od)
                    delay_h = min(3.0, max(0.5, (1.0 / vf - 1.0) * 0.65))
                    rate = int(o.sla_penalty_rate_vnd_per_hour or 500000)
                    flat_breach = 1500000 if od >= 25.0 else 0
                    baseline_sla_cost += int(round(delay_h * rate + flat_breach))

            # A3. INVARIANT 100%-Facility Unmitigated Warehouse & Downtime Damage
            baseline_inv_damage = int(resource_result.total_unmitigated_loss_vnd)

            # Total Baseline TEEL (strictly invariant across optimization policies!)
            base_logistics = baseline_stall_cost + baseline_sla_cost
            base_teel = calculate_teel(base_logistics, baseline_inv_damage, 0)

            # ----------------------------------------------------------------------
            # B. Optimized Outcome (OR-Tools VRPTW-F + SCIP Integer-Pump Drawdown MILP)
            # ----------------------------------------------------------------------
            opt_fuel = routing_result.total_fuel_cost_vnd
            opt_sla = routing_result.total_sla_penalty_vnd
            opt_stall = routing_result.total_stall_risk_cost_vnd
            # Residual inventory damage honestly preserves unprotected/partial-drawdown facility losses!
            opt_inv = max(0, baseline_inv_damage - resource_result.total_avoided_inventory_loss_vnd)

            opt_logistics = opt_fuel + opt_sla + opt_stall
            opt_teel = calculate_teel(opt_logistics, opt_inv, 0)

            total_mit_cost = resource_result.total_mitigation_cost_vnd

            # Final Economic Ledger metrics
            avoided_loss = calculate_gross_avoided_loss(base_teel, opt_teel)
            neb = calculate_neb(avoided_loss, total_mit_cost)
            _, roi_str = calculate_roi_multiplier(avoided_loss, total_mit_cost)
            gross_rate, net_rate = calculate_savings_rates(base_teel, avoided_loss, neb)

            opt_stalls_count = sum(1 for r in routing_result.routes if r.stall_risk_cost_vnd >= 17500000)
            baseline_breakdown = {
                "stall_cost_vnd": baseline_stall_cost,
                "stalls_count": baseline_stalls_high_risk,
                "sla_cost_vnd": baseline_sla_cost,
                "delayed_count": baseline_delayed_count,
                "inventory_loss_vnd": baseline_inv_damage,
                "fuel_cost_vnd": 0,
            }
            optimized_breakdown = {
                "stall_cost_vnd": opt_stall,
                "stalls_count": opt_stalls_count,
                "sla_cost_vnd": opt_sla,
                "delayed_count": routing_result.total_orders_delayed,
                "inventory_loss_vnd": opt_inv,
                "fuel_cost_vnd": opt_fuel,
            }

            operating_mode = "HOLD_AND_PROTECT" if routing_result.is_contingency_triggered else "FLOOD_DISPATCH"
            saved_stalls = max(0, baseline_stalls_high_risk - opt_stalls_count)
            unsafe_routes = [
                r for r in routing_result.routes
                if r.orders_serviced and r.max_water_depth_cm > r.max_wading_depth_cm
            ]
            if not unsafe_routes:
                fleet_phrase = (
                    f"Né ngập an toàn 100% cho {routing_result.total_orders_serviced} đơn hàng trên "
                    f"{routing_result.total_vehicles_assigned} xe vận hành "
                    f"(triệt tiêu {saved_stalls} nguy cơ thủy kích; 0 xe vượt ngưỡng gầm)"
                )
            else:
                fleet_phrase = (
                    f"Điều phối {routing_result.total_orders_serviced} đơn hàng trên "
                    f"{routing_result.total_vehicles_assigned} xe "
                    f"(giảm {saved_stalls} nguy cơ thủy kích so với thụ động; cảnh báo {len(unsafe_routes)} tuyến "
                    f"có cửa ngõ ngập sâu hơn gầm xe cần giám sát/cân nhắc hoãn)"
                )
            narrative = (
                f"Kế hoạch điều phối tối ưu hóa FEC: {fleet_phrase}, triển khai "
                f"{resource_result.total_pumps_deployed}/{resource_result.available_pumps_pool} máy bơm và "
                f"{resource_result.total_workers_deployed} công nhân. Lợi ích kinh tế ròng (NEB) đạt {neb:,} VNĐ, ROI {roi_str}."
            )
            if routing_result.is_contingency_triggered:
                narrative = (
                    f"KÍCH HOẠT GIAO THỨC PHÒNG VỆ KHẨN CẤP HOLD & PROTECT: Do {routing_result.contingency_reason} "
                    f"Toàn bộ đội xe tạm khóa xuất bến để triệt tiêu nguy cơ thủy kích 100%. "
                    f"Tập trung 100% nguồn lực bảo vệ kho bãi trọng điểm và gửi thông báo Force Majeure miễn phạt SLA."
                )
            elif resource_result.advisory_notes and getattr(resource_req, "allocate_all_to_priority", False):
                narrative = f"{narrative} {resource_result.advisory_notes}"

        summary = OptimizationComparisonSummary(
            baseline_teel_vnd=base_teel,
            optimized_teel_vnd=opt_teel,
            gross_avoided_loss_vnd=avoided_loss,
            total_mitigation_cost_vnd=total_mit_cost,
            net_economic_benefit_vnd=neb,
            roi_multiplier=roi_str,
            gross_savings_rate_percent=gross_rate,
            net_savings_rate_percent=net_rate,
            narrative=narrative,
        )

        total_solve_time = int((time.time() - start_time) * 1000)

        breakdown_payload = {
            **summary.model_dump(),
            "operating_mode": operating_mode,
            "peak_flood_cm": round(peak_flood_cm, 1),
            "peak_flood_hour": peak_flood_hour,
            "baseline_breakdown": baseline_breakdown,
            "optimized_breakdown": optimized_breakdown,
            "total_pumps_deployed": resource_result.total_pumps_deployed,
            "total_workers_deployed": resource_result.total_workers_deployed,
            "available_pumps_pool": resource_result.available_pumps_pool,
            "available_workers_pool": resource_result.available_workers_pool,
            "advisory_notes": resource_result.advisory_notes,
            "allocate_all_to_priority": bool(getattr(resource_req, "allocate_all_to_priority", False)),
            "priority_facility_ids": list(getattr(resource_req, "priority_facility_ids", []) or []),
            "solve_time_ms": total_solve_time,
            "routing_solve_time_ms": routing_result.solve_time_ms,
            "milp_solve_time_ms": resource_result.solve_time_ms,
            "resource_allocations": [a.model_dump() for a in resource_result.allocations],
            "routing_summary": {
                "strategy": routing_result.strategy.value,
                "total_vehicles_assigned": routing_result.total_vehicles_assigned,
                "total_fleet_vehicles": len(routing_result.routes),
                "total_orders_serviced": routing_result.total_orders_serviced,
                "total_orders_delayed": routing_result.total_orders_delayed,
                "total_detour_km": routing_result.total_detour_km,
                "total_fuel_cost_vnd": routing_result.total_fuel_cost_vnd,
                "total_sla_penalty_vnd": routing_result.total_sla_penalty_vnd,
                "total_stall_risk_cost_vnd": routing_result.total_stall_risk_cost_vnd,
            },
            "routes_summary": [
                {
                    "vehicle_id": r.vehicle_id,
                    "plate_no_hash": r.plate_no_hash,
                    "vehicle_type": r.vehicle_type,
                    "max_wading_depth_cm": r.max_wading_depth_cm,
                    "strategy": r.strategy.value,
                    "planned_departure_clock": r.planned_departure_clock,
                    "orders_count": len(r.orders_serviced),
                    "total_distance_km": r.total_distance_km,
                    "total_payload_kg": r.total_payload_kg,
                    "max_water_depth_cm": r.max_water_depth_cm,
                    "detour_fuel_cost_vnd": r.detour_fuel_cost_vnd,
                    "sla_penalty_vnd": r.sla_penalty_vnd,
                    "stall_risk_cost_vnd": r.stall_risk_cost_vnd,
                    "bypass_corridor": r.bypass_corridor,
                    "depot_label": r.depot_label,
                    "routing_engine_source": getattr(r, "routing_engine_source", "FLOOD_AWARE_GRAPH"),
                }
                for r in routing_result.routes
            ],
        }

        overall_status = SolverStatus.OPTIMAL
        if routing_result.solver_status == SolverStatus.INFEASIBLE or resource_result.solver_status == SolverStatus.INFEASIBLE:
            overall_status = SolverStatus.INFEASIBLE

        # 6. Database Persistence
        run_record = None
        if persist_to_db:
            run_record = OptimizationRun(
                scenario_id=scenario.id,
                solver_status=overall_status.value,
                solve_time_ms=total_solve_time,
            )
            self.db.add(run_record)
            self.db.commit()
            self.db.refresh(run_record)

            # Persist Dispatch Plans (including exact Flood-Aware OSM street polyline geometry!)
            for route_plan in routing_result.routes:
                dp = DispatchPlan(
                    run_id=run_record.id,
                    vehicle_id=route_plan.vehicle_id,
                    planned_departure=route_plan.planned_departure_clock,
                    dispatch_strategy=route_plan.strategy.value,
                    route_path_json=json.dumps([wp.model_dump() for wp in route_plan.waypoints], ensure_ascii=False),
                    route_geometry_json=(
                        json.dumps(route_plan.route_geometry)
                        if getattr(route_plan, "route_geometry", None)
                        else None
                    ),
                )
                self.db.add(dp)

            # Persist Financial Ledger
            ledger = EconomicLedger(
                run_id=run_record.id,
                scenario_id=scenario.id,
                dataset_version_id=version_id,
                baseline_teel_vnd=summary.baseline_teel_vnd,
                optimized_teel_vnd=summary.optimized_teel_vnd,
                gross_avoided_loss_vnd=summary.gross_avoided_loss_vnd,
                total_mitigation_cost_vnd=summary.total_mitigation_cost_vnd,
                net_economic_benefit_vnd=summary.net_economic_benefit_vnd,
                roi_multiplier=summary.roi_multiplier,
                savings_rate_percent=summary.gross_savings_rate_percent,
                net_savings_rate_percent=summary.net_savings_rate_percent,
                breakdown_json=json.dumps(breakdown_payload, ensure_ascii=False),
                provenance="[NORMAL_OPERATIONS]" if is_normal_weather else "[OPTIMAL_DISPATCH_PLAN]",
            )
            self.db.add(ledger)
            self.db.commit()

        run_id_val = run_record.id if run_record else "ephemeral_run"

        return FullOptimizationRunResponse(
            run_id=run_id_val,
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            solver_status=overall_status,
            solve_time_ms=total_solve_time,
            routing=routing_result,
            resources=resource_result,
            financial_ledger=summary,
            provenance="[OPTIMAL_DISPATCH_PLAN]",
        )
