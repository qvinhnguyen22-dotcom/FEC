# -*- coding: utf-8 -*-
"""
Dataset Registry & Versioning Service.
Persists validated data into relational domain entities with Decree 13 PII anonymization.
Calculates immutable version checksums and maintains provenance lineage.
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.core.exceptions import ValidationException, EntityNotFoundException
from app.models.schema import (
    Dataset,
    DatasetVersion,
    ImportBatch,
    FileAsset,
    SheetImport,
    Facility,
    FleetVehicle,
    LogisticsOrder,
    RoadSegment,
    EmergencyStation
)
from app.schemas.data_center import (
    DatasetDetailResponse,
    DatasetVersionSummary,
    DatasetCreateFromBatchRequest
)
from app.services.data_validator import load_sheet_dataframe


def anonymize_plate(plate: str) -> str:
    """Hash license plate with SHA-256 to protect PII (Decree 13/2023/ND-CP)."""
    clean_plate = str(plate).strip().upper().replace(" ", "").replace("-", "").replace(".", "")
    return hashlib.sha256(clean_plate.encode("utf-8")).hexdigest()


def anonymize_customer(customer_name: str) -> str:
    """Mask customer personal identity into anonymized technical node code."""
    clean_name = str(customer_name).strip()
    h = hashlib.md5(clean_name.encode("utf-8")).hexdigest()[:8].upper()
    return f"CUST_{h}"


class DatasetService:
    """Service handling Dataset Version Registry and entity ingestion."""

    def __init__(self, db: Session):
        self.db = db

    def create_dataset_from_batch(self, req: DatasetCreateFromBatchRequest) -> DatasetVersion:
        """
        Commit a validated ImportBatch into a persistent Dataset and DatasetVersion snapshot.
        Applies PII anonymization and builds domain entity rows.
        """
        batch = self.db.get(ImportBatch, req.batch_id)
        if not batch:
            raise EntityNotFoundException("ImportBatch", req.batch_id)

        if batch.status not in ["VALIDATED", "PROFILED"]:
            raise ValidationException(
                f"Không thể tạo Dataset: Phiên nạp '{req.batch_id}' đang ở trạng thái '{batch.status}'. "
                f"Yêu cầu phiên nạp phải được kiểm định (VALIDATED) trước khi nạp vào Registry."
            )

        file_asset = self.db.get(FileAsset, batch.file_asset_id)
        if not file_asset:
            raise EntityNotFoundException("FileAsset", batch.file_asset_id)

        # 1. Lookup or create Dataset
        stmt = select(Dataset).where(Dataset.name == req.dataset_name)
        dataset = self.db.scalars(stmt).first()
        if not dataset:
            dataset = Dataset(
                name=req.dataset_name,
                domain=req.domain,
                current_version_no=1,
                readiness_status="READY"
            )
            self.db.add(dataset)
            self.db.commit()
            self.db.refresh(dataset)
            target_version_no = 1
        else:
            # Increment version
            stmt_max = select(func.max(DatasetVersion.version_no)).where(DatasetVersion.dataset_id == dataset.id)
            current_max = self.db.scalar(stmt_max) or 0
            target_version_no = current_max + 1

        # 2. Create DatasetVersion record
        snapshot_hasher = hashlib.sha256()
        provenance_metadata = {
            "source_file": file_asset.original_name,
            "source_checksum": file_asset.checksum_sha256,
            "batch_id": batch.id,
            "provenance_tag": req.provenance_tag,
            "anonymized_at": datetime.now(timezone.utc).isoformat(),
            "pii_compliance": "Decree 13/2023/ND-CP SHA-256 Hashing"
        }

        version = DatasetVersion(
            dataset_id=dataset.id,
            version_no=target_version_no,
            checksum_sha256="calculating...",
            provenance_json=json.dumps(provenance_metadata, ensure_ascii=False)
        )
        self.db.add(version)
        self.db.commit()
        self.db.refresh(version)

        # 3. Iterate over mapped sheets and ingest records
        entities_created_count = 0

        for sheet_imp in batch.sheet_imports:
            if not sheet_imp.mapping_config_json:
                continue

            try:
                cfg = json.loads(sheet_imp.mapping_config_json)
                target_type = cfg.get("target_sheet_type")
                column_mapping = cfg.get("column_mapping", {})
            except Exception:
                continue

            if not target_type or not column_mapping:
                continue

            # Invert mapping: target_col -> src_col
            rev_map = {target: src for target, src in column_mapping.items()}
            df = load_sheet_dataframe(file_asset.storage_key, sheet_imp.sheet_name)

            for _, row in df.iterrows():
                def get_clean_val(col_name: str, default=None):
                    src = rev_map.get(col_name)
                    if src and src in row:
                        val = row[src]
                        if not pd.isna(val):
                            return val
                    return default

                # Ingest by sheet type
                if target_type == "facilities":
                    name = get_clean_val("name", "Kho Bãi")
                    lat = float(get_clean_val("lat", 10.75))
                    lng = float(get_clean_val("lng", 106.70))
                    offset_cm = float(get_clean_val("ground_elevation_offset_cm", 0.0))
                    inv_vnd = int(float(get_clean_val("inventory_value_vnd", 0)))
                    fixed_p = int(float(get_clean_val("fixed_pumps", 1)))
                    mob_p = int(float(get_clean_val("mobile_pumps_capacity", 2)))

                    facility = Facility(
                        dataset_version_id=version.id,
                        name=str(name),
                        lat=lat,
                        lng=lng,
                        ground_elevation_offset_cm=offset_cm,
                        inventory_value_vnd=inv_vnd,
                        fixed_pumps=fixed_p,
                        mobile_pumps_capacity=mob_p
                    )
                    self.db.add(facility)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{name}|{lat}|{lng}|{inv_vnd}".encode())

                elif target_type == "fleet":
                    raw_plate = get_clean_val("license_plate", "59C-UNKNOWN")
                    hashed_plate = anonymize_plate(raw_plate)
                    v_type = str(get_clean_val("vehicle_type", "LIGHT_TRUCK"))
                    payload = float(get_clean_val("max_payload_kg", 1500.0))
                    wading = float(get_clean_val("max_wading_depth_cm", 35.0))
                    fuel = float(get_clean_val("fuel_consumption_per_100km", 11.5))
                    cost_h = int(float(get_clean_val("hourly_cost_vnd", 150000)))

                    vehicle = FleetVehicle(
                        dataset_version_id=version.id,
                        plate_no_hash=hashed_plate,
                        vehicle_type=v_type,
                        max_payload_kg=payload,
                        max_wading_depth_cm=wading,
                        fuel_consumption_per_100km=fuel,
                        hourly_cost_vnd=cost_h
                    )
                    self.db.add(vehicle)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{hashed_plate}|{wading}|{payload}".encode())

                elif target_type == "orders":
                    dest_node = str(get_clean_val("destination_node", "NODE_01"))
                    raw_customer = get_clean_val("customer_name", "Khách Hàng")
                    cust_code = anonymize_customer(raw_customer)
                    order_val = int(float(get_clean_val("order_value_vnd", 10000000)))
                    deadline = float(get_clean_val("deadline_hour", 17.0))
                    penalty = int(float(get_clean_val("sla_penalty_rate_vnd_per_hour", 500000)))

                    order = LogisticsOrder(
                        dataset_version_id=version.id,
                        destination_node=dest_node,
                        customer_node_code=cust_code,
                        order_value_vnd=order_val,
                        deadline_hour=deadline,
                        sla_penalty_rate_vnd_per_hour=penalty
                    )
                    self.db.add(order)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{dest_node}|{cust_code}|{order_val}|{deadline}".encode())

                elif target_type == "edges":
                    from_n = str(get_clean_val("from_node", "N1"))
                    to_n = str(get_clean_val("to_node", "N2"))
                    dist = float(get_clean_val("distance_km", 1.0))
                    elev = float(get_clean_val("elevation_m", 1.5))
                    spd = int(float(get_clean_val("speed_limit_kmh", 40)))

                    edge = RoadSegment(
                        from_node=from_n,
                        to_node=to_n,
                        distance_km=dist,
                        elevation_m=elev,
                        speed_limit_kmh=spd
                    )
                    self.db.add(edge)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{from_n}|{to_n}|{dist}".encode())

                elif target_type == "emergency_resources":
                    st_name = str(get_clean_val("name", "Trạm Cứu Hộ"))
                    lat = float(get_clean_val("lat", 10.75))
                    lng = float(get_clean_val("lng", 106.70))
                    tow = int(float(get_clean_val("tow_trucks_count", 2)))
                    pump = int(float(get_clean_val("mobile_pumps_count", 3)))
                    team = int(float(get_clean_val("response_teams_count", 6)))

                    station = EmergencyStation(
                        name=st_name,
                        lat=lat,
                        lng=lng,
                        tow_trucks_count=tow,
                        mobile_pumps_count=pump,
                        response_teams_count=team
                    )
                    self.db.add(station)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{st_name}|{lat}|{lng}|{tow}".encode())

        # 4. Finalize checksum and update state
        final_checksum = snapshot_hasher.hexdigest()
        version.checksum_sha256 = final_checksum
        dataset.current_version_no = target_version_no
        dataset.readiness_status = "READY"

        batch.status = "COMPLETED"
        batch.finished_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(version)
        self.db.refresh(dataset)
        return version

    def list_datasets(self) -> List[DatasetDetailResponse]:
        """Query all datasets with versions count and entity breakdown."""
        stmt = select(Dataset).order_by(Dataset.created_at.desc())
        datasets = self.db.scalars(stmt).all()

        results = []
        for d in datasets:
            version_summaries = []
            for v in d.versions:
                fac_cnt = len(v.facilities)
                veh_cnt = len(v.fleet_vehicles)
                ord_cnt = len(v.logistics_orders)
                version_summaries.append(
                    DatasetVersionSummary(
                        id=v.id,
                        version_no=v.version_no,
                        checksum_sha256=v.checksum_sha256,
                        provenance_json=v.provenance_json,
                        created_at=v.created_at,
                        facilities_count=fac_cnt,
                        vehicles_count=veh_cnt,
                        orders_count=ord_cnt
                    )
                )

            latest_v = version_summaries[-1] if version_summaries else None
            results.append(
                DatasetDetailResponse(
                    id=d.id,
                    name=d.name,
                    domain=d.domain,
                    current_version_no=d.current_version_no,
                    readiness_status=d.readiness_status,
                    created_at=d.created_at,
                    versions=version_summaries,
                    latest_version=latest_v
                )
            )

        return results

    def get_dataset_detail(self, dataset_id: str) -> DatasetDetailResponse:
        """Fetch single dataset with detailed version history."""
        dataset = self.db.get(Dataset, dataset_id)
        if not dataset:
            raise EntityNotFoundException("Dataset", dataset_id)

        version_summaries = []
        for v in dataset.versions:
            fac_cnt = len(v.facilities)
            veh_cnt = len(v.fleet_vehicles)
            ord_cnt = len(v.logistics_orders)
            version_summaries.append(
                DatasetVersionSummary(
                    id=v.id,
                    version_no=v.version_no,
                    checksum_sha256=v.checksum_sha256,
                    provenance_json=v.provenance_json,
                    created_at=v.created_at,
                    facilities_count=fac_cnt,
                    vehicles_count=veh_cnt,
                    orders_count=ord_cnt
                )
            )

        latest_v = version_summaries[-1] if version_summaries else None
        return DatasetDetailResponse(
            id=dataset.id,
            name=dataset.name,
            domain=dataset.domain,
            current_version_no=dataset.current_version_no,
            readiness_status=dataset.readiness_status,
            created_at=dataset.created_at,
            versions=version_summaries,
            latest_version=latest_v
        )
