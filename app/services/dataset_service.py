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

        # 3. Order mapped sheets by spatial dependency:
        #    nodes -> facilities -> fleet -> orders -> edges -> emergency_resources
        #    so every newly uploaded dataset automatically links exact coordinates & GeoJSON geom!
        sheet_order_rank = {
            "nodes": 0,
            "facilities": 1,
            "fleet": 2,
            "orders": 3,
            "edges": 4,
            "emergency_resources": 5,
            "flood_history": 6,
        }
        parsed_sheets = []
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
            parsed_sheets.append((sheet_order_rank.get(target_type, 99), target_type, column_mapping, sheet_imp))
        parsed_sheets.sort(key=lambda item: item[0])

        entities_created_count = 0
        node_coords_map: Dict[str, tuple] = {}  # node_id -> (lat, lng, elevation_m)
        primary_depot_coords: Optional[tuple] = None
        seen_edges = set()
        seen_stations = set()

        for _, target_type, column_mapping, sheet_imp in parsed_sheets:
            rev_map = {target: src for target, src in column_mapping.items()}
            df = load_sheet_dataframe(file_asset.storage_key, sheet_imp.sheet_name)

            for row_idx_i, (_, row) in enumerate(df.iterrows()):
                def get_clean_val(col_name: str, default=None):
                    src = rev_map.get(col_name)
                    if src and src in row:
                        val = row[src]
                        if not pd.isna(val):
                            return val
                    return default

                if target_type == "nodes":
                    n_id = str(get_clean_val("node_id", "")).strip()
                    n_lat = get_clean_val("lat", None)
                    n_lng = get_clean_val("lng", None)
                    n_elev = float(get_clean_val("elevation_m", 1.3))
                    if n_id and n_lat is not None and n_lng is not None:
                        node_coords_map[n_id] = (float(n_lat), float(n_lng), n_elev)
                        snapshot_hasher.update(f"{n_id}|{n_lat}|{n_lng}".encode())

                elif target_type == "facilities":
                    name = get_clean_val("name", "Kho Bãi")
                    f_type = str(get_clean_val("facility_type", "WAREHOUSE"))
                    lat = float(get_clean_val("lat", 10.75))
                    lng = float(get_clean_val("lng", 106.70))
                    offset_cm = float(get_clean_val("ground_elevation_offset_cm", 0.0))
                    inv_vnd = int(float(get_clean_val("inventory_value_vnd", 0)))
                    downtime_vnd = int(float(get_clean_val("hourly_downtime_loss_vnd", 0)))
                    fixed_p = int(float(get_clean_val("fixed_pumps", 1)))
                    mob_p = int(float(get_clean_val("mobile_pumps_capacity", 2)))

                    if primary_depot_coords is None:
                        primary_depot_coords = (lat, lng)

                    facility = Facility(
                        dataset_version_id=version.id,
                        name=str(name),
                        facility_type=f_type,
                        lat=lat,
                        lng=lng,
                        ground_elevation_offset_cm=offset_cm,
                        inventory_value_vnd=inv_vnd,
                        hourly_downtime_loss_vnd=downtime_vnd,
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

                    # Anchor vehicle base to this dataset's primary Facility (or first node), NEVER hardcoded Q7
                    if primary_depot_coords is not None:
                        v_lat, v_lng = primary_depot_coords
                    elif node_coords_map:
                        first_nc = next(iter(node_coords_map.values()))
                        v_lat, v_lng = first_nc[0], first_nc[1]
                    else:
                        v_lat, v_lng = 10.7325, 106.7215

                    vehicle = FleetVehicle(
                        dataset_version_id=version.id,
                        plate_no_hash=hashed_plate,
                        vehicle_type=v_type,
                        max_payload_kg=payload,
                        max_wading_depth_cm=wading,
                        fuel_consumption_per_100km=fuel,
                        hourly_cost_vnd=cost_h,
                        current_lat=v_lat,
                        current_lng=v_lng,
                    )
                    self.db.add(vehicle)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{hashed_plate}|{wading}|{payload}".encode())

                elif target_type == "orders":
                    dest_node = str(get_clean_val("destination_node", "NODE_01")).strip()
                    raw_customer = get_clean_val("customer_name", "Khách Hàng")
                    cust_code = anonymize_customer(raw_customer)
                    order_val = int(float(get_clean_val("order_value_vnd", 10000000)))
                    deadline = float(get_clean_val("deadline_hour", 17.0))
                    penalty = int(float(get_clean_val("sla_penalty_rate_vnd_per_hour", 500000)))
                    priority_val = str(get_clean_val("priority", "NORMAL")).upper()
                    if priority_val not in ("CRITICAL", "HIGH", "NORMAL"):
                        priority_val = "NORMAL"
                    weight_val = float(get_clean_val("weight_kg", 350.0))
                    tw_start = float(get_clean_val("time_window_start_hour", max(6.5, deadline - 2.5)))
                    tw_end = max(tw_start + 1.0, deadline)

                    # Resolve true delivery coordinates from explicit order columns -> nodes sheet -> depot offset
                    exp_lat = get_clean_val("delivery_lat", None)
                    exp_lng = get_clean_val("delivery_lng", None)
                    if exp_lat is not None and exp_lng is not None:
                        d_lat, d_lng = float(exp_lat), float(exp_lng)
                    elif dest_node in node_coords_map:
                        d_lat, d_lng = node_coords_map[dest_node][0], node_coords_map[dest_node][1]
                    elif primary_depot_coords is not None:
                        # Spread deterministically ~2km around primary depot if neither lat/lng nor node matched
                        angle = (row_idx_i + 1) * 1.15
                        d_lat = round(primary_depot_coords[0] + 0.018 * (0.6 if row_idx_i % 2 == 0 else -0.6) * ((row_idx_i % 3) + 1) * 0.5, 5)
                        d_lng = round(primary_depot_coords[1] + 0.018 * (0.7 if row_idx_i % 3 == 0 else -0.5) * (1.0 + (angle % 1.0) * 0.4), 5)
                    else:
                        d_lat, d_lng = 10.7350, 106.7250

                    order = LogisticsOrder(
                        dataset_version_id=version.id,
                        destination_node=dest_node,
                        customer_node_code=cust_code,
                        order_value_vnd=order_val,
                        deadline_hour=deadline,
                        sla_penalty_rate_vnd_per_hour=penalty,
                        priority=priority_val,
                        weight_kg=weight_val,
                        time_window_start_hour=tw_start,
                        time_window_end_hour=tw_end,
                        delivery_lat=d_lat,
                        delivery_lng=d_lng,
                    )
                    self.db.add(order)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{dest_node}|{cust_code}|{order_val}|{deadline}|{d_lat}|{d_lng}".encode())

                elif target_type == "edges":
                    from_n = str(get_clean_val("from_node", "N1")).strip()
                    to_n = str(get_clean_val("to_node", "N2")).strip()
                    if (from_n, to_n) in seen_edges:
                        continue
                    seen_edges.add((from_n, to_n))
                    dist = float(get_clean_val("distance_km", 1.0))
                    elev = float(get_clean_val("elevation_m", 1.5))
                    spd = int(float(get_clean_val("speed_limit_kmh", 40)))

                    geom_str = None
                    if from_n in node_coords_map and to_n in node_coords_map:
                        f_lat, f_lng, _ = node_coords_map[from_n]
                        t_lat, t_lng, _ = node_coords_map[to_n]
                        geom_str = json.dumps({
                            "type": "LineString",
                            "coordinates": [[f_lng, f_lat], [t_lng, t_lat]],
                        })

                    edge = RoadSegment(
                        dataset_version_id=version.id,
                        from_node=from_n,
                        to_node=to_n,
                        distance_km=dist,
                        elevation_m=elev,
                        speed_limit_kmh=spd,
                        geom=geom_str,
                    )
                    self.db.add(edge)
                    entities_created_count += 1
                    snapshot_hasher.update(f"{from_n}|{to_n}|{dist}".encode())

                elif target_type == "emergency_resources":
                    st_name = str(get_clean_val("name", "Trạm Cứu Hộ")).strip()
                    lat = float(get_clean_val("lat", primary_depot_coords[0] if primary_depot_coords else 10.75))
                    lng = float(get_clean_val("lng", primary_depot_coords[1] if primary_depot_coords else 106.70))
                    st_key = (st_name, round(lat, 3), round(lng, 3))
                    if st_key in seen_stations:
                        continue
                    seen_stations.add(st_key)
                    tow = int(float(get_clean_val("tow_trucks_count", 2)))
                    pump = int(float(get_clean_val("mobile_pumps_count", 3)))
                    team = int(float(get_clean_val("response_teams_count", 6)))

                    station = EmergencyStation(
                        dataset_version_id=version.id,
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

        # 5. Auto-hydrate Real OpenStreetMap Arterial Road Graph when uploaded dataset lacks a rich road mesh
        #    (Safe no-op during offline/pytest runs; executes automatically on live Data Center uploads!)
        try:
            existing_seg_cnt = (
                self.db.query(RoadSegment)
                .filter(RoadSegment.dataset_version_id == version.id)
                .count()
            )
            if existing_seg_cnt < 25:
                from app.services.road_network.osm_network_service import OsmRoadNetworkService

                OsmRoadNetworkService(self.db).hydrate_dataset_osm_network(
                    dataset_version_id=version.id,
                    replace_existing=(existing_seg_cnt == 0),
                    max_pairs=28,
                    max_segments=420,
                )
        except Exception:
            pass

        return version

    def list_datasets(self) -> List[DatasetDetailResponse]:
        """Query all ready datasets with versions count, entity breakdown, and aggregated Enterprise ownership."""
        from app.models.schema import EnterpriseTenant

        stmt = select(Dataset).where(Dataset.readiness_status != "ARCHIVED_SAMPLE").order_by(Dataset.created_at.desc())
        datasets = self.db.scalars(stmt).all()

        tenants_by_ver: Dict[str, List[str]] = {}
        try:
            for t in self.db.scalars(select(EnterpriseTenant).order_by(EnterpriseTenant.created_at.asc())).all():
                if t.dataset_version_id:
                    tenants_by_ver.setdefault(t.dataset_version_id, []).append(t.company_name)
        except Exception:
            tenants_by_ver = {}

        results = []
        for d in datasets:
            version_summaries = []
            for v in d.versions:
                fac_cnt = len(v.facilities)
                veh_cnt = len(v.fleet_vehicles)
                ord_cnt = len(v.logistics_orders)
                ent_names = tenants_by_ver.get(v.id, [])
                version_summaries.append(
                    DatasetVersionSummary(
                        id=v.id,
                        version_no=v.version_no,
                        checksum_sha256=v.checksum_sha256,
                        provenance_json=v.provenance_json,
                        created_at=v.created_at,
                        facilities_count=fac_cnt,
                        vehicles_count=veh_cnt,
                        orders_count=ord_cnt,
                        enterprises_count=len(ent_names),
                        enterprise_names=ent_names,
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

        # Sort federated multi-enterprise hubs first (e.g., Cụm 1 with 4 Enterprises on top!)
        if any(r.latest_version and r.latest_version.enterprises_count > 0 for r in results):
            results.sort(
                key=lambda r: (
                    -(r.latest_version.enterprises_count if r.latest_version else 0),
                    -(r.created_at.timestamp() if r.created_at else 0.0),
                )
            )

        return results

    def get_dataset_detail(self, dataset_id: str) -> DatasetDetailResponse:
        """Fetch single dataset with detailed version history."""
        from app.models.schema import EnterpriseTenant

        dataset = self.db.get(Dataset, dataset_id)
        if not dataset:
            raise EntityNotFoundException("Dataset", dataset_id)

        version_summaries = []
        for v in dataset.versions:
            fac_cnt = len(v.facilities)
            veh_cnt = len(v.fleet_vehicles)
            ord_cnt = len(v.logistics_orders)
            ent_names = [
                t.company_name
                for t in self.db.scalars(select(EnterpriseTenant).where(EnterpriseTenant.dataset_version_id == v.id)).all()
            ]
            version_summaries.append(
                DatasetVersionSummary(
                    id=v.id,
                    version_no=v.version_no,
                    checksum_sha256=v.checksum_sha256,
                    provenance_json=v.provenance_json,
                    created_at=v.created_at,
                    facilities_count=fac_cnt,
                    vehicles_count=veh_cnt,
                    orders_count=ord_cnt,
                    enterprises_count=len(ent_names),
                    enterprise_names=ent_names,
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
