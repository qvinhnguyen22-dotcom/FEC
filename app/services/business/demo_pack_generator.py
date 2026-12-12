# -*- coding: utf-8 -*-
"""
Generates 10 tailored Excel (.xlsx) test data packs — 1 per Enterprise — in
`sample_data/enterprise_demo_packs/` so users/judges can test uploading real multi-sheet
warehouse/factory, fleet, and order data directly into `/enterprise`.
"""

import os
from typing import Any, Dict, List
import pandas as pd
from app.core.config import settings

PACK_SPECS: List[Dict[str, Any]] = [
    {
        "tenant_code": "ENT-NIDEC-KCX",
        "filename": "01_Nidec_KCX_TanThuan_TestPack.xlsx",
        "company_name": "Nhà Máy Điện Tử Nidec (KCX Tân Thuận)",
        "email": "nidec@fec-enterprise.vn",
        "facilities": [
            {"name": "Xưởng Động Cơ Nidec Khu C (Mở rộng)", "facility_type": "FACTORY", "lat": 10.7568, "lng": 106.7312, "inventory_value_vnd": 780000000, "hourly_downtime_loss_vnd": 42000000},
            {"name": "Kho Ngoại Quan Vi Mạch Nidec KCX", "facility_type": "WAREHOUSE", "lat": 10.7525, "lng": 106.7278, "inventory_value_vnd": 520000000, "hourly_downtime_loss_vnd": 18000000},
        ],
        "fleet": [
            {"plate_no": "51H-88101", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 3500, "max_wading_depth_cm": 45},
            {"plate_no": "51H-88102", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1500, "max_wading_depth_cm": 35},
            {"plate_no": "51H-88103", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 5000, "max_wading_depth_cm": 48},
        ],
        "orders": [
            {"destination_node": "CANG_TAN_THUAN_XUAT_KHAU", "order_value_vnd": 95000000, "weight_kg": 620, "delivery_lat": 10.7618, "delivery_lng": 106.7290},
            {"destination_node": "KHO_INTEL_TRUNG_CHUYEN_Q7", "order_value_vnd": 72000000, "weight_kg": 410, "delivery_lat": 10.7435, "delivery_lng": 106.7165},
            {"destination_node": "GA_HANG_HOA_HIEP_PHUOC", "order_value_vnd": 54000000, "weight_kg": 380, "delivery_lat": 10.7215, "delivery_lng": 106.7345},
        ],
    },
    {
        "tenant_code": "ENT-LOTTE-COLD",
        "filename": "02_Lotte_ColdChain_Q7_TestPack.xlsx",
        "company_name": "Lotte Global Cold-Chain Logistics Q7",
        "email": "lotte@fec-enterprise.vn",
        "facilities": [
            {"name": "Kho Lạnh Âm Sâu Lotte Phú Mỹ 2 (-25°C)", "facility_type": "WAREHOUSE", "lat": 10.7292, "lng": 106.7298, "inventory_value_vnd": 690000000, "hourly_downtime_loss_vnd": 32000000},
        ],
        "fleet": [
            {"plate_no": "51C-66201", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 3500, "max_wading_depth_cm": 42},
            {"plate_no": "51C-66202", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1800, "max_wading_depth_cm": 36},
            {"plate_no": "51C-66203", "vehicle_type": "VAN", "max_payload_kg": 1000, "max_wading_depth_cm": 32},
        ],
        "orders": [
            {"destination_node": "LOTTE_MART_NAM_SAI_GON", "order_value_vnd": 64000000, "weight_kg": 540, "delivery_lat": 10.7408, "delivery_lng": 106.7022},
            {"destination_node": "SIEU_THI_PHU_MY_HUNG", "order_value_vnd": 41000000, "weight_kg": 290, "delivery_lat": 10.7285, "delivery_lng": 106.7195},
        ],
    },
    {
        "tenant_code": "ENT-VINAMILK-SC",
        "filename": "03_Vinamilk_NamSaiGon_TestPack.xlsx",
        "company_name": "Tổ Hợp Nhà Máy & Kho Vận Sữa Nam Sài Gòn",
        "email": "vinamilk@fec-enterprise.vn",
        "facilities": [
            {"name": "Xưởng Đóng Gói Sữa Chua Lạnh Hiệp Phước", "facility_type": "FACTORY", "lat": 10.7235, "lng": 106.7330, "inventory_value_vnd": 810000000, "hourly_downtime_loss_vnd": 38000000},
            {"name": "Trung Tâm Phân Phối Sữa Nguyễn Văn Linh", "facility_type": "WAREHOUSE", "lat": 10.7310, "lng": 106.7120, "inventory_value_vnd": 470000000, "hourly_downtime_loss_vnd": 16000000},
        ],
        "fleet": [
            {"plate_no": "51D-77301", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 4500, "max_wading_depth_cm": 46},
            {"plate_no": "51D-77302", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 2000, "max_wading_depth_cm": 38},
        ],
        "orders": [
            {"destination_node": "DAI_LY_SUA_TAN_PHONG_Q7", "order_value_vnd": 58000000, "weight_kg": 510, "delivery_lat": 10.7365, "delivery_lng": 106.7115},
            {"destination_node": "HE_THONG_TRUONG_HOC_NHA_BE", "order_value_vnd": 39000000, "weight_kg": 340, "delivery_lat": 10.7155, "delivery_lng": 106.7310},
        ],
    },
    {
        "tenant_code": "ENT-PHUTHUAN-SME",
        "filename": "04_PhuThuan_SME_Q7_TestPack.xlsx",
        "company_name": "Kho Tiếp Vận Nhanh Phú Thuận Express",
        "email": "phuthuan@fec-enterprise.vn",
        "demo_scenario_note": "Kịch bản vượt hạn mức gói PLUS (chặn kho thứ 3, gợi ý nâng PRO/ULTRA; vẫn nạp xe & đơn)",
        "facilities": [
            {"name": "Kho Mở Rộng Phú Thuận Q7 (Vượt trần 2 kho gói PLUS)", "facility_type": "WAREHOUSE", "lat": 10.7355, "lng": 106.7360, "inventory_value_vnd": 310000000, "hourly_downtime_loss_vnd": 12000000},
        ],
        "fleet": [
            {"plate_no": "51D-44101", "vehicle_type": "VAN", "max_payload_kg": 950, "max_wading_depth_cm": 30},
            {"plate_no": "51D-44102", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1500, "max_wading_depth_cm": 35},
            {"plate_no": "51D-44103", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1500, "max_wading_depth_cm": 35},
        ],
        "orders": [
            {"destination_node": "BUU_CUC_HUYNH_TAN_PHAT", "order_value_vnd": 22000000, "weight_kg": 180, "delivery_lat": 10.7392, "delivery_lng": 106.7318},
            {"destination_node": "SHOP_TMĐT_TAN_KIENG_Q7", "order_value_vnd": 19500000, "weight_kg": 145, "delivery_lat": 10.7488, "delivery_lng": 106.7125},
            {"destination_node": "CHUNG_CU_SUNRISE_Q7", "order_value_vnd": 16000000, "weight_kg": 110, "delivery_lat": 10.7412, "delivery_lng": 106.7018},
        ],
    },
    {
        "tenant_code": "ENT-SNP-CATLAI",
        "filename": "05_TanCang_CatLai_TestPack.xlsx",
        "company_name": "Tổng Công Ty Tân Cảng Sài Gòn – Cát Lái",
        "email": "tancang@fec-enterprise.vn",
        "facilities": [
            {"name": "Bãi Container Lạnh ICD Tân Cảng Phú Hữu", "facility_type": "PORT_DEPOT", "lat": 10.7685, "lng": 106.7985, "inventory_value_vnd": 1250000000, "hourly_downtime_loss_vnd": 65000000},
            {"name": "Kho CFS Hàng Xuất Khẩu Cát Lái B3", "facility_type": "WAREHOUSE", "lat": 10.7595, "lng": 106.7890, "inventory_value_vnd": 890000000, "hourly_downtime_loss_vnd": 40000000},
        ],
        "fleet": [
            {"plate_no": "51R-90111", "vehicle_type": "HEAVY_TRUCK", "max_payload_kg": 12000, "max_wading_depth_cm": 52},
            {"plate_no": "51R-90112", "vehicle_type": "HEAVY_TRUCK", "max_payload_kg": 12000, "max_wading_depth_cm": 52},
            {"plate_no": "51C-90113", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 5000, "max_wading_depth_cm": 45},
        ],
        "orders": [
            {"destination_node": "ICD_SONG_THAN_THU_DUC", "order_value_vnd": 135000000, "weight_kg": 1800, "delivery_lat": 10.8690, "delivery_lng": 106.7520},
            {"destination_node": "KCX_LINH_TRUNG_1", "order_value_vnd": 98000000, "weight_kg": 1200, "delivery_lat": 10.8715, "delivery_lng": 106.7680},
        ],
    },
    {
        "tenant_code": "ENT-SEHC-SHTP",
        "filename": "06_Samsung_SHTP_ThuDuc_TestPack.xlsx",
        "company_name": "Nhà Máy Samsung CE Complex (Khu Công Nghệ Cao)",
        "email": "samsung@fec-enterprise.vn",
        "facilities": [
            {"name": "Nhà Máy Màn Hình QLED Samsung SHTP Giai Đoạn 2", "facility_type": "FACTORY", "lat": 10.8432, "lng": 106.8012, "inventory_value_vnd": 1480000000, "hourly_downtime_loss_vnd": 75000000},
        ],
        "fleet": [
            {"plate_no": "51H-55601", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 4500, "max_wading_depth_cm": 46},
            {"plate_no": "51H-55602", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 4500, "max_wading_depth_cm": 46},
        ],
        "orders": [
            {"destination_node": "CANG_CAT_LAI_GATE_B", "order_value_vnd": 165000000, "weight_kg": 950, "delivery_lat": 10.7605, "delivery_lng": 106.7915},
            {"destination_node": "KHO_LINH_KIEN_VO_CHI_CONG", "order_value_vnd": 112000000, "weight_kg": 680, "delivery_lat": 10.8180, "delivery_lng": 106.7920},
        ],
    },
    {
        "tenant_code": "ENT-POUYUEN-BT",
        "filename": "07_PouYuen_TanTao_BinhTan_TestPack.xlsx",
        "company_name": "Nhà Máy PouYuen Việt Nam (KCN Tân Tạo)",
        "email": "pouyuen@fec-enterprise.vn",
        "facilities": [
            {"name": "Xưởng Giày Thể Thao Xuất Khẩu PouYuen Khu D", "facility_type": "FACTORY", "lat": 10.7548, "lng": 106.5935, "inventory_value_vnd": 820000000, "hourly_downtime_loss_vnd": 45000000},
        ],
        "fleet": [
            {"plate_no": "51C-33701", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 4000, "max_wading_depth_cm": 44},
            {"plate_no": "51C-33702", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1800, "max_wading_depth_cm": 36},
        ],
        "orders": [
            {"destination_node": "KCN_VINH_LOC_BINH_TAN", "order_value_vnd": 68000000, "weight_kg": 520, "delivery_lat": 10.8185, "delivery_lng": 106.5880},
            {"destination_node": "CANG_CONTAINER_HIEP_PHUOC", "order_value_vnd": 84000000, "weight_kg": 740, "delivery_lat": 10.7420, "delivery_lng": 106.6180},
        ],
    },
    {
        "tenant_code": "ENT-NTL-WEST",
        "filename": "08_NhatTin_Logistics_BinhTan_TestPack.xlsx",
        "company_name": "Kho Tiếp Vận Nhất Tín Logistics Bình Tân",
        "email": "nhattin@fec-enterprise.vn",
        "demo_scenario_note": "Kịch bản vượt hạn mức gói PLUS tại Cụm 3 Bình Tân",
        "facilities": [
            {"name": "Kho Phân Loại Nhất Tín QL1A (Vượt trần PLUS)", "facility_type": "WAREHOUSE", "lat": 10.7640, "lng": 106.6045, "inventory_value_vnd": 280000000, "hourly_downtime_loss_vnd": 10000000},
        ],
        "fleet": [
            {"plate_no": "51D-22801", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1500, "max_wading_depth_cm": 35},
            {"plate_no": "51D-22802", "vehicle_type": "VAN", "max_payload_kg": 900, "max_wading_depth_cm": 30},
        ],
        "orders": [
            {"destination_node": "CHO_LON_QUAN_6", "order_value_vnd": 26000000, "weight_kg": 210, "delivery_lat": 10.7510, "delivery_lng": 106.6490},
            {"destination_node": "AEON_MALL_BINH_TAN", "order_value_vnd": 31000000, "weight_kg": 260, "delivery_lat": 10.7428, "delivery_lng": 106.6118},
        ],
    },
    {
        "tenant_code": "ENT-MINHPHU-CT",
        "filename": "09_MinhPhu_TraNoc_CanTho_TestPack.xlsx",
        "company_name": "Tổ Hợp Chế Biến Thủy Sản Minh Phú – Trà Nóc",
        "email": "minhphu@fec-enterprise.vn",
        "facilities": [
            {"name": "Kho Cấp Đông Tôm Xuất Khẩu Minh Phú Trà Nóc 2", "facility_type": "FACTORY", "lat": 10.0915, "lng": 105.7145, "inventory_value_vnd": 910000000, "hourly_downtime_loss_vnd": 44000000},
        ],
        "fleet": [
            {"plate_no": "65C-19901", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 4500, "max_wading_depth_cm": 45},
            {"plate_no": "65C-19902", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 2000, "max_wading_depth_cm": 38},
        ],
        "orders": [
            {"destination_node": "CANG_CAI_CUI_CAN_THO", "order_value_vnd": 92000000, "weight_kg": 780, "delivery_lat": 10.0025, "delivery_lng": 105.8120},
            {"destination_node": "TRUNG_TAM_NINH_KIEU", "order_value_vnd": 47000000, "weight_kg": 320, "delivery_lat": 10.0340, "delivery_lng": 105.7850},
        ],
    },
    {
        "tenant_code": "ENT-HOATHO-DN",
        "filename": "10_HoaTho_HoaKhanh_DaNang_TestPack.xlsx",
        "company_name": "Tổng Công Ty CP Dệt May Hòa Thọ (KCN Hòa Khánh)",
        "email": "hoatho@fec-enterprise.vn",
        "facilities": [
            {"name": "Nhà Máy May Veston Xuất Khẩu Hòa Thọ Khu B", "facility_type": "FACTORY", "lat": 16.0735, "lng": 108.1530, "inventory_value_vnd": 740000000, "hourly_downtime_loss_vnd": 35000000},
        ],
        "fleet": [
            {"plate_no": "43C-88011", "vehicle_type": "MEDIUM_TRUCK", "max_payload_kg": 3800, "max_wading_depth_cm": 44},
            {"plate_no": "43C-88012", "vehicle_type": "LIGHT_TRUCK", "max_payload_kg": 1600, "max_wading_depth_cm": 36},
        ],
        "orders": [
            {"destination_node": "CANG_TIEN_SA_DA_NANG", "order_value_vnd": 86000000, "weight_kg": 650, "delivery_lat": 16.1180, "delivery_lng": 108.2140},
            {"destination_node": "GA_HANG_HOA_SAN_BAY_DA_NANG", "order_value_vnd": 63000000, "weight_kg": 410, "delivery_lat": 16.0535, "delivery_lng": 108.2025},
        ],
    },
]


