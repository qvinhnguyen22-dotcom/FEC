# THIẾT KẾ CƠ SỞ DỮ LIỆU CHUẨN HÓA (DATABASE SCHEMA SPECIFICATION)

**Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
**Tài liệu tham chiếu:** `FEC_MASTER_SPECIFICATION_FINAL.docx` & `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx`  
**Hệ quản trị mục tiêu:** PostgreSQL 16 + PostGIS (Cloud) / SQLite 3.40+ (Local Demo)  
**ORM Framework:** SQLAlchemy 2.0  

---

## 1. NGUYÊN TẮC THIẾT KẾ CƠ SỞ DỮ LIỆU

1. **Chuẩn hóa 3NF kết hợp mở rộng Không gian:** Đảm bảo toàn vẹn dữ liệu quan hệ, loại bỏ trùng lặp và hỗ trợ các kiểu dữ liệu địa lý hình học (`Point`, `LineString`).
2. **Nguyên tắc Bất biến Dữ liệu Thô (Raw Data Immutability):** Tệp Excel/CSV nạp vào được lưu trữ nguyên vẹn kèm mã băm SHA-256 Checksum; các lần import sinh Dataset Version mới mà không ghi đè dữ liệu cũ.
3. **Bảo vệ Dữ liệu Cá nhân theo Nghị định 13/2023/NĐ-CP:** Không lưu trữ tên thật khách hàng, số điện thoại, địa chỉ nhà riêng hoặc biển số xe dạng rõ; toàn bộ được mã hóa định danh kỹ thuật (`customer_node_code`, `plate_no_hash`).
4. **Kiểm toán Hoạt động Bất biến (Append-Only Audit Trail):** Bảng `audit_logs` chỉ hỗ trợ thao tác ghi thêm (`INSERT`), nghiêm cấm sửa đổi (`UPDATE`) hoặc xóa bỏ (`DELETE`).

---

## 2. SƠ ĐỒ THỰC THỂ QUAN HỆ (ENTITY RELATIONSHIP DIAGRAM)

```
+--------------------+       1:N       +----------------------+
|    file_assets     | --------------< |    import_batches    |
+--------------------+                 +----------------------+
                                                  │ 1:N
                                                  ▼
                                       +----------------------+
                                       |    sheet_imports     |
                                       +----------------------+

+--------------------+       1:N       +----------------------+
|      datasets      | --------------< |   dataset_versions   |
+--------------------+                 +----------------------+
                                                  │
         ┌───────────────────┬────────────────────┼───────────────────┐
         │ 1:N               │ 1:N                │ 1:N               │ 1:N
         ▼                   ▼                    ▼                   ▼
+-----------------+ +-----------------+ +------------------+ +-----------------+
|   facilities    | | fleet_vehicles  | | logistics_orders | |    scenarios    |
+-----------------+ +-----------------+ +------------------+ +-----------------+
                                                                      │ 1:N
                                                                      ▼
                                                          +----------------------+
                                                          |  flood_predictions   |
                                                          +----------------------+
                                                                      │ 1:N
                                                                      ▼
                                                          +----------------------+
                                                          |  optimization_runs   |
                                                          +----------------------+
                                                                      │
                                                ┌─────────────────────┴─────────────┐
                                                │ 1:N                               │ 1:1
                                                ▼                                   ▼
                                      +--------------------+              +--------------------+
                                      |   dispatch_plans   |              |  economic_ledgers  |
                                      +--------------------+              +--------------------+

+--------------------+                 +----------------------+
| emergency_stations |                 |      audit_logs      |
+--------------------+                 +----------------------+
```

---

## 3. DANH SÁCH 16 THỰC THỂ DỮ LIỆU & CHI TIẾT THUỘC TÍNH

