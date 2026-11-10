# -*- coding: utf-8 -*-
"""Generate realistic sample enterprise datasets for demonstration and testing."""

import os
import pandas as pd

SAMPLE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sample_data")
os.makedirs(SAMPLE_DIR, exist_ok=True)

# 1. Facilities Sheet
facilities_data = [
    {
        "facility_id": "FAC_HTP_01",
        "ten_kho": "Kho Trung Tâm Huỳnh Tấn Phát",
        "vi_do": 10.7483,
        "kinh_do": 106.7291,
        "cot_nen_cm": 15.0,
        "gia_tri_kho": 25000000000,
        "may_bom_co_dinh": 2,
        "suc_chua_may_bom": 3
    },
    {
        "facility_id": "FAC_TT_02",
        "ten_kho": "Kho Hậu Cần Tân Thuận",
        "vi_do": 10.7621,
        "kinh_do": 106.7214,
        "cot_nen_cm": 10.0,
        "gia_tri_kho": 18000000000,
        "may_bom_co_dinh": 1,
        "suc_chua_may_bom": 2
    },
    {
        "facility_id": "FAC_NTT_03",
        "ten_kho": "Kho Phân Phối Nguyễn Thị Thập",
        "vi_do": 10.7412,
        "kinh_do": 106.7089,
        "cot_nen_cm": 25.0,
        "gia_tri_kho": 32000000000,
        "may_bom_co_dinh": 3,
        "suc_chua_may_bom": 4
    },
    {
        "facility_id": "FAC_PMH_04",
        "ten_kho": "Kho Dược Phẩm Phú Mỹ Hưng",
        "vi_do": 10.7295,
        "kinh_do": 106.7156,
        "cot_nen_cm": 30.0,
        "gia_tri_kho": 15000000000,
        "may_bom_co_dinh": 2,
        "suc_chua_may_bom": 2
    }
]

# 2. Fleet Sheet
fleet_data = [
    {
        "vehicle_id": "TRUCK_01",
        "bien_so_xe": "59C-123.45",
        "loai_xe": "VAN",
        "tai_trong_kg": 1000.0,
        "nguong_ngap_cm": 28.0,
        "tieu_hao_xang": 9.5,
        "chi_phi_gio": 120000
    },
    {
        "vehicle_id": "TRUCK_02",
        "bien_so_xe": "59C-678.90",
        "loai_xe": "LIGHT_TRUCK",
        "tai_trong_kg": 1500.0,
        "nguong_ngap_cm": 32.0,
        "tieu_hao_xang": 11.5,
        "chi_phi_gio": 150000
    },
    {
        "vehicle_id": "TRUCK_03",
        "bien_so_xe": "59D-112.23",
        "loai_xe": "LIGHT_TRUCK",
        "tai_trong_kg": 1800.0,
        "nguong_ngap_cm": 35.0,
        "tieu_hao_xang": 12.0,
        "chi_phi_gio": 160000
    },
    {
        "vehicle_id": "TRUCK_04",
        "bien_so_xe": "59D-445.56",
        "loai_xe": "LIGHT_TRUCK",
        "tai_trong_kg": 2400.0,
        "nguong_ngap_cm": 38.0,
        "tieu_hao_xang": 13.0,
        "chi_phi_gio": 180000
    },
    {
        "vehicle_id": "TRUCK_05",
        "bien_so_xe": "50H-998.87",
        "loai_xe": "HEAVY_TRUCK",
        "tai_trong_kg": 5000.0,
        "nguong_ngap_cm": 45.0,
        "tieu_hao_xang": 18.0,
        "chi_phi_gio": 250000
    },
    {
        "vehicle_id": "TRUCK_06",
        "bien_so_xe": "50H-334.45",
        "loai_xe": "LIGHT_TRUCK",
        "tai_trong_kg": 1500.0,
        "nguong_ngap_cm": 30.0,
        "tieu_hao_xang": 11.5,
        "chi_phi_gio": 150000
    }
]

