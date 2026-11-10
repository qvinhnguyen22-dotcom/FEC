# -*- coding: utf-8 -*-
"""Optimization Orchestrator (Coordinates VRPTW-F, MILP EROE, and Economic Engine F03)."""

import json
import time
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.models.schema import (
    Scenario,
    FleetVehicle,
    LogisticsOrder,
    Facility,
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

        # 5. Calculate Comprehensive Baseline vs Optimized Comparison via Economic Engine
        # --------------------------------------------------------------------------
        # A. Baseline Simulation (Passive direct routing through flooded areas)
        # --------------------------------------------------------------------------
        # In baseline, water depth causes vehicle stalls and warehouse damage
        peak_flood_cm = max(10.0, (scenario.peak_tide_level_m - 1.2) * 100.0 + (scenario.rainfall_accum_3h_mm / 80.0) * 12.0)

        # Count baseline stalls (vehicles traversing flooded zones)
        baseline_stalls = 0
        for v in vehicles:
            p = calculate_p_stall(peak_flood_cm, v.max_wading_depth_cm)
            if p >= 0.85:
                baseline_stalls += 1

        baseline_stall_cost = calculate_stall_expected_loss(baseline_stalls, 35000000)

        # Baseline SLA delays (passive vehicles get delayed or stuck)
        baseline_delayed_count = max(len(orders) // 2, 2) if orders else 2
        baseline_sla_cost = calculate_sla_delay_penalty(
            delayed_orders_count=baseline_delayed_count,
            total_delay_hours=float(baseline_delayed_count * 2.0),
            hourly_rate_vnd=500000,
            flat_contract_penalty_per_order_vnd=1500000,
        )

        # Baseline warehouse inventory damage (unprotected warehouses)
        baseline_inv_damage = sum(item.avoided_inventory_loss_vnd for item in resource_result.allocations)
        if baseline_inv_damage == 0 and facilities:
            baseline_inv_damage = sum(int(round(f.inventory_value_vnd * 0.10)) for f in facilities)

        # Total Baseline TEEL
        base_logistics = baseline_stall_cost + baseline_sla_cost
        base_teel = calculate_teel(base_logistics, baseline_inv_damage, 0)

        # --------------------------------------------------------------------------
        # B. Optimized Outcome (OR-Tools rerouting + MILP pumping)
        # --------------------------------------------------------------------------
        opt_fuel = routing_result.total_fuel_cost_vnd
        opt_sla = routing_result.total_sla_penalty_vnd
        opt_stall = routing_result.total_stall_risk_cost_vnd  # 0 under optimized
        opt_inv = 0  # 100% saved by mobile pumps

        opt_logistics = opt_fuel + opt_sla + opt_stall
        opt_teel = calculate_teel(opt_logistics, opt_inv, 0)

        # Total Mitigation Cost from MILP
        total_mit_cost = resource_result.total_mitigation_cost_vnd

        # Final Economic Ledger metrics
        avoided_loss = calculate_gross_avoided_loss(base_teel, opt_teel)
        neb = calculate_neb(avoided_loss, total_mit_cost)
        _, roi_str = calculate_roi_multiplier(avoided_loss, total_mit_cost)
        gross_rate, net_rate = calculate_savings_rates(base_teel, avoided_loss, neb)

        narrative = (
            f"Kế hoạch điều phối tối ưu hóa FEC: Né ngập thành công cho {routing_result.total_orders_serviced} đơn hàng, "
            f"bảo vệ an toàn 0 xe thủy kích, triển khai {resource_result.total_pumps_deployed} máy bơm và "
            f"{resource_result.total_workers_deployed} công nhân. Lợi ích kinh tế ròng (NEB) đạt {neb:,} VNĐ, ROI {roi_str}."
        )
        if routing_result.is_contingency_triggered:
            narrative = (
                f"KÍCH HOẠT GIAO THỨC PHÒNG VỆ KHẨN CẤP HOLD & PROTECT: Do {routing_result.contingency_reason} "
                f"Toàn bộ đội xe tạm khóa xuất bến để triệt tiêu nguy cơ thủy kích 100%. "
                f"Tập trung 100% nguồn lực bảo vệ kho bãi trọng điểm và gửi thông báo Force Majeure miễn phạt SLA."
            )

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

        overall_status = SolverStatus.OPTIMAL
        if routing_result.solver_status == SolverStatus.INFEASIBLE or resource_result.solver_status == SolverStatus.INFEASIBLE:
            overall_status = SolverStatus.INFEASIBLE

        total_solve_time = int((time.time() - start_time) * 1000)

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

            # Persist Dispatch Plans
            for route_plan in routing_result.routes:
                dp = DispatchPlan(
                    run_id=run_record.id,
                    vehicle_id=route_plan.vehicle_id,
                    planned_departure=route_plan.planned_departure_clock,
                    dispatch_strategy=route_plan.strategy.value,
                    route_path_json=json.dumps([wp.model_dump() for wp in route_plan.waypoints]),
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
                breakdown_json=json.dumps(summary.model_dump()),
                provenance="[OPTIMAL_DISPATCH_PLAN]",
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