### Bảng 1: `file_assets` (Quản trị tệp tin tải lên)
- **Mục đích:** Lưu trữ metadata của các tệp tin thô được nạp vào hệ thống; đảm bảo tính bất biến.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Thuộc tính:**
  - `original_name`: VARCHAR(255) NOT NULL - Tên tệp gốc do người dùng tải lên.
  - `storage_key`: VARCHAR(512) NOT NULL - Đường dẫn lưu trữ tệp trên disk/object storage.
  - `checksum_sha256`: VARCHAR(64) NOT NULL - Mã băm SHA-256 kiểm tra tính toàn vẹn.
  - `size_bytes`: BIGINT NOT NULL - Kích thước tệp (bytes).
  - `uploaded_by`: VARCHAR(64) DEFAULT 'admin' - Người dùng tải lên.
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 2: `import_batches` (Quản lý phiên nạp dữ liệu Data Center)
- **Mục đích:** Theo dõi vòng đời của một phiên xử lý tệp đa sheet tại Data Center (F01).
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `file_asset_id` REFERENCES `file_assets(id)`.
- **Thuộc tính:**
  - `status`: VARCHAR(32) DEFAULT 'PROCESSING' - Trạng thái: `PROCESSING`, `VALIDATED`, `REJECTED`, `COMPLETED`.
  - `total_files`: INT DEFAULT 1 - Số lượng tệp nạp.
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.
  - `finished_at`: TIMESTAMP WITH TIME ZONE NULL.

