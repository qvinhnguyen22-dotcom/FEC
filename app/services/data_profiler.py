# -*- coding: utf-8 -*-
"""
Data Profiling & File Ingestion Service.
Handles Excel & CSV parsing, SHA-256 calculation, column profiling, type inference, and duplicate detection.
"""

import os
import csv
import io
import re
import unicodedata
import hashlib
import json
from typing import Dict, List, Any, Tuple
import pandas as pd
import numpy as np
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.exceptions import ValidationException
from app.models.schema import FileAsset, ImportBatch, SheetImport
from app.schemas.data_center import ColumnProfile, SheetProfile
from app.services.column_mapper import auto_detect_sheet_type, suggest_column_mappings


def _norm_csv_col_token(col_name: Any) -> str:
    txt = str(col_name or "").replace("đ", "d").replace("Đ", "D")
    txt = unicodedata.normalize("NFD", txt)
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", txt).strip("_")


def _detect_csv_section_kind(row_cells: List[str]) -> str:
    tokens = {_norm_csv_col_token(c) for c in row_cells if str(c or "").strip()}
    if not tokens:
        return ""
    if tokens & {
        "ten_co_so_kho_xuong",
        "facility_type",
        "loai_co_so",
        "inventory_value_vnd",
        "gia_tri_ton_kho_vnd",
        "gia_tri_ton_kho",
        "facility_name",
    }:
        return "Facilities"
    if tokens & {
        "bien_so_xe",
        "bien_so",
        "plate_no",
        "vehicle_type",
        "loai_phuong_tien",
        "max_wading_depth_cm",
        "gioi_han_loi_nuoc_gam_xe_cm",
        "gioi_han_loi_nuoc_cm",
        "max_payload_kg",
        "tai_trong_toi_da_kg",
    }:
        return "Fleet"
    if tokens & {
        "diem_giao_hang",
        "diem_giao",
        "destination_node",
        "order_value_vnd",
        "gia_tri_don_hang_vnd",
        "khoi_luong_hang_kg",
        "deadline_hour",
    }:
        return "Orders"
    return ""


def parse_csv_to_named_dataframes(raw_bytes: bytes, default_sheet_name: str = "sheet1") -> Dict[str, pd.DataFrame]:
    """Parse single-table CSV or multi-section Vietnamese/English enterprise CSV into named DataFrames."""
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw_bytes.decode("utf-8", errors="replace")

    all_rows = [
        [c.strip() for c in r]
        for r in csv.reader(io.StringIO(text))
        if any(str(c or "").strip() for c in r)
    ]

    sections: List[Tuple[str, List[str], List[List[str]]]] = []
    cur_kind = ""
    cur_header: List[str] = []
    cur_data: List[List[str]] = []

    for row in all_rows:
        kind = _detect_csv_section_kind(row)
        if kind:
            if cur_header and cur_data:
                sections.append((cur_kind, cur_header, cur_data))
            cur_kind = kind
            cur_header = [c for c in row if c != ""] or row
            cur_data = []
        elif cur_header:
            # Normalize row width to match current section header
            width = len(cur_header)
            padded = (row + [""] * width)[:width]
            cur_data.append(padded)

    if cur_header and cur_data:
        sections.append((cur_kind, cur_header, cur_data))

    if len(sections) >= 2:
        out: Dict[str, pd.DataFrame] = {}
        for idx, (kind, header, rows) in enumerate(sections):
            sname = kind if kind not in out else f"{kind}_{idx}"
            df = pd.DataFrame(rows, columns=header)
            for col in df.columns:
                num_col = pd.to_numeric(df[col], errors="coerce")
                if num_col.notna().sum() == len(df) and len(df) > 0:
                    df[col] = num_col
            out[sname] = df
        return out

    return {default_sheet_name: pd.read_csv(io.BytesIO(raw_bytes))}


def calculate_sha256(content: bytes) -> str:
    """Compute hex SHA-256 checksum for byte sequence."""
    hasher = hashlib.sha256()
    hasher.update(content)
    return hasher.hexdigest()