FACILITY_TYPE_VI: Dict[str, str] = {
    "FACTORY": "Nhà máy",
    "WAREHOUSE": "Kho hàng",
    "PORT_DEPOT": "Bãi cảng / ICD",
}

VEHICLE_TYPE_VI: Dict[str, str] = {
    "VAN": "Xe van",
    "LIGHT_TRUCK": "Xe tải nhẹ",
    "MEDIUM_TRUCK": "Xe tải trung",
    "HEAVY_TRUCK": "Xe tải nặng / Container",
}

DESTINATION_NODE_VI: Dict[str, str] = {
    "CANG_TAN_THUAN_XUAT_KHAU": "Cảng Tân Thuận Xuất Khẩu",
    "KHO_INTEL_TRUNG_CHUYEN_Q7": "Kho Intel Trung Chuyển Q7",
    "GA_HANG_HOA_HIEP_PHUOC": "Ga Hàng Hóa Hiệp Phước",
    "LOTTE_MART_NAM_SAI_GON": "Siêu thị Lotte Mart Nam Sài Gòn",
    "SIEU_THI_PHU_MY_HUNG": "Siêu thị Phú Mỹ Hưng",
    "DAI_LY_SUA_TAN_PHONG_Q7": "Đại lý Sữa Tân Phong Q7",
    "HE_THONG_TRUONG_HOC_NHA_BE": "Hệ thống Trường học Nhà Bè",
    "BUU_CUC_HUYNH_TAN_PHAT": "Bưu cục Huỳnh Tấn Phát",
    "SHOP_TMĐT_TAN_KIENG_Q7": "Trung tâm TMĐT Tân Kiểng Q7",
    "CHUNG_CU_SUNRISE_Q7": "Khu Cư xá Sunrise City Q7",
    "ICD_SONG_THAN_THU_DUC": "ICD Sóng Thần Thủ Đức",
    "KCX_LINH_TRUNG_1": "KCX Linh Trung 1",
    "CANG_CAT_LAI_GATE_B": "Cảng Cát Lái (Cổng B)",
    "KHO_LINH_KIEN_VO_CHI_CONG": "Kho Linh Kiện Võ Chí Công",
    "KCN_VINH_LOC_BINH_TAN": "KCN Vĩnh Lộc Bình Tân",
    "CANG_CONTAINER_HIEP_PHUOC": "Cảng Container Hiệp Phước",
    "CHO_LON_QUAN_6": "Chợ Lớn Quận 6",
    "AEON_MALL_BINH_TAN": "Trung tâm TM Aeon Mall Bình Tân",
    "CANG_CAI_CUI_CAN_THO": "Cảng Cái Cui Cần Thơ",
    "TRUNG_TAM_NINH_KIEU": "Trung tâm Ninh Kiều Cần Thơ",
    "CANG_TIEN_SA_DA_NANG": "Cảng Tiên Sa Đà Nẵng",
    "GA_HANG_HOA_SAN_BAY_DA_NANG": "Ga Hàng Hóa Sân Bay Đà Nẵng",
}