# 3. Orders Sheet
orders_data = [
    {
        "order_id": "ORD_MED_01",
        "diem_giao": "NODE_Q7_05",
        "ten_khach_hang": "Bệnh Viện Đa Khoa Quận 7",
        "gia_tri_don": 25000000,
        "gio_giao_hen": 16.5,
        "don_gia_phat": 1000000
    },
    {
        "order_id": "ORD_RET_02",
        "diem_giao": "NODE_Q7_08",
        "ten_khach_hang": "Siêu Thị Lotte Mart Quận 7",
        "gia_tri_don": 55000000,
        "gio_giao_hen": 16.0,
        "don_gia_phat": 800000
    },
    {
        "order_id": "ORD_RET_03",
        "diem_giao": "NODE_Q7_12",
        "ten_khach_hang": "Chuỗi Cửa Hàng Bách Hóa Xanh",
        "gia_tri_don": 32000000,
        "gio_giao_hen": 17.0,
        "don_gia_phat": 500000
    },
    {
        "order_id": "ORD_CONV_04",
        "diem_giao": "NODE_Q7_15",
        "ten_khach_hang": "Cửa Hàng Circle K Tân Mỹ",
        "gia_tri_don": 15000000,
        "gio_giao_hen": 17.5,
        "don_gia_phat": 400000
    },
    {
        "order_id": "ORD_MED_05",
        "diem_giao": "NODE_Q7_03",
        "ten_khach_hang": "Trung Tâm Y Tế Dự Phòng Tân Thuận",
        "gia_tri_don": 20000000,
        "gio_giao_hen": 15.5,
        "don_gia_phat": 1200000
    },
    {
        "order_id": "ORD_RET_06",
        "diem_giao": "NODE_Q7_09",
        "ten_khach_hang": "Siêu Thị Co.op Mart Huỳnh Tấn Phát",
        "gia_tri_don": 42000000,
        "gio_giao_hen": 16.2,
        "don_gia_phat": 750000
    },
    {
        "order_id": "ORD_FNB_07",
        "diem_giao": "NODE_Q7_14",
        "ten_khach_hang": "Nhà Hàng Duyên Hải Phú Mỹ Hưng",
        "gia_tri_don": 18000000,
        "gio_giao_hen": 18.0,
        "don_gia_phat": 450000
    },
    {
        "order_id": "ORD_RET_08",
        "diem_giao": "NODE_Q7_11",
        "ten_khach_hang": "Đại Lý Sữa Vinamilk Lâm Văn Bền",
        "gia_tri_don": 28000000,
        "gio_giao_hen": 16.8,
        "don_gia_phat": 600000
    }
]

# 4. Nodes Sheet
nodes_data = [
    {"node_id": "NODE_Q7_01", "name": "Ngã 4 Huỳnh Tấn Phát - Nguyễn Thị Thập", "lat": 10.7480, "lng": 106.7290, "elevation_m": 1.2},
    {"node_id": "NODE_Q7_02", "name": "Cầu Phú Mỹ Nhánh Q7", "lat": 10.7430, "lng": 106.7380, "elevation_m": 2.5},
    {"node_id": "NODE_Q7_03", "name": "Cổng KCX Tân Thuận", "lat": 10.7620, "lng": 106.7210, "elevation_m": 1.4},
    {"node_id": "NODE_Q7_04", "name": "Giao lộ Nguyễn Hữu Thọ - D1", "lat": 10.7510, "lng": 106.7020, "elevation_m": 1.6},
    {"node_id": "NODE_Q7_05", "name": "Cổng Bệnh Viện Quận 7", "lat": 10.7410, "lng": 106.7150, "elevation_m": 1.1},
    {"node_id": "NODE_Q7_06", "name": "Cầu Đa Khoa", "lat": 10.7380, "lng": 106.7220, "elevation_m": 1.3},
    {"node_id": "NODE_Q7_07", "name": "Ngã 3 Lâm Văn Bền - Nguyễn Thị Thập", "lat": 10.7440, "lng": 106.7190, "elevation_m": 1.5},
    {"node_id": "NODE_Q7_08", "name": "Vòng xoay Lotte Mart Q7", "lat": 10.7530, "lng": 106.7050, "elevation_m": 1.8},
    {"node_id": "NODE_Q7_09", "name": "Chợ Tân Thuận Đông", "lat": 10.7580, "lng": 106.7250, "elevation_m": 0.9},
    {"node_id": "NODE_Q7_10", "name": "Cầu Phú Xuân", "lat": 10.7210, "lng": 106.7320, "elevation_m": 1.0}
]

