# -*- coding: utf-8 -*-
"""Scenario Builder Service (What-If Simulation, Dynamic Forecast, Full Optimization, and Comparative Analytics)."""

from datetime import datetime, timezone
import time
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from app.models.schema import (
    Scenario,
    DatasetVersion,
    OptimizationRun,
    EconomicLedger,
    RoadSegment,
    FloodPrediction,
)
from app.schemas.scenario import (
    ScenarioPresetItem,
    ScenarioCreateRequest,
    ScenarioUpdateRequest,
    ScenarioResponse,
    ScenarioExecutionResult,
    ScenarioComparisonRequest,
    ScenarioMetricItem,
    ScenarioComparisonResponse,
)
from app.schemas.flood import ForecastRequest
from app.schemas.optimization import FullOptimizationRequest
from app.services.flood_intelligence.prediction_manager import FloodPredictionManager
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator

PRESET_SCENARIOS: List[ScenarioPresetItem] = [
    ScenarioPresetItem(
        preset_id="PRESET_Q7_HISTORIC_TIDE",
        name="Triều Cường Lịch Sử Quận 7 (20/10/2023)",
        description="Tái hiện sự kiện triều cường lịch sử 1.68m kết hợp mưa dông 85mm trên địa bàn Quận 7, TP.HCM.",
        rainfall_accum_3h_mm=85.0,
        peak_tide_level_m=1.68,
        mitigation_budget_cap_vnd=10000000,
        category="HISTORIC_FLOOD",
    ),
    ScenarioPresetItem(
        preset_id="PRESET_Q7_EXTREME_COMBO",
        name="Mưa Cực Đoan Kết Hợp Đỉnh Triều Cường Kỷ Lục",
        description="Kịch bản siêu ngập: Lượng mưa cực đoan 150mm trong 3 giờ kết hợp đỉnh triều 1.80m gây ngập diện rộng toàn bộ tuyến Huỳnh Tấn Phát và Trần Xuân Soạn.",
        rainfall_accum_3h_mm=150.0,
        peak_tide_level_m=1.80,
        mitigation_budget_cap_vnd=25000000,
        category="EXTREME_WEATHER",
    ),
    ScenarioPresetItem(
        preset_id="PRESET_Q7_BUDGET_AUSTERITY",
        name="Cắt Giảm Ngân Sách Khẩn Cấp (Stress-Test)",
        description="Mô phỏng điều kiện triều 1.65m và mưa 60mm nhưng ngân sách can thiệp bị siết chặt chỉ còn 2.000.000 VNĐ, thử thách khả năng ưu tiên nguồn lực của thuật toán.",
        rainfall_accum_3h_mm=60.0,
        peak_tide_level_m=1.65,
        mitigation_budget_cap_vnd=2000000,
        category="BUDGET_AUSTERITY",
    ),
]


