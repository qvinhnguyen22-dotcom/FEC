# -*- coding: utf-8 -*-
"""
Data Center RESTful API Endpoints (Module F01).
Implements file upload, profiling, column mapping, 4-tier validation, and dataset registry.
"""

import json
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, status, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.core.config import settings
from app.core.exceptions import ValidationException, EntityNotFoundException
from app.schemas.common import UnifiedResponse, ProvenanceLabel
from app.schemas.data_center import (
    ImportBatchResponse,
    BatchMappingRequest,
    BatchValidationResponse,
    DatasetCreateFromBatchRequest,
    DatasetDetailResponse,
    TargetSheetSchema
)
from app.models.schema import ImportBatch, SheetImport, FileAsset, User
from app.services.data_profiler import DataProfilerService
from app.services.column_mapper import TARGET_SHEET_SCHEMAS, validate_column_mapping
from app.services.data_validator import DataValidatorService
from app.services.dataset_service import DatasetService

router = APIRouter(
    prefix="/data",
    tags=["Data Center (F01)"],
    dependencies=[Depends(get_current_user)],
)


@router.post("/imports", response_model=UnifiedResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upload_and_profile_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Step 1 & 2 of Data Center Wizard:
    Upload CSV or Excel (single/multi-sheet), calculate SHA-256 immutability hash,
    and profile sheets for data types, missing values, duplicates, and structure.
    """
    if not file.filename:
        raise ValidationException("Tên tệp không hợp lệ hoặc bị thiếu.")

    content = await file.read()
    profiler = DataProfilerService(db)
    batch = profiler.ingest_and_profile_file(
        filename=file.filename,
        content=content,
        uploaded_by=current_user.username
    )

    # Prepare detailed response
    sheets_info = []
    for s in batch.sheet_imports:
        profile_data = json.loads(s.profile_json) if s.profile_json else {}
        mapping_data = json.loads(s.mapping_config_json) if s.mapping_config_json else {}
        sheets_info.append({
            "id": s.id,
            "sheet_name": s.sheet_name,
            "detected_sheet_type": mapping_data.get("target_sheet_type"),
            "status": s.status,
            "row_count": s.row_count,
            "column_count": profile_data.get("column_count", 0),
            "duplicate_row_count": profile_data.get("duplicate_row_count", 0),
            "columns": profile_data.get("columns", []),
            "sample_rows": profile_data.get("sample_rows", []),
            "suggested_mapping": mapping_data.get("column_mapping", {})
        })

    data = {
        "batch_id": batch.id,
        "file_asset_id": batch.file_asset_id,
        "original_name": file.filename,
        "checksum_sha256": batch.file_asset.checksum_sha256 if batch.file_asset else None,
        "size_bytes": len(content),
        "status": batch.status,
        "total_sheets": len(sheets_info),
        "sheets": sheets_info,
        "message": f"Tệp '{file.filename}' đã được nạp và phân tích cấu trúc thành công ({len(sheets_info)} sheets)."
    }

    return UnifiedResponse(
        status="success",
        data=data,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/imports", response_model=UnifiedResponse[List[Dict[str, Any]]])
def list_import_batches(db: Session = Depends(get_db)):
    """List all ingestion batches and their processing lifecycle status."""
    stmt = select(ImportBatch).order_by(ImportBatch.created_at.desc())
    batches = db.scalars(stmt).all()

    results = []
    for b in batches:
        results.append({
            "id": b.id,
            "original_name": b.file_asset.original_name if b.file_asset else "unknown",
            "checksum_sha256": b.file_asset.checksum_sha256 if b.file_asset else None,
            "size_bytes": b.file_asset.size_bytes if b.file_asset else 0,
            "status": b.status,
            "total_sheets": len(b.sheet_imports),
            "created_at": b.created_at.isoformat() if b.created_at else None,
            "finished_at": b.finished_at.isoformat() if b.finished_at else None
        })

    return UnifiedResponse(
        status="success",
        data=results,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/imports/{batch_id}", response_model=UnifiedResponse[Dict[str, Any]])
@router.get("/imports/{batch_id}/sheets", response_model=UnifiedResponse[Dict[str, Any]])
def get_import_batch_detail(batch_id: str, db: Session = Depends(get_db)):
    """Fetch complete detail of an import batch including all sheets, profiles and mappings (Chapter 7.1)."""
    batch = db.get(ImportBatch, batch_id)
    if not batch:
        raise EntityNotFoundException("ImportBatch", batch_id)

    sheets_info = []
    for s in batch.sheet_imports:
        profile_data = json.loads(s.profile_json) if s.profile_json else {}
        mapping_data = json.loads(s.mapping_config_json) if s.mapping_config_json else {}
        val_errors = json.loads(s.validation_errors_json) if s.validation_errors_json else []
        sheets_info.append({
            "id": s.id,
            "sheet_name": s.sheet_name,
            "target_sheet_type": mapping_data.get("target_sheet_type"),
            "column_mapping": mapping_data.get("column_mapping", {}),
            "status": s.status,
            "row_count": s.row_count,
            "valid_row_count": s.valid_row_count,
            "rejected_row_count": s.rejected_row_count,
            "column_count": profile_data.get("column_count", 0),
            "duplicate_row_count": profile_data.get("duplicate_row_count", 0),
            "columns": profile_data.get("columns", []),
            "sample_rows": profile_data.get("sample_rows", []),
            "validation_errors": val_errors
        })

    data = {
        "batch_id": batch.id,
        "file_asset_id": batch.file_asset_id,
        "original_name": batch.file_asset.original_name if batch.file_asset else None,
        "checksum_sha256": batch.file_asset.checksum_sha256 if batch.file_asset else None,
        "status": batch.status,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
        "finished_at": batch.finished_at.isoformat() if batch.finished_at else None,
        "sheets": sheets_info
    }

    return UnifiedResponse(
        status="success",
        data=data,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/schemas/targets", response_model=UnifiedResponse[Dict[str, TargetSheetSchema]])
def get_standard_target_schemas():
    """Return standard FEC 7-sheet schemas for frontend mapping dropdowns."""
    return UnifiedResponse(
        status="success",
        data=TARGET_SHEET_SCHEMAS,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/sample-templates/download")
def download_sample_template():
    """Download the official realistic 7-sheet Excel template for enterprise ingestion."""
    import os
    template_path = os.path.join(settings.PROJECT_ROOT, "sample_data", "q7_logistics_enterprise_7sheets.xlsx")
    if not os.path.exists(template_path):
        raise EntityNotFoundException("TemplateFile", "q7_logistics_enterprise_7sheets.xlsx")

    return FileResponse(
        path=template_path,
        filename="FEC_Q7_Enterprise_Logistics_Template_7Sheets.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@router.put("/imports/{batch_id}/mapping", response_model=UnifiedResponse[Dict[str, Any]])
def update_column_mapping(
    batch_id: str,
    mapping_req: BatchMappingRequest,
    db: Session = Depends(get_db)
):
    """
    Step 3 of Data Center Wizard:
    Persist customized column mapping between source columns and FEC schema.
    """
    batch = db.get(ImportBatch, batch_id)
    if not batch:
        raise EntityNotFoundException("ImportBatch", batch_id)

    updated_sheets = []
    for sheet_cfg in mapping_req.mappings:
        # Find corresponding SheetImport
        stmt = select(SheetImport).where(
            SheetImport.batch_id == batch_id,
            SheetImport.sheet_name == sheet_cfg.sheet_name
        )
        sheet_imp = db.scalars(stmt).first()
        if not sheet_imp:
            continue

        # Validate mapping has all required columns
        is_valid, missing_required = validate_column_mapping(
            sheet_cfg.target_sheet_type,
            sheet_cfg.column_mapping
        )

        mapping_wrapper = {
            "target_sheet_type": sheet_cfg.target_sheet_type,
            "column_mapping": sheet_cfg.column_mapping
        }
        sheet_imp.mapping_config_json = json.dumps(mapping_wrapper, ensure_ascii=False)
        sheet_imp.status = "MAPPED" if is_valid else "PENDING"
        updated_sheets.append({
            "sheet_name": sheet_cfg.sheet_name,
            "target_sheet_type": sheet_cfg.target_sheet_type,
            "is_valid": is_valid,
            "missing_required_columns": missing_required
        })

    batch.status = "MAPPED"
    db.commit()

    return UnifiedResponse(
        status="success",
        data={
            "batch_id": batch_id,
            "status": "MAPPED",
            "updated_sheets": updated_sheets,
            "message": "Cấu hình ánh xạ cột đã được cập nhật thành công."
        },
        provenance=ProvenanceLabel.USER_OVERRIDE
    )


@router.post("/imports/{batch_id}/validate", response_model=UnifiedResponse[BatchValidationResponse])
def run_batch_validation(batch_id: str, db: Session = Depends(get_db)):
    """
    Step 4 of Data Center Wizard:
    Execute 4-tier data quality validation (Schema, Temporal, Spatial, Value Range).
    """
    validator = DataValidatorService(db)
    validation_resp = validator.validate_batch(batch_id)

    return UnifiedResponse(
        status="success",
        data=validation_resp,
        provenance=ProvenanceLabel.DERIVED
    )


@router.post("/datasets", response_model=UnifiedResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
def commit_dataset_from_batch(
    req: DatasetCreateFromBatchRequest,
    db: Session = Depends(get_db)
):
    """
    Step 5 of Data Center Wizard:
    Persist clean validated data into Dataset Version Registry.
    Applies PII anonymization (Decree 13/2023) and creates domain entities.
    """
    dataset_service = DatasetService(db)
    version = dataset_service.create_dataset_from_batch(req)

    data = {
        "dataset_id": version.dataset_id,
        "dataset_name": req.dataset_name,
        "version_id": version.id,
        "version_no": version.version_no,
        "checksum_sha256": version.checksum_sha256,
        "facilities_count": len(version.facilities),
        "vehicles_count": len(version.fleet_vehicles),
        "orders_count": len(version.logistics_orders),
        "message": f"Bộ dữ liệu '{req.dataset_name}' (Phiên bản {version.version_no}) đã được lưu trữ thành công vào Registry!"
    }

    return UnifiedResponse(
        status="success",
        data=data,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/datasets", response_model=UnifiedResponse[List[DatasetDetailResponse]])
def list_datasets_registry(db: Session = Depends(get_db)):
    """List all registered enterprise datasets, versions, and entity counts."""
    service = DatasetService(db)
    datasets = service.list_datasets()

    return UnifiedResponse(
        status="success",
        data=datasets,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.get("/datasets/{dataset_id}", response_model=UnifiedResponse[DatasetDetailResponse])
def get_dataset_registry_detail(dataset_id: str, db: Session = Depends(get_db)):
    """Fetch single dataset with its complete version snapshot history."""
    service = DatasetService(db)
    dataset = service.get_dataset_detail(dataset_id)

    return UnifiedResponse(
        status="success",
        data=dataset,
        provenance=ProvenanceLabel.OBSERVED
    )


@router.post("/datasets/{version_id}/sync-osm-network", response_model=UnifiedResponse[Dict[str, Any]])
def sync_dataset_osm_road_network(
    version_id: str,
    replace_existing: bool = True,
    db: Session = Depends(get_db),
):
    """
    Tự động đồng bộ mạng lưới đường bộ thực tế từ OpenStreetMap (OSRM multi-alternative graph)
    theo bounding box kho bãi & đơn hàng của phiên bản dữ liệu `version_id` và lưu cache vào SQLite.
    """
    from app.services.road_network.osm_network_service import OsmRoadNetworkService

    osm_svc = OsmRoadNetworkService(db)
    stats = osm_svc.hydrate_dataset_osm_network(
        dataset_version_id=version_id,
        replace_existing=replace_existing,
        max_pairs=34,
        max_segments=550,
    )
    return UnifiedResponse(
        status="success",
        data=stats,
        message=(
            f"Đã đồng bộ {stats.get('segments_created', 0)} đoạn đường OpenStreetMap thực tế "
            f"({stats.get('named_streets_count', 0)} tên đường)."
            if stats.get("status") == "SUCCESS"
            else f"Trạng thái đồng bộ OSM: {stats.get('status')}"
        ),
        provenance=ProvenanceLabel.OBSERVED,
    )
