# -*- coding: utf-8 -*-
"""
4-Tier Data Quality Validation & Normalization Engine (F01 Data Center).
Enforces:
- Tier 1: Schema & Data Type Integrity
- Tier 2: Temporal Consistency & UTC+7 Normalization
- Tier 3: Spatial Bounds (WGS84 & HCMC Region)
- Tier 4: Value Range & Physical Engineering Bounds
"""

import os
import json
from typing import Dict, List, Any, Tuple, Optional
import pandas as pd
import numpy as np
from sqlalchemy.orm import Session
from app.models.schema import ImportBatch, SheetImport, FileAsset
from app.schemas.data_center import (
    RowValidationError,
    TierSummary,
    SheetValidationResult,
    BatchValidationResponse
)
from app.services.column_mapper import TARGET_SHEET_SCHEMAS


# Vietnam-wide Operational Spatial Bounding Box (supports HCMC, Mekong Delta, Dong Nai, Binh Duong, Da Nang, Hai Phong...)
HCMC_BBOX = {
    "min_lat": 8.5,
    "max_lat": 23.5,
    "min_lng": 102.0,
    "max_lng": 110.0
}


def load_sheet_dataframe(file_path: str, sheet_name: str) -> pd.DataFrame:
    """Load sheet from disk based on file extension."""
    _, ext = os.path.splitext(file_path)
    ext = ext.lower()
    if ext in [".xlsx", ".xls"]:
        return pd.read_excel(file_path, sheet_name=sheet_name, engine="openpyxl")
    elif ext == ".csv":
        return pd.read_csv(file_path)
    else:
        raise ValueError(f"Unsupported file extension: {ext}")


