# -*- coding: utf-8 -*-
"""
Column Mapping Definitions and Auto-Detection Heuristics for FEC Ingestion.
Standardizes 7 enterprise sheets: facilities, fleet, orders, nodes, edges, emergency_resources, flood_history.
"""

from typing import Dict, List, Optional, Tuple, Any
from app.schemas.data_center import TargetSheetSchema, TargetColumnSpec


# ==============================================================================
# STANDARD 7-SHEET SPECIFICATIONS
# ==============================================================================

TARGET_SHEET_SCHEMAS: Dict[str, TargetSheetSchema] = {
    "facilities": TargetSheetSchema(
        sheet_type="facilities",
        display_name="Kho Bãi & Điểm Tập Kết (Facilities)",
        description="Hồ sơ kỹ thuật các kho bãi, ngạch nền kho và giá trị tồn kho cần bảo vệ.",
        columns=[
            TargetColumnSpec(
                name="facility_id",
                data_type="STRING",
                required=False,
                description="Mã định danh kho (nếu không có sẽ tự sinh)",
                aliases=["ma_kho", "facility_code", "id", "depot_id"]
            ),
            TargetColumnSpec(
                name="name",
                data_type="STRING",
                required=True,
                description="Tên cơ sở kho bãi",
                aliases=["ten_kho", "ten_co_so", "ten", "depot_name", "facility_name", "dia_diem"]
            ),
            TargetColumnSpec(
                name="lat",
                data_type="FLOAT",
                required=True,
                description="Vĩ độ WGS84 (Latitude)",
                aliases=["vi_do", "latitude", "lat", "y"]
            ),
            TargetColumnSpec(
                name="lng",
                data_type="FLOAT",
                required=True,
                description="Kinh độ WGS84 (Longitude)",
                aliases=["kinh_do", "longitude", "lng", "long", "x"]
            ),
            TargetColumnSpec(
                name="ground_elevation_offset_cm",
                data_type="FLOAT",
                required=False,
                description="Cốt nền kho so với mặt đường (cm, mặc định 0.0)",
                aliases=["cot_nen", "offset_cm", "ground_elevation", "elevation_offset", "ngach_kho"]
            ),
            TargetColumnSpec(
                name="inventory_value_vnd",
                data_type="INTEGER",
                required=True,
                description="Tổng giá trị hàng hóa lưu kho (VNĐ)",
                aliases=["gia_tri_kho", "inventory_value", "tong_gia_tri", "hang_ton", "stock_value_vnd"]
            ),
            TargetColumnSpec(
                name="fixed_pumps",
                data_type="INTEGER",
                required=False,
                description="Số máy bơm cố định có sẵn tại kho (mặc định 1)",
                aliases=["may_bom_co_dinh", "fixed_pumps_count", "pumps_fixed"]
            ),
            TargetColumnSpec(
                name="mobile_pumps_capacity",
                data_type="INTEGER",
                required=False,
                description="Khả năng tiếp nhận máy bơm di động tối đa (mặc định 2)",
                aliases=["suc_chua_may_bom", "mobile_pumps_cap", "max_mobile_pumps"]
            ),
            TargetColumnSpec(
                name="facility_type",
                data_type="STRING",
                required=False,
                description="Loại hình cơ sở: WAREHOUSE, FACTORY, EPZ_HUB, PORT_DEPOT",
                aliases=["loai_co_so", "facility_type", "loai_hinh", "category"]
            ),
            TargetColumnSpec(
                name="hourly_downtime_loss_vnd",
                data_type="INTEGER",
                required=False,
                description="Chi phí ngừng dây chuyền sản xuất mỗi giờ khi bị ngập (VNĐ/giờ)",
                aliases=["chi_phi_ngung_chuyen", "hourly_downtime_loss_vnd", "downtime_loss_vnd", "ton_that_ngung_xuong"]
            ),
        ]
    ),
    "fleet": TargetSheetSchema(
        sheet_type="fleet",
        display_name="Đội Xe Vận Tải (Fleet Vehicles)",
        description="Thông số kỹ thuật đội xe, tải trọng và ngưỡng ngập an toàn tối đa (wading depth).",
        columns=[
            TargetColumnSpec(
                name="vehicle_id",
                data_type="STRING",
                required=False,
                description="Mã xe định danh nội bộ",
                aliases=["ma_xe", "truck_id", "id", "vehicle_code"]
            ),
            TargetColumnSpec(
                name="license_plate",
                data_type="STRING",
                required=True,
                description="Biển số xe (sẽ được tự động băm SHA-256 bảo vệ PII)",
                aliases=["bien_so", "bien_so_xe", "plate", "plate_number", "so_xe"]
            ),
            TargetColumnSpec(
                name="vehicle_type",
                data_type="STRING",
                required=False,
                description="Loại phương tiện: VAN, LIGHT_TRUCK, HEAVY_TRUCK",
                aliases=["loai_xe", "type", "truck_type", "vehicle_category"]
            ),
            TargetColumnSpec(
                name="max_payload_kg",
                data_type="FLOAT",
                required=False,
                description="Tải trọng tối đa (kg, mặc định 1500kg)",
                aliases=["tai_trong", "tai_trong_kg", "payload", "capacity_kg"]
            ),
            TargetColumnSpec(
                name="max_wading_depth_cm",
                data_type="FLOAT",
                required=True,
                description="Ngưỡng chịu ngập tối đa trước khi thủy kích (cm)",
                aliases=["nguong_ngap", "loi_nuoc", "wading_depth", "wading_depth_cm", "do_sau_ngap_toi_da"]
            ),
            TargetColumnSpec(
                name="fuel_consumption_per_100km",
                data_type="FLOAT",
                required=False,
                description="Định mức tiêu hao nhiên liệu (lít/100km, mặc định 11.5)",
                aliases=["tieu_hao_nhien_lieu", "tieu_hao_xang", "fuel_rate", "fuel_per_100km", "xang_dau"]
            ),
            TargetColumnSpec(
                name="hourly_cost_vnd",
                data_type="INTEGER",
                required=False,
                description="Chi phí xe & tài xế theo giờ (VNĐ/giờ, mặc định 150.000)",
                aliases=["chi_phi_gio", "hourly_rate", "cost_per_hour", "luong_tai_xe_gio"]
            ),
        ]
    ),
    "orders": TargetSheetSchema(
        sheet_type="orders",
        display_name="Đơn Hàng Giao Nhận (Logistics Orders)",
        description="Danh sách đơn hàng vận chuyển trong ngày, cam kết SLA và mức phạt hợp đồng trễ hẹn.",
        columns=[
            TargetColumnSpec(
                name="order_id",
                data_type="STRING",
                required=False,
                description="Mã đơn hàng",
                aliases=["ma_don", "id", "order_code", "so_don"]
            ),
            TargetColumnSpec(
                name="destination_node",
                data_type="STRING",
                required=True,
                description="Nút giao thông hoặc địa chỉ giao hàng trên bản đồ",
                aliases=["diem_giao", "destination", "nut_giao", "to_node", "diem_den", "address"]
            ),
            TargetColumnSpec(
                name="customer_name",
                data_type="STRING",
                required=True,
                description="Tên khách hàng / Điểm nhận hàng (sẽ được ẩn danh thành customer_node_code)",
                aliases=["khach_hang", "ten_khach_hang", "customer", "receiver", "client_name"]
            ),
            TargetColumnSpec(
                name="order_value_vnd",
                data_type="INTEGER",
                required=True,
                description="Giá trị đơn hàng (VNĐ)",
                aliases=["gia_tri_don", "order_value", "tien_hang", "gia_tri", "tong_tien"]
            ),
            TargetColumnSpec(
                name="deadline_hour",
                data_type="FLOAT",
                required=True,
                description="Khung giờ cam kết giao hàng (vd: 16.5 = 16h30)",
                aliases=["gio_giao_hen", "deadline", "delivery_window_end", "han_chot", "gio_giao"]
            ),
            TargetColumnSpec(
                name="sla_penalty_rate_vnd_per_hour",
                data_type="INTEGER",
                required=False,
                description="Đơn giá phạt trễ hẹn mỗi giờ (VNĐ/giờ, mặc định 500.000)",
                aliases=["don_gia_phat", "sla_penalty", "penalty_rate", "phat_tre_hen"]
            ),
            TargetColumnSpec(
                name="priority",
                data_type="STRING",
                required=False,
                description="Mức độ ưu tiên đơn hàng: CRITICAL, HIGH, NORMAL",
                aliases=["uu_tien", "muc_uu_tien", "priority_level"]
            ),
            TargetColumnSpec(
                name="weight_kg",
                data_type="FLOAT",
                required=False,
                description="Khối lượng đơn hàng (kg, mặc định 350kg)",
                aliases=["khoi_luong", "khoi_luong_kg", "trong_luong", "weight"]
            ),
            TargetColumnSpec(
                name="time_window_start_hour",
                data_type="FLOAT",
                required=False,
                description="Giờ mở cửa nhận hàng (vd: 7.0 = 07:00)",
                aliases=["gio_bat_dau", "window_start", "tu_gio"]
            ),
            TargetColumnSpec(
                name="delivery_lat",
                data_type="FLOAT",
                required=False,
                description="Vĩ độ WGS84 điểm giao hàng (tự động tra theo sheet nodes nếu bỏ trống)",
                aliases=["vi_do_giao", "vi_do", "lat", "latitude"]
            ),
            TargetColumnSpec(
                name="delivery_lng",
                data_type="FLOAT",
                required=False,
                description="Kinh độ WGS84 điểm giao hàng (tự động tra theo sheet nodes nếu bỏ trống)",
                aliases=["kinh_do_giao", "kinh_do", "lng", "longitude"]
            ),
        ]
    ),
    "nodes": TargetSheetSchema(
        sheet_type="nodes",
        display_name="Nút Giao Thông Bản Đồ (Map Nodes)",
        description="Mạng lưới các nút giao cắt, ngã tư và cao độ tự nhiên trích xuất từ DEM.",
        columns=[
            TargetColumnSpec(
                name="node_id",
                data_type="STRING",
                required=True,
                description="Mã định danh nút giao (vd: NODE_Q7_01)",
                aliases=["ma_nut", "id", "node_code"]
            ),
            TargetColumnSpec(
                name="name",
                data_type="STRING",
                required=False,
                description="Tên nút hoặc ngã tư giao lộ",
                aliases=["ten_nut", "giao_lo", "junction_name", "location"]
            ),
            TargetColumnSpec(
                name="lat",
                data_type="FLOAT",
                required=True,
                description="Vĩ độ WGS84",
                aliases=["vi_do", "latitude", "lat", "y"]
            ),
            TargetColumnSpec(
                name="lng",
                data_type="FLOAT",
                required=True,
                description="Kinh độ WGS84",
                aliases=["kinh_do", "longitude", "lng", "x"]
            ),
            TargetColumnSpec(
                name="elevation_m",
                data_type="FLOAT",
                required=False,
                description="Cao độ tự nhiên (mét)",
                aliases=["cao_do", "elevation", "altitude_m"]
            ),
        ]
    ),
    "edges": TargetSheetSchema(
        sheet_type="edges",
        display_name="Cung Tuyến Giao Thông (Road Segments)",
        description="Mạng lưới các đoạn đường kết nối hai nút giao, chiều dài và giới hạn tốc độ.",
        columns=[
            TargetColumnSpec(
                name="from_node",
                data_type="STRING",
                required=True,
                description="Nút bắt đầu",
                aliases=["nut_dau", "start_node", "from", "origin"]
            ),
            TargetColumnSpec(
                name="to_node",
                data_type="STRING",
                required=True,
                description="Nút kết thúc",
                aliases=["nut_cuoi", "end_node", "to", "destination"]
            ),
            TargetColumnSpec(
                name="distance_km",
                data_type="FLOAT",
                required=True,
                description="Chiều dài đoạn đường (km)",
                aliases=["chieu_dai_km", "distance", "length_km", "khoang_cach"]
            ),
            TargetColumnSpec(
                name="elevation_m",
                data_type="FLOAT",
                required=False,
                description="Cao độ trung bình đoạn đường (mét, mặc định 1.5m)",
                aliases=["cao_do", "elevation", "road_elevation_m"]
            ),
            TargetColumnSpec(
                name="speed_limit_kmh",
                data_type="INTEGER",
                required=False,
                description="Tốc độ tối đa khi khô ráo (km/h, mặc định 40)",
                aliases=["toc_do_toi_da", "speed_limit", "max_speed"]
            ),
        ]
    ),
    "emergency_resources": TargetSheetSchema(
        sheet_type="emergency_resources",
        display_name="Trạm Cứu Hộ & Nguồn Lực (Emergency Stations)",
        description="Hồ sơ trạm cứu hộ, xe cẩu sàn trượt chuyên dụng và máy bơm di động công suất lớn.",
        columns=[
            TargetColumnSpec(
                name="name",
                data_type="STRING",
                required=True,
                description="Tên trạm cứu hộ",
                aliases=["ten_tram", "station_name", "name", "tram_cuu_ho"]
            ),
            TargetColumnSpec(
                name="lat",
                data_type="FLOAT",
                required=True,
                description="Vĩ độ WGS84",
                aliases=["vi_do", "latitude", "lat"]
            ),
            TargetColumnSpec(
                name="lng",
                data_type="FLOAT",
                required=True,
                description="Kinh độ WGS84",
                aliases=["kinh_do", "longitude", "lng"]
            ),
            TargetColumnSpec(
                name="tow_trucks_count",
                data_type="INTEGER",
                required=False,
                description="Số xe cẩu cứu hộ sẵn sàng (mặc định 2)",
                aliases=["xe_cau", "tow_trucks", "so_xe_cau"]
            ),
            TargetColumnSpec(
                name="mobile_pumps_count",
                data_type="INTEGER",
                required=False,
                description="Số máy bơm di động sẵn sàng (mặc định 3)",
                aliases=["may_bom_di_dong", "mobile_pumps", "so_may_bom"]
            ),
            TargetColumnSpec(
                name="response_teams_count",
                data_type="INTEGER",
                required=False,
                description="Số đội phản ứng nhanh (mặc định 6)",
                aliases=["doi_phan_ung", "teams_count", "nhan_luc"]
            ),
        ]
    ),
    "flood_history": TargetSheetSchema(
        sheet_type="flood_history",
        display_name="Quan Trắc Lịch Sử Ngập (Flood History)",
        description="Chuỗi dữ liệu lịch sử mưa, triều cường và ngập thực tế phục vụ đối soát.",
        columns=[
            TargetColumnSpec(
                name="timestamp",
                data_type="DATETIME",
                required=True,
                description="Thời điểm quan trắc",
                aliases=["thoi_gian", "date_time", "time", "observed_at"]
            ),
            TargetColumnSpec(
                name="rainfall_mm",
                data_type="FLOAT",
                required=False,
                description="Lượng mưa đo được (mm)",
                aliases=["luong_mua", "rain_mm", "precipitation"]
            ),
            TargetColumnSpec(
                name="tide_level_m",
                data_type="FLOAT",
                required=False,
                description="Mực nước đỉnh triều (mét)",
                aliases=["muc_nuoc_trieu", "tide_m", "tide_level"]
            ),
            TargetColumnSpec(
                name="observed_depth_cm",
                data_type="FLOAT",
                required=True,
                description="Độ sâu ngập thực tế quan trắc được (cm)",
                aliases=["do_sau_ngap_cm", "depth_cm", "muc_ngap"]
            ),
            TargetColumnSpec(
                name="location_id",
                data_type="STRING",
                required=False,
                description="Mã đoạn đường hoặc địa điểm quan trắc",
                aliases=["vi_tri", "location", "segment_id"]
            ),
        ]
    )
}