### Bảng 3: `sheet_imports` (Chi tiết cấu hình và kiểm định từng sheet)
- **Mục đích:** Quản lý trạng thái phân tích, ánh xạ cột và kết quả kiểm định cho từng sheet trong file Excel.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `batch_id` REFERENCES `import_batches(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `sheet_name`: VARCHAR(64) NOT NULL - Tên sheet (`nodes`, `edges`, `fleet`, `orders`...).
  - `mapping_config_json`: JSONB / TEXT - Cấu hình ánh xạ cột giữa file tải lên và schema hệ thống.
  - `status`: VARCHAR(32) DEFAULT 'PENDING' - Trạng thái: `PENDING`, `MAPPED`, `VALID`, `INVALID`.
  - `row_count`: INT DEFAULT 0 - Tổng số dòng dữ liệu trong sheet.
  - `valid_row_count`: INT DEFAULT 0 - Số dòng hợp lệ sau kiểm định.
  - `rejected_row_count`: INT DEFAULT 0 - Số dòng bị gắn cờ lỗi / loại bỏ.

### Bảng 4: `datasets` (Danh mục bộ dữ liệu doanh nghiệp)
- **Mục đích:** Lưu trữ thông tin định danh cho từng bộ dữ liệu nghiệp vụ của doanh nghiệp.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Thuộc tính:**
  - `name`: VARCHAR(128) NOT NULL - Tên bộ dữ liệu (vd: "Đội xe Logistics Quận 7").
  - `domain`: VARCHAR(64) DEFAULT 'LOGISTICS_Q7' - Miền nghiệp vụ.
  - `current_version_no`: INT DEFAULT 1 - Phiên bản hiện hành mới nhất.
  - `readiness_status`: VARCHAR(32) DEFAULT 'READY' - Trạng thái sẵn sàng nạp solver.
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 5: `dataset_versions` (Phiên bản dữ liệu snapshot)
- **Mục đích:** Lưu trữ các phiên bản snapshot dữ liệu bất biến phục vụ khả năng tái lập thử nghiệm 100%.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `dataset_id` REFERENCES `datasets(id)` ON DELETE CASCADE.
- **Ràng buộc duy nhất:** UNIQUE(`dataset_id`, `version_no`).
- **Thuộc tính:**
  - `version_no`: INT NOT NULL - Số thứ tự phiên bản (1, 2, 3...).
  - `checksum_sha256`: VARCHAR(64) NOT NULL - Mã băm toàn bộ snapshot dữ liệu sạch.
  - `provenance_json`: JSONB / TEXT - Metadata nguồn gốc dữ liệu (`[OBSERVED]`, `[SYNTHETIC]`).
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 6: `facilities` (Hồ sơ kho bãi & cơ sở phân phối)
- **Mục đích:** Lưu thông số kỹ thuật, cao độ ngạch kho và giá trị hàng tồn kho cần bảo vệ.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `dataset_version_id` REFERENCES `dataset_versions(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `name`: VARCHAR(128) NOT NULL - Tên kho (vd: "Kho A - Huỳnh Tấn Phát").
  - `lat`: DOUBLE PRECISION NOT NULL - Vĩ độ (WGS84).
  - `lng`: DOUBLE PRECISION NOT NULL - Kinh độ (WGS84).
  - `ground_elevation_offset_cm`: DOUBLE PRECISION DEFAULT 0.0 - Cốt nền kho so với mặt đường (cm).
  - `inventory_value_vnd`: BIGINT NOT NULL - Tổng giá trị hàng hóa lưu kho (VNĐ).
  - `fixed_pumps`: INT DEFAULT 1 - Số máy bơm cố định có sẵn.
  - `mobile_pumps_capacity`: INT DEFAULT 2 - Số máy bơm di động tối đa có thể tiếp nhận.

### Bảng 7: `road_segments` (Mạng lưới cung đường giao thông đô thị)
- **Mục đích:** Mô hình hóa đồ thị giao thông đô thị phục vụ thuật toán định tuyến và gán độ sâu ngập.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Thuộc tính:**
  - `from_node`: VARCHAR(64) NOT NULL - Nút giao thông bắt đầu.
  - `to_node`: VARCHAR(64) NOT NULL - Nút giao thông kết thúc.
  - `distance_km`: DOUBLE PRECISION NOT NULL - Chiều dài đoạn đường (km).
  - `elevation_m`: DOUBLE PRECISION NOT NULL - Cao độ tự nhiên trích xuất từ DEM (mét).
  - `speed_limit_kmh`: INT DEFAULT 40 - Tốc độ lưu thông tối đa trong điều kiện khô ráo.
  - `geom`: GEOMETRY(LineString, 4326) / TEXT - Hình học tọa độ không gian WGS84.

### Bảng 8: `fleet_vehicles` (Danh mục phương tiện vận tải thương mại)
- **Mục đích:** Lưu hồ sơ kỹ thuật xe tải, tải trọng và ngưỡng ngập an toàn tối đa.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `dataset_version_id` REFERENCES `dataset_versions(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `plate_no_hash`: VARCHAR(64) NOT NULL - Biển số xe đã được băm SHA-256 (bảo vệ PII).
  - `vehicle_type`: VARCHAR(32) DEFAULT 'LIGHT_TRUCK' - Loại xe: `VAN`, `LIGHT_TRUCK`, `HEAVY_TRUCK`.
  - `max_payload_kg`: DOUBLE PRECISION DEFAULT 1500.0 - Tải trọng chuyên chở tối đa.
  - `max_wading_depth_cm`: DOUBLE PRECISION NOT NULL - Ngưỡng chịu ngập tối đa trước khi thủy kích (cm).
  - `fuel_consumption_per_100km`: DOUBLE PRECISION DEFAULT 11.5 - Định mức tiêu hao dầu (lít/100km).
  - `hourly_cost_vnd`: INT DEFAULT 150000 - Chi phí khấu hao và lương tài xế theo giờ (VNĐ/h).

### Bảng 9: `logistics_orders` (Danh mục đơn hàng vận chuyển trong ngày)
- **Mục đích:** Lưu thông tin điểm giao hàng, khung giờ cam kết (Time Windows) và mức phạt SLA.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `dataset_version_id` REFERENCES `dataset_versions(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `destination_node`: VARCHAR(64) NOT NULL - Nút giao thông nhận hàng trên bản đồ.
  - `customer_node_code`: VARCHAR(64) NOT NULL - Mã điểm nhận hàng đã ẩn danh hóa (vd: `CUST_MED_89`).
  - `order_value_vnd`: BIGINT NOT NULL - Giá trị đơn hàng (VNĐ).
  - `deadline_hour`: DOUBLE PRECISION NOT NULL - Khung giờ cam kết giao hàng SLA (vd: 16.5 = 16h30).
  - `sla_penalty_rate_vnd_per_hour`: INT DEFAULT 500000 - Đơn giá phạt trễ hẹn hợp đồng mỗi giờ.

### Bảng 10: `emergency_stations` (Trạm cứu hộ & nguồn lực khẩn cấp)
- **Mục đích:** Lưu vị trí các trạm cứu hộ và kho thiết bị máy bơm di động, xe cẩu chuyên dụng.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Thuộc tính:**
  - `name`: VARCHAR(128) NOT NULL - Tên trạm (vd: "Trạm Cứu hộ Tân Thuận").
  - `lat`: DOUBLE PRECISION NOT NULL - Vĩ độ trạm.
  - `lng`: DOUBLE PRECISION NOT NULL - Kinh độ trạm.
  - `tow_trucks_count`: INT DEFAULT 2 - Số lượng xe cẩu sàn trượt gầm cao sẵn sàng xuất kích.
  - `mobile_pumps_count`: INT DEFAULT 3 - Số lượng máy bơm công suất lớn di động sẵn có.
  - `response_teams_count`: INT DEFAULT 6 - Số lượng công nhân phản ứng nhanh sẵn sàng điều động.

### Bảng 11: `scenarios` (Kịch bản mô phỏng What-If)
- **Mục đích:** Quản lý các kịch bản môi trường và giả định vận hành do người dùng thiết lập.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `dataset_version_id` REFERENCES `dataset_versions(id)`.
- **Thuộc tính:**
  - `name`: VARCHAR(128) NOT NULL - Tên kịch bản (vd: "Triều cường Q7 - 20/10/2023").
  - `rainfall_accum_3h_mm`: DOUBLE PRECISION DEFAULT 85.0 - Lượng mưa tích lũy giả định 3 giờ (mm).
  - `peak_tide_level_m`: DOUBLE PRECISION DEFAULT 1.68 - Mực nước đỉnh triều giả định (mét).
  - `mitigation_budget_cap_vnd`: INT DEFAULT 10000000 - Trần ngân sách can thiệp phòng hộ (VNĐ).
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 12: `flood_predictions` (Kết quả dự báo độ sâu ngập động)
- **Mục đích:** Lưu kết quả dự báo độ sâu ngập theo giờ cho từng đoạn đường từ mô hình Nowcasting.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:**
  - `scenario_id` REFERENCES `scenarios(id)` ON DELETE CASCADE.
  - `segment_id` REFERENCES `road_segments(id)`.
- **Thuộc tính:**
  - `horizon_min`: INT NOT NULL - Bước thời gian dự báo tương lai (30, 60, 90, 120, 180 phút).
  - `predicted_depth_cm`: DOUBLE PRECISION NOT NULL - Độ sâu ngập dự báo (cm).
  - `severity_level`: VARCHAR(32) NOT NULL - Mức độ: `GREEN_SAFE`, `YELLOW_WARN`, `ORANGE_ALERT`, `RED_CRITICAL`.

### Bảng 13: `optimization_runs` (Lịch sử thực thi bộ giải Google OR-Tools)
- **Mục đích:** Ghi nhận phiên chạy tối ưu hóa định tuyến và phân bổ nguồn lực.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `scenario_id` REFERENCES `scenarios(id)`.
- **Thuộc tính:**
  - `solver_status`: VARCHAR(32) NOT NULL - Trạng thái nghiệm: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `TIMEOUT`.
  - `solve_time_ms`: INT NOT NULL - Thời gian thực thi của solver (milliseconds).
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 14: `dispatch_plans` (Kế hoạch điều vận cụ thể cho từng phương tiện)
- **Mục đích:** Lưu lịch trình xuất bến, chiến lược thời gian và danh sách cung đường của từng xe.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `run_id` REFERENCES `optimization_runs(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `vehicle_id`: VARCHAR(36) NOT NULL - Mã phương tiện được chỉ định.
  - `planned_departure`: VARCHAR(16) NOT NULL - Giờ xuất bến dự kiến (vd: "15:20").
  - `dispatch_strategy`: VARCHAR(32) NOT NULL - Chiến lược: `PRE_DISPATCH`, `HOLD_AND_WAIT`, `DYNAMIC_REROUTE`.
  - `route_path_json`: JSONB / TEXT NOT NULL - Mảng danh sách các nút giao và thời gian tiếp cận.

### Bảng 15: `economic_ledgers` (Bảng cân đối tài chính định lượng kết quả điều hành)
- **Mục đích:** Lưu trữ hạch toán chi tiết các dòng tiền tổn thất, chi phí can thiệp và lợi ích kinh tế ròng.
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Khóa ngoại:** `run_id` REFERENCES `optimization_runs(id)` ON DELETE CASCADE.
- **Thuộc tính:**
  - `baseline_teel_vnd`: BIGINT NOT NULL - Tổn thất kịch bản thụ động (VNĐ).
  - `optimized_teel_vnd`: BIGINT NOT NULL - Tổn thất sau khi tối ưu hóa FEC (VNĐ).
  - `gross_avoided_loss_vnd`: BIGINT NOT NULL - Tổng tổn thất tránh được = $TEEL_{\text{base}} - TEEL_{\text{opt}}$.
  - `total_mitigation_cost_vnd`: BIGINT NOT NULL - Tổng chi phí can thiệp phòng hộ.
  - `net_economic_benefit_vnd`: BIGINT NOT NULL - Lợi ích kinh tế ròng (NEB) = Avoided Loss - Mitigation Cost.
  - `roi_multiplier`: VARCHAR(16) NOT NULL - Tỷ suất sinh lời hoàn vốn (vd: "88.5x").
  - `savings_rate_percent`: DOUBLE PRECISION NOT NULL - Tỷ lệ tiết kiệm tổn thất thô (81.5%).
  - `created_at`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

### Bảng 16: `audit_logs` (Nhật ký kiểm toán append-only ghi nhận quyết định)
- **Mục đích:** Ghi nhận mọi thao tác phê duyệt, từ chối hoặc ghi đè tham số của con người (Human-in-the-Loop).
- **Khóa chính:** `id` (VARCHAR(36) UUID).
- **Thuộc tính:**
  - `user_id`: VARCHAR(64) NOT NULL - Định danh người dùng thực hiện thao tác.
  - `action_type`: VARCHAR(64) NOT NULL - Loại hành động: `APPROVE_OPTIMIZATION`, `REJECT_PLAN`, `OVERRIDE_DIRECTIVE`.
  - `old_state_json`: JSONB / TEXT NULL - Trạng thái hệ thống trước hành động.
  - `new_state_json`: JSONB / TEXT NULL - Trạng thái hệ thống sau hành động.
  - `timestamp`: TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP.

---

## 4. CHIẾN LƯỢC CHỈ MỤC & TỐI ƯU HÓA TRUY VẤN (INDEXES)

Để bảo đảm thời gian truy vấn $< 50\text{ms}$ khi render bản đồ GIS và bảng cân đối dòng tiền:
```sql
-- 1. Tối ưu truy vấn dữ liệu dự báo ngập theo kịch bản và khung giờ
CREATE INDEX idx_flood_pred_scenario_horizon ON flood_predictions(scenario_id, horizon_min);

-- 2. Tối ưu truy vấn kế hoạch điều vận theo phiên chạy tối ưu
CREATE INDEX idx_dispatch_plans_run ON dispatch_plans(run_id);

-- 3. Tối ưu truy vấn nhật ký kiểm toán theo thời gian giảm dần
CREATE INDEX idx_audit_logs_timestamp_desc ON audit_logs(timestamp DESC);

-- 4. Tối ưu truy vấn không gian trên bảng road_segments (PostgreSQL PostGIS)
CREATE INDEX idx_road_segments_spatial ON road_segments USING GIST(geom);
```
