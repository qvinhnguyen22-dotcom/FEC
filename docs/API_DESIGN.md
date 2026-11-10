# THIẾT KẾ GIAO DIỆN LẬP TRÌNH ỨNG DỤNG (RESTFUL API & WEBSOCKET DESIGN)

**Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
**Tài liệu tham chiếu:** `FEC_MASTER_SPECIFICATION_FINAL.docx` & `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx`  
**Base URL:** `/api/v1`  
**Quy chuẩn định dạng:** JSON (snake_case), HTTP Status Codes chuẩn quốc tế, RESTful endpoints kebab-case.  

---

## 1. NGUYÊN TẮC THIẾT KẾ & ĐỊNH DẠNG LỖI THỐNG NHẤT

### 1.1. Cấu Trúc Phản Hồi Thành Công Chuẩn (Unified Success Envelope)
```json
{
  "status": "SUCCESS",
  "data": { ... },
  "provenance": "DERIVED_OPTIMIZED",
  "timestamp": "2026-11-10T17:00:00+07:00"
}
```

### 1.2. Cấu Trúc Phản Hồi Lỗi Chuẩn (Unified Error Envelope)
Mọi lỗi nghiệp vụ hoặc ngoại lệ hệ thống đều trả về mã lỗi có cấu trúc, không để crash ứng dụng:
```json
{
  "status": "ERROR",
  "error": {
    "code": "ROUTING_INFEASIBLE",
    "message": "Không tìm thấy cung đường di chuyển khả thi do độ sâu ngập vượt quá wading depth của toàn bộ đội xe.",
    "details": {
      "scenario_id": "SCENARIO_Q7_PEAK",
      "max_depth_cm": 65.0,
      "wading_limit_cm": 30.0
    },
    "contingency_action": "TRIGGER_HOLD_AND_PROTECT"
  },
  "timestamp": "2026-11-10T17:00:00+07:00"
}
```

---

## 2. DANH MỤC 13 RESTFUL API ENDPOINTS TOÀN DIỆN

| Phương thức & Endpoint | Phân Hệ | Mục Đích Nghiệp Vụ | Mã Phản Hồi Chính |
|---|---|---|---|
| `POST /api/v1/data/imports` | F01. Data Center | Khởi tạo phiên nạp, tải tệp Excel/CSV lên lưu trữ tạm thời an toàn. | 201 Created, 400 Bad Request, 413 Too Large |
| `GET /api/v1/data/imports/{id}/sheets` | F01. Data Center | Đọc danh mục sheet trong workbook, số dòng/cột và 5 dòng dữ liệu mẫu. | 200 OK, 404 Not Found |
| `PUT /api/v1/data/imports/{id}/mapping` | F01. Data Center | Lưu cấu hình ánh xạ cột, xác nhận đơn vị đo lường và hệ tọa độ WGS84. | 200 OK, 422 Unprocessable |
| `POST /api/v1/data/imports/{id}/validate` | F01. Data Center | Kích hoạt bộ kiểm định chất lượng 4 tầng, trả về số dòng hợp lệ/lỗi. | 200 OK |
| `POST /api/v1/data/datasets` | F01. Data Center | Tạo Dataset Version mới từ dữ liệu sạch đã kiểm định thành công. | 201 Created, 409 Conflict |
| `GET /api/v1/scenarios/presets` | F07. Scenario Builder | Lấy danh mục 3 kịch bản mẫu cài đặt sẵn (MODE 1 Demo nhanh 3 phút). | 200 OK |
| `POST /api/v1/scenarios` | F07. Scenario Builder | Tạo hoặc nhân bản kịch bản mô phỏng với tham số ghi đè (overrides). | 201 Created, 422 Unprocessable |
| `POST /api/v1/forecast/depth` | F02. Flood Intelligence | Kích hoạt mô hình dự báo độ sâu ngập trên mạng lưới đường sá trong 3 giờ. | 200 OK, 503 Fallback Triggered |
| `GET /api/v1/flood/realtime-map` | F02. Flood Intelligence | Trả về lớp dữ liệu GeoJSON rủi ro ngập phục vụ render bản đồ MapLibre GL. | 200 OK |
| `POST /api/v1/ai/compile-directive` | F06. Semantic AI Compiler | Biên dịch khẩu lệnh tiếng Việt tự nhiên thành cấu trúc ràng buộc JSON. | 200 OK, 400 Unsafe Directive |
| `POST /api/v1/optimize/dispatch` | F04. Logistics Optimization | Chạy bộ giải Google OR-Tools VRPTW-F tối ưu kế hoạch điều vận né ngập. | 200 OK (Optimal/Infeasible) |
| `POST /api/v1/optimize/resources` | F05. Resource Response | Chạy bộ giải Google OR-Tools MILP phân bổ máy bơm và nhân lực kho bãi. | 200 OK (Optimal/Infeasible) |
| `POST /api/v1/optimize/approve` | F08. Command Dashboard | Trưởng ca bấm nút phê duyệt phương án, lưu nhật ký kiểm toán bất biến. | 200 OK, 403 Forbidden |
| `GET /api/v1/reports/export` | F08. Command Dashboard | Xuất báo cáo tài chính kiểm toán so sánh Baseline vs Optimized (PDF/CSV). | 200 File Stream |

---

## 3. ĐẶC TẢ CHI TIẾT REQUEST & RESPONSE PAYLOADS MẪU

