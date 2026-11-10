# -*- coding: utf-8 -*-
"""Google OR-Tools MILP EROE Solver (F05 Resource Response Engine).

Implements Mixed-Integer Linear Programming for mobile pump and worker allocation:
  Maximize NEB = Sum_i [ Avoided_Loss_i * x_i - (x_i * Unit_Pump_Cost + y_i * Unit_Worker_Cost) ]
  Subject to:
    Sum_i x_i <= Total_Pumps
    Sum_i y_i <= Total_Workers
    Sum_i Cost_i <= Mitigation_Budget_Cap
    Avoided_Loss_i >= Cost_i (BCR > 1.0)
"""

import time
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from ortools.linear_solver import pywraplp

from app.models.schema import Facility, Scenario, EmergencyStation
from app.schemas.optimization import (
    SolverStatus,
    WarehouseAllocationItem,
    ResourceAllocationResult,
    ResourceAllocationRequest,
)
from app.services.economic_engine.formulas import (
    calculate_inventory_loss,
    calculate_mitigation_cost,
)


class MilpResourceAllocator:
    def __init__(self, db: Session):
        self.db = db

    def solve(
        self,
        facilities: List[Facility],
        scenario: Scenario,
        req: ResourceAllocationRequest,
    ) -> ResourceAllocationResult:
        """Solve SCIP MILP optimization for mobile pump and emergency worker allocation."""
        start_time = time.time()

        if len(facilities) == 0:
            return ResourceAllocationResult(
                solver_status=SolverStatus.FEASIBLE,
                solve_time_ms=0,
                total_pumps_deployed=0,
                total_workers_deployed=0,
                total_mitigation_cost_vnd=0,
                total_avoided_inventory_loss_vnd=0,
                total_net_economic_benefit_vnd=0,
                allocations=[],
            )

        # 1. Determine available resources (either from request override or emergency stations in DB)
        total_pumps = req.available_mobile_pumps
        total_workers = req.available_workers
        budget_cap = (
            req.mitigation_budget_cap_vnd
            if req.mitigation_budget_cap_vnd is not None
            else (scenario.mitigation_budget_cap_vnd if scenario.mitigation_budget_cap_vnd is not None else 10000000)
        )

        unit_pump_cost = req.unit_pump_cost_vnd
        unit_worker_cost = req.unit_worker_cost_vnd

        # 2. Compute unmitigated inventory loss for each facility under scenario peak water depth
        peak_flood_cm = max(10.0, (scenario.peak_tide_level_m - 1.2) * 100.0 + (scenario.rainfall_accum_3h_mm / 80.0) * 12.0)

        unmitigated_losses = {}
        for fac in facilities:
            fac_water_depth = max(0.0, peak_flood_cm - fac.ground_elevation_offset_cm)
            loss, _ = calculate_inventory_loss(
                water_depth_cm=fac_water_depth,
                ground_inventory_value_vnd=fac.inventory_value_vnd,
                pallet_height_cm=15.0
            )
            unmitigated_losses[fac.id] = loss

        # 3. Initialize OR-Tools SCIP Solver
        solver = pywraplp.Solver.CreateSolver("SCIP")
        if not solver:
            # Fallback to CBC or basic solver if SCIP missing
            solver = pywraplp.Solver.CreateSolver("CBC")

        num_fac = len(facilities)

        # 4. Decision Variables
        # x[i]: Binary variable, 1 if mobile pump is allocated to facility i, 0 otherwise
        x = {}
        # y[i]: Integer variable, number of workers assigned to facility i (0 to 4 workers per facility)
        y = {}

        for i, fac in enumerate(facilities):
            x[i] = solver.BoolVar(f"x_{fac.id}")
            y[i] = solver.IntVar(0, 4, f"y_{fac.id}")

        # 5. Objective Function: Maximize Net Economic Benefit (NEB)
        # Maximize: Sum_i [ unmitigated_losses[i] * x[i] - (unit_pump_cost * x[i] + unit_worker_cost * y[i]) ]
        objective = solver.Objective()
        for i, fac in enumerate(facilities):
            avoided_loss = unmitigated_losses[fac.id]
            objective.SetCoefficient(x[i], avoided_loss - unit_pump_cost)
            objective.SetCoefficient(y[i], -unit_worker_cost)
        objective.SetMaximization()

        # 6. Constraints
        # Constraint 1: Total mobile pumps deployed <= total_pumps
        pump_constraint = solver.Constraint(0, total_pumps, "TotalPumps")
        for i in range(num_fac):
            pump_constraint.SetCoefficient(x[i], 1)

        # Constraint 2: Total workers deployed <= total_workers
        worker_constraint = solver.Constraint(0, total_workers, "TotalWorkers")
        for i in range(num_fac):
            worker_constraint.SetCoefficient(y[i], 1)

        # Constraint 3: Mitigation Budget Cap
        budget_constraint = solver.Constraint(0, budget_cap, "BudgetCap")
        for i in range(num_fac):
            budget_constraint.SetCoefficient(x[i], unit_pump_cost)
            budget_constraint.SetCoefficient(y[i], unit_worker_cost)

        # Constraint 4: Coupling constraint (workers only deployed if warehouse receives pumps)
        # y[i] <= 4 * x[i]  <=>  y[i] - 4*x[i] <= 0
        for i in range(num_fac):
            coupling = solver.Constraint(-solver.infinity(), 0, f"Coupling_{i}")
            coupling.SetCoefficient(y[i], 1)
            coupling.SetCoefficient(x[i], -4)

        # 7. Solve
        status = solver.Solve()
        solve_time_ms = int((time.time() - start_time) * 1000)

        # 8. Extract Allocations
        allocations: List[WarehouseAllocationItem] = []
        tot_pumps_used = 0
        tot_workers_used = 0
        tot_mit_cost = 0
        tot_avoided_loss = 0

        solver_status_enum = SolverStatus.OPTIMAL if status == pywraplp.Solver.OPTIMAL else (
            SolverStatus.FEASIBLE if status == pywraplp.Solver.FEASIBLE else SolverStatus.INFEASIBLE
        )

        for i, fac in enumerate(facilities):
            pumps_assigned = int(round(x[i].solution_value())) if solver_status_enum != SolverStatus.INFEASIBLE else 0
            workers_assigned = int(round(y[i].solution_value())) if solver_status_enum != SolverStatus.INFEASIBLE else 0

            pump_cost = pumps_assigned * unit_pump_cost
            worker_cost = workers_assigned * unit_worker_cost
            mit_cost = pump_cost + worker_cost

            avoided_loss = unmitigated_losses[fac.id] if pumps_assigned > 0 else 0
            net_benefit = avoided_loss - mit_cost
            bcr = round(avoided_loss / float(mit_cost), 2) if mit_cost > 0 else (1.0 if avoided_loss == 0 else 0.0)

            tot_pumps_used += pumps_assigned
            tot_workers_used += workers_assigned
            tot_mit_cost += mit_cost
            tot_avoided_loss += avoided_loss

            allocations.append(
                WarehouseAllocationItem(
                    facility_id=fac.id,
                    facility_name=fac.name,
                    ground_inventory_value_vnd=fac.inventory_value_vnd,
                    water_depth_cm=round(peak_flood_cm - fac.ground_elevation_offset_cm, 1),
                    pumps_allocated=pumps_assigned,
                    workers_allocated=workers_assigned,
                    pump_cost_vnd=pump_cost,
                    worker_cost_vnd=worker_cost,
                    total_mitigation_cost_vnd=mit_cost,
                    avoided_inventory_loss_vnd=avoided_loss,
                    net_economic_benefit_vnd=net_benefit,
                    benefit_cost_ratio=bcr,
                    is_fully_protected=pumps_assigned > 0,
                )
            )

        tot_neb = tot_avoided_loss - tot_mit_cost

        # TC-ERR-03: Insufficient pump resources warning & manual mitigation recommendation
        advisory = None
        if total_pumps == 0 and any(a.water_depth_cm > 15.0 for a in allocations):
            advisory = (
                "Cảnh báo thiếu hụt nguồn lực máy bơm (0 máy sẵn sàng). "
                "Đề xuất kích hoạt phương án phòng thủ thủ công: kê nâng pallet hàng hóa tối thiểu 30cm "
                "và đắp đê bao cát chắn nước tại các cửa kho."
            )

        return ResourceAllocationResult(
            solver_status=solver_status_enum,
            solve_time_ms=solve_time_ms,
            total_pumps_deployed=tot_pumps_used,
            total_workers_deployed=tot_workers_used,
            total_mitigation_cost_vnd=tot_mit_cost,
            total_avoided_inventory_loss_vnd=tot_avoided_loss,
            total_net_economic_benefit_vnd=tot_neb,
            allocations=allocations,
            advisory_notes=advisory,
        )
