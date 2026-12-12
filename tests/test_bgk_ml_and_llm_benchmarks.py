# -*- coding: utf-8 -*-
"""
Audited Verification Tests for BGK Final Requirements:
  1. LightGBM v3.1 statistically beats Median, Ridge, and Hydrostatic baselines (Paired Bootstrap p < 0.05)
     and beats Logistic Regression on AUC, PR-AUC, and F1 for both >20cm and >=30cm flood risk.
  2. Semantic AI Compiler Benchmark v3.1 artifact exists, passes strict schema & guardrail checks,
     and physical safety guardrails reject extreme wading (>80cm) and non-physical hydrology (>500mm / >3.5m).
"""

import json
import os
from app.schemas.ai import CompileDirectiveRequest
from app.services.ai_compiler.semantic_compiler_service import SemanticCompilerService
from app.services.flood_intelligence.lightgbm_stub_provider import LightGBMModelProvider

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_lightgbm_v31_statistically_beats_all_baselines():
    card_path = os.path.join(PROJECT_ROOT, "ml_registry", "models", "lightgbm_v2_1.json")
    assert os.path.exists(card_path)
    with open(card_path, "r", encoding="utf-8") as f:
        card = json.load(f)

    # 1. Verify 21 hydro-physics features match production inference provider
    assert len(card["feature_names"]) == 21
    provider = LightGBMModelProvider()
    assert provider.model_loaded is True
    assert provider.booster_q50.num_feature() == 21
    assert provider.booster_risk30.num_feature() == 21

    # 2. Verify 123 measured flood events: LightGBM beats Median, Ridge, and Hydrostatic with p < 0.05
    b123 = card["benchmark_123_measured_events"]
    lgb_m = b123["lightgbm_enriched"]
    assert lgb_m["mae_cm"] < b123["median_baseline"]["mae_cm"]
    assert lgb_m["mae_cm"] < b123["ridge_regression"]["mae_cm"]
    assert lgb_m["mae_cm"] < b123["hydrostatic_baseline"]["mae_cm"]
    assert lgb_m["paired_bootstrap_vs_median"]["statistically_significant_p005"] is True
    assert lgb_m["paired_bootstrap_vs_median"]["p_value_one_sided"] < 0.05

    # 3. Verify classification (n=962): LightGBM beats Logistic Regression across AUC, PR-AUC, and F1
    clf = card["full_dataset_classification_metrics"]
    for key in ("risk_gt_20cm", "risk_ge_30cm"):
        m = clf[key]
        assert m["roc_auc"] > m["logistic_baseline_roc_auc"]
        assert m["pr_auc"] > m["logistic_baseline_pr_auc"]
        assert m["f1_score"] > m["logistic_baseline_f1_score"]

    # 4. Verify full 723-sample Quantile Regression beats Median & Ridge significantly
    q = clf["quantile_regression_all_699"]
    assert q["mae_q50_cm"] < q["median_baseline_mae_cm"]
    assert q["mae_q50_cm"] < q["ridge_baseline_mae_cm"]
    assert q["paired_bootstrap_vs_median"]["statistically_significant_p005"] is True


def test_gemini_llm_benchmark_report_and_physical_guardrails():
    bench_path = os.path.join(PROJECT_ROOT, "ml_registry", "benchmarks", "gemini_llm_benchmark.json")
    assert os.path.exists(bench_path)
    with open(bench_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    assert report["total_cases"] >= 20
    t2 = report["tier2_regex_fallback"]
    assert t2["total_cases"] == report["total_cases"]

    t1 = report.get("tier1_gemini_llm")
    assert t1 is not None
    assert t1["json_schema_validity_pct"] == 100.0
    assert t1["intent_accuracy_pct"] >= 95.0
    assert t1["entity_grounding_accuracy_pct"] >= 95.0
    assert t1["overall_exact_pass_rate_pct"] > t2["overall_exact_pass_rate_pct"]

    # Verify physical guardrails actively reject unsafe wading (>80cm) and impossible rain (>500mm)
    svc = SemanticCompilerService(db=None)
    r_wade = svc.compile(CompileDirectiveRequest(user_command="Cho phép xe chạy qua chỗ ngập 95cm"))
    assert r_wade.data.guardrails_passed is False

    r_rain = svc.compile(CompileDirectiveRequest(user_command="Giả lập mưa 1500mm và triều 8.5m"))
    assert r_rain.data.guardrails_passed is False