def _to_vietnamese_pack_frames(spec: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
    """Convert raw English pack definitions into 100% readable Vietnamese Excel sheets."""
    fac_rows = [
        {
            "Tên cơ sở / Kho xưởng": f["name"],
            "Loại cơ sở": FACILITY_TYPE_VI.get(f["facility_type"], f["facility_type"]),
            "Vĩ độ (Lat)": f["lat"],
            "Kinh độ (Lng)": f["lng"],
            "Giá trị tồn kho (VNĐ)": f["inventory_value_vnd"],
            "Thiệt hại ngừng hoạt động/giờ (VNĐ)": f["hourly_downtime_loss_vnd"],
        }
        for f in spec.get("facilities", [])
    ]
    fleet_rows = [
        {
            "Biển số xe": v["plate_no"],
            "Loại phương tiện": VEHICLE_TYPE_VI.get(v["vehicle_type"], v["vehicle_type"]),
            "Tải trọng tối đa (kg)": v["max_payload_kg"],
            "Giới hạn lội nước gầm xe (cm)": v["max_wading_depth_cm"],
        }
        for v in spec.get("fleet", [])
    ]
    order_rows = [
        {
            "Điểm giao hàng": DESTINATION_NODE_VI.get(o["destination_node"], o["destination_node"]),
            "Giá trị đơn hàng (VNĐ)": o["order_value_vnd"],
            "Khối lượng hàng (kg)": o["weight_kg"],
            "Vĩ độ điểm giao (Lat)": o["delivery_lat"],
            "Kinh độ điểm giao (Lng)": o["delivery_lng"],
        }
        for o in spec.get("orders", [])
    ]
    return {
        "Kho_va_Nha_May": pd.DataFrame(fac_rows),
        "Doi_Xe_Van_Tai": pd.DataFrame(fleet_rows),
        "Don_Hang_Giao": pd.DataFrame(order_rows),
    }


def ensure_enterprise_demo_packs_generated(force: bool = False) -> str:
    """Create all 10 .xlsx test files in `sample_data/enterprise_demo_packs/` if missing (or when forced)."""
    out_dir = os.path.join(settings.PROJECT_ROOT, "sample_data", "enterprise_demo_packs")
    os.makedirs(out_dir, exist_ok=True)

    for spec in PACK_SPECS:
        fpath = os.path.join(out_dir, spec["filename"])
        if not force and os.path.exists(fpath) and os.path.getsize(fpath) > 500:
            continue
        frames = _to_vietnamese_pack_frames(spec)
        with pd.ExcelWriter(fpath, engine="openpyxl") as writer:
            for sheet_name, df in frames.items():
                if not df.empty:
                    df.to_excel(writer, sheet_name=sheet_name, index=False)

    return out_dir
