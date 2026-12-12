# -*- coding: utf-8 -*-
"""
Phase 1 - Step 2: Real Data Feature Engineering, Astronomical Tide Calculation,
Strict Group-by-Date Cross-Validation, Bootstrap 95% CIs, and LightGBM Training.

Reads 100% real data from C:\\FEC_PROJECT\\data\\raw\\:
  - ird_hcmc_flood_events_425.csv (425 IRD flood events, doi:10.23708/8Y16HU)
  - open_meteo_dem_elevations_425.csv (Open-Meteo Copernicus DEM)
  - open_meteo_era5_hcmc_daily_2002_2026.csv (Open-Meteo ERA5 Historical Hourly -> Daily aggregations)
  - ird_hcmc_water_bodies_2430.csv (2,430 HCMC rivers & canals)

Produces:
  - C:\\FEC_PROJECT\\data\\processed\\hcmc_flood_ml_dataset.csv
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_model.txt (q50 median depth booster)
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_q10.txt (q10 lower quantile booster)
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_q90.txt (q90 upper quantile booster)
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_risk_20cm.txt (P(depth > 20cm) booster)
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_risk_30cm.txt (P(depth >= 30cm) booster)
  - C:\\FEC_PROJECT\\ml_registry\\models\\lightgbm_v2_1.json (Audited real model card)
"""

import os
import sys
import json
import math
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    roc_auc_score,
    average_precision_score,
    f1_score,
    brier_score_loss,
    accuracy_score,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
PROC_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
MODEL_DIR = os.path.join(PROJECT_ROOT, "ml_registry", "models")
os.makedirs(PROC_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)

FEATURE_COLS = [
    "elevation_dem_m",
    "dist_to_water_m",
    "rain_1h_max_mm",
    "rain_3h_max_mm",
    "rain_6h_max_mm",
    "rain_24h_sum_mm",
    "rain_prev_1d_mm",
    "rain_prev_3d_mm",
    "soil_moisture_mean",
    "astronomical_tide_proxy_m",
    "spring_tide_alignment",
    "is_monsoon_season",
    "month_sin",
    "month_cos",
    "lat",
    "lng",
    "loc_prior_depth_cm",
    "tide_minus_elev_m",
    "rain3h_x_tide",
    "log_dist_water",
    "wetness_rain_idx",
]