# 5. Edges Sheet
edges_data = [
    {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_02", "chieu_dai_km": 1.8, "cao_do": 1.3, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_03", "chieu_dai_km": 2.2, "cao_do": 1.1, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_07", "chieu_dai_km": 1.2, "cao_do": 1.4, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_03", "to_node": "NODE_Q7_09", "chieu_dai_km": 1.0, "cao_do": 0.8, "toc_do_toi_da": 30},
    {"from_node": "NODE_Q7_07", "to_node": "NODE_Q7_05", "chieu_dai_km": 1.5, "cao_do": 1.0, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_05", "to_node": "NODE_Q7_06", "chieu_dai_km": 0.9, "cao_do": 1.2, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_04", "to_node": "NODE_Q7_08", "chieu_dai_km": 1.4, "cao_do": 1.7, "toc_do_toi_da": 50},
    {"from_node": "NODE_Q7_08", "to_node": "NODE_Q7_07", "chieu_dai_km": 2.0, "cao_do": 1.5, "toc_do_toi_da": 40},
    {"from_node": "NODE_Q7_06", "to_node": "NODE_Q7_10", "chieu_dai_km": 2.5, "cao_do": 0.9, "toc_do_toi_da": 40}
]

# 6. Emergency Resources Sheet
emergency_data = [
    {
        "name": "Trạm Cứu Hộ Tân Thuận",
        "lat": 10.7600,
        "lng": 106.7230,
        "tow_trucks_count": 2,
        "mobile_pumps_count": 3,
        "response_teams_count": 6
    },
    {
        "name": "Trạm Cứu Hộ Huỳnh Tấn Phát",
        "lat": 10.7450,
        "lng": 106.7310,
        "tow_trucks_count": 3,
        "mobile_pumps_count": 4,
        "response_teams_count": 8
    },
    {
        "name": "Trạm Cứu Hộ Phú Mỹ Hưng",
        "lat": 10.7310,
        "lng": 106.7120,
        "tow_trucks_count": 2,
        "mobile_pumps_count": 2,
        "response_teams_count": 5
    }
]

# 7. Flood History Sheet
flood_data = [
    {"timestamp": "2023-10-20 15:30:00", "rainfall_mm": 85.0, "tide_level_m": 1.68, "observed_depth_cm": 35.0, "location_id": "HTP_PX"},
    {"timestamp": "2023-10-20 16:30:00", "rainfall_mm": 92.0, "tide_level_m": 1.72, "observed_depth_cm": 52.0, "location_id": "HTP_PX"},
    {"timestamp": "2023-10-20 17:30:00", "rainfall_mm": 40.0, "tide_level_m": 1.65, "observed_depth_cm": 42.0, "location_id": "HTP_PX"},
    {"timestamp": "2023-10-20 18:30:00", "rainfall_mm": 10.0, "tide_level_m": 1.50, "observed_depth_cm": 20.0, "location_id": "HTP_PX"}
]


def generate_files():
    excel_path = os.path.join(SAMPLE_DIR, "q7_logistics_enterprise_7sheets.xlsx")
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        pd.DataFrame(facilities_data).to_excel(writer, sheet_name="facilities", index=False)
        pd.DataFrame(fleet_data).to_excel(writer, sheet_name="fleet", index=False)
        pd.DataFrame(orders_data).to_excel(writer, sheet_name="orders", index=False)
        pd.DataFrame(nodes_data).to_excel(writer, sheet_name="nodes", index=False)
        pd.DataFrame(edges_data).to_excel(writer, sheet_name="edges", index=False)
        pd.DataFrame(emergency_data).to_excel(writer, sheet_name="emergency_resources", index=False)
        pd.DataFrame(flood_data).to_excel(writer, sheet_name="flood_history", index=False)
    print(f"Generated 7-sheet Excel: {excel_path}")

    # Valid CSV
    csv_valid_path = os.path.join(SAMPLE_DIR, "sample_facilities.csv")
    pd.DataFrame(facilities_data).to_csv(csv_valid_path, index=False)
    print(f"Generated Valid CSV: {csv_valid_path}")

    # Invalid CSV (with negative values, out of bound coords) for negative testing
    invalid_fleet = [
        {"bien_so_xe": "59C-999.99", "nguong_ngap_cm": -15.0, "chi_phi_gio": -50000},  # Negative wading & cost
        {"bien_so_xe": "59C-888.88", "nguong_ngap_cm": 250.0, "chi_phi_gio": 150000}, # Wading depth > 150cm
    ]
    csv_invalid_path = os.path.join(SAMPLE_DIR, "invalid_sample_fleet.csv")
    pd.DataFrame(invalid_fleet).to_csv(csv_invalid_path, index=False)
    print(f"Generated Invalid CSV: {csv_invalid_path}")


if __name__ == "__main__":
    generate_files()
