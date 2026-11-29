# -*- coding: utf-8 -*-
"""Google OR-Tools SCIP MILP EROE Solver (F05 Resource Response Engine).

Implements Piecewise-Linear Integer-Pump Drawdown Mixed-Integer Linear Programming:
  - Each mobile pump (150 m3/h) draws down local water depth by Delta_h_i cm depending
    on facility scale (WAREHOUSE: 20cm, FACTORY: 15cm, EPZ_HUB / PORT_DEPOT: 13cm).
  - Exact avoided loss at integer pump tier k:
      Avoided_Loss(i, k) = Loss_i(d_i) - Loss_i(max(0, d_i - k * Delta_h_i))
  - Auto-syncs available mobile pumps & workers from deduplicated cluster EmergencyStations
    when not explicitly overridden in the request.
  - Strictly preserves total_unmitigated_loss_vnd (100% facility Baseline invariant).
"""

import time
from typing import Optional, List, Dict, Tuple, Any
from sqlalchemy.orm import Session

from ortools.linear_solver import pywraplp

from app.models.schema import Facility, Scenario
from app.schemas.optimization import (
    SolverStatus,
    WarehouseAllocationItem,
    ResourceAllocationResult,
    ResourceAllocationRequest,
)
from app.services.economic_engine.formulas import calculate_inventory_loss
from app.services.flood_intelligence.hydrology_utils import (
    calculate_effective_flood_depth_cm,
    resolve_cluster_emergency_stations,
)


# Physical drawdown (cm per 150 m3/h mobile pump) & per-pump sandbag/manifold/barrier cost (VND)
FACILITY_DEFENSE_PROFILES: Dict[str, Tuple[float, int]] = {
    "WAREHOUSE":  (20.0, 150000),
    "FACTORY":    (15.0, 220000),
    "EPZ_HUB":    (13.0, 280000),
    "PORT_DEPOT": (13.0, 280000),
}


def _compute_facility_loss_parts(fac: Facility, depth_cm: float) -> Tuple[int, int]:
    """Compute (inventory_loss_vnd, production_downtime_loss_vnd) at given net water depth."""
    if depth_cm <= 15.0:
        return 0, 0
    inv_loss, _ = calculate_inventory_loss(
        water_depth_cm=depth_cm,
        ground_inventory_value_vnd=fac.inventory_value_vnd,
        pallet_height_cm=15.0,
    )
    downtime_hourly = getattr(fac, "hourly_downtime_loss_vnd", 0) or 0
    downtime_loss = 0
    if downtime_hourly > 0:
        disruption_hours = min(6.0, max(1.0, (depth_cm - 15.0) / 8.0))
        downtime_loss = int(round(downtime_hourly * disruption_hours))
    return inv_loss, downtime_loss


def _compute_facility_loss_at_depth(fac: Facility, depth_cm: float) -> int:
    """Compute combined inventory + production downtime loss (VND) at given net water depth."""
    inv_l, dt_l = _compute_facility_loss_parts(fac, depth_cm)
    return inv_l + dt_l


