# FLOOD ECONOMIC COMMANDER (FEC 2.1)
> **Cyber-Physical Decision Support System for Urban Logistics & Climate Adaptation**  
> *"Biến dữ liệu ngập lụt thành quyết định kinh tế!"*

[![Python](https://img.shields.io/badge/Python-3.12.7-3776AB.svg?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Google OR-Tools](https://img.shields.io/badge/OR--Tools-9.11+-FF6F00.svg?style=flat&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![Tests](https://img.shields.io/badge/Tests-110%20PASS-brightgreen.svg?style=flat)](tests/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg?style=flat&logo=docker&logoColor=white)](Dockerfile)

---

## 1. Giới Thiệu & Bài Toán Giải Quyết

Khi triều cường đạt đỉnh hoặc mưa cực đoan kết hợp xả lũ, doanh nghiệp logistics và bán lẻ đối mặt với khủng hoảng kép:
1. **Xe giao hàng bị chết máy / thủy kích:** Chi phí cứu hộ, đại tu động cơ từ 35 - 80 triệu VNĐ/xe; đình trệ chuỗi cung ứng.
2. **Kho bãi bị nước tràn ngập:** Hàng hóa lưu kho tại tầng thấp bị ướt, hư hỏng hàng trăm triệu VNĐ; vi phạm cam kết SLA giao nhận.

**FLOOD ECONOMIC COMMANDER (FEC 2.1)** là giải pháp chuyển đổi từ **cảnh báo thời tiết thụ động** sang **điều hành kinh tế vi mô chủ động**:
- **Dự báo ngập động Nowcasting (F02):** Ước tính độ sâu ngập (cm) và mức suy giảm vận tốc theo 5 mốc thời gian (+30m, +60m, +90m đỉnh triều, +120m, +180m).
- **Lượng hóa tổn thất kinh tế vi mô (F03):** Đo lường chuẩn xác Tổng tổn thất kỳ vọng **TEEL** (Total Expected Economic Loss), Tổn thất phòng ngừa **Avoided Loss**, Chi phí can thiệp **Mitigation Cost**, Lợi ích ròng **NEB** (Net Economic Benefit), và Hệ số hoàn vốn **ROI Multiplier**.
- **Định tuyến né ngập VRPTW-F (F04):** Tối ưu hóa lộ trình xe tải né ngập, phân bổ khung giờ tránh đỉnh triều, kích hoạt giao thức **Hold & Protect** khi toàn tuyến bị chia cắt.
- **Phân bổ máy bơm kho bãi MILP (F05):** Giải thuật quy hoạch nguyên SCIP tối đa hóa NEB bảo vệ kho xung yếu.
- **Trợ lý AI khẩu lệnh tiếng Việt (F06):** Biên dịch chỉ thị tự nhiên thành ràng buộc toán học có kiểm duyệt an toàn (Safety Guardrails).
- **Mô phỏng kịch bản What-If Sandbox (F07):** Cho phép người dùng điều chỉnh mưa, triều, trần ngân sách và so sánh ma trận kịch bản đối chuẩn.
- **Bảng chỉ huy & Quản trị phê duyệt (F08):** Giao diện Dark Mode tương tác toàn diện tại `/dashboard` kèm quy trình duyệt Human-in-the-Loop, nhật ký kiểm toán bất biến `audit_logs`, và xuất báo cáo CSV/HTML in ấn chuyên nghiệp.

---

## 2. Công Nghệ Cốt Lõi (Tech Stack)

| Thành phần | Công nghệ lựa chọn | Mục đích sử dụng |
|---|---|---|
| **Ngôn ngữ** | Python 3.12.7 | Xử lý dữ liệu, giải thuật vận trù học & API |
| **API Framework** | FastAPI + Uvicorn | RESTful API async, tự động sinh OpenAPI Swagger Docs |
| **Data Validation** | Pydantic v2 | Xác thực kiểu dữ liệu chặt chẽ, data contracts |
| **Database ORM** | SQLAlchemy 2.0 | Ánh xạ 17 thực thể quan hệ, hỗ trợ SQLite & PostgreSQL/PostGIS |
| **Optimization Solver** | Google OR-Tools 9.11+ | VRPTW Routing Solver & SCIP Mixed-Integer Linear Programming |
| **Nowcasting Engine** | LightGBM Stub / Hydrostatic DEM | ML-Ready Provider Interface 3 cấp phân tầng |
| **AI NLP Compiler** | Google Gemini 1.5 Flash + Regex | Phân tích cú pháp chỉ thị tiếng Việt tự nhiên |
| **Frontend UI** | HTML5 / CSS3 (Tailwind) / Leaflet GIS / Chart.js | Giao diện Dark Mode tương tác trực tiếp, bản đồ vector và time-slider |
| **Đóng gói container** | Docker & Docker Compose | Đóng gói một lệnh triển khai đám mây 0 đồng |

---

## 3. Khởi Chạy Nhanh (Quick Start)

### Cách 1: Chạy Môi Trường Python Cục Bộ

```powershell
# 1. Clone repository & di chuyển vào thư mục dự án
cd C:\FEC_PROJECT

# 2. Kích hoạt môi trường ảo Python
.\.venv\Scripts\Activate.ps1

# 3. Khởi tạo cơ sở dữ liệu và nạp dữ liệu demo Quận 7 (Idempotent seed)
python -c "from app.db.seed import seed_demo_data; seed_demo_data()"

# 4. Khởi chạy máy chủ FastAPI Backend & Web UI
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Truy cập hệ thống trên trình duyệt:
- **Bảng Chỉ Huy Điều Hành (Command Dashboard):** [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
- **Trung Tâm Dữ Liệu (Data Center Wizard):** [http://localhost:8000/datacenter](http://localhost:8000/datacenter)
- **Bản Đồ Ngập GIS Tác Chiến (Flood Map):** [http://localhost:8000/flood-map](http://localhost:8000/flood-map)
- **Tài Liệu Swagger API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check API:** [http://localhost:8000/health](http://localhost:8000/health)

### Cách 2: Triển Khai Bằng Docker Compose (Đám Mây 0 Đồng)

```bash
# Xây dựng và khởi chạy container
docker compose up -d --build

# Xem log hoạt động
docker compose logs -f fec-api
```

---

## 4. Tài Khoản Demo Phân Quyền (RBAC)

Hệ thống cài đặt sẵn 5 tài khoản mẫu đại diện cho 5 vai trò vận hành:

| Tên Đăng Nhập | Mật Khẩu | Vai Trò (Role) | Quyền Hạn Nghiệp Vụ |
|---|---|---|---|
| `admin` | `Admin@2026` | `ROLE_ADMIN` | Toàn quyền quản trị hệ thống, người dùng, cấu hình |
| `dispatcher_q7` | `Dispatcher@2026` | `ROLE_DISPATCHER` | Điều phối đội xe, chạy OR-Tools, phê duyệt phương án |
| `cfo_lead` | `Cfo@2026` | `ROLE_CFO` | Xem sổ cái kinh tế, điều chỉnh ngân sách, phê duyệt chi phí |
| `wh_mgr_q7` | `Warehouse@2026` | `ROLE_WH_MGR` | Giám sát kho Huỳnh Tấn Phát, tiếp nhận máy bơm |
| `emergency_op` | `Emergency@2026` | `ROLE_EMERGENCY` | Kích hoạt giao thức phòng vệ khẩn cấp Hold & Protect |

---

## 5. Kịch Bản Thao Diễn End-to-End (15 Bước)

Quy trình điều hành khép kín chuẩn hóa được kiểm định tự động:
1. **Kiểm tra sức khỏe hệ thống:** `GET /health` xác nhận cơ sở dữ liệu kết nối.
2. **Đăng nhập:** `POST /api/v1/auth/login` cấp Bearer Token.
3. **Chọn Dataset:** Chọn bộ dữ liệu lịch sử Quận 7 (`DSV_Q7_HISTORICAL_OCT2023`).
4. **Kiểm định chất lượng 4 tầng:** Xem báo cáo profiling và tỷ lệ đạt chuẩn.
5. **Hiển thị rủi ro ngập Nowcasting:** Quan sát 4 cấp rủi ro (Xanh/Vàng/Cam/Đỏ) theo khung giờ +30m..+180m trên bản đồ Leaflet.
6. **Kiểm tra an toàn lội nước đội xe:** Đánh giá an toàn xe tải nhẹ với mực nước 38cm (`REROUTE_MANDATORY` / `HOLD_AND_PROTECT`).
7. **Xem thiệt hại Baseline:** Tổn thất dự báo thụ động 186.2 triệu VNĐ.
8. **Nhập chỉ thị AI tiếng Việt:** *"Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, không vượt ngân sách 20 triệu."*
9. **Biên dịch & kiểm duyệt an toàn:** Trích xuất ý định, ràng buộc ngân sách và thời gian.
10. **Chạy tối ưu hóa OR-Tools:** VRPTW-F né ngập + MILP phân bổ máy bơm kho bãi.
11. **Tính lại hiệu quả kinh tế:** Tổn thất tối ưu giảm xuống 34.4 triệu VNĐ; Phòng ngừa 151.8 triệu VNĐ; ROI đạt 88.5x.
12. **Mô phỏng What-If:** Điều chỉnh thanh trượt triều 1.75m, so sánh ma trận đa kịch bản.
13. **Phê duyệt phương án:** Chỉ huy trưởng bấm duyệt kế hoạch (`PENDING_APPROVAL` -> `APPROVED` -> `EXECUTED`).
14. **Tra cứu nhật ký kiểm toán:** Truy vết lịch sử hành vi bất biến trong bảng `audit_logs`.
15. **Xuất báo cáo đa định dạng:** Tải file CSV điều vận, CSV sổ cái kinh tế, và Báo cáo điều hành Executive HTML in ấn.

---

## 6. Kết Quả Kiểm Thử Toàn Diện (110 Tests PASS)

```text
======================== 110 passed, 65 warnings in 75.32s ========================
- test_api_foundation.py:            17/17 PASSED
- test_auth.py:                       4/4  PASSED
- test_database.py:                  11/11 PASSED
- test_data_center.py:               10/10 PASSED
- test_flood_intelligence.py:        12/12 PASSED
- test_fleet.py:                      5/5  PASSED
- test_orders.py:                     4/4  PASSED
- test_economic_engine.py:           12/12 PASSED
- test_optimization.py:              10/10 PASSED
- test_ai_compiler.py:                8/8  PASSED
- test_scenarios.py:                  7/7  PASSED
- test_governance_and_dashboard.py:   9/9  PASSED
- test_edge_cases.py (10 Cases):     10/10 PASSED
- test_end_to_end_acceptance.py:      1/1  PASSED
- test_performance.py:                1/1  PASSED
```

Chạy toàn bộ test suite bằng lệnh:
```powershell
pytest -v
```

---

## 7. Cấu Trúc Thư Mục Dự Án

```text
FEC_PROJECT/
├── app/
│   ├── api/                     # REST API Routers (v1)
│   │   ├── v1/                  # Endpoints: auth, data_center, flood, fleet, orders, economics, optimization, ai, scenarios, governance, reports
│   │   ├── dependencies.py      # Dependency injection & RBAC role guards
│   │   └── router.py            # Central router hub
│   ├── core/                    # Security, database connection, exceptions, logging
│   ├── db/                      # Seed scripts (seed.py idempotent)
│   ├── models/                  # SQLAlchemy 2.0 ORM Schema (17 entities)
│   ├── repositories/            # Data access layer
│   ├── schemas/                 # Pydantic v2 data models & validation
│   ├── services/                # Business logic engines:
│   │   ├── ai_compiler/         # Gemini LLM Tool Calling & Deterministic Regex Fallback
│   │   ├── economic_engine/     # Microeconomic formulas (TEEL, NEB, ROI, Avoided Loss)
│   │   ├── flood_intelligence/  # Nowcasting prediction manager & fallback providers
│   │   ├── optimization/        # OR-Tools VRPTW-F routing solver & SCIP MILP allocator
│   │   ├── data_profiler.py     # Ingestion & 4-tier data quality validation
│   │   ├── governance_service.py# Approvals lifecycle & audit logging
│   │   └── reporting_service.py # CSV & Printable HTML report streaming
│   ├── templates/               # Web UI (dashboard.html, datacenter.html, flood_map.html)
│   └── main.py                  # FastAPI application entrypoint
├── docs/                        # Architecture, database schema, API design, ML guide
├── ml_registry/                 # Model cards & ML-ready metadata
├── sample_data/                 # District 7 benchmark template files (7-sheet Excel)
├── tests/                       # Pytest test suite (110 automated tests)
├── Dockerfile                   # Production Docker container
├── docker-compose.yml           # Zero-cost cloud deployment compose
└── requirements.txt             # Python dependencies list
```

---

## 8. Bản Quyền & Giấy Phép
Dự án được phát triển theo đặc tả kỹ thuật **FEC 2.1 Master Specification** và **AI Implementation Blueprint**.
Mọi quyền sở hữu trí tuệ thuộc về nhóm phát triển FLOOD ECONOMIC COMMANDER (FEC).
