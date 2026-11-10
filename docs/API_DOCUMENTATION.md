# TÀI LIỆU ĐẶC TẢ API (FEC 2.1 API DOCUMENTATION)

> **Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
> **Phiên bản:** 2.1.0-PRODUCTION  
> **Base URL:** `http://localhost:8000/api/v1`  
> **Định dạng dữ liệu:** `application/json`  
> **Cơ chế xác thực:** HTTP Bearer JWT Token (`Authorization: Bearer <token>`)

---

## 1. Chuẩn Hóa Định Dạng Phản Hồi (Unified API Envelope)

Mọi API response thành công đều tuân thủ cấu trúc đồng nhất:
```json
{
  "status": "success",
  "data": { ... },
  "message": "Thông điệp phản hồi nghiệp vụ",
  "provenance": "[OBSERVED]" | "[SYNTHETIC]" | "[FORECAST]" | "[AUDITED_CALCULATION]",
  "timestamp": "2026-11-10T16:00:00.000Z"
}
```

Phản hồi lỗi chuẩn:
```json
{
  "status": "ERROR",
  "error": {
    "code": "VALIDATION_ERROR" | "FORBIDDEN" | "UNAUTHORIZED" | "NOT_FOUND",
    "message": "Mô tả chi tiết nguyên nhân lỗi",
    "details": null
  },
  "timestamp": "2026-11-10T16:00:00.000Z"
}
```

---

## 2. Danh Mục Endpoints Chi Tiết

### 2.1. Xác Thực & Phân Quyền (Authentication & RBAC)
- **`POST /api/v1/auth/login`**: Đăng nhập hệ thống, cấp phát Bearer Token.
- **`GET /api/v1/auth/me`**: Lấy thông tin tài khoản đang đăng nhập.
- **`GET /api/v1/auth/rbac-test/{role}`**: Endpoint kiểm tra phân quyền RBAC.

### 2.2. Trung Tâm Dữ Liệu (F01 Data Center)
- **`POST /api/v1/data/imports`**: Tải lên tệp tin Excel 7-sheet hoặc CSV (`multipart/form-data`).
- **`GET /api/v1/data/imports`**: Lấy danh sách các lô nạp dữ liệu.
- **`POST /api/v1/data/imports/{id}/validate`**: Chạy quy trình kiểm định chất lượng dữ liệu 4 tầng.
- **`POST /api/v1/data/datasets`**: Đăng ký Dataset Version vào hệ thống.
- **`GET /api/v1/data/datasets`**: Tra cứu danh mục Dataset và Dataset Version.

### 2.3. Trí Tuệ Ngập Lụt (F02 Flood Intelligence)
- **`POST /api/v1/forecast/depth`**: Dự báo độ sâu ngập động đa mốc thời gian (+30m, +60m, +90m, +120m, +180m).
- **`GET /api/v1/flood/realtime-map`**: Trích xuất dữ liệu không gian GeoJSON FeatureCollection (Point và LineString).
- **`GET /api/v1/flood/locations`**: Lấy danh mục các trạm quan trắc ngập và cao độ DEM.
- **`GET /api/v1/flood/locations/{id}/history`**: Tra cứu chuỗi dữ liệu ngập lịch sử theo trạm.
- **`GET /api/v1/flood/providers`**: Liệt kê danh sách các nhà cung cấp dự báo (Synthetic, LightGBM Stub, Rule-Based DEM Fallback).

### 2.4. Quản Lý Đội Xe & An Toàn Lội Nước (Fleet Management)
- **`GET /api/v1/fleet`**: Danh sách đội xe, lọc theo trạng thái vận hành hoặc phiên bản dataset.
- **`POST /api/v1/fleet`**: Thêm mới phương tiện với tải trọng, thể tích và giới hạn lội nước.
- **`GET /api/v1/fleet/{id}/wading-check`**: Kiểm tra an toàn lội nước thực nghiệm: `PASS`, `CAUTION_SLOW`, `REROUTE_MANDATORY`, `HOLD_AND_PROTECT`.
- **`GET /api/v1/fleet/summary`**: Thống kê tổng quan năng lực đội xe.