### 3.1. F06 Semantic AI Compiler: POST `/api/v1/ai/compile-directive`
- **Request Payload:**
```json
{
  "user_command": "Ưu tiên giao đơn hàng Bệnh viện Quận 7 trước 16h30, cấp thêm ngân sách làm thêm giờ tối đa 5 triệu đồng, nếu đường ngập quá 25cm thì cho xe dừng chờ nước rút.",
  "scenario_id": "SCENARIO_Q7_PEAK_FLOOD",
  "actor_role": "ROLE_DISPATCHER"
}
```
- **Response Payload (HTTP 200 OK):**
```json
{
  "status": "SUCCESS",
  "data": {
    "intent": "LOGISTICS_DISPATCH_OVERRIDE",
    "priority_order_ids": ["ORD_MED_HOSP_Q7"],
    "deadline_overrides": [
      {
        "order_id": "ORD_MED_HOSP_Q7",
        "deadline_hour": 16.5
      }
    ],
    "max_allowable_wading_depth_cm": 25.0,
    "overtime_budget_cap_vnd": 5000000,
    "hold_policy_if_flooded": true,
    "guardrails_passed": true,
    "explanation": "Đã ghi nhận ưu tiên đơn y tế Bệnh viện Q7 trước 16:30, trần ngân sách tăng ca 5.000.000 VNĐ và khóa cung đường ngập >25cm."
  },
  "provenance": "USER_OVERRIDE",
  "timestamp": "2026-11-10T16:30:00+07:00"
}
```

### 3.2. F04 Logistics Optimization: POST `/api/v1/optimize/dispatch`
- **Request Payload:**
```json
{
  "scenario_id": "SCENARIO_Q7_PEAK_FLOOD",
  "dataset_version_id": "DS_VER_20261110_01",
  "rainfall_accum_3h_mm": 85.0,
  "peak_tide_level_m": 1.68,
  "mitigation_budget_cap_vnd": 10000000,
  "overtime_wage_per_worker_hour": 100000
}
```
- **Response Payload (HTTP 200 OK):**
```json
{
  "status": "SUCCESS",
  "data": {
    "run_id": "RUN_OPT_20261110_9981",
    "solver_status": "OPTIMAL",
    "solve_time_ms": 1420,
    "dispatch_plans": [
      {
        "vehicle_id": "TRUCK_01",
        "strategy": "PRE_DISPATCH",
        "planned_departure": "15:20",
        "route_nodes": ["DEPOT_Q7", "NODE_04", "NODE_12", "CUST_MED_89", "DEPOT_Q7"],
        "max_depth_encountered_cm": 12.0,
        "stall_risk": 0.0
      },
      {
        "vehicle_id": "TRUCK_02",
        "strategy": "HOLD_AND_WAIT",
        "planned_departure": "18:45",
        "route_nodes": ["DEPOT_Q7", "NODE_01", "CUST_RETAIL_14", "DEPOT_Q7"],
        "max_depth_encountered_cm": 14.5,
        "stall_risk": 0.0
      }
    ],
    "financial_impact_ledger": {
      "baseline_teel_vnd": 186200000,
      "optimized_teel_vnd": 34400000,
      "gross_avoided_loss_vnd": 151800000,
      "total_mitigation_cost_vnd": 1715000,
      "net_economic_benefit_vnd": 150085000,
      "roi_multiplier": "88.5x",
      "gross_savings_rate_percent": 81.5,
      "net_savings_rate_percent": 80.6
    }
  },
  "provenance": "DERIVED_OPTIMIZED",
  "timestamp": "2026-11-10T16:31:00+07:00"
}
```

### 3.3. F08 Human-in-the-Loop Approval: POST `/api/v1/optimize/approve`
- **Request Payload:**
```json
{
  "run_id": "RUN_OPT_20261110_9981",
  "approver_user_id": "DISPATCHER_LEAD_01",
  "action": "APPROVE",
  "approval_notes": "Đã kiểm tra lộ trình né ngập đường Huỳnh Tấn Phát; đồng ý lệnh xuất bến sớm lúc 15:20."
}
```
- **Response Payload (HTTP 200 OK):**
```json
{
  "status": "SUCCESS",
  "data": {
    "audit_log_id": "AUDIT_20261110_4412",
    "run_id": "RUN_OPT_20261110_9981",
    "approval_status": "APPROVED",
    "execution_dispatched": true,
    "timestamp": "2026-11-10T16:32:00+07:00"
  },
  "provenance": "AUDITED_DECISION"
}
```

---

## 4. GIAO THỨC WEBSOCKET TRUYỀN PHÁT THỜI GIAN THỰC (`/ws/live-stream`)

Endpoint `/ws/live-stream` duy trì kết nối hai chiều độ trễ $< 50\text{ms}$ giữa Server và Dashboard client:
```json
// Event: FLOOD_LEVEL_UPDATE
{
  "event_type": "FLOOD_LEVEL_UPDATE",
  "payload": {
    "segment_id": "ROAD_HUYNH_TAN_PHAT_Q7",
    "depth_cm": 38.5,
    "severity": "RED_CRITICAL",
    "water_level_m": 1.68
  }
}

// Event: RESCUE_DISPATCHED
{
  "event_type": "RESCUE_DISPATCHED",
  "payload": {
    "station_name": "Trạm Cứu hộ Tân Thuận",
    "destination_lat": 10.7321,
    "destination_lng": 106.7289,
    "eta_minutes": 14,
    "equipment": "01 Xe cẩu sàn trượt gầm cao"
  }
}
```