# ==============================================================================
# INTELLIGENT AUTO-DETECTION & HEURISTICS
# ==============================================================================

def normalize_text(text: str) -> str:
    """Normalize string for fuzzy alias matching (lowercase, no accents, strip)."""
    text = str(text).lower().strip()
    import unicodedata
    normalized = unicodedata.normalize('NFKD', text)
    stripped = ''.join(c for c in normalized if not unicodedata.combining(c))
    return stripped.replace(" ", "_").replace("-", "_")


def auto_detect_sheet_type(sheet_name: str, source_columns: List[str]) -> Optional[str]:
    """
    Intelligently infer which target sheet type a given sheet belongs to.
    Combines sheet name matching and column signature overlap.
    """
    norm_name = normalize_text(sheet_name)

    # 1. Direct name match
    name_hints = {
        "facilities": ["kho", "facility", "depot", "warehouse", "nha_kho"],
        "fleet": ["xe", "fleet", "truck", "vehicle", "phuong_tien", "doi_xe"],
        "orders": ["don", "order", "delivery", "giao_hang", "khach_hang", "hang_hoa"],
        "nodes": ["node", "nut", "giao_lo", "junction"],
        "edges": ["edge", "road", "segment", "duong", "tuyen_duong"],
        "emergency_resources": ["cuu_ho", "emergency", "station", "tram", "nguon_luc"],
        "flood_history": ["lich_su", "history", "quan_trac", "mua_trieu", "flood"]
    }

    for sheet_type, hints in name_hints.items():
        if any(h in norm_name for h in hints):
            return sheet_type

    # 2. Overlap signature match based on columns
    norm_cols = [normalize_text(c) for c in source_columns]
    best_type = None
    best_score = 0

    for sheet_type, schema in TARGET_SHEET_SCHEMAS.items():
        score = 0
        for col_spec in schema.columns:
            target_norm = normalize_text(col_spec.name)
            aliases_norm = [normalize_text(a) for a in col_spec.aliases]
            all_patterns = [target_norm] + aliases_norm

            for sc in norm_cols:
                if any(p == sc or p in sc for p in all_patterns):
                    score += 2 if col_spec.required else 1
                    break

        if score > best_score and score >= 3:
            best_score = score
            best_type = sheet_type

    return best_type