def infer_column_type(series: pd.Series) -> str:
    """Infer semantic data type of a Pandas series."""
    # Drop nulls for type detection
    non_nulls = series.dropna()
    if len(non_nulls) == 0:
        return "STRING"

    # Boolean
    if pd.api.types.is_bool_dtype(series):
        return "BOOLEAN"

    # Datetime
    if pd.api.types.is_datetime64_any_dtype(series):
        return "DATETIME"

    # Integer
    if pd.api.types.is_integer_dtype(series):
        return "INTEGER"

    # Float or coercible to numeric
    if pd.api.types.is_float_dtype(series):
        # Check if actually integers disguised as float (e.g. [1.0, 2.0])
        try:
            if (non_nulls % 1 == 0).all():
                return "INTEGER"
        except Exception:
            pass
        return "FLOAT"

    # Try numeric conversion
    converted_numeric = pd.to_numeric(non_nulls, errors="coerce")
    if converted_numeric.notnull().mean() > 0.8:
        if (converted_numeric.dropna() % 1 == 0).all():
            return "INTEGER"
        return "FLOAT"

    # Try datetime conversion
    try:
        converted_dates = pd.to_datetime(non_nulls, errors="coerce")
        if converted_dates.notnull().mean() > 0.8:
            return "DATETIME"
    except Exception:
        pass

    return "STRING"


def profile_dataframe(df: pd.DataFrame, sheet_name: str) -> SheetProfile:
    """Analyze DataFrame structure, data types, missing values, duplicates, and summary statistics."""
    row_count = int(len(df))
    col_count = int(len(df.columns))
    dup_count = int(df.duplicated().sum())

    col_profiles: List[ColumnProfile] = []

    for col in df.columns:
        series = df[col]
        null_count = int(series.isnull().sum())
        total_count = row_count
        null_pct = round((null_count / total_count * 100), 2) if total_count > 0 else 0.0
        unique_cnt = int(series.nunique(dropna=True))
        inferred_type = infer_column_type(series)

        # Sample values
        samples = [
            None if pd.isna(v) else (int(v) if isinstance(v, (np.integer, int)) else (float(v) if isinstance(v, (np.floating, float)) else str(v)))
            for v in series.dropna().unique()[:5]
        ]

        min_val = None
        max_val = None
        mean_val = None

        if inferred_type in ["INTEGER", "FLOAT"]:
            num_series = pd.to_numeric(series, errors="coerce").dropna()
            if not num_series.empty:
                min_val = float(num_series.min())
                max_val = float(num_series.max())
                mean_val = round(float(num_series.mean()), 2)

        col_profiles.append(
            ColumnProfile(
                name=str(col),
                inferred_type=inferred_type,
                total_count=total_count,
                null_count=null_count,
                null_percentage=null_pct,
                unique_count=unique_cnt,
                sample_values=samples,
                min_value=min_val,
                max_value=max_val,
                mean_value=mean_val
            )
        )

    # Detect sheet type & suggest mappings
    col_names = [str(c) for c in df.columns]
    detected_type = auto_detect_sheet_type(sheet_name, col_names)

    # Convert first 5 sample rows safely
    sample_rows = []
    head_df = df.head(5).copy()
    for row in head_df.to_dict(orient="records"):
        clean_row = {}
        for k, v in row.items():
            if pd.isna(v):
                clean_row[str(k)] = None
            elif isinstance(v, (np.integer, int)):
                clean_row[str(k)] = int(v)
            elif isinstance(v, (np.floating, float)):
                clean_row[str(k)] = float(v)
            else:
                clean_row[str(k)] = str(v)
        sample_rows.append(clean_row)

    return SheetProfile(
        sheet_name=sheet_name,
        detected_sheet_type=detected_type,
        row_count=row_count,
        column_count=col_count,
        duplicate_row_count=dup_count,
        columns=col_profiles,
        sample_rows=sample_rows
    )


