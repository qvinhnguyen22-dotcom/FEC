# -*- coding: utf-8 -*-
"""Microeconomic Mathematical Formulas Single Source of Truth (F03 Economic Loss Engine).

Implements strict managerial economic accounting standards:
1. Rule 1: Strict separation between Loss (TEEL) and Mitigation Cost (C_mitigation). No double counting.
2. Rule 2: Cash-flow grounding (VND cash value auditable via financial invoices).
3. Rule 3: Opportunity cost calculated on Contribution Margin (20-30%), not gross revenue.
"""

from typing import Optional, List, Tuple, Union, Dict, Any


def calculate_p_stall(depth_cm: float, max_wading_depth_cm: Optional[float] = None) -> float:
    """Calculate empirical step probability P(stall | depth) of engine hydro-lock.

    Section 6.2.1 Step Function:
      - depth <= 20 cm: P(stall) = 0.00 (under vehicle ground clearance)
      - 20 cm < depth <= 30 cm: P(stall) = 0.15 (water wake risk from adjacent heavy vehicles)
      - 30 cm < depth <= 40 cm: P(stall) = 0.85 (water reaches air intake manifold)
      - depth > 40 cm: P(stall) = 1.00 (water enters combustion chambers, 100% hydro-lock)

    If max_wading_depth_cm is specified and exceeded, P(stall) = 1.00 immediately.
    """
    if depth_cm <= 0.0:
        return 0.0

    # Physical override if vehicle wading capacity is provided
    if max_wading_depth_cm is not None and max_wading_depth_cm > 0.0:
        if depth_cm > max_wading_depth_cm:
            return 1.0
        # If water reaches within 5cm of vehicle limit, probability escalates
        if depth_cm > (max_wading_depth_cm - 5.0):
            return max(0.85, 0.15 if depth_cm <= 30.0 else 0.85)

    if depth_cm <= 20.0:
        return 0.00
    elif depth_cm <= 30.0:
        return 0.15
    elif depth_cm <= 40.0:
        return 0.85
    else:
        return 1.00


def calculate_depth_damage_rate(water_depth_cm: float, pallet_height_cm: float = 15.0) -> float:
    """Calculate warehouse inventory damage rate Phi(d) from Depth-Damage Curve.

    Section 6.2.2 Curve:
      - 0 - 15 cm (Mức Xanh): Phi = 0.0% (Goods placed on standard 15cm pallets are 100% safe)
      - 15 - 30 cm (Mức Vàng): Phi = 15% - 30% (Water reaches cardboard box base, capillary soaking)
      - 30 - 45 cm (Mức Cam): Phi = 70% - 80% (Water submerses half the pallet tier)
      - > 45 cm (Mức Đỏ): Phi = 100% (Full submersion of ground tier goods)
    """
    if water_depth_cm <= pallet_height_cm:
        return 0.00

    if water_depth_cm <= 30.0:
        # Linear interpolation between 15% and 30%
        # At 15cm -> 0.15, at 30cm -> 0.30
        fraction = (water_depth_cm - 15.0) / 15.0
        return 0.15 + fraction * (0.30 - 0.15)
    elif water_depth_cm <= 45.0:
        # Linear interpolation between 70% and 80%
        # At 30cm -> 0.70, at 45cm -> 0.80
        fraction = (water_depth_cm - 30.0) / 15.0
        return 0.70 + fraction * (0.80 - 0.70)
    else:
        return 1.00


def calculate_fuel_cost(
    extra_distance_km: float,
    fuel_consumption_per_100km: float = 11.5,
    diesel_price_vnd: int = 22500,
) -> int:
    """Calculate extra detour fuel cost: Delta_Distance_km * (Fuel_Rate_L / 100) * Diesel_Price_VND."""
    if extra_distance_km <= 0.0 or fuel_consumption_per_100km <= 0.0 or diesel_price_vnd <= 0:
        return 0
    liters = extra_distance_km * (fuel_consumption_per_100km / 100.0)
    return int(round(liters * diesel_price_vnd))


def calculate_sla_delay_penalty(
    delayed_orders_count: int = 0,
    total_delay_hours: float = 0.0,
    hourly_rate_vnd: int = 500000,
    flat_contract_penalty_per_order_vnd: int = 2000000,
) -> int:
    """Calculate SLA delay compensation: Sum(delay_hours * hourly_rate) + flat_breach_penalty."""
    if delayed_orders_count <= 0 and total_delay_hours <= 0.0:
        return 0
    flat_penalty = max(0, delayed_orders_count) * max(0, flat_contract_penalty_per_order_vnd)
    hourly_penalty = max(0.0, total_delay_hours) * max(0, hourly_rate_vnd)
    return int(round(flat_penalty + hourly_penalty))


def calculate_stall_expected_loss(
    stalled_count: Union[int, float],
    recovery_cost_per_vehicle_vnd: int = 35000000,
) -> int:
    """Calculate hydro-lock recovery cost: stalled_count * recovery_cost."""
    if stalled_count <= 0 or recovery_cost_per_vehicle_vnd <= 0:
        return 0
    return int(round(stalled_count * recovery_cost_per_vehicle_vnd))


def calculate_logistics_loss(
    extra_fuel_cost_vnd: int,
    sla_delay_penalty_vnd: int,
    stall_recovery_cost_vnd: int,
) -> int:
    """Calculate C_logistics = C_extra_fuel + C_SLA_delay + C_stall_expected."""
    return max(0, extra_fuel_cost_vnd) + max(0, sla_delay_penalty_vnd) + max(0, stall_recovery_cost_vnd)