class MilpResourceAllocator:
    def __init__(self, db: Session):
        self.db = db

    def solve(
        self,
        facilities: List[Facility],
        scenario: Scenario,
        req: ResourceAllocationRequest,
    ) -> ResourceAllocationResult:
        """Solve SCIP MILP optimization for integer mobile pump & worker allocation."""
        start_time = time.time()

        if len(facilities) == 0:
            return ResourceAllocationResult(
                solver_status=SolverStatus.FEASIBLE,
                solve_time_ms=0,
                total_pumps_deployed=0,
                total_workers_deployed=0,
                available_pumps_pool=0,
                available_workers_pool=0,
                total_unmitigated_loss_vnd=0,
                total_mitigation_cost_vnd=0,
                total_avoided_inventory_loss_vnd=0,
                total_net_economic_benefit_vnd=0,
                allocations=[],
            )

        # 1. Resolve available mobile pumps & workers (explicit override or cluster EmergencyStations)
        _, station_pumps, station_workers = resolve_cluster_emergency_stations(
            self.db,
            getattr(scenario, "dataset_version_id", None),
            facilities,
        )
        default_pumps = station_pumps if station_pumps > 0 else max(3, min(6, len(facilities)))
        default_workers = station_workers if station_workers > 0 else max(8, default_pumps * 3)

        total_pumps = req.available_mobile_pumps if req.available_mobile_pumps is not None else default_pumps
        total_workers = req.available_workers if req.available_workers is not None else default_workers
        budget_cap = (
            req.mitigation_budget_cap_vnd
            if req.mitigation_budget_cap_vnd is not None
            else (scenario.mitigation_budget_cap_vnd if scenario.mitigation_budget_cap_vnd is not None else 10000000)
        )

        unit_pump_cost = req.unit_pump_cost_vnd
        unit_worker_cost = req.unit_worker_cost_vnd

        # 2. Compute UNIFIED Hybrid LightGBM + River-Distance local water depth per facility
        #    (Exact same hydrological engine that colors the GIS Map -> zero road vs warehouse schism!)
        from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider

        fac_depths: Dict[str, float] = {}
        unmitigated_losses: Dict[str, int] = {}
        unmitigated_downtime: Dict[str, int] = {}

        lgb_surface_map: Dict[str, float] = {}
        try:
            lgb_provider = LightGBMModelProvider()
            if lgb_provider.model_loaded:
                fac_elevs = {fac.id: 1.10 for fac in facilities}
                fac_coords = {fac.id: (float(fac.lat), float(fac.lng)) for fac in facilities}
                lgb_surface_map = lgb_provider.predict_flood_depths(
                    segment_elevations=fac_elevs,
                    horizon_min=90,
                    rainfall_accum_3h_mm=float(scenario.rainfall_accum_3h_mm),
                    peak_tide_level_m=float(scenario.peak_tide_level_m),
                    segment_coords=fac_coords,
                )
        except Exception:
            lgb_surface_map = {}

        for fac in facilities:
            offset_cm = max(0.0, float(fac.ground_elevation_offset_cm or 0.0))
            if fac.id in lgb_surface_map:
                if float(scenario.rainfall_accum_3h_mm) < 5.0 and float(scenario.peak_tide_level_m) <= 1.35:
                    local_depth = 0.0
                else:
                    local_depth = round(max(0.0, float(lgb_surface_map[fac.id]) - offset_cm), 1)
            else:
                local_depth = calculate_effective_flood_depth_cm(
                    rainfall_3h_mm=scenario.rainfall_accum_3h_mm,
                    peak_tide_m=scenario.peak_tide_level_m,
                    lat=float(fac.lat),
                    lng=float(fac.lng),
                    elevation_m=1.10,
                    ground_offset_cm=offset_cm,
                )
            fac_depths[fac.id] = local_depth
            inv_l, dt_l = _compute_facility_loss_parts(fac, local_depth)
            unmitigated_losses[fac.id] = inv_l + dt_l
            unmitigated_downtime[fac.id] = dt_l

        total_unmitigated_loss = sum(unmitigated_losses.values())
        max_fac_depth = max(fac_depths.values(), default=0.0)

        # Dry / Safe local conditions: all facilities below 15cm pallet height (0 inventory loss)
        if total_unmitigated_loss == 0 and max_fac_depth < 15.0:
            dry_allocs = [
                WarehouseAllocationItem(
                    facility_id=fac.id,
                    facility_name=fac.name,
                    ground_inventory_value_vnd=fac.inventory_value_vnd,
                    water_depth_cm=fac_depths[fac.id],
                    residual_water_depth_cm=fac_depths[fac.id],
                    pumps_allocated=0,
                    workers_allocated=0,
                    pump_cost_vnd=0,
                    worker_cost_vnd=0,
                    barrier_cost_vnd=0,
                    total_mitigation_cost_vnd=0,
                    unmitigated_loss_vnd=0,
                    residual_loss_vnd=0,
                    avoided_inventory_loss_vnd=0,
                    net_economic_benefit_vnd=0,
                    benefit_cost_ratio=1.0,
                    is_fully_protected=True,
                )
                for fac in facilities
            ]
            return ResourceAllocationResult(
                solver_status=SolverStatus.OPTIMAL,
                solve_time_ms=int((time.time() - start_time) * 1000),
                total_pumps_deployed=0,
                total_workers_deployed=0,
                available_pumps_pool=total_pumps,
                available_workers_pool=total_workers,
                total_unmitigated_loss_vnd=0,
                total_mitigation_cost_vnd=0,
                total_avoided_inventory_loss_vnd=0,
                total_net_economic_benefit_vnd=0,
                allocations=dry_allocs,
                advisory_notes=(
                    "Mực nước tại tất cả cơ sở/kho bãi đều dưới ngưỡng pallet an toàn (< 15 cm). "
                    "Không cần điều động máy bơm di động hay nhân lực ứng cứu."
                ),
            )

        # 3. Priority & Exclusive All-Pumps Setup
        priority_ids = set(getattr(req, "priority_facility_ids", None) or [])
        matched_priority_facs = [f for f in facilities if f.id in priority_ids]
        allocate_all_exclusive = bool(getattr(req, "allocate_all_to_priority", False)) and bool(matched_priority_facs)

        # Compute unconstrained multi-facility benchmark NEB for accurate Trade-off advisory
        benchmark_multi_neb: Optional[int] = None
        if allocate_all_exclusive:
            std_req = req.model_copy(
                update={
                    "allocate_all_to_priority": False,
                    "priority_facility_ids": [],
                    "available_mobile_pumps": total_pumps,
                    "available_workers": total_workers,
                }
            )
            std_res = self.solve(facilities=facilities, scenario=scenario, req=std_req)
            benchmark_multi_neb = std_res.total_net_economic_benefit_vnd

        # 4. Build Exact Piecewise-Linear SCIP MILP Model
        solver = pywraplp.Solver.CreateSolver("SCIP")
        if not solver:
            solver = pywraplp.Solver.CreateSolver("CBC")

        num_fac = len(facilities)
        excluded_ids = set(req.excluded_facility_ids or [])
        pump_targets: Dict[str, int] = {
            str(fid): max(0, int(cnt))
            for fid, cnt in (req.facility_pump_targets or {}).items()
        }
        for fid, cnt in pump_targets.items():
            if cnt == 0:
                excluded_ids.add(fid)

        z: Dict[Tuple[int, int], Any] = {}
        y: Dict[int, Any] = {}
        tier_avoided: Dict[Tuple[int, int], int] = {}
        tier_residual_depth: Dict[Tuple[int, int], float] = {}
        tier_barrier_cost: Dict[Tuple[int, int], int] = {}
        fac_max_k: Dict[int, int] = {}

        for i, fac in enumerate(facilities):
            f_type = str(getattr(fac, "facility_type", "WAREHOUSE") or "WAREHOUSE").upper()
            delta_h, barrier_base = FACILITY_DEFENSE_PROFILES.get(f_type, (16.0, 600000))
            base_depth = fac_depths[fac.id]
            base_loss = unmitigated_losses[fac.id]

            if total_pumps <= 0 or fac.id in excluded_ids:
                max_k = 0
            elif allocate_all_exclusive:
                max_k = total_pumps if fac.id in priority_ids else 0
            elif fac.id in pump_targets and pump_targets[fac.id] > 0:
                cap_k = int(fac.mobile_pumps_capacity or 3)
                max_k = min(total_pumps, max(cap_k, pump_targets[fac.id]))
            else:
                cap_k = int(fac.mobile_pumps_capacity or 3)
                max_k = min(total_pumps, max(1, cap_k))
            fac_max_k[i] = max_k

            for k in range(max_k + 1):
                z[(i, k)] = solver.BoolVar(f"z_{i}_{k}")
                res_d = round(max(0.0, base_depth - k * delta_h), 1)
                res_l = _compute_facility_loss_at_depth(fac, res_d)
                tier_residual_depth[(i, k)] = res_d
                tier_avoided[(i, k)] = max(0, base_loss - res_l)
                tier_barrier_cost[(i, k)] = k * barrier_base if k >= 1 else 0

            # Exactly one pump tier selected per facility: sum_k z[i, k] == 1
            one_tier = solver.Constraint(1, 1, f"OneTier_{i}")
            for k in range(max_k + 1):
                one_tier.SetCoefficient(z[(i, k)], 1)

            y[i] = solver.IntVar(0, max(0, total_workers), f"y_{i}")

        # 5. Objective Function: Maximize Exact Net Economic Benefit (+ lexical commander priority / exact pump target)
        priority_bonus = 5_000_000_000
        objective = solver.Objective()
        for i, fac in enumerate(facilities):
            max_k = fac_max_k[i]
            is_prio = fac.id in priority_ids and fac.id not in excluded_ids
            exact_target = pump_targets.get(fac.id)
            for k in range(max_k + 1):
                avoid_k = tier_avoided[(i, k)]
                pump_and_barrier = k * unit_pump_cost + tier_barrier_cost[(i, k)]
                if exact_target is not None and exact_target > 0 and fac.id not in excluded_ids:
                    capped_t = min(max_k, exact_target)
                    # Strongly prefer reaching exact commander target (or as close as feasible under budget)
                    closeness_bonus = priority_bonus * (capped_t - abs(k - capped_t))
                    coeff = closeness_bonus + (avoid_k - pump_and_barrier)
                elif allocate_all_exclusive and is_prio:
                    # Concentrate maximum feasible pumps on prioritized facility
                    coeff = priority_bonus * k + (avoid_k - pump_and_barrier)
                else:
                    prio_boost = (priority_bonus * (1 if k >= 1 else 0)) if (is_prio and (unmitigated_losses[fac.id] > 0 or fac_depths[fac.id] > 10.0)) else 0
                    coeff = (avoid_k - pump_and_barrier) + prio_boost
                objective.SetCoefficient(z[(i, k)], coeff)
            objective.SetCoefficient(y[i], -unit_worker_cost)
        objective.SetMaximization()

        # 6. Global Resource & Budget Constraints
        # Constraint 1: Total mobile pumps deployed <= total_pumps
        pump_ct = solver.Constraint(0, max(0, total_pumps), "TotalPumps")
        for i in range(num_fac):
            for k in range(1, fac_max_k[i] + 1):
                pump_ct.SetCoefficient(z[(i, k)], k)

        # Constraint 2: Total workers deployed <= total_workers
        worker_ct = solver.Constraint(0, max(0, total_workers), "TotalWorkers")
        for i in range(num_fac):
            worker_ct.SetCoefficient(y[i], 1)

        # Constraint 3: Mitigation Budget Cap (pumps + barriers + workers <= budget_cap)
        budget_ct = solver.Constraint(0, max(0, budget_cap), "BudgetCap")
        for i in range(num_fac):
            for k in range(1, fac_max_k[i] + 1):
                budget_ct.SetCoefficient(z[(i, k)], k * unit_pump_cost + tier_barrier_cost[(i, k)])
            budget_ct.SetCoefficient(y[i], unit_worker_cost)

        # Constraint 4: Coupling between pumps & operators (min_w * P_i <= y_i <= 4 * P_i)
        min_w = 2 if total_workers >= 2 else (1 if total_workers >= 1 else 0)
        for i in range(num_fac):
            up_ct = solver.Constraint(-solver.infinity(), 0, f"CouplingUp_{i}")
            up_ct.SetCoefficient(y[i], 1)
            for k in range(1, fac_max_k[i] + 1):
                up_ct.SetCoefficient(z[(i, k)], -4 * k)

            if min_w > 0:
                low_ct = solver.Constraint(0, solver.infinity(), f"CouplingLow_{i}")
                low_ct.SetCoefficient(y[i], 1)
                for k in range(1, fac_max_k[i] + 1):
                    low_ct.SetCoefficient(z[(i, k)], -min_w * k)

        # 7. Solve
        status = solver.Solve()
        solve_time_ms = int((time.time() - start_time) * 1000)

        solver_status_enum = (
            SolverStatus.OPTIMAL
            if status == pywraplp.Solver.OPTIMAL
            else (SolverStatus.FEASIBLE if status == pywraplp.Solver.FEASIBLE else SolverStatus.INFEASIBLE)
        )

        # 8. Extract Exact Allocation Items
        allocations: List[WarehouseAllocationItem] = []
        tot_pumps_used = 0
        tot_workers_used = 0
        tot_mit_cost = 0
        tot_avoided_loss = 0

        for i, fac in enumerate(facilities):
            chosen_k = 0
            if solver_status_enum != SolverStatus.INFEASIBLE:
                for k in range(fac_max_k[i] + 1):
                    if z[(i, k)].solution_value() > 0.5:
                        chosen_k = k
                        break
            workers_assigned = int(round(y[i].solution_value())) if solver_status_enum != SolverStatus.INFEASIBLE else 0

            pump_cost = chosen_k * unit_pump_cost
            barrier_cost = tier_barrier_cost[(i, chosen_k)]
            worker_cost = workers_assigned * unit_worker_cost
            mit_cost = pump_cost + barrier_cost + worker_cost

            base_loss = unmitigated_losses[fac.id]
            avoided_loss = tier_avoided[(i, chosen_k)]
            residual_loss = max(0, base_loss - avoided_loss)
            residual_depth = tier_residual_depth[(i, chosen_k)]
            net_benefit = avoided_loss - mit_cost
            bcr = round(avoided_loss / float(mit_cost), 2) if mit_cost > 0 else (1.0 if base_loss == 0 else 0.0)

            is_fully_prot = (residual_depth <= 15.0) or (chosen_k > 0 and residual_loss == 0)

            tot_pumps_used += chosen_k
            tot_workers_used += workers_assigned
            tot_mit_cost += mit_cost
            tot_avoided_loss += avoided_loss

            allocations.append(
                WarehouseAllocationItem(
                    facility_id=fac.id,
                    facility_name=fac.name,
                    ground_inventory_value_vnd=fac.inventory_value_vnd,
                    water_depth_cm=fac_depths[fac.id],
                    residual_water_depth_cm=residual_depth,
                    pumps_allocated=chosen_k,
                    workers_allocated=workers_assigned,
                    pump_cost_vnd=pump_cost,
                    worker_cost_vnd=worker_cost,
                    barrier_cost_vnd=barrier_cost,
                    total_mitigation_cost_vnd=mit_cost,
                    downtime_loss_vnd=unmitigated_downtime.get(fac.id, 0),
                    unmitigated_loss_vnd=base_loss,
                    residual_loss_vnd=residual_loss,
                    avoided_inventory_loss_vnd=avoided_loss,
                    net_economic_benefit_vnd=net_benefit,
                    benefit_cost_ratio=bcr,
                    is_fully_protected=is_fully_prot,
                )
            )

        tot_neb = tot_avoided_loss - tot_mit_cost

        # Advisory & Trade-off Notes
        advisory = None
        if total_pumps == 0 and any(a.water_depth_cm > 15.0 for a in allocations):
            advisory = (
                "Cảnh báo thiếu hụt nguồn lực máy bơm (0 máy sẵn sàng). "
                "Đề xuất kích hoạt phương án phòng thủ thủ công: kê nâng pallet hàng hóa tối thiểu 30cm "
                "và đắp đê bao cát chắn nước tại các cửa kho."
            )
        elif allocate_all_exclusive:
            prio_names = ", ".join(f.name for f in matched_priority_facs)
            unprotected_flooded = sum(
                1 for a in allocations if a.facility_id not in priority_ids and a.water_depth_cm > 15.0
            )
            neb_gap = max(0, (benchmark_multi_neb or 0) - tot_neb)
            advisory = (
                f"Cảnh báo đánh đổi kinh tế (Trade-off): Đã dồn toàn bộ {tot_pumps_used}/{total_pumps} máy bơm "
                f"({tot_workers_used} nhân lực) cho {prio_names} theo chỉ thị tập trung độc quyền. "
            )
            if neb_gap > 0 or unprotected_flooded > 0:
                advisory += (
                    f"Phương án tập trung này có tổng NEB thấp hơn phương án tối ưu đa điểm "
                    f"{neb_gap:,} VNĐ và để trống bảo vệ tại {unprotected_flooded} cơ sở ngập khác."
                )
            else:
                advisory += "Chưa ghi nhận tổn thất đánh đổi bổ sung tại các cơ sở còn lại."

        return ResourceAllocationResult(
            solver_status=solver_status_enum,
            solve_time_ms=solve_time_ms,
            total_pumps_deployed=tot_pumps_used,
            total_workers_deployed=tot_workers_used,
            available_pumps_pool=total_pumps,
            available_workers_pool=total_workers,
            total_unmitigated_loss_vnd=total_unmitigated_loss,
            total_mitigation_cost_vnd=tot_mit_cost,
            total_avoided_inventory_loss_vnd=tot_avoided_loss,
            total_net_economic_benefit_vnd=tot_neb,
            allocations=allocations,
            advisory_notes=advisory,
        )