### 2.5. Quản Lý Đơn Hàng & SLA (Logistics Orders)
- **`GET /api/v1/orders`**: Danh sách đơn hàng, lọc theo mức ưu tiên (`CRITICAL`, `HIGH`, `NORMAL`).
- **`POST /api/v1/orders`**: Thêm mới đơn hàng với địa chỉ WGS84 và giá trị hàng hóa.
- **`PUT /api/v1/orders/{id}`**: Cập nhật trạng thái đơn hàng hoặc đổi điểm giao đến.
- **`GET /api/v1/orders/summary`**: Thống kê doanh thu, tỷ lệ giao trễ và phân bổ đơn hàng.

### 2.6. Cỗ Máy Kinh Tế Vi Mô (F03 Economic Loss Engine)
- **`POST /api/v1/economics/teel`**: Tính toán chi tiết Tổng tổn thất kỳ vọng (Logistics + Kho bãi + Đơn hàng hủy).
- **`POST /api/v1/economics/compare`**: So sánh kinh tế toàn diện Baseline vs Optimized, tính Avoided Loss, Mitigation Cost, NEB, ROI.
- **`GET /api/v1/economics/q7-benchmark`**: Lấy số liệu kiểm chuẩn độc lập Quận 7 (20/10/2023).
- **`GET /api/v1/economics/ledgers`**: Tra cứu lịch sử sổ cái kinh tế.

### 2.7. Tối Ưu Hóa Điều Vận & Nguồn Lực (F04/F05 Operations Research)
- **`POST /api/v1/optimize/dispatch`**: Chạy thuật toán định tuyến né ngập VRPTW-F (Google OR-Tools).
- **`POST /api/v1/optimize/resources`**: Chạy thuật toán SCIP MILP phân bổ máy bơm kho bãi.
- **`POST /api/v1/optimize/full-run`**: Phối hợp tối ưu hóa toàn diện (VRPTW-F + MILP + Sổ cái kinh tế).
- **`POST /api/v1/emergency/hold-and-protect`**: Kích hoạt giao thức phòng vệ khẩn cấp cực đoan khi toàn tuyến bị ngập sâu.
- **`GET /api/v1/dispatch/plans/{run_id}`**: Tra cứu chi tiết lộ trình từng xe theo lần chạy tối ưu.
- **`GET /api/v1/optimize/runs`**: Lấy danh sách lịch sử các lần chạy tối ưu hóa.

### 2.8. Trợ Lý Khẩu Lệnh AI & Kịch Bản What-If (F06/F07)
- **`POST /api/v1/ai/compile-directive`**: Biên dịch khẩu lệnh tiếng Việt thành Intent, Constraints và JSON Request.
- **`POST /api/v1/ai/execute-directive`**: Biên dịch và tự động thực thi module tối ưu hóa tương ứng.
- **`GET /api/v1/scenarios/presets`**: Lấy 3 kịch bản mẫu cài đặt sẵn (Triều lịch sử, Siêu bão đỉnh triều, Cắt giảm ngân sách).
- **`POST /api/v1/scenarios`**: Tạo kịch bản mô phỏng What-If tùy biến.
- **`POST /api/v1/scenarios/{id}/execute`**: Chạy mô phỏng toàn trình cho một kịch bản.
- **`POST /api/v1/scenarios/compare`**: So sánh ma trận đa kịch bản đồng thời.

### 2.9. Bảng Chỉ Huy, Phê Duyệt & Báo Cáo (F08 Governance)
- **`GET /api/v1/dashboard/metrics`**: Lấy toàn bộ chỉ số KPI thời gian thực cho Bảng chỉ huy điều hành.
- **`POST /api/v1/optimize/approve`**: Phê duyệt kế hoạch điều phối (`PENDING_APPROVAL` -> `APPROVED`).
- **`POST /api/v1/optimize/reject`**: Bác bỏ kế hoạch điều phối kèm lý do giải trình.
- **`POST /api/v1/optimize/execute-plan`**: Ban hành lệnh điều vận thực tế (`APPROVED` -> `EXECUTED`).
- **`GET /api/v1/audit/logs`**: Tra cứu nhật ký kiểm toán bất biến.
- **`GET /api/v1/reports/export/routes-csv`**: Xuất lộ trình điều phối phương tiện file CSV.
- **`GET /api/v1/reports/export/economics-csv`**: Xuất sổ cái kinh tế file CSV.
- **`GET /api/v1/reports/export/executive-html`**: Xuất báo cáo điều hành Executive HTML chuẩn in ấn `@media print`.
- **`GET /api/v1/reports/scenarios/{id}`**: Lấy báo cáo chi tiết kịch bản mô phỏng.