def calculate_inventory_loss(
    water_depth_cm: float,
    ground_inventory_value_vnd: int,
    pallet_height_cm: float = 15.0,
) -> Tuple[int, float]:
    """Calculate warehouse inventory damage C_inventory = Phi(d) * ground_inventory_value_vnd.

    Returns:
        (inventory_loss_vnd, damage_rate_percent)
    """
    if water_depth_cm <= 0.0 or ground_inventory_value_vnd <= 0:
        return 0, 0.0
    rate = calculate_depth_damage_rate(water_depth_cm, pallet_height_cm)
    loss = int(round(rate * ground_inventory_value_vnd))
    return loss, round(rate * 100.0, 2)


def calculate_opportunity_loss(
    cancelled_orders_gross_revenue_vnd: int,
    contribution_margin_rate: float = 0.25,
) -> Tuple[int, int]:
    """Calculate opportunity loss C_opportunity = gross_revenue * margin_rate.

    Rule 3: Cancelled orders only forfeit contribution margin (20-30%), not entire gross revenue.
    Returns:
        (lost_revenue_gross_vnd, lost_profit_opportunity_vnd)
    """
    if cancelled_orders_gross_revenue_vnd <= 0:
        return 0, 0
    margin = min(1.0, max(0.0, contribution_margin_rate))
    lost_profit = int(round(cancelled_orders_gross_revenue_vnd * margin))
    return cancelled_orders_gross_revenue_vnd, lost_profit


def calculate_teel(
    c_logistics_vnd: int,
    c_inventory_vnd: int,
    c_opportunity_vnd: int,
) -> int:
    """Calculate Total Expected Economic Loss TEEL = C_logistics + C_inventory + C_opportunity."""
    return max(0, c_logistics_vnd) + max(0, c_inventory_vnd) + max(0, c_opportunity_vnd)


def calculate_mitigation_cost(
    pump_count: int = 2,
    pump_operating_hours: float = 5.0,
    pump_fuel_consumption_l_per_h: float = 3.0,
    diesel_price_vnd: int = 22500,
    worker_count: int = 4,
    worker_overtime_hours: float = 4.0,
    worker_hourly_overtime_wage_vnd: int = 65000,
    barrier_sandbag_material_cost_vnd: int = 0,
) -> Tuple[int, int, int, int]:
    """Calculate defensive intervention expenditure C_mitigation = C_pump + C_worker + C_barrier.

    District 7 calibrated benchmark:
      - 2 pumps * 5h * 3 L/h * 22,500 VND/L = 675,000 VND
      - 4 workers * 4h * 65,000 VND/h = 1,040,000 VND
      - Total = 675,000 + 1,040,000 = 1,715,000 VND

    Returns:
        (pump_fuel_cost, worker_overtime_cost, barrier_cost, total_mitigation_cost)
    """
    pump_fuel = int(round(
        max(0, pump_count) * max(0.0, pump_operating_hours) * max(0.0, pump_fuel_consumption_l_per_h) * max(0, diesel_price_vnd)
    ))
    worker_pay = int(round(
        max(0, worker_count) * max(0.0, worker_overtime_hours) * max(0, worker_hourly_overtime_wage_vnd)
    ))
    barrier_cost = max(0, barrier_sandbag_material_cost_vnd)
    total = pump_fuel + worker_pay + barrier_cost
    return pump_fuel, worker_pay, barrier_cost, total


def calculate_gross_avoided_loss(teel_baseline_vnd: int, teel_optimized_vnd: int) -> int:
    """Gross_Avoided_Loss = max(0, TEEL_baseline - TEEL_optimized)."""
    return max(0, teel_baseline_vnd - teel_optimized_vnd)


def calculate_neb(gross_avoided_loss_vnd: int, total_mitigation_cost_vnd: int) -> int:
    """Net Economic Benefit NEB = Gross_Avoided_Loss - C_mitigation."""
    return gross_avoided_loss_vnd - total_mitigation_cost_vnd


def calculate_roi_multiplier(gross_avoided_loss_vnd: int, total_mitigation_cost_vnd: int) -> Tuple[Optional[float], str]:
    """Calculate ROI Multiplier = Gross_Avoided_Loss / C_mitigation.

    Returns:
        (float_ratio_or_none, formatted_string_e.g._'88.5x')
    """
    if total_mitigation_cost_vnd <= 0:
        if gross_avoided_loss_vnd > 0:
            return None, "Inf (Zero Cost)"
        return None, "N/A"
    ratio = gross_avoided_loss_vnd / float(total_mitigation_cost_vnd)
    return round(ratio, 3), f"{ratio:.1f}x"


def calculate_savings_rates(
    teel_baseline_vnd: int,
    gross_avoided_loss_vnd: int,
    neb_vnd: int,
) -> Tuple[float, float]:
    """Calculate Gross Avoided Loss Rate (%) and Net Savings Rate (%).

    Section 6.4:
      - Gross_Savings_Rate = (Gross_Avoided_Loss / TEEL_baseline) * 100% (81.5%)
      - Net_Savings_Rate = (NEB / TEEL_baseline) * 100% (80.6%)
    """
    if teel_baseline_vnd <= 0:
        return 0.0, 0.0
    gross_rate = (gross_avoided_loss_vnd / float(teel_baseline_vnd)) * 100.0
    net_rate = (neb_vnd / float(teel_baseline_vnd)) * 100.0
    return round(gross_rate, 3), round(net_rate, 3)