class ScenarioService:
    """Service managing What-If scenarios lifecycle, execution, and multi-scenario comparison."""

    def __init__(self, db: Session):
        self.db = db
        self.flood_manager = FloodPredictionManager()
        self.orchestrator = OptimizationOrchestrator(db)

    def get_presets(self) -> List[ScenarioPresetItem]:
        """Return predefined demo scenario presets for 3-minute quick exploration."""
        return PRESET_SCENARIOS

    def create_scenario(self, req: ScenarioCreateRequest) -> ScenarioResponse:
        """Create or clone a What-If scenario."""
        version_id = req.dataset_version_id
        if not version_id:
            # Pick latest dataset version
            latest_ver = self.db.query(DatasetVersion).order_by(desc(DatasetVersion.created_at)).first()
            if not latest_ver:
                raise ValueError("Không tìm thấy DatasetVersion nào trong cơ sở dữ liệu. Vui lòng nạp dữ liệu trước.")
            version_id = latest_ver.id

        rainfall = req.rainfall_accum_3h_mm
        tide = req.peak_tide_level_m
        budget = req.mitigation_budget_cap_vnd

        if req.base_scenario_id:
            base_sc = self.db.query(Scenario).filter(Scenario.id == req.base_scenario_id).first()
            if base_sc:
                if req.rainfall_accum_3h_mm == 85.0 and base_sc.rainfall_accum_3h_mm != 85.0:
                    rainfall = base_sc.rainfall_accum_3h_mm
                if req.peak_tide_level_m == 1.68 and base_sc.peak_tide_level_m != 1.68:
                    tide = base_sc.peak_tide_level_m
                if req.mitigation_budget_cap_vnd == 10000000 and base_sc.mitigation_budget_cap_vnd != 10000000:
                    budget = base_sc.mitigation_budget_cap_vnd

        scenario = Scenario(
            dataset_version_id=version_id,
            name=req.name,
            rainfall_accum_3h_mm=rainfall,
            peak_tide_level_m=tide,
            mitigation_budget_cap_vnd=budget,
        )
        self.db.add(scenario)
        self.db.commit()
        self.db.refresh(scenario)

        return self._format_scenario_response(scenario)

    def list_scenarios(self, skip: int = 0, limit: int = 50) -> Tuple[List[ScenarioResponse], int]:
        """Retrieve paginated list of scenarios with their latest run outcomes."""
        total = self.db.query(Scenario).count()
        scenarios = (
            self.db.query(Scenario)
            .order_by(desc(Scenario.created_at))
            .offset(skip)
            .limit(limit)
            .all()
        )
        return [self._format_scenario_response(sc) for sc in scenarios], total

    def get_scenario(self, scenario_id: str) -> ScenarioResponse:
        """Fetch scenario by ID."""
        sc = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
        if not sc:
            raise ValueError(f"Không tìm thấy kịch bản với ID '{scenario_id}'.")
        return self._format_scenario_response(sc)

    def update_scenario(self, scenario_id: str, req: ScenarioUpdateRequest) -> ScenarioResponse:
        """Update scenario parameters."""
        sc = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
        if not sc:
            raise ValueError(f"Không tìm thấy kịch bản với ID '{scenario_id}'.")

        if req.name is not None:
            sc.name = req.name
        if req.rainfall_accum_3h_mm is not None:
            sc.rainfall_accum_3h_mm = req.rainfall_accum_3h_mm
        if req.peak_tide_level_m is not None:
            sc.peak_tide_level_m = req.peak_tide_level_m
        if req.mitigation_budget_cap_vnd is not None:
            sc.mitigation_budget_cap_vnd = req.mitigation_budget_cap_vnd

        self.db.commit()
        self.db.refresh(sc)
        return self._format_scenario_response(sc)

    def delete_scenario(self, scenario_id: str) -> bool:
        """Delete scenario and cascade associations."""
        sc = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
        if not sc:
            return False
        self.db.delete(sc)
        self.db.commit()
        return True

    def execute_scenario(
        self,
        scenario_id: str,
        preferred_provider: str = "synthetic",
    ) -> ScenarioExecutionResult:
        """
        Execute end-to-end simulation for a scenario:
        1. Dynamic flood nowcast across 5 horizons.
        2. OR-Tools VRPTW-F routing + SCIP MILP pump allocation.
        3. Financial ledger generation and persistence.
        """
        start_time = time.time()
        sc = self.db.query(Scenario).filter(Scenario.id == scenario_id).first()
        if not sc:
            raise ValueError(f"Không tìm thấy kịch bản với ID '{scenario_id}'.")

        # 1. Step 1: Execute dynamic flood forecast and persist predictions
        forecast_req = ForecastRequest(
            scenario_id=sc.id,
            rainfall_accum_3h_mm=sc.rainfall_accum_3h_mm,
            peak_tide_level_m=sc.peak_tide_level_m,
            horizons_min=[30, 60, 90, 120, 180],
            provider_name=preferred_provider,
        )
        forecast_resp = self.flood_manager.execute_nowcast(forecast_req, self.db)

        # 2. Step 2: Run Optimization Orchestrator
        full_opt_req = FullOptimizationRequest(
            scenario_id=sc.id,
        )
        opt_resp = self.orchestrator.run_full_optimization(full_opt_req, persist_to_db=True)

        solve_time_ms = int((time.time() - start_time) * 1000)
        scenario_resp = self._format_scenario_response(sc)

        forecast_summary = {
            "total_segments_evaluated": forecast_resp.total_segments_evaluated,
            "severity_counts": forecast_resp.summary_by_severity,
            "provider_name": forecast_resp.provider_metadata.provider_name,
            "provenance": forecast_resp.provider_metadata.provenance_label,
        }

        # Lookup persisted ledger ID
        persisted_ledger = (
            self.db.query(EconomicLedger)
            .filter(EconomicLedger.run_id == opt_resp.run_id)
            .first()
        )
        ledger_id_val = persisted_ledger.id if persisted_ledger else None

        return ScenarioExecutionResult(
            scenario=scenario_resp,
            forecast_summary=forecast_summary,
            optimization_summary=opt_resp.financial_ledger.model_dump(),
            run_id=opt_resp.run_id,
            ledger_id=ledger_id_val,
            solve_time_ms=solve_time_ms,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def compare_scenarios(self, req: ScenarioComparisonRequest) -> ScenarioComparisonResponse:
        """
        Execute side-by-side comparison across 2 to 10 scenarios.
        Guarantees that every scenario has authentic, non-random calculated metrics.
        """
        scenario_metrics: List[ScenarioMetricItem] = []

        for sc_id in req.scenario_ids:
            sc = self.db.query(Scenario).filter(Scenario.id == sc_id).first()
            if not sc:
                continue

            # Check if an OptimizationRun and EconomicLedger already exist
            latest_run = (
                self.db.query(OptimizationRun)
                .filter(OptimizationRun.scenario_id == sc.id)
                .order_by(desc(OptimizationRun.created_at))
                .first()
            )

            latest_ledger = None
            if latest_run:
                latest_ledger = (
                    self.db.query(EconomicLedger)
                    .filter(EconomicLedger.run_id == latest_run.id)
                    .first()
                )

            # If no run exists, execute it now to ensure mathematical grounding
            if not latest_run or not latest_ledger:
                exec_result = self.execute_scenario(sc.id)
                latest_run = (
                    self.db.query(OptimizationRun)
                    .filter(OptimizationRun.scenario_id == sc.id)
                    .order_by(desc(OptimizationRun.created_at))
                    .first()
                )
                latest_ledger = (
                    self.db.query(EconomicLedger)
                    .filter(EconomicLedger.run_id == latest_run.id)
                    .first()
                )

            orders_serviced = len(latest_run.dispatch_plans) if latest_run and latest_run.dispatch_plans else 0
            pumps_deployed = 0
            if latest_ledger and latest_ledger.total_mitigation_cost_vnd > 0:
                pumps_deployed = max(1, latest_ledger.total_mitigation_cost_vnd // 700000)

            item = ScenarioMetricItem(
                scenario_id=sc.id,
                scenario_name=sc.name,
                rainfall_mm=sc.rainfall_accum_3h_mm,
                peak_tide_m=sc.peak_tide_level_m,
                budget_cap_vnd=sc.mitigation_budget_cap_vnd,
                baseline_teel_vnd=latest_ledger.baseline_teel_vnd if latest_ledger else 0,
                optimized_teel_vnd=latest_ledger.optimized_teel_vnd if latest_ledger else 0,
                gross_avoided_loss_vnd=latest_ledger.gross_avoided_loss_vnd if latest_ledger else 0,
                total_mitigation_cost_vnd=latest_ledger.total_mitigation_cost_vnd if latest_ledger else 0,
                net_economic_benefit_vnd=latest_ledger.net_economic_benefit_vnd if latest_ledger else 0,
                roi_multiplier=latest_ledger.roi_multiplier if latest_ledger else "0.0x",
                gross_savings_rate_percent=latest_ledger.savings_rate_percent if latest_ledger else 0.0,
                net_savings_rate_percent=latest_ledger.net_savings_rate_percent if latest_ledger else 0.0,
                solver_status=latest_run.solver_status if latest_run else "NOT_SOLVED",
                orders_serviced=orders_serviced,
                pumps_deployed=pumps_deployed,
            )
            scenario_metrics.append(item)

        if not scenario_metrics:
            raise ValueError("Không có kịch bản hợp lệ nào để so sánh.")

        # Find best performers
        best_neb_item = max(scenario_metrics, key=lambda m: m.net_economic_benefit_vnd)

        def parse_roi(roi_str: str) -> float:
            try:
                return float(roi_str.replace("x", "").strip())
            except Exception:
                return 0.0

        highest_roi_item = max(scenario_metrics, key=lambda m: parse_roi(m.roi_multiplier))

        # Build managerial comparative analysis
        analysis_lines = [
            f"BÁO CÁO PHÂN TÍCH SO SÁNH HIỆU QUẢ KINH TẾ GIỮA {len(scenario_metrics)} KỊCH BẢN:",
            f"- Kịch bản có Lợi ích Kinh tế Ròng (NEB) cao nhất: '{best_neb_item.scenario_name}' với NEB đạt {best_neb_item.net_economic_benefit_vnd:,} VNĐ.",
            f"- Kịch bản có Tỷ suất Lợi nhuận Can thiệp (ROI) cao nhất: '{highest_roi_item.scenario_name}' với ROI {highest_roi_item.roi_multiplier}.",
        ]
        for m in scenario_metrics:
            analysis_lines.append(
                f"  • [{m.scenario_name}] Mưa {m.rainfall_mm}mm, Triều {m.peak_tide_m}m: "
                f"Tổn thất cơ sở TEEL {m.baseline_teel_vnd:,} VNĐ -> Sau tối ưu {m.optimized_teel_vnd:,} VNĐ "
                f"(Tránh được {m.gross_avoided_loss_vnd:,} VNĐ, Tiết kiệm ròng {m.net_savings_rate_percent:.1f}%)."
            )

        return ScenarioComparisonResponse(
            compared_scenarios=scenario_metrics,
            best_neb_scenario_id=best_neb_item.scenario_id,
            best_neb_scenario_name=best_neb_item.scenario_name,
            highest_roi_scenario_id=highest_roi_item.scenario_id,
            highest_roi_multiplier=highest_roi_item.roi_multiplier,
            comparative_analysis="\n".join(analysis_lines),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def _format_scenario_response(self, sc: Scenario) -> ScenarioResponse:
        """Helper to serialize Scenario with latest run context."""
        latest_run = (
            self.db.query(OptimizationRun)
            .filter(OptimizationRun.scenario_id == sc.id)
            .order_by(desc(OptimizationRun.created_at))
            .first()
        )
        latest_run_id = latest_run.id if latest_run else None
        latest_status = latest_run.solver_status if latest_run else None

        latest_ledger_dict = None
        if latest_run:
            ledger = (
                self.db.query(EconomicLedger)
                .filter(EconomicLedger.run_id == latest_run.id)
                .first()
            )
            if ledger:
                latest_ledger_dict = {
                    "id": ledger.id,
                    "baseline_teel_vnd": ledger.baseline_teel_vnd,
                    "optimized_teel_vnd": ledger.optimized_teel_vnd,
                    "gross_avoided_loss_vnd": ledger.gross_avoided_loss_vnd,
                    "total_mitigation_cost_vnd": ledger.total_mitigation_cost_vnd,
                    "net_economic_benefit_vnd": ledger.net_economic_benefit_vnd,
                    "roi_multiplier": ledger.roi_multiplier,
                    "savings_rate_percent": ledger.savings_rate_percent,
                    "net_savings_rate_percent": ledger.net_savings_rate_percent,
                    "provenance": ledger.provenance,
                }

        created_str = sc.created_at.isoformat() if sc.created_at else datetime.now(timezone.utc).isoformat()
        return ScenarioResponse(
            id=sc.id,
            dataset_version_id=sc.dataset_version_id,
            name=sc.name,
            rainfall_accum_3h_mm=sc.rainfall_accum_3h_mm,
            peak_tide_level_m=sc.peak_tide_level_m,
            mitigation_budget_cap_vnd=sc.mitigation_budget_cap_vnd,
            created_at=created_str,
            latest_optimization_run_id=latest_run_id,
            latest_solver_status=latest_status,
            latest_ledger=latest_ledger_dict,
        )