def suggest_column_mappings(target_sheet_type: str, source_columns: List[str]) -> Dict[str, str]:
    """
    Generate auto-mapped dictionary mapping target_column_name -> source_column_name.
    """
    if target_sheet_type not in TARGET_SHEET_SCHEMAS:
        return {}

    schema = TARGET_SHEET_SCHEMAS[target_sheet_type]
    mappings: Dict[str, str] = {}
    used_sources = set()

    # Pass 1: Exact and Alias matches
    for col_spec in schema.columns:
        target_name = col_spec.name
        target_norm = normalize_text(target_name)
        aliases_norm = [normalize_text(a) for a in col_spec.aliases]
        match_candidates = [target_norm] + aliases_norm

        for src in source_columns:
            if src in used_sources:
                continue
            src_norm = normalize_text(src)
            if src_norm in match_candidates:
                mappings[target_name] = src
                used_sources.add(src)
                break

    # Pass 2: Substring matches for remaining unmapped targets
    for col_spec in schema.columns:
        target_name = col_spec.name
        if target_name in mappings:
            continue

        target_norm = normalize_text(target_name)
        aliases_norm = [normalize_text(a) for a in col_spec.aliases]
        match_candidates = [target_norm] + aliases_norm

        for src in source_columns:
            if src in used_sources:
                continue
            src_norm = normalize_text(src)
            if any(candidate in src_norm or src_norm in candidate for candidate in match_candidates):
                mappings[target_name] = src
                used_sources.add(src)
                break

    return mappings


def validate_column_mapping(target_sheet_type: str, mappings: Dict[str, str]) -> Tuple[bool, List[str]]:
    """
    Validate whether all required columns for the target sheet are mapped.
    Returns (is_valid, list_of_missing_required_columns).
    """
    if target_sheet_type not in TARGET_SHEET_SCHEMAS:
        return False, [f"Loại sheet '{target_sheet_type}' không nằm trong chuẩn 7 sheet của FEC."]

    schema = TARGET_SHEET_SCHEMAS[target_sheet_type]
    missing = []

    for col in schema.columns:
        if col.required:
            src_mapped = mappings.get(col.name)
            if not src_mapped or str(src_mapped).strip() == "":
                missing.append(col.name)

    return len(missing) == 0, missing