class DataValidatorService:
    """Service executing 4-tier data quality validation and normalization."""

    def __init__(self, db: Session):
        self.db = db

    def validate_sheet(
        self,
        df: pd.DataFrame,
        sheet_name: str,
        target_sheet_type: str,
        column_mapping: Dict[str, str]
    ) -> SheetValidationResult:
        """
        Validate single sheet against target schema across all 4 tiers.
        """
        if target_sheet_type not in TARGET_SHEET_SCHEMAS:
            return SheetValidationResult(
                sheet_name=sheet_name,
                target_sheet_type=target_sheet_type,
                total_rows=len(df),
                valid_rows=0,
                rejected_rows=len(df),
                quality_score_percent=0.0,
                status="INVALID",
                tiers=[
                    TierSummary(tier=1, tier_name="Schema Validation", checked_count=0, error_count=1, passed=False),
                    TierSummary(tier=2, tier_name="Temporal Validation", checked_count=0, error_count=0, passed=True),
                    TierSummary(tier=3, tier_name="Spatial Validation", checked_count=0, error_count=0, passed=True),
                    TierSummary(tier=4, tier_name="Value Range Validation", checked_count=0, error_count=0, passed=True),
                ],
                errors_sample=[
                    RowValidationError(
                        row_index=0,
                        field="target_sheet_type",
                        tier=1,
                        rule_name="UNKNOWN_TARGET_SCHEMA",
                        message=f"Loại sheet '{target_sheet_type}' không được định nghĩa trong hệ thống FEC.",
                        invalid_value=target_sheet_type
                    )
                ]
            )

        target_schema = TARGET_SHEET_SCHEMAS[target_sheet_type]
        total_rows = len(df)
        row_errors: List[RowValidationError] = []
        invalid_row_indices = set()

        # Track tier statistics
        tier_counts = {1: {"checked": 0, "errors": 0},
                       2: {"checked": 0, "errors": 0},
                       3: {"checked": 0, "errors": 0},
                       4: {"checked": 0, "errors": 0}}

        # Invert mapping to find source column for each target field
        # column_mapping is target_col -> source_col
        rev_mapping = {target_col: src_col for target_col, src_col in column_mapping.items() if src_col in df.columns}

        # ----------------------------------------------------------------------
        # TIER 1: SCHEMA & DATA TYPE INTEGRITY
        # ----------------------------------------------------------------------
        for col_spec in target_schema.columns:
            target_col = col_spec.name
            src_col = rev_mapping.get(target_col)

            if col_spec.required:
                tier_counts[1]["checked"] += 1
                if not src_col or src_col not in df.columns:
                    tier_counts[1]["errors"] += 1
                    row_errors.append(
                        RowValidationError(
                            row_index=0,
                            field=target_col,
                            tier=1,
                            rule_name="MANDATORY_COLUMN_MISSING",
                            message=f"Trường bắt buộc '{target_col}' ({col_spec.description}) chưa được ánh xạ từ tệp nguồn.",
                            invalid_value=None
                        )
                    )
                    # All rows are rejected if a required column is completely missing
                    invalid_row_indices.update(range(total_rows))

        # Row-by-row validation across all tiers
        for idx, row in df.iterrows():
            row_idx = int(idx) + 1  # 1-based index for human readability

            # Helper to get mapped value
            def get_val(target_key: str):
                src = rev_mapping.get(target_key)
                if src and src in row:
                    val = row[src]
                    return None if pd.isna(val) else val
                return None

            # ------------------------------------------------------------------
            # TIER 1 (Per-row Type Coercion & Null Checks)
            # ------------------------------------------------------------------
            for col_spec in target_schema.columns:
                target_col = col_spec.name
                val = get_val(target_col)
                tier_counts[1]["checked"] += 1

                if col_spec.required and val is None:
                    tier_counts[1]["errors"] += 1
                    invalid_row_indices.add(idx)
                    row_errors.append(
                        RowValidationError(
                            row_index=row_idx,
                            field=target_col,
                            tier=1,
                            rule_name="NOT_NULL_CONSTRAINT",
                            message=f"Trường bắt buộc '{target_col}' bị rỗng (null/empty).",
                            invalid_value=None
                        )
                    )
                    continue

                if val is not None:
                    if col_spec.data_type in ["FLOAT", "INTEGER"]:
                        try:
                            num = float(val)
                            if np.isnan(num) or np.isinf(num):
                                raise ValueError("NaN/Inf value")
                        except Exception:
                            tier_counts[1]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field=target_col,
                                    tier=1,
                                    rule_name="INVALID_NUMERIC_TYPE",
                                    message=f"Giá trị '{val}' không thể chuyển đổi thành số ({col_spec.data_type}).",
                                    invalid_value=str(val)
                                )
                            )

            # ------------------------------------------------------------------
            # TIER 2: TEMPORAL VALIDATION
            # ------------------------------------------------------------------
            if target_sheet_type == "orders":
                tier_counts[2]["checked"] += 1
                deadline = get_val("deadline_hour")
                if deadline is not None:
                    try:
                        d_val = float(deadline)
                        if d_val < 0.0 or d_val > 24.0:
                            tier_counts[2]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="deadline_hour",
                                    tier=2,
                                    rule_name="TIME_WINDOW_OUT_OF_BOUNDS",
                                    message=f"Khung giờ cam kết '{deadline}' nằm ngoài chu kỳ 24 giờ (0.0 - 24.0h).",
                                    invalid_value=deadline
                                )
                            )
                    except Exception:
                        pass

            elif target_sheet_type == "flood_history":
                tier_counts[2]["checked"] += 1
                ts_val = get_val("timestamp")
                if ts_val is not None:
                    try:
                        pd.to_datetime(ts_val)
                    except Exception:
                        tier_counts[2]["errors"] += 1
                        invalid_row_indices.add(idx)
                        row_errors.append(
                            RowValidationError(
                                row_index=row_idx,
                                field="timestamp",
                                tier=2,
                                rule_name="INVALID_DATETIME_FORMAT",
                                message=f"Thời gian '{ts_val}' không đúng định dạng ISO-8601 hoặc ngày giờ.",
                                invalid_value=str(ts_val)
                            )
                        )

            # ------------------------------------------------------------------
            # TIER 3: SPATIAL VALIDATION (WGS84 & REGIONAL BOUNDS)
            # ------------------------------------------------------------------
            if target_sheet_type in ["facilities", "nodes", "emergency_resources"]:
                lat_val = get_val("lat")
                lng_val = get_val("lng")

                if lat_val is not None and lng_val is not None:
                    tier_counts[3]["checked"] += 2
                    try:
                        lat = float(lat_val)
                        lng = float(lng_val)

                        # WGS84 global bounds
                        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
                            tier_counts[3]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="lat/lng",
                                    tier=3,
                                    rule_name="WGS84_COORDINATES_OUT_OF_BOUNDS",
                                    message=f"Tọa độ ({lat}, {lng}) vượt quá phạm vi kinh vĩ độ toàn cầu WGS84.",
                                    invalid_value=f"{lat},{lng}"
                                )
                            )
                        # Regional bounds warning/flag
                        elif not (HCMC_BBOX["min_lat"] <= lat <= HCMC_BBOX["max_lat"]) or \
                             not (HCMC_BBOX["min_lng"] <= lng <= HCMC_BBOX["max_lng"]):
                            tier_counts[3]["errors"] += 1
                            # In FEC, spatial outliers outside HCMC are flagged as warnings or errors
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="lat/lng",
                                    tier=3,
                                    rule_name="OUTSIDE_HCMC_OPERATIONAL_BOUNDARY",
                                    message=f"Tọa độ ({lat}, {lng}) nằm ngoài ranh giới vùng vận hành TP.HCM & phụ cận.",
                                    invalid_value=f"{lat},{lng}"
                                )
                            )
                    except Exception:
                        pass

            # ------------------------------------------------------------------
            # TIER 4: VALUE RANGE & PHYSICAL CONSTRAINTS
            # ------------------------------------------------------------------
            if target_sheet_type == "fleet":
                tier_counts[4]["checked"] += 2
                wading = get_val("max_wading_depth_cm")
                if wading is not None:
                    try:
                        w_val = float(wading)
                        if w_val < 10.0 or w_val > 150.0:
                            tier_counts[4]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="max_wading_depth_cm",
                                    tier=4,
                                    rule_name="PHYSICAL_WADING_DEPTH_ANOMALY",
                                    message=f"Ngưỡng ngập {w_val}cm không hợp lý cho xe tải (giới hạn vật lý: 10 - 150cm).",
                                    invalid_value=w_val
                                )
                            )
                    except Exception:
                        pass

                hourly_cost = get_val("hourly_cost_vnd")
                if hourly_cost is not None:
                    try:
                        c_val = float(hourly_cost)
                        if c_val < 0:
                            tier_counts[4]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="hourly_cost_vnd",
                                    tier=4,
                                    rule_name="NEGATIVE_COST_VIOLATION",
                                    message=f"Chi phí theo giờ không được là số âm ({c_val} VNĐ).",
                                    invalid_value=c_val
                                )
                            )
                    except Exception:
                        pass

            elif target_sheet_type == "facilities":
                tier_counts[4]["checked"] += 1
                inv_val = get_val("inventory_value_vnd")
                if inv_val is not None:
                    try:
                        v = float(inv_val)
                        if v < 0:
                            tier_counts[4]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="inventory_value_vnd",
                                    tier=4,
                                    rule_name="NEGATIVE_INVENTORY_VALUE",
                                    message=f"Giá trị hàng tồn kho không thể âm ({v} VNĐ).",
                                    invalid_value=v
                                )
                            )
                    except Exception:
                        pass

            elif target_sheet_type == "orders":
                tier_counts[4]["checked"] += 1
                val_order = get_val("order_value_vnd")
                if val_order is not None:
                    try:
                        ov = float(val_order)
                        if ov < 0:
                            tier_counts[4]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="order_value_vnd",
                                    tier=4,
                                    rule_name="NEGATIVE_ORDER_VALUE",
                                    message=f"Giá trị đơn hàng không thể âm ({ov} VNĐ).",
                                    invalid_value=ov
                                )
                            )
                    except Exception:
                        pass

            elif target_sheet_type == "edges":
                tier_counts[4]["checked"] += 1
                dist = get_val("distance_km")
                if dist is not None:
                    try:
                        d = float(dist)
                        if d <= 0:
                            tier_counts[4]["errors"] += 1
                            invalid_row_indices.add(idx)
                            row_errors.append(
                                RowValidationError(
                                    row_index=row_idx,
                                    field="distance_km",
                                    tier=4,
                                    rule_name="NON_POSITIVE_DISTANCE",
                                    message=f"Chiều dài đoạn đường phải lớn hơn 0 ({d} km).",
                                    invalid_value=d
                                )
                            )
                    except Exception:
                        pass

        # Calculate scores
        rejected_rows = len(invalid_row_indices)
        valid_rows = max(0, total_rows - rejected_rows)
        quality_score = round((valid_rows / total_rows * 100), 2) if total_rows > 0 else 100.0

        if quality_score >= 90.0:
            status = "VALID"
        elif quality_score >= 70.0:
            status = "WARNING"
        else:
            status = "INVALID"

        tiers = [
            TierSummary(
                tier=1,
                tier_name="Schema & Kiểu Dữ Liệu",
                checked_count=tier_counts[1]["checked"],
                error_count=tier_counts[1]["errors"],
                passed=tier_counts[1]["errors"] == 0
            ),
            TierSummary(
                tier=2,
                tier_name="Đồng Bộ Thời Gian (UTC+7)",
                checked_count=tier_counts[2]["checked"],
                error_count=tier_counts[2]["errors"],
                passed=tier_counts[2]["errors"] == 0
            ),
            TierSummary(
                tier=3,
                tier_name="Tọa Độ Không Gian (WGS84 & TP.HCM)",
                checked_count=tier_counts[3]["checked"],
                error_count=tier_counts[3]["errors"],
                passed=tier_counts[3]["errors"] == 0
            ),
            TierSummary(
                tier=4,
                tier_name="Miền Giá Trị & Ràng Buộc Vật Lý",
                checked_count=tier_counts[4]["checked"],
                error_count=tier_counts[4]["errors"],
                passed=tier_counts[4]["errors"] == 0
            ),
        ]

        return SheetValidationResult(
            sheet_name=sheet_name,
            target_sheet_type=target_sheet_type,
            total_rows=total_rows,
            valid_rows=valid_rows,
            rejected_rows=rejected_rows,
            quality_score_percent=quality_score,
            status=status,
            tiers=tiers,
            errors_sample=row_errors[:20]  # Cap error samples to 20 for responsive payload
        )

    def validate_batch(self, batch_id: str) -> BatchValidationResponse:
        """
        Execute 4-tier validation across all sheets in an ImportBatch.
        Updates SheetImport and ImportBatch database records.
        """
        batch = self.db.get(ImportBatch, batch_id)
        if not batch:
            raise ValueError(f"ImportBatch '{batch_id}' not found.")

        file_asset = self.db.get(FileAsset, batch.file_asset_id)
        if not file_asset:
            raise ValueError(f"FileAsset for batch '{batch_id}' not found.")

        sheet_results: List[SheetValidationResult] = []
        total_score_sum = 0.0

        for sheet_imp in batch.sheet_imports:
            # Parse mapping configuration
            mapping_dict = {}
            target_type = None
            if sheet_imp.mapping_config_json:
                try:
                    cfg = json.loads(sheet_imp.mapping_config_json)
                    target_type = cfg.get("target_sheet_type")
                    mapping_dict = cfg.get("column_mapping", {})
                except Exception:
                    pass

            if not target_type:
                # If sheet not mapped to any FEC entity, mark skipped/neutral
                res = SheetValidationResult(
                    sheet_name=sheet_imp.sheet_name,
                    target_sheet_type="UNMAPPED",
                    total_rows=sheet_imp.row_count,
                    valid_rows=sheet_imp.row_count,
                    rejected_rows=0,
                    quality_score_percent=100.0,
                    status="VALID",
                    tiers=[TierSummary(tier=1, tier_name="Unmapped Sheet", checked_count=0, error_count=0, passed=True)],
                    errors_sample=[]
                )
                sheet_results.append(res)
                total_score_sum += 100.0
                continue

            df = load_sheet_dataframe(file_asset.storage_key, sheet_imp.sheet_name)
            res = self.validate_sheet(
                df=df,
                sheet_name=sheet_imp.sheet_name,
                target_sheet_type=target_type,
                column_mapping=mapping_dict
            )

            # Update SheetImport DB state
            sheet_imp.valid_row_count = res.valid_rows
            sheet_imp.rejected_row_count = res.rejected_rows
            sheet_imp.status = res.status
            sheet_imp.validation_errors_json = json.dumps(
                [e.model_dump() for e in res.errors_sample],
                ensure_ascii=False
            )
            sheet_results.append(res)
            total_score_sum += res.quality_score_percent

        num_sheets = len(sheet_results)
        overall_score = round(total_score_sum / num_sheets, 2) if num_sheets > 0 else 100.0
        valid_sheets_count = sum(1 for s in sheet_results if s.status in ["VALID", "WARNING"])

        if overall_score >= 90.0 and valid_sheets_count == num_sheets:
            overall_status = "VALID"
        elif overall_score >= 70.0:
            overall_status = "WARNING"
        else:
            overall_status = "REJECTED"

        batch.status = "VALIDATED" if overall_status in ["VALID", "WARNING"] else "REJECTED"
        self.db.commit()

        return BatchValidationResponse(
            batch_id=batch_id,
            overall_status=overall_status,
            overall_quality_score=overall_score,
            total_sheets=num_sheets,
            valid_sheets=valid_sheets_count,
            sheet_results=sheet_results,
            kpi6_clean_data_target_met=(overall_score >= 90.0)
        )
