# -*- coding: utf-8 -*-
"""
Phase 3:
  1. Generate rich B2B 7-Sheet Excel & CSV sample files (with real IRD EPZs/Factories/Ports & IRD+ERA5 flood history)
     in both C:\\FEC_PROJECT\\sample_data\\ and C:\\Users\\qvinh\\Downloads\\ for Data Center upload testing.
  2. Run end-to-end OptimizationOrchestrator verification across all 4 scenarios in fec_local.db.
"""

import os
import sys
import shutil
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from app.core.database import SessionLocal
from app.models.schema import Scenario
from app.schemas.optimization import FullOptimizationRequest
from app.services.optimization.optimization_orchestrator import OptimizationOrchestrator

SAMPLE_DIR = os.path.join(PROJECT_ROOT, "sample_data")
DOWNLOADS_DIR = os.path.join(os.path.expanduser("~"), "Downloads")


def build_data_center_upload_files():
    print("=== 1. GENERATING DATA CENTER TEST FILES (EXCEL 7-SHEETS & CSV) ===")

    df_facilities = pd.DataFrame([
        {"facility_id": "FAC_EPZ_TT", "ten_kho": "Khu chế xuất (KCX) Tân Thuận", "loai_co_so": "EPZ_HUB", "vi_do": 10.7598, "kinh_do": 106.7405, "cot_nen_cm": 12.0, "gia_tri_kho": 320000000, "chi_phi_ngung_chuyen": 45000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_PORT_TT", "ten_kho": "Cảng Tân Thuận (Quận 7)", "loai_co_so": "PORT_DEPOT", "vi_do": 10.7574, "kinh_do": 106.7271, "cot_nen_cm": 10.0, "gia_tri_kho": 240000000, "chi_phi_ngung_chuyen": 35000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_MAY_NB", "ten_kho": "Công Ty May Nhà Bè", "loai_co_so": "FACTORY", "vi_do": 10.7559, "kinh_do": 106.7297, "cot_nen_cm": 8.0, "gia_tri_kho": 185000000, "chi_phi_ngung_chuyen": 28000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_EPZ_LT1", "ten_kho": "Khu chế xuất Linh Trung I (Thủ Đức)", "loai_co_so": "EPZ_HUB", "vi_do": 10.8664, "kinh_do": 106.7712, "cot_nen_cm": 15.0, "gia_tri_kho": 350000000, "chi_phi_ngung_chuyen": 50000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_VNM_TD", "ten_kho": "Xí nghiệp Kho vận Công ty CP Sữa Việt Nam", "loai_co_so": "WAREHOUSE", "vi_do": 10.8424, "kinh_do": 106.7585, "cot_nen_cm": 10.0, "gia_tri_kho": 260000000, "chi_phi_ngung_chuyen": 25000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_SUA_TT", "ten_kho": "Nhà máy sữa Trường Thọ (Thủ Đức)", "loai_co_so": "FACTORY", "vi_do": 10.8430, "kinh_do": 106.7608, "cot_nen_cm": 8.0, "gia_tri_kho": 210000000, "chi_phi_ngung_chuyen": 38000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_PORT_CL", "ten_kho": "Cảng Cát Lái (TP. Thủ Đức)", "loai_co_so": "PORT_DEPOT", "vi_do": 10.7667, "kinh_do": 106.7950, "cot_nen_cm": 14.0, "gia_tri_kho": 410000000, "chi_phi_ngung_chuyen": 55000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_KCN_TT", "ten_kho": "Khu Công Nghiệp (KCN) Tân Tạo (Bình Tân)", "loai_co_so": "EPZ_HUB", "vi_do": 10.7375, "kinh_do": 106.5917, "cot_nen_cm": 10.0, "gia_tri_kho": 275000000, "chi_phi_ngung_chuyen": 42000000, "may_bom_co_dinh": 2, "suc_chua_may_bom": 3},
        {"facility_id": "FAC_BITIS", "ten_kho": "Công ty TNHH SX Hàng tiêu dùng Bình Tiên (Biti's)", "loai_co_so": "FACTORY", "vi_do": 10.7375, "kinh_do": 106.6323, "cot_nen_cm": 10.0, "gia_tri_kho": 195000000, "chi_phi_ngung_chuyen": 28000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
        {"facility_id": "FAC_CHOLIMEX", "ten_kho": "Công ty CP XNK & Đầu tư Chợ Lớn (Cholimex)", "loai_co_so": "FACTORY", "vi_do": 10.7534, "kinh_do": 106.6654, "cot_nen_cm": 12.0, "gia_tri_kho": 180000000, "chi_phi_ngung_chuyen": 24000000, "may_bom_co_dinh": 1, "suc_chua_may_bom": 2},
    ])

    df_fleet = pd.DataFrame([
        {"vehicle_id": "TRK_B2B_01", "bien_so_xe": "51C-801.12", "loai_xe": "LIGHT_TRUCK", "tai_trong_kg": 1500, "nguong_ngap_cm": 30.0, "tieu_hao_xang": 11.5, "chi_phi_gio": 150000},
        {"vehicle_id": "TRK_B2B_02", "bien_so_xe": "51C-802.34", "loai_xe": "LIGHT_TRUCK", "tai_trong_kg": 1500, "nguong_ngap_cm": 30.0, "tieu_hao_xang": 11.5, "chi_phi_gio": 150000},
        {"vehicle_id": "TRK_B2B_03", "bien_so_xe": "51C-803.56", "loai_xe": "LIGHT_TRUCK", "tai_trong_kg": 1800, "nguong_ngap_cm": 32.0, "tieu_hao_xang": 12.0, "chi_phi_gio": 160000},
        {"vehicle_id": "TRK_B2B_04", "bien_so_xe": "51C-804.78", "loai_xe": "LIGHT_TRUCK", "tai_trong_kg": 1500, "nguong_ngap_cm": 30.0, "tieu_hao_xang": 11.5, "chi_phi_gio": 150000},
        {"vehicle_id": "TRK_B2B_05", "bien_so_xe": "51D-905.11", "loai_xe": "MEDIUM_TRUCK", "tai_trong_kg": 3500, "nguong_ngap_cm": 45.0, "tieu_hao_xang": 15.0, "chi_phi_gio": 220000},
        {"vehicle_id": "TRK_B2B_06", "bien_so_xe": "51D-906.22", "loai_xe": "MEDIUM_TRUCK", "tai_trong_kg": 3500, "nguong_ngap_cm": 45.0, "tieu_hao_xang": 15.0, "chi_phi_gio": 220000},
        {"vehicle_id": "VAN_B2B_07", "bien_so_xe": "51D-707.89", "loai_xe": "VAN", "tai_trong_kg": 850, "nguong_ngap_cm": 22.0, "tieu_hao_xang": 8.5, "chi_phi_gio": 120000},
        {"vehicle_id": "VAN_B2B_08", "bien_so_xe": "51D-708.90", "loai_xe": "VAN", "tai_trong_kg": 850, "nguong_ngap_cm": 22.0, "tieu_hao_xang": 8.5, "chi_phi_gio": 120000},
    ])

    df_orders = pd.DataFrame([
        {"order_id": "ORD_EPZ_01", "diem_giao": "NODE_Q7_03", "ten_khach_hang": "Khu chế xuất Tân Thuận - Khu A", "gia_tri_don": 48000000, "gio_giao_hen": 10.0, "don_gia_phat": 800000},
        {"order_id": "ORD_EPZ_02", "diem_giao": "NODE_Q7_01", "ten_khach_hang": "Cảng Tân Thuận Quận 7", "gia_tri_don": 36000000, "gio_giao_hen": 10.5, "don_gia_phat": 600000},
        {"order_id": "ORD_EPZ_03", "diem_giao": "NODE_Q7_02", "ten_khach_hang": "Tổng Công ty May Nhà Bè", "gia_tri_don": 29000000, "gio_giao_hen": 11.0, "don_gia_phat": 500000},
        {"order_id": "ORD_EPZ_04", "diem_giao": "NODE_Q7_07", "ten_khach_hang": "Depot Chân Thật Phú Thuận", "gia_tri_don": 22000000, "gio_giao_hen": 11.5, "don_gia_phat": 500000},
        {"order_id": "ORD_EPZ_05", "diem_giao": "NODE_TD_01", "ten_khach_hang": "Khu chế xuất Linh Trung I", "gia_tri_don": 52000000, "gio_giao_hen": 10.0, "don_gia_phat": 900000},
        {"order_id": "ORD_EPZ_06", "diem_giao": "NODE_TD_03", "ten_khach_hang": "Kho vận Vinamilk Thủ Đức", "gia_tri_don": 38000000, "gio_giao_hen": 10.5, "don_gia_phat": 700000},
        {"order_id": "ORD_EPZ_07", "diem_giao": "NODE_TD_05", "ten_khach_hang": "ICD Sotrans Thủ Đức", "gia_tri_don": 44000000, "gio_giao_hen": 11.0, "don_gia_phat": 750000},
        {"order_id": "ORD_EPZ_08", "diem_giao": "NODE_BT_01", "ten_khach_hang": "KCN Tân Tạo Bình Tân", "gia_tri_don": 46000000, "gio_giao_hen": 11.5, "don_gia_phat": 800000},
    ])

    df_nodes = pd.DataFrame([
        {"node_id": "NODE_Q7_01", "name": "Ngã 4 Huỳnh Tấn Phát - Nguyễn Thị Thập", "lat": 10.7480, "lng": 106.7290, "elevation_m": 1.2},
        {"node_id": "NODE_Q7_02", "name": "Chân Cầu Phú Mỹ (Quận 7)", "lat": 10.7430, "lng": 106.7380, "elevation_m": 1.3},
        {"node_id": "NODE_Q7_03", "name": "Khu Chế Xuất Tân Thuận", "lat": 10.7598, "lng": 106.7405, "elevation_m": 1.1},
        {"node_id": "NODE_Q7_07", "name": "Trục Lâm Văn Bền - Phú Thuận", "lat": 10.7440, "lng": 106.7190, "elevation_m": 1.4},
        {"node_id": "NODE_TD_01", "name": "Cổng Khu Chế Xuất Linh Trung I", "lat": 10.8664, "lng": 106.7712, "elevation_m": 2.2},
        {"node_id": "NODE_TD_03", "name": "Cụm Kho Vận & Nhà Máy Sữa Trường Thọ", "lat": 10.8424, "lng": 106.7585, "elevation_m": 1.2},
        {"node_id": "NODE_TD_05", "name": "Cụm Cảng ICD Sotrans - Xa Lộ Hà Nội", "lat": 10.8228, "lng": 106.7570, "elevation_m": 1.05},
        {"node_id": "NODE_TD_07", "name": "Quốc lộ 13 - Hiệp Bình Chánh (Cầu Ông Dầu)", "lat": 10.8280, "lng": 106.7220, "elevation_m": 0.85},
        {"node_id": "NODE_BT_01", "name": "Khu Công Nghiệp Tân Tạo (Bình Tân)", "lat": 10.7375, "lng": 106.5917, "elevation_m": 0.95},
        {"node_id": "NODE_BT_04", "name": "Nhà máy Bình Tiên Biti's", "lat": 10.7375, "lng": 106.6323, "elevation_m": 1.05},
    ])

    df_edges = pd.DataFrame([
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_02", "chieu_dai_km": 1.8, "cao_do": 1.3, "toc_do_toi_da": 40},
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_03", "chieu_dai_km": 2.2, "cao_do": 1.1, "toc_do_toi_da": 40},
        {"from_node": "NODE_Q7_01", "to_node": "NODE_Q7_07", "chieu_dai_km": 1.2, "cao_do": 1.4, "toc_do_toi_da": 40},
        {"from_node": "NODE_TD_01", "to_node": "NODE_TD_03", "chieu_dai_km": 3.2, "cao_do": 1.5, "toc_do_toi_da": 45},
        {"from_node": "NODE_TD_03", "to_node": "NODE_TD_05", "chieu_dai_km": 2.4, "cao_do": 1.05, "toc_do_toi_da": 40},
        {"from_node": "NODE_TD_05", "to_node": "NODE_TD_07", "chieu_dai_km": 3.1, "cao_do": 0.85, "toc_do_toi_da": 35},
        {"from_node": "NODE_BT_01", "to_node": "NODE_BT_04", "chieu_dai_km": 4.2, "cao_do": 1.00, "toc_do_toi_da": 40},
    ])

    df_emergency = pd.DataFrame([
        {"name": "Trạm Ứng Cứu Khẩn Cấp KCX Tân Thuận & Cảng Quận 7", "lat": 10.7574, "lng": 106.7271, "tow_trucks_count": 3, "mobile_pumps_count": 4, "response_teams_count": 8},
        {"name": "Trạm Ứng Cứu Khẩn Cấp Thủ Đức - Quốc Lộ 13 & Cát Lái", "lat": 10.8424, "lng": 106.7585, "tow_trucks_count": 3, "mobile_pumps_count": 4, "response_teams_count": 8},
        {"name": "Trạm Ứng Cứu Khu Tây - KCN Tân Tạo & Quốc Lộ 1A", "lat": 10.7429, "lng": 106.6002, "tow_trucks_count": 2, "mobile_pumps_count": 3, "response_teams_count": 6},
    ])

    # Load 15 real measured flood records from processed IRD+ERA5 dataset
    df_proc = pd.read_csv(os.path.join(PROJECT_ROOT, "data", "processed", "hcmc_flood_ml_dataset.csv"))
    df_real_obs = df_proc[(df_proc["sample_type"] == "IRD_OBSERVED_FLOOD") & (df_proc["has_measured_depth"] == 1)].head(15)
    df_flood_hist = pd.DataFrame({
        "timestamp": [f"{d} 16:30:00" for d in df_real_obs["date_iso"]],
        "rainfall_mm": df_real_obs["rain_3h_max_mm"].round(1),
        "tide_level_m": df_real_obs["astronomical_tide_proxy_m"].round(2),
        "observed_depth_cm": df_real_obs["water_depth_cm"].round(1),
        "location_id": df_real_obs["Location_name"],
    })

    excel_name = "FEC_3Cum_KCX_NhaXuong_ToanTP_7Sheets.xlsx"
    excel_path = os.path.join(SAMPLE_DIR, excel_name)
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        df_facilities.to_excel(writer, sheet_name="facilities", index=False)
        df_fleet.to_excel(writer, sheet_name="fleet", index=False)
        df_orders.to_excel(writer, sheet_name="orders", index=False)
        df_nodes.to_excel(writer, sheet_name="nodes", index=False)
        df_edges.to_excel(writer, sheet_name="edges", index=False)
        df_emergency.to_excel(writer, sheet_name="emergency_resources", index=False)
        df_flood_hist.to_excel(writer, sheet_name="flood_history", index=False)

    csv_fac_name = "co_so_kcx_nha_xuong_b2b.csv"
    csv_fac_path = os.path.join(SAMPLE_DIR, csv_fac_name)
    df_facilities.to_csv(csv_fac_path, index=False, encoding="utf-8-sig")

    # Copy both to Downloads for easy user access
    shutil.copyfile(excel_path, os.path.join(DOWNLOADS_DIR, excel_name))
    shutil.copyfile(csv_fac_path, os.path.join(DOWNLOADS_DIR, csv_fac_name))
    print(f"  [OK] Created 7-sheet Excel: {excel_path} & copied to Downloads")
    print(f"  [OK] Created Facilities CSV: {csv_fac_path} & copied to Downloads")


def run_multi_cluster_optimization_verification():
    print("\n=== 2. RUNNING END-TO-END OPTIMIZATION ACROSS ALL SCENARIOS IN fec_local.db ===")
    db = SessionLocal()
    try:
        orchestrator = OptimizationOrchestrator(db)
        scenarios = db.query(Scenario).all()
        for sc in scenarios:
            req = FullOptimizationRequest(scenario_id=sc.id)
            res = orchestrator.run_full_optimization(req, persist_to_db=True)
            fl = res.financial_ledger
            rt = res.routing
            rs = res.resources
            max_wp_depth = max((wp.water_depth_cm for r in rt.routes for wp in r.waypoints), default=0.0)
            print(f"\n  Scenario: {sc.name}")
            print(f"    Solver Status : {res.solver_status.value} ({res.solve_time_ms} ms)")
            print(f"    Routing       : Serviced={rt.total_orders_serviced}, Detour={rt.total_detour_km} km, Fuel={rt.total_fuel_cost_vnd:,} VND, MaxWaypointDepth={max_wp_depth} cm, StallCost={rt.total_stall_risk_cost_vnd:,} VND")
            print(f"    Resources MILP: Pumps={rs.total_pumps_deployed}, Workers={rs.total_workers_deployed}, MitCost={rs.total_mitigation_cost_vnd:,} VND, AvoidedInv+Downtime={rs.total_avoided_inventory_loss_vnd:,} VND")
            print(f"    Economics     : Baseline TEEL={fl.baseline_teel_vnd:,} -> Optimized TEEL={fl.optimized_teel_vnd:,} VND | NEB={fl.net_economic_benefit_vnd:,} VND ({fl.gross_savings_rate_percent:.1f}% saved, ROI {fl.roi_multiplier})")
    finally:
        db.close()


if __name__ == "__main__":
    build_data_center_upload_files()
    run_multi_cluster_optimization_verification()