class DataProfilerService:
    """Service orchestrating file ingestion and multi-sheet data profiling."""

    def __init__(self, db: Session):
        self.db = db
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    def ingest_and_profile_file(
        self,
        filename: str,
        content: bytes,
        uploaded_by: str = "admin"
    ) -> ImportBatch:
        """
        Validate, save file with SHA-256 hashing, profile all sheets, and persist metadata.
        """
        # 1. File verification & size validation
        size_bytes = len(content)
        if size_bytes == 0:
            raise ValidationException("Tệp tin tải lên rỗng (0 bytes). Vui lòng chọn tệp hợp lệ.")

        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if size_bytes > max_bytes:
            raise ValidationException(
                f"Kích thước tệp ({round(size_bytes / (1024 * 1024), 2)} MB) vượt quá giới hạn tối đa "
                f"cho phép ({settings.MAX_UPLOAD_SIZE_MB} MB)."
            )

        # File extension verification
        _, ext = os.path.splitext(filename)
        ext = ext.lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise ValidationException(
                f"Định dạng tệp '{ext}' không được hỗ trợ. Hệ thống chỉ chấp nhận: "
                f"{', '.join(settings.ALLOWED_EXTENSIONS)}"
            )

        # 2. Checksum calculation & file persistence
        checksum = calculate_sha256(content)
        safe_filename = f"{checksum[:12]}_{filename}"
        storage_path = os.path.join(settings.UPLOAD_DIR, safe_filename)

        with open(storage_path, "wb") as f:
            f.write(content)

        # 3. Create FileAsset record
        file_asset = FileAsset(
            original_name=filename,
            storage_key=storage_path,
            checksum_sha256=checksum,
            size_bytes=size_bytes,
            uploaded_by=uploaded_by
        )
        self.db.add(file_asset)
        self.db.commit()
        self.db.refresh(file_asset)

        # 4. Create ImportBatch
        import_batch = ImportBatch(
            file_asset_id=file_asset.id,
            status="PROCESSING",
            total_files=1
        )
        self.db.add(import_batch)
        self.db.commit()
        self.db.refresh(import_batch)

        # 5. Read sheets and profile
        sheets_dict: Dict[str, pd.DataFrame] = {}
        try:
            if ext in [".xlsx", ".xls"]:
                excel_file = pd.ExcelFile(storage_path, engine="openpyxl")
                for sheet_name in excel_file.sheet_names:
                    df = pd.read_excel(excel_file, sheet_name=sheet_name)
                    sheets_dict[sheet_name] = df
            elif ext == ".csv":
                default_name = os.path.splitext(filename)[0]
                sheets_dict.update(parse_csv_to_named_dataframes(content, default_sheet_name=default_name))
        except Exception as e:
            import_batch.status = "REJECTED"
            self.db.commit()
            raise ValidationException(f"Không thể đọc cấu trúc tệp dữ liệu: {str(e)}")

        if not sheets_dict:
            import_batch.status = "REJECTED"
            self.db.commit()
            raise ValidationException("Tệp tin không chứa sheet hoặc dữ liệu nào hợp lệ.")

        # 6. Profile each sheet and save SheetImport
        for sheet_name, df in sheets_dict.items():
            profile = profile_dataframe(df, sheet_name)

            # Auto suggest mapping if detected
            initial_mapping = {}
            if profile.detected_sheet_type:
                initial_mapping = suggest_column_mappings(
                    profile.detected_sheet_type,
                    [c.name for c in profile.columns]
                )

            mapping_wrapper = {
                "target_sheet_type": profile.detected_sheet_type,
                "column_mapping": initial_mapping
            }

            sheet_import = SheetImport(
                batch_id=import_batch.id,
                sheet_name=sheet_name,
                mapping_config_json=json.dumps(mapping_wrapper, ensure_ascii=False),
                profile_json=json.dumps(profile.model_dump(), ensure_ascii=False),
                validation_errors_json=json.dumps([], ensure_ascii=False),
                status="MAPPED" if initial_mapping else "PENDING",
                row_count=profile.row_count,
                valid_row_count=0,
                rejected_row_count=0
            )
            self.db.add(sheet_import)

        import_batch.status = "PROFILED"
        self.db.commit()
        self.db.refresh(import_batch)
        return import_batch
