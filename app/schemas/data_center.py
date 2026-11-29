# -*- coding: utf-8 -*-
"""
Pydantic Schemas for F01 Data Center Module.
Covers File Upload, Data Profiling, Column Mapping, 4-Tier Quality Validation, and Dataset Registry.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


# ==============================================================================
# 1. FILE UPLOAD & PROFILING SCHEMAS
# ==============================================================================

class ColumnProfile(BaseModel):
    """Detailed profile metrics for an individual column."""
    name: str
    inferred_type: str  # INTEGER, FLOAT, STRING, DATETIME, BOOLEAN
    total_count: int
    null_count: int
    null_percentage: float
    unique_count: int
    sample_values: List[Any] = []
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None
    mean_value: Optional[float] = None


class SheetProfile(BaseModel):
    """Profiling analysis for a single sheet or CSV file."""
    sheet_name: str
    detected_sheet_type: Optional[str] = None  # facilities, fleet, orders, nodes, edges, emergency_resources, flood_history
    row_count: int
    column_count: int
    duplicate_row_count: int
    columns: List[ColumnProfile]
    sample_rows: List[Dict[str, Any]] = []


class FileAssetDetail(BaseModel):
    id: str
    original_name: str
    checksum_sha256: str
    size_bytes: int
    uploaded_by: str
    created_at: datetime


class ImportBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    file_asset_id: str
    file_asset: Optional[FileAssetDetail] = None
    status: str  # PROCESSING, PROFILED, MAPPED, VALIDATED, REJECTED, COMPLETED
    total_files: int
    sheets: List[Dict[str, Any]] = []
    created_at: datetime
    finished_at: Optional[datetime] = None


# ==============================================================================
# 2. COLUMN MAPPING SCHEMAS
# ==============================================================================

class TargetColumnSpec(BaseModel):
    name: str
    data_type: str
    required: bool
    description: str
    aliases: List[str] = []


class TargetSheetSchema(BaseModel):
    sheet_type: str
    display_name: str
    description: str
    columns: List[TargetColumnSpec]


class SheetMappingConfig(BaseModel):
    sheet_name: str
    target_sheet_type: str
    column_mapping: Dict[str, str]  # target_column -> source_column


class BatchMappingRequest(BaseModel):
    mappings: List[SheetMappingConfig]


# ==============================================================================
# 3. 4-TIER DATA QUALITY VALIDATION SCHEMAS
# ==============================================================================

class RowValidationError(BaseModel):
    row_index: int
    field: str
    tier: int  # 1: Schema, 2: Temporal, 3: Spatial, 4: Value Range
    rule_name: str
    message: str
    invalid_value: Optional[Any] = None


class TierSummary(BaseModel):
    tier: int
    tier_name: str
    checked_count: int
    error_count: int
    passed: bool


class SheetValidationResult(BaseModel):
    sheet_name: str
    target_sheet_type: str
    total_rows: int
    valid_rows: int
    rejected_rows: int
    quality_score_percent: float
    status: str  # VALID, WARNING, INVALID
    tiers: List[TierSummary]
    errors_sample: List[RowValidationError] = []


class BatchValidationResponse(BaseModel):
    batch_id: str
    overall_status: str  # VALID, WARNING, REJECTED
    overall_quality_score: float
    total_sheets: int
    valid_sheets: int
    sheet_results: List[SheetValidationResult]
    kpi6_clean_data_target_met: bool  # quality >= 90% (KPI 6 in Master Spec)


# ==============================================================================
# 4. DATASET REGISTRY SCHEMAS
# ==============================================================================

class DatasetCreateFromBatchRequest(BaseModel):
    batch_id: str
    dataset_name: str
    domain: str = "LOGISTICS_Q7"
    provenance_tag: str = "[OBSERVED]"  # [OBSERVED] or [SYNTHETIC]


class DatasetVersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_no: int
    checksum_sha256: str
    provenance_json: Optional[str] = None
    created_at: datetime
    facilities_count: int = 0
    vehicles_count: int = 0
    orders_count: int = 0
    enterprises_count: int = 0
    enterprise_names: List[str] = []


class DatasetDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    domain: str
    current_version_no: int
    readiness_status: str
    created_at: datetime
    versions: List[DatasetVersionSummary] = []
    latest_version: Optional[DatasetVersionSummary] = None