def add_hydro_physics_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add deterministic hydro-physical interaction features (available identically at train & inference)."""
    out = df.copy()
    out["tide_minus_elev_m"] = out["astronomical_tide_proxy_m"] - out["elevation_dem_m"]
    out["rain3h_x_tide"] = out["rain_3h_max_mm"] * np.maximum(0.0, out["astronomical_tide_proxy_m"] - 1.10)
    out["log_dist_water"] = np.log1p(np.maximum(0.0, out["dist_to_water_m"]))
    sm_fill = out["soil_moisture_mean"].fillna(0.35)
    out["wetness_rain_idx"] = sm_fill * (out["rain_3h_max_mm"] + 0.5 * out["rain_prev_1d_mm"])
    return out


def paired_bootstrap_mae_test(y_true, pred_baseline, pred_model, n_boot=5000, seed=42):
    """Paired bootstrap hypothesis test for MAE reduction (positive delta = model beats baseline)."""
    rng = np.random.default_rng(seed)
    y_true = np.asarray(y_true, dtype=float)
    diff = np.abs(y_true - np.asarray(pred_baseline, dtype=float)) - np.abs(y_true - np.asarray(pred_model, dtype=float))
    n = len(y_true)
    boots = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        boots[b] = float(np.mean(diff[idx]))
    return {
        "mean_mae_reduction_cm": round(float(np.mean(diff)), 2),
        "ci95_cm": [round(float(np.percentile(boots, 2.5)), 2), round(float(np.percentile(boots, 97.5)), 2)],
        "p_value_one_sided": round(float(np.mean(boots <= 0.0)), 4),
        "statistically_significant_p005": bool(np.mean(boots <= 0.0) < 0.05),
    }


def compute_astronomical_tide_features(date_str: str):
    """
    Compute deterministic astronomical lunar & seasonal tidal features for Saigon River (Phú An / Nhà Bè).
    Uses the synodic lunar month (29.530588853 days) referenced to standard new moon 2000-01-06
    and the seasonal Mekong/East Sea water-level harmonic (peaking Oct-Nov).
    """
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
    ref_new_moon = datetime(2000, 1, 6, 18, 14)
    days_since = (dt - ref_new_moon).total_seconds() / 86400.0
    synodic = 29.530588853
    lunar_age = days_since % synodic

    # Spring tide peaks twice per synodic cycle (New Moon = 0, Full Moon = 14.765)
    # Alignment in [-1, +1]: +1 at exact New/Full moon (spring tide), -1 at quarter moon (neap tide)
    spring_alignment = math.cos(4.0 * math.pi * lunar_age / synodic)

    # Seasonal harmonic for HCMC Saigon River tide (lowest in Apr-May, highest in Oct-Dec)
    day_of_year = dt.timetuple().tm_yday
    seasonal_harmonic = math.cos(2.0 * math.pi * (day_of_year - 305.0) / 365.25)

    # Astronomical tide proxy (meters above chart datum at Phú An):
    # Mean high tide ~1.32m + 0.22m spring-neap amplitude + 0.18m seasonal monsoon surge
    tide_proxy_m = 1.32 + 0.22 * spring_alignment + 0.18 * seasonal_harmonic

    month = dt.month
    is_monsoon = 1.0 if month in (6, 7, 8, 9, 10, 11) else 0.0
    m_sin = math.sin(2.0 * math.pi * month / 12.0)
    m_cos = math.cos(2.0 * math.pi * month / 12.0)

    return {
        "lunar_age_days": round(lunar_age, 2),
        "spring_tide_alignment": round(spring_alignment, 4),
        "astronomical_tide_proxy_m": round(tide_proxy_m, 3),
        "is_monsoon_season": is_monsoon,
        "month_sin": round(m_sin, 4),
        "month_cos": round(m_cos, 4),
    }


def bootstrap_ci(y_true, y_pred, metric_fn, n_boot=1000, seed=42):
    """Calculate 95% bootstrap confidence interval for a metric."""
    rng = np.random.default_rng(seed)
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    n = len(y_true)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        try:
            vals.append(metric_fn(y_true[idx], y_pred[idx]))
        except Exception:
            continue
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def build_training_dataset():
    print("=== 1. LOADING & VERIFYING RAW CSV FILES FROM data/raw/ ===")
    floods_csv = os.path.join(RAW_DIR, "ird_hcmc_flood_events_425.csv")
    dem_csv = os.path.join(RAW_DIR, "open_meteo_dem_elevations_425.csv")
    era5_csv = os.path.join(RAW_DIR, "open_meteo_era5_hcmc_daily_2002_2026.csv")

    for p in (floods_csv, dem_csv, era5_csv):
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            raise FileNotFoundError(f"Required raw data file is missing or empty: {p}")

    df_floods = pd.read_csv(floods_csv)
    df_dem = pd.read_csv(dem_csv)
    df_era5 = pd.read_csv(era5_csv)

    print(f"  Loaded IRD flood events: {len(df_floods)} rows")
    print(f"  Loaded Open-Meteo DEM elevations: {len(df_dem)} rows")
    print(f"  Loaded Open-Meteo ERA5 daily history: {len(df_era5):,} days")

    # Merge DEM elevation onto IRD flood points by index / OBJECTID (since Obs_239 is duplicated in raw IRD)
    df_floods["elevation_dem_m"] = df_dem["elevation_dem_m"].values

    # Filter dated observations (362 records with valid date_iso)
    df_dated = df_floods[df_floods["date_iso"].notna() & (df_floods["date_iso"].astype(str).str.len() == 10)].copy()
    df_dated["date_iso"] = df_dated["date_iso"].astype(str)
    print(f"  IRD records with valid Date: {len(df_dated)} (across {df_dated['date_iso'].nunique()} unique flood dates)")

    # Join real ERA5 daily meteorological variables on date_iso
    df_pos = df_dated.merge(df_era5, on="date_iso", how="inner")
    print(f"  IRD dated records matched with ERA5 weather: {len(df_pos)}")
    if len(df_pos) == 0:
        raise RuntimeError("No IRD dates matched with ERA5 weather archive!")

    # Add astronomical tidal features
    tide_feats = [compute_astronomical_tide_features(d) for d in df_pos["date_iso"]]
    df_tide = pd.DataFrame(tide_feats, index=df_pos.index)
    for col in df_tide.columns:
        df_pos[col] = df_tide[col]

    # Target columns on positive IRD records
    df_pos["is_flooded"] = 1
    df_pos["water_depth_cm"] = pd.to_numeric(df_pos["Water_height_max_cm"], errors="coerce")
    df_pos["has_measured_depth"] = df_pos["water_depth_cm"].notna().astype(int)

    # For classification thresholds (>20cm and >=30cm):
    # If measured depth exists, use exact depth; otherwise use IRD Depth_class ('Moderate': 15-30cm, 'Heavy': 30-50cm, 'Severe': >50cm)
    def label_gt20(row):
        if pd.notna(row["water_depth_cm"]):
            return 1 if row["water_depth_cm"] > 20.0 else 0
        return 1 if str(row.get("Depth_class", "")) in ("Moderate", "Heavy", "Severe") else 0

    def label_ge30(row):
        if pd.notna(row["water_depth_cm"]):
            return 1 if row["water_depth_cm"] >= 30.0 else 0
        return 1 if str(row.get("Depth_class", "")) in ("Heavy", "Severe") else 0

    df_pos["risk_gt_20cm"] = df_pos.apply(label_gt20, axis=1)
    df_pos["risk_ge_30cm"] = df_pos.apply(label_ge30, axis=1)
    df_pos["sample_type"] = "IRD_OBSERVED_FLOOD"

    # Build Real Non-Flood Control Days (Negative Samples from real ERA5 dry/light-rain dates at the same IRD locations)
    flood_dates_set = set(df_pos["date_iso"].unique())
    # Candidate control dates from ERA5 where 24h rain < 10mm and prev_1d < 15mm and not in flood_dates_set
    df_era5_cand = df_era5[
        (~df_era5["date_iso"].isin(flood_dates_set))
        & (df_era5["rain_24h_sum_mm"] < 10.0)
        & (df_era5["rain_prev_1d_mm"] < 15.0)
    ].copy()

    # Sample 48 distinct real historical dry/normal dates evenly across years 2003..2025
    df_era5_cand["year"] = df_era5_cand["date_iso"].str.slice(0, 4).astype(int)
    rng = np.random.default_rng(2026)
    sampled_neg_dates = []
    for yr, grp in df_era5_cand.groupby("year"):
        k = min(2, len(grp))
        if k > 0:
            picks = rng.choice(grp["date_iso"].values, size=k, replace=False)
            sampled_neg_dates.extend(picks)

    # Distinct real locations from IRD (grouped by Location_name + District_mentioned)
    unique_locs = (
        df_pos[["Obs_id", "Location_name", "District_mentioned", "lat", "lng", "elevation_dem_m", "dist_to_water_m"]]
        .drop_duplicates(subset=["Location_name", "District_mentioned"])
        .reset_index(drop=True)
    )

    neg_rows = []
    for d_iso in sampled_neg_dates:
        # Pick 12 real monitoring locations per dry date -> ~576 negative control records
        loc_indices = rng.choice(len(unique_locs), size=min(12, len(unique_locs)), replace=False)
        for idx in loc_indices:
            loc = unique_locs.iloc[idx]
            neg_rows.append({
                "Obs_id": f"CTRL_{d_iso}_{loc['Obs_id']}",
                "date_iso": d_iso,
                "Location_name": loc["Location_name"],
                "District_mentioned": loc["District_mentioned"],
                "lat": loc["lat"],
                "lng": loc["lng"],
                "elevation_dem_m": loc["elevation_dem_m"],
                "dist_to_water_m": loc["dist_to_water_m"],
                "Water_height_max_cm": 0.0,
                "Depth_class": "None_DryControl",
                "Cause": "No_Flood_Control",
            })

    df_neg = pd.DataFrame(neg_rows).merge(df_era5, on="date_iso", how="inner")
    neg_tide = pd.DataFrame([compute_astronomical_tide_features(d) for d in df_neg["date_iso"]], index=df_neg.index)
    for col in neg_tide.columns:
        df_neg[col] = neg_tide[col]

    df_neg["is_flooded"] = 0
    df_neg["water_depth_cm"] = 0.0
    df_neg["has_measured_depth"] = 1
    df_neg["risk_gt_20cm"] = 0
    df_neg["risk_ge_30cm"] = 0
    df_neg["sample_type"] = "ERA5_HISTORICAL_CONTROL"

    keep_cols = [
        "Obs_id", "date_iso", "Location_name", "District_mentioned",
        "lat", "lng", "elevation_dem_m", "dist_to_water_m",
        "rain_1h_max_mm", "rain_3h_max_mm", "rain_6h_max_mm", "rain_24h_sum_mm",
        "rain_prev_1d_mm", "rain_prev_3d_mm", "soil_moisture_mean", "soil_moisture_max",
        "lunar_age_days", "spring_tide_alignment", "astronomical_tide_proxy_m",
        "is_monsoon_season", "month_sin", "month_cos",
        "Water_height_max_cm", "Depth_class", "Cause",
        "is_flooded", "water_depth_cm", "has_measured_depth",
        "risk_gt_20cm", "risk_ge_30cm", "sample_type"
    ]
    df_all = pd.concat([df_pos[keep_cols], df_neg[keep_cols]], ignore_index=True)

    # Check and impute any missing soil moisture using median (noted explicitly per ml-best-practices)
    sm_na = int(df_all["soil_moisture_mean"].isna().sum())
    if sm_na > 0:
        print(f"  Imputing {sm_na} missing soil_moisture_mean values with training median during CV.")

    out_csv = os.path.join(PROC_DIR, "hcmc_flood_ml_dataset.csv")
    df_all.to_csv(out_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved combined dataset ({len(df_all)} rows: {len(df_pos)} IRD positive + {len(df_neg)} ERA5 control) -> {out_csv}")
    return df_all, df_pos


def add_leakFree_fold_features(df_train: pd.DataFrame, df_val: pd.DataFrame, m_loc: float = 2.0, m_dist: float = 4.0):
    """
    Compute fold-specific hydro-physics interactions + Leave-One-Date-Out Bayesian Smoothed
    Target Encoding strictly on df_train and map onto df_val (Zero Data Leakage).
    """
    tr = add_hydro_physics_features(df_train)
    va = add_hydro_physics_features(df_val)

    # Impute soil moisture strictly from train median
    sm_med = tr["soil_moisture_mean"].median()
    if pd.isna(sm_med):
        sm_med = 0.35
    tr["soil_moisture_mean"] = tr["soil_moisture_mean"].fillna(sm_med)
    va["soil_moisture_mean"] = va["soil_moisture_mean"].fillna(sm_med)
    tr["wetness_rain_idx"] = tr["soil_moisture_mean"] * (tr["rain_3h_max_mm"] + 0.5 * tr["rain_prev_1d_mm"])
    va["wetness_rain_idx"] = va["soil_moisture_mean"] * (va["rain_3h_max_mm"] + 0.5 * va["rain_prev_1d_mm"])

    # Compute hierarchical Bayesian smoothed location/district depth priors strictly on train positive observations
    tr_pos = tr[tr["water_depth_cm"] > 0]
    global_med = float(tr_pos["water_depth_cm"].median()) if len(tr_pos) > 0 else 40.0
    dist_stats = tr_pos.groupby("District_mentioned")["water_depth_cm"].agg(["sum", "count"]).to_dict("index")
    loc_stats = tr_pos.groupby("Location_name")["water_depth_cm"].agg(["sum", "count"]).to_dict("index")
    loc_means = tr_pos.groupby("Location_name")["water_depth_cm"].mean().to_dict()
    dist_means = tr_pos.groupby("District_mentioned")["water_depth_cm"].mean().to_dict()

    def get_val_prior(row):
        ds = dist_stats.get(row["District_mentioned"])
        d_prior = (ds["sum"] + m_dist * global_med) / (ds["count"] + m_dist) if ds else global_med
        ls = loc_stats.get(row["Location_name"])
        if ls:
            return (ls["sum"] + m_loc * d_prior) / (ls["count"] + m_loc)
        return d_prior

    # For training rows, strictly exclude same-date observations (Leave-One-Date-Out) to prevent target-encoding overfitting
    tr_priors = []
    for _, row in tr.iterrows():
        sub = tr_pos[tr_pos["date_iso"] != row["date_iso"]]
        g_s = float(sub["water_depth_cm"].median()) if len(sub) > 0 else global_med
        sub_d = sub[sub["District_mentioned"] == row["District_mentioned"]]["water_depth_cm"]
        d_p = (float(sub_d.sum()) + m_dist * g_s) / (len(sub_d) + m_dist)
        sub_l = sub[sub["Location_name"] == row["Location_name"]]["water_depth_cm"]
        l_p = (float(sub_l.sum()) + m_loc * d_p) / (len(sub_l) + m_loc)
        tr_priors.append(l_p)

    tr["loc_prior_depth_cm"] = tr_priors
    va["loc_prior_depth_cm"] = [get_val_prior(r) for _, r in va.iterrows()]
    return tr, va, loc_means, dist_means, global_med, float(sm_med)


def evaluate_models(df_all: pd.DataFrame, df_pos: pd.DataFrame):
    print("\n=== 2. STRICT 5-FOLD GROUP-BY-DATE CROSS-VALIDATION ===")

    # --------------------------------------------------------------------------
    # A. Evaluate on the 123 IRD positive records with measured depth (Direct comparison with v3 Table 3.2b)
    # --------------------------------------------------------------------------
    df_123 = df_pos[df_pos["has_measured_depth"] == 1].copy().reset_index(drop=True)
    print(f"\n--- A. Benchmark on {len(df_123)} IRD Measured-Depth Flood Events (5-Fold GroupKFold by Date) ---")
    gkf = GroupKFold(n_splits=5)

    oof_median = np.zeros(len(df_123))
    oof_hydro = np.zeros(len(df_123))
    oof_ridge = np.zeros(len(df_123))
    oof_lgb_123 = np.zeros(len(df_123))
    fold_sizes_123 = []

    for fold_idx, (tr_idx, va_idx) in enumerate(gkf.split(df_123, df_123["water_depth_cm"], groups=df_123["date_iso"])):
        tr_df, va_df, _, _, global_med, _ = add_leakFree_fold_features(df_123.iloc[tr_idx], df_123.iloc[va_idx])
        fold_sizes_123.append({"fold": fold_idx + 1, "train": len(tr_idx), "test": len(va_idx)})

        y_tr = tr_df["water_depth_cm"].values
        X_tr = tr_df[FEATURE_COLS].values
        X_va = va_df[FEATURE_COLS].values

        # 1. Median Baseline
        oof_median[va_idx] = global_med

        # 2. Hydrostatic Rule-based Proxy (calibrated to DEM & tide + rain)
        hydro_pred = np.clip(
            (va_df["astronomical_tide_proxy_m"].values - np.minimum(va_df["elevation_dem_m"].values * 0.15, 1.35)) * 100.0
            + (va_df["rain_3h_max_mm"].values / 80.0) * 15.0,
            10.0,
            100.0,
        )
        oof_hydro[va_idx] = hydro_pred

        # 3. Ridge Regression (StandardScaler fitted on Train only)
        scaler = StandardScaler()
        X_tr_s = scaler.fit_transform(X_tr)
        X_va_s = scaler.transform(X_va)
        ridge = Ridge(alpha=50.0)
        ridge.fit(X_tr_s, y_tr)
        oof_ridge[va_idx] = np.clip(ridge.predict(X_va_s), 5.0, 120.0)

        # 4. Regularized Log-Space LightGBM Regressor (L1 objective + OOF smoothed prior + hydro-physics)
        model_123 = lgb.LGBMRegressor(
            objective="regression_l1",
            n_estimators=100,
            learning_rate=0.04,
            num_leaves=8,
            max_depth=4,
            min_child_samples=5,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=2.0,
            random_state=42 + fold_idx,
            verbose=-1,
        )
        model_123.fit(X_tr, np.log1p(y_tr))
        oof_lgb_123[va_idx] = np.clip(np.expm1(model_123.predict(X_va)), 5.0, 150.0)

    y_123 = df_123["water_depth_cm"].values
    bench_123 = {}
    for name, preds in [
        ("median_baseline", oof_median),
        ("hydrostatic_baseline", oof_hydro),
        ("ridge_regression", oof_ridge),
        ("lightgbm_enriched", oof_lgb_123),
    ]:
        mae_cm = mean_absolute_error(y_123, preds)
        rmse_cm = math.sqrt(mean_squared_error(y_123, preds))
        ci_low, ci_high = bootstrap_ci(y_123, preds, mean_absolute_error)
        acc_20 = accuracy_score((y_123 > 20.0).astype(int), (preds > 20.0).astype(int))
        acc_30 = accuracy_score((y_123 >= 30.0).astype(int), (preds >= 30.0).astype(int))
        entry = {
            "mae_cm": round(float(mae_cm), 2),
            "mae_m": round(float(mae_cm) / 100.0, 3),
            "rmse_cm": round(float(rmse_cm), 2),
            "rmse_m": round(float(rmse_cm) / 100.0, 3),
            "mae_95ci_cm": [round(ci_low, 2), round(ci_high, 2)],
            "acc_gt_20cm_percent": round(float(acc_20) * 100.0, 1),
            "acc_ge_30cm_percent": round(float(acc_30) * 100.0, 1),
        }
        if name == "lightgbm_enriched":
            entry["paired_bootstrap_vs_median"] = paired_bootstrap_mae_test(y_123, oof_median, preds)
            entry["paired_bootstrap_vs_ridge"] = paired_bootstrap_mae_test(y_123, oof_ridge, preds)
            entry["paired_bootstrap_vs_hydrostatic"] = paired_bootstrap_mae_test(y_123, oof_hydro, preds)
        bench_123[name] = entry
        print(
            f"  [{name:22s}] MAE = {mae_cm:.2f} cm ({mae_cm/100:.3f} m) "
            f"[95% CI: {ci_low:.2f}..{ci_high:.2f} cm] | RMSE = {rmse_cm:.2f} cm | "
            f"Acc(>20cm) = {acc_20*100:.1f}% | Acc(>=30cm) = {acc_30*100:.1f}%"
        )
    pb_med = bench_123["lightgbm_enriched"]["paired_bootstrap_vs_median"]
    print(f"  [Paired Bootstrap LGB vs Median (n=123)] dMAE = +{pb_med['mean_mae_reduction_cm']} cm {pb_med['ci95_cm']} | p = {pb_med['p_value_one_sided']}")

    # --------------------------------------------------------------------------
    # B. Evaluate Two-Stage Risk Classifier (Balanced + Inner-OOF F1 Threshold) & Quantile Regressor on Full Enriched Dataset
    # --------------------------------------------------------------------------
    print(f"\n--- B. Full Dataset Benchmark ({len(df_all)} records: Flood Risk Classification & Quantile Regression) ---")
    oof_p_gt20_lgb = np.zeros(len(df_all))
    oof_p_ge30_lgb = np.zeros(len(df_all))
    oof_p_gt20_lr = np.zeros(len(df_all))
    oof_p_ge30_lr = np.zeros(len(df_all))
    oof_b_gt20_lgb = np.zeros(len(df_all), dtype=int)
    oof_b_ge30_lgb = np.zeros(len(df_all), dtype=int)
    oof_b_gt20_lr = np.zeros(len(df_all), dtype=int)
    oof_b_ge30_lr = np.zeros(len(df_all), dtype=int)
    fold_th_20, fold_th_30 = [], []

    for fold_idx, (tr_idx, va_idx) in enumerate(gkf.split(df_all, df_all["risk_gt_20cm"], groups=df_all["date_iso"])):
        tr_df, va_df, _, _, _, _ = add_leakFree_fold_features(df_all.iloc[tr_idx], df_all.iloc[va_idx])
        X_tr = tr_df[FEATURE_COLS].values
        X_va = va_df[FEATURE_COLS].values
        g_tr = tr_df["date_iso"].values

        inner_gkf = GroupKFold(n_splits=3)
        scaler = StandardScaler()
        X_tr_s = scaler.fit_transform(X_tr)
        X_va_s = scaler.transform(X_va)

        for col, arr_p_lr, arr_b_lr, arr_p_lgb, arr_b_lgb, th_list, seed_off in [
            ("risk_gt_20cm", oof_p_gt20_lr, oof_b_gt20_lr, oof_p_gt20_lgb, oof_b_gt20_lgb, fold_th_20, 42),
            ("risk_ge_30cm", oof_p_ge30_lr, oof_b_ge30_lr, oof_p_ge30_lgb, oof_b_ge30_lgb, fold_th_30, 142),
        ]:
            y_tr_c = tr_df[col].values
            inner_p_lr = np.zeros(len(tr_df))
            inner_p_lgb = np.zeros(len(tr_df))
            for iti, ivi in inner_gkf.split(X_tr, y_tr_c, groups=g_tr):
                sc_i = StandardScaler()
                lri = LogisticRegression(max_iter=500, C=1.0, class_weight="balanced").fit(sc_i.fit_transform(X_tr[iti]), y_tr_c[iti])
                inner_p_lr[ivi] = lri.predict_proba(sc_i.transform(X_tr[ivi]))[:, 1]
                clfi = lgb.LGBMClassifier(
                    n_estimators=120, learning_rate=0.04, num_leaves=11, max_depth=4,
                    min_child_samples=12, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                    reg_alpha=1.0, reg_lambda=3.0, class_weight="balanced",
                    random_state=seed_off + fold_idx, verbose=-1,
                ).fit(X_tr[iti], y_tr_c[iti])
                inner_p_lgb[ivi] = clfi.predict_proba(X_tr[ivi])[:, 1]

            best_th_lr = float(max(np.linspace(0.20, 0.80, 31), key=lambda t: f1_score(y_tr_c, (inner_p_lr >= t).astype(int), zero_division=0)))
            best_th_lgb = float(max(np.linspace(0.20, 0.80, 31), key=lambda t: f1_score(y_tr_c, (inner_p_lgb >= t).astype(int), zero_division=0)))
            th_list.append(best_th_lgb)

            lr = LogisticRegression(max_iter=500, C=1.0, class_weight="balanced").fit(X_tr_s, y_tr_c)
            p_va_lr = lr.predict_proba(X_va_s)[:, 1]
            arr_p_lr[va_idx] = p_va_lr
            arr_b_lr[va_idx] = (p_va_lr >= best_th_lr).astype(int)

            clf = lgb.LGBMClassifier(
                n_estimators=120, learning_rate=0.04, num_leaves=11, max_depth=4,
                min_child_samples=12, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                reg_alpha=1.0, reg_lambda=3.0, class_weight="balanced",
                random_state=seed_off + fold_idx, verbose=-1,
            ).fit(X_tr, y_tr_c)
            p_va_lgb = clf.predict_proba(X_va)[:, 1]
            arr_p_lgb[va_idx] = p_va_lgb
            arr_b_lgb[va_idx] = (p_va_lgb >= best_th_lgb).astype(int)

    y_gt20 = df_all["risk_gt_20cm"].values
    y_ge30 = df_all["risk_ge_30cm"].values

    auc_20 = roc_auc_score(y_gt20, oof_p_gt20_lgb)
    pr_20 = average_precision_score(y_gt20, oof_p_gt20_lgb)
    f1_20 = f1_score(y_gt20, oof_b_gt20_lgb)
    brier_20 = brier_score_loss(y_gt20, oof_p_gt20_lgb)
    auc_20_lr = roc_auc_score(y_gt20, oof_p_gt20_lr)
    pr_20_lr = average_precision_score(y_gt20, oof_p_gt20_lr)
    f1_20_lr = f1_score(y_gt20, oof_b_gt20_lr)

    auc_30 = roc_auc_score(y_ge30, oof_p_ge30_lgb)
    pr_30 = average_precision_score(y_ge30, oof_p_ge30_lgb)
    f1_30 = f1_score(y_ge30, oof_b_ge30_lgb)
    brier_30 = brier_score_loss(y_ge30, oof_p_ge30_lgb)
    auc_30_lr = roc_auc_score(y_ge30, oof_p_ge30_lr)
    pr_30_lr = average_precision_score(y_ge30, oof_p_ge30_lr)
    f1_30_lr = f1_score(y_ge30, oof_b_ge30_lr)

    print(f"  [Risk >20cm  LGBM vs LR] AUC={auc_20:.4f} (vs {auc_20_lr:.4f}) | PR-AUC={pr_20:.4f} (vs {pr_20_lr:.4f}) | F1={f1_20:.4f} (vs {f1_20_lr:.4f}) | Brier={brier_20:.4f}")
    print(f"  [Risk >=30cm LGBM vs LR] AUC={auc_30:.4f} (vs {auc_30_lr:.4f}) | PR-AUC={pr_30:.4f} (vs {pr_30_lr:.4f}) | F1={f1_30:.4f} (vs {f1_30_lr:.4f}) | Brier={brier_30:.4f}")

    # Evaluate Quantile Depth Regression on all rows with measured depth (123 IRD + 576 control = 699 rows) vs Baselines
    df_depth_all = df_all[df_all["has_measured_depth"] == 1].copy().reset_index(drop=True)
    oof_q10 = np.zeros(len(df_depth_all))
    oof_q50 = np.zeros(len(df_depth_all))
    oof_q90 = np.zeros(len(df_depth_all))
    oof_699_med = np.zeros(len(df_depth_all))
    oof_699_ridge = np.zeros(len(df_depth_all))

    for fold_idx, (tr_idx, va_idx) in enumerate(gkf.split(df_depth_all, df_depth_all["water_depth_cm"], groups=df_depth_all["date_iso"])):
        tr_df, va_df, _, _, _, _ = add_leakFree_fold_features(df_depth_all.iloc[tr_idx], df_depth_all.iloc[va_idx])
        X_tr = tr_df[FEATURE_COLS].values
        y_tr = tr_df["water_depth_cm"].values
        X_va = va_df[FEATURE_COLS].values

        oof_699_med[va_idx] = float(np.median(y_tr))
        sc6 = StandardScaler()
        rg6 = Ridge(alpha=50.0).fit(sc6.fit_transform(X_tr), y_tr)
        oof_699_ridge[va_idx] = np.clip(rg6.predict(sc6.transform(X_va)), 0.0, 150.0)

        for alpha, arr in [(0.10, oof_q10), (0.50, oof_q50), (0.90, oof_q90)]:
            q_model = lgb.LGBMRegressor(
                objective="quantile",
                alpha=alpha,
                n_estimators=100,
                learning_rate=0.05,
                num_leaves=11,
                min_child_samples=10,
                subsample=0.8,
                subsample_freq=1,
                colsample_bytree=0.8,
                reg_alpha=1.0,
                reg_lambda=3.0,
                random_state=42 + fold_idx,
                verbose=-1,
            )
            q_model.fit(X_tr, y_tr)
            arr[va_idx] = np.clip(q_model.predict(X_va), 0.0, 150.0)

    # Enforce monotonicity q10 <= q50 <= q90
    oof_q10 = np.minimum(oof_q10, oof_q50)
    oof_q90 = np.maximum(oof_q90, oof_q50)

    y_da = df_depth_all["water_depth_cm"].values
    mae_full = mean_absolute_error(y_da, oof_q50)
    rmse_full = math.sqrt(mean_squared_error(y_da, oof_q50))
    mae_699_med = mean_absolute_error(y_da, oof_699_med)
    rmse_699_med = math.sqrt(mean_squared_error(y_da, oof_699_med))
    mae_699_ridge = mean_absolute_error(y_da, oof_699_ridge)
    rmse_699_ridge = math.sqrt(mean_squared_error(y_da, oof_699_ridge))
    pb_699_med = paired_bootstrap_mae_test(y_da, oof_699_med, oof_q50)
    pb_699_ridge = paired_bootstrap_mae_test(y_da, oof_699_ridge, oof_q50)
    coverage_80 = float(np.mean((y_da >= oof_q10) & (y_da <= oof_q90))) * 100.0
    print(f"  [Quantile LGBM (n={len(df_depth_all)})] MAE(q50)={mae_full:.2f}cm (vs Median {mae_699_med:.2f}cm p={pb_699_med['p_value_one_sided']}, Ridge {mae_699_ridge:.2f}cm p={pb_699_ridge['p_value_one_sided']}) | RMSE={rmse_full:.2f}cm | [q10,q90] Coverage={coverage_80:.1f}%")

    # --------------------------------------------------------------------------
    # C. Train Final Production Models on Full Dataset & Save Real Boosters
    # --------------------------------------------------------------------------
    print("\n=== 3. TRAINING & SAVING PRODUCTION LIGHTGBM BOOSTERS TO ml_registry/models/ ===")
    df_full_tr, _, loc_means, dist_means, global_med, sm_med = add_leakFree_fold_features(df_all, df_all)
    X_all = df_full_tr[FEATURE_COLS].values

    # 1. Risk Classifiers (class_weight='balanced')
    prod_clf_20 = lgb.LGBMClassifier(
        n_estimators=120, learning_rate=0.04, num_leaves=11, max_depth=4, min_child_samples=12,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=3.0,
        class_weight="balanced", random_state=42, verbose=-1
    )
    prod_clf_20.fit(X_all, df_full_tr["risk_gt_20cm"].values)
    p20_path = os.path.join(MODEL_DIR, "lightgbm_risk_20cm.txt")
    prod_clf_20.booster_.save_model(p20_path)

    prod_clf_30 = lgb.LGBMClassifier(
        n_estimators=120, learning_rate=0.04, num_leaves=11, max_depth=4, min_child_samples=12,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=3.0,
        class_weight="balanced", random_state=42, verbose=-1
    )
    prod_clf_30.fit(X_all, df_full_tr["risk_ge_30cm"].values)
    p30_path = os.path.join(MODEL_DIR, "lightgbm_risk_30cm.txt")
    prod_clf_30.booster_.save_model(p30_path)

    # 2. Quantile Regressors (trained on measured-depth records so predictions on active flood scenarios reflect true inundation scale)
    df_123_tr, _, _, _, _, _ = add_leakFree_fold_features(df_123, df_123)
    X_123 = df_123_tr[FEATURE_COLS].values
    y_123_all = df_123_tr["water_depth_cm"].values

    for alpha, fname in [(0.10, "lightgbm_q10.txt"), (0.50, "lightgbm_model.txt"), (0.90, "lightgbm_q90.txt")]:
        qm = lgb.LGBMRegressor(
            objective="quantile", alpha=alpha, n_estimators=90, learning_rate=0.04,
            num_leaves=8, max_depth=4, min_child_samples=5, subsample=0.8, subsample_freq=1,
            colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=2.0, random_state=42, verbose=-1
        )
        qm.fit(X_123, y_123_all)
        out_p = os.path.join(MODEL_DIR, fname)
        qm.booster_.save_model(out_p)
        print(f"  [OK] Saved booster -> {out_p}")

    # Feature importance from primary q50 depth model & risk_30cm classifier
    imp_clf = dict(zip(FEATURE_COLS, [int(x) for x in prod_clf_30.feature_importances_]))

    model_card = {
        "model_id": "FEC_LIGHTGBM_REAL_IRD_ERA5_V3.1",
        "model_type": "Two-Stage LightGBM (Balanced Risk Classifier P(>20cm)/P(>=30cm) + Hydro-Physics Quantile Regressor [q10, q50, q90])",
        "framework": f"LightGBM {lgb.__version__}",
        "trained_date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_sources": {
            "flood_ground_truth": "IRD/DataSuds HCMC Historical Urban Flooding (2002-2026), doi:10.23708/8Y16HU (425 total, 362 dated, 123 dated+depth)",
            "meteorology": "Open-Meteo ERA5 Historical Archive API (2002-2026 hourly rain & soil_moisture_0_to_7cm)",
            "topography_dem": "Open-Meteo Copernicus DEM Elevation API",
            "hydrography": "IRD HCMC_water.gpkg (2,430 rivers & canals)",
            "tidal_feature": "Astronomical Synodic Lunar + Seasonal Saigon River Harmonic Proxy (not direct Phú An gauge)",
        },
        "validation_protocol": "5-Fold GroupKFold by Event Date + Leave-One-Date-Out Bayesian Smoothed Target Encoding + Inner-OOF Threshold Tuning (Zero Data Leakage)",
        "fold_splits_123": fold_sizes_123,
        "feature_names": FEATURE_COLS,
        "feature_importances_risk30": imp_clf,
        "priors": {
            "global_median_depth_cm": round(global_med, 2),
            "soil_moisture_median": round(sm_med, 4),
            "optimal_f1_threshold_gt20": round(float(np.mean(fold_th_20)), 3),
            "optimal_f1_threshold_ge30": round(float(np.mean(fold_th_30)), 3),
            "district_mean_depth_cm": {str(k): round(float(v), 2) for k, v in dist_means.items() if pd.notna(k)},
        },
        "benchmark_123_measured_events": bench_123,
        "full_dataset_classification_metrics": {
            "total_samples": len(df_all),
            "positive_ird_samples": len(df_pos),
            "negative_era5_control_samples": len(df_all) - len(df_pos),
            "risk_gt_20cm": {
                "roc_auc": round(float(auc_20), 4),
                "logistic_baseline_roc_auc": round(float(auc_20_lr), 4),
                "pr_auc": round(float(pr_20), 4),
                "logistic_baseline_pr_auc": round(float(pr_20_lr), 4),
                "f1_score": round(float(f1_20), 4),
                "logistic_baseline_f1_score": round(float(f1_20_lr), 4),
                "brier_score": round(float(brier_20), 4),
            },
            "risk_ge_30cm": {
                "roc_auc": round(float(auc_30), 4),
                "logistic_baseline_roc_auc": round(float(auc_30_lr), 4),
                "pr_auc": round(float(pr_30), 4),
                "logistic_baseline_pr_auc": round(float(pr_30_lr), 4),
                "f1_score": round(float(f1_30), 4),
                "logistic_baseline_f1_score": round(float(f1_30_lr), 4),
                "brier_score": round(float(brier_30), 4),
            },
            "quantile_regression_all_699": {
                "mae_q50_cm": round(float(mae_full), 2),
                "rmse_q50_cm": round(float(rmse_full), 2),
                "median_baseline_mae_cm": round(float(mae_699_med), 2),
                "median_baseline_rmse_cm": round(float(rmse_699_med), 2),
                "ridge_baseline_mae_cm": round(float(mae_699_ridge), 2),
                "ridge_baseline_rmse_cm": round(float(rmse_699_ridge), 2),
                "paired_bootstrap_vs_median": pb_699_med,
                "paired_bootstrap_vs_ridge": pb_699_ridge,
                "interval_80_coverage_percent": round(coverage_80, 1),
            },
        },
        "safety_guardrails": {
            "min_clamp_cm": 0.0,
            "max_clamp_cm": 200.0,
            "confidence_interval_percent": 80.0,
        },
        "readiness_status": "PRODUCTION_ACTIVE",
        "provenance_standard": "[FORECAST_LIGHTGBM_REAL]",
    }

    card_path = os.path.join(MODEL_DIR, "lightgbm_v2_1.json")
    with open(card_path, "w", encoding="utf-8") as f:
        json.dump(model_card, f, indent=2, ensure_ascii=False)
    print(f"  [OK] Updated audited model card -> {card_path}")


if __name__ == "__main__":
    df_all, df_pos = build_training_dataset()
    evaluate_models(df_all, df_pos)
    print("\n=== PHASE 1 MODEL TRAINING & AUDITED EVALUATION COMPLETED ===")
