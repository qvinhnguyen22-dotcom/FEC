# KIẾN TRÚC TỔNG THỂ HỆ THỐNG FEC 2.1 (SYSTEM ARCHITECTURE SPECIFICATION)

**Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
**Tài liệu tham chiếu:** `FEC_MASTER_SPECIFICATION_FINAL.docx` & `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx`  
**Phiên bản kiến trúc:** 2.1.0-DESIGN  
**Trạng thái:** **LOCKED & VERIFIED (ĐÃ PHÊ DUYỆT)**  

---

## 1. TỔNG QUAN KIẾN TRÚC HỆ THỐNG

FLOOD ECONOMIC COMMANDER (FEC 2.1) là một hệ thống hỗ trợ ra quyết định thông minh (Cyber-Physical Decision Support System). Kiến trúc của FEC 2.1 được thiết kế theo mô hình **Hướng Sự Kiện Đa Tầng (Event-Driven Layered Architecture)** với nguyên tắc **phân tách độc lập ba lớp công nghệ (Tri-Level Decoupling)**:
- **Tầng Dự báo (Predictive):** LightGBM / Baseline Hydrostatic Provider ước tính độ sâu ngập động (cm) theo chuỗi thời gian.
- **Tầng Ngữ nghĩa (Semantic AI):** LLM Tool Calling (Gemini Flash) với Local Regex Fallback biên dịch khẩu lệnh tiếng Việt thành ràng buộc toán học JSON.
- **Tầng Tối ưu hóa (Prescriptive Operations Research):** Google OR-Tools giải quyết bài toán định tuyến đội xe né ngập (VRPTW-F) và bài toán quy hoạch nguyên phân bổ máy bơm kho bãi (MILP EROE).

---

## 2. SƠ ĐỒ KIẾN TRÚC C4 MODEL

### 2.1. System Context Diagram (C4 Level 1)
```
+-----------------------------------------------------------------------------------------+
|                                SYSTEM CONTEXT (C4 LEVEL 1)                              |
+-----------------------------------------------------------------------------------------+
|                                                                                         |
|   [NGƯỜI DÙNG: CFO / ĐIỀU PHỐI VIÊN / QUẢN LÝ KHO / CỨU HỘ / QUẢN TRỊ VIÊN]             |
|                                   │                                                     |
|                    HTTPS / WSS / REST API / Chat Tiếng Việt                             |
|                                   ▼                                                     |
|   +---------------------------------------------------------------------------------+   |
|   |                 FLOOD ECONOMIC COMMANDER (FEC 2.1 SYSTEM)                       |   |
|   |  - F01. Data Center: Quản trị & kiểm định dữ liệu Excel 7-sheet                 |   |
|   |  - F02. Flood Intelligence: Dự báo độ sâu ngập Nowcasting                       |   |
|   |  - F03. Economic Loss Engine: Lượng hóa tổn thất TEEL & Lợi ích NEB             |   |
|   |  - F04. Logistics Optimization: Định tuyến xe né ngập VRPTW-F                   |   |
|   |  - F05. Warehouse & Resource Response: Phân bổ máy bơm MILP & Hold & Protect    |   |
|   |  - F06. Semantic AI Compiler: Trợ lý AI biên dịch khẩu lệnh                     |   |
|   |  - F07. Scenario Builder: Mô phỏng kịch bản What-If                             |   |
|   |  - F08. Economic Command Dashboard: Trung tâm chỉ huy dòng tiền & bản đồ GIS   |   |
|   +---------------------------------------------------------------------------------+   |
|          │                                   │                                │         |
|          ▼                                   ▼                                ▼         |
|   [DỮ LIỆU KHÍ TƯỢNG THỦY VĂN]       [HỆ THỐNG DOANH NGHIỆP]         [BẢN ĐỒ & TILE SERVER]     |
|   - Trạm triều Phú An, Nhà Bè        - Hồ sơ đội xe tải thương mại   - OpenStreetMap / CartoDB  |
|   - Trạm mưa radar Tân Sơn Hòa       - Danh mục đơn hàng & SLA       - Lớp GeoJSON hạ tầng TP.HCM|
|   - Mô hình số cao độ tự nhiên DEM   - Giá trị hàng tồn kho bãi                                 |
+-----------------------------------------------------------------------------------------+
```

### 2.2. Container Architecture Diagram (C4 Level 2)
```
+-----------------------------------------------------------------------------------------+
|                           CONTAINER ARCHITECTURE (C4 LEVEL 2)                           |
+-----------------------------------------------------------------------------------------+
|                                                                                         |
|  +-------------------------------------+      +-------------------------------------+   |
|  |   CLIENT CONTAINER: React 18 / Vite |      |    API GATEWAY: FastAPI (Async)     |   |
|  |   - Tailwind CSS / Dark Mode Theme  | ===> |    - Pydantic v2 Serialization      |   |
|  |   - MapLibre GL JS Vector Maps      |      |    - JWT Authentication / RBAC      |   |
|  |   - WebSocket Client (Port 3000)    |      |    - CORS & Timing Middleware       |   |
|  +-------------------------------------+      +-------------------------------------+   |
|                                                                  │                      |
|         ┌────────────────────────────────────────────────────────┼────────────────┐     |
|         ▼                                                        ▼                ▼     |
|  +--------------------+   +--------------------+   +------------------------------+     |
|  |  ML NOWCASTING     |   |  OR-TOOLS SOLVER   |   |   SEMANTIC AI COMPILER       |     |
|  |  - BaselineProvider|   |  - VRPTW (pywrapcp)|   |   - Google Gemini 1.5 Flash  |     |
|  |  - LightGBM Card   |   |  - MILP (pywraplp) |   |   - Local Regex Fallback     |     |
|  |  - Spatial Feature |   |  - Hold & Protect  |   |   - Safety Guardrails        |     |
|  +--------------------+   +--------------------+   +------------------------------+     |
|         │                           │                            │                      |
|         └───────────────────────────┼────────────────────────────┘                      |
|                                     ▼                                                   |
|  +-----------------------------------------------------------------------------------+  |
|  |   PERSISTENCE CONTAINER: PostgreSQL 16 + PostGIS / SQLite 3.40+ (SQLAlchemy 2.0)   |  |
|  |   - 16 Relational Tables, Spatial GiST Indexes, Append-only Audit Trail           |  |
|  +-----------------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------------+
```

---

## 3. THIẾT KẾ CHI TIẾT TỪNG PHÂN TẦNG KỸ THUẬT

### 3.1. Frontend Architecture (React 18 + Vite)
- **Framework & Build Tool:** React 18 + Vite (SPA) sử dụng TypeScript, nạp nhanh, zero server-side latency, tương thích 100% với môi trường container hoặc static hosting (Vercel / Cloudflare Pages).
- **Styling:** Tailwind CSS v3 với bảng màu **Dark Mode Default** chuyên dụng cho trung tâm chỉ huy cứu hộ:
  - Nền chính: Slate 900 (`#0F172A`), Vùng điều khiển: Slate 800 (`#1E293B`).
  - Màu tín hiệu quốc tế: Xanh neon Emerald (`#10B981` - An toàn / Tiết kiệm ròng), Vàng hổ phách Amber (`#F59E0B` - Cảnh báo triều), Cam rực Orange (`#F97316` - Nguy hiểm), Đỏ thẫm Crimson (`#EF4444` - Thủy kích).
- **Bản đồ GIS Không gian:** MapLibre GL JS kết nối nền bản đồ vector/raster OpenStreetMap & CartoDB Voyager miễn phí (không phụ thuộc token Mapbox trả phí); biểu diễn lớp nhiệt ngập lụt động và vệt xe di chuyển.
- **State Management & Live Updates:**
  - `Zustand`: Quản lý client state (kịch bản hiện tại, bộ lọc thời gian Time-Slider, trạng thái chat).
  - `React Query`: Quản lý server state, cache kết quả API và refetch tự động.
  - `WebSocket Client`: Nhận tín hiệu phát trực tiếp từ backend khi có sự cố khẩn cấp hoặc khi bộ giải OR-Tools hoàn tất tính toán.

### 3.2. Backend Architecture (FastAPI & Clean Modular Monolith)
Backend được tổ chức theo kiến trúc Clean Architecture rõ ràng, độc lập trách nhiệm:
```
backend/
├── app/
│   ├── api/                  # API Controllers (Routers)
│   │   ├── data.py           # F01 Data Center endpoints
│   │   ├── flood.py          # F02 Flood Intelligence endpoints
│   │   ├── economics.py      # F03 Economic Engine endpoints
│   │   ├── dispatch.py       # F04 Logistics Optimization endpoints
│   │   ├── resources.py      # F05 Warehouse & Resource endpoints
│   │   ├── ai.py             # F06 Semantic AI Compiler endpoints
│   │   ├── scenarios.py      # F07 Scenario Builder endpoints
│   │   ├── dashboard.py      # F08 Command Dashboard endpoints
│   │   └── websocket.py      # Real-time event broadcasting
│   ├── core/                 # Cấu hình hệ thống, bảo mật, database session
│   ├── models/               # SQLAlchemy 2.0 ORM Entities (16 bảng)
│   ├── schemas/              # Pydantic v2 Contracts & Serialization
│   └── services/             # Business Logic & Solvers
│       ├── data_center.py    # 4-tier validation & Excel parser
│       ├── flood_provider.py # PredictionProvider abstraction
│       ├── economic_engine.py# TEEL, NEB, Hydro-lock math
│       ├── flood_router.py   # Google OR-Tools VRPTW-F
│       ├── resource_allocator.py # Google OR-Tools MILP EROE
│       ├── semantic_compiler.py  # LLM Tool Calling & Regex Fallback
│       ├── scenario_service.py   # What-If simulator
│       └── dashboard_service.py  # Executive ledger consolidator
└── tests/                    # Pytest test suite (10 Edge Cases)
```

### 3.3. Database Architecture & Dual Database Strategy
- **Chiến lược Cơ sở Dữ liệu Kép (Dual Strategy):**
  - **Môi trường Demo / Local:** Sử dụng SQLite cục bộ với file `fec_local.db` để đảm bảo hệ thống có thể chạy offline 100% trên laptop mà không lo ngại rủi ro rớt mạng Internet khi thuyết trình.
  - **Môi trường Cloud / Production:** Sử dụng PostgreSQL 16 + PostGIS (kết nối Supabase Free Tier) để hỗ trợ các truy vấn không gian phức tạp và GiST spatial indexes.
  - **Tính trong suốt:** Toàn bộ tầng truy cập dữ liệu được bọc qua SQLAlchemy 2.0 ORM, chuyển đổi giữa hai hệ quản trị chỉ bằng cách thay đổi biến môi trường `DATABASE_URL`.

### 3.4. Authentication, Authorization & Human-in-the-Loop
- **Xác thực:** JWT Stateless Bearer Token (thuật toán HS256) chứa `user_id`, `role`, và `exp`.
- **Phân quyền vai trò (RBAC):**
  - `ROLE_CFO`: Xem Executive Dashboard, duyệt phương án có chi phí $> 5.000.000\text{ VNĐ}$, xuất báo cáo tài chính.
  - `ROLE_DISPATCHER`: Quản lý đội xe, chạy bộ giải VRPTW, duyệt phương án điều phối Pre-dispatch / Wait.
  - `ROLE_WH_MGR`: Theo dõi ngập kho, yêu cầu máy bơm di động, xác nhận kê pallet.
  - `ROLE_EMERGENCY`: Tiếp nhận tín hiệu SOS, điều xe cứu hộ sàn trượt gầm cao.
  - `ROLE_ADMIN`: Nạp file Excel tại Data Center, cấu hình tham số hệ thống.
- **Nguyên tắc Giám sát Con người (Human-in-the-Loop):** Hệ thống đóng vai trò là Hệ thống Hỗ trợ Ra Quyết định (Decision Support System). Tuyệt đối không tự động phát lệnh xuất bến nếu chưa có cú nhấp chuột xác nhận của Trưởng ca điều vận. Thao tác phê duyệt được ghi nhật ký bất biến vào bảng `audit_logs`.

---

## 4. TỔ CHỨC CÁC CỖ MÁY CÔNG NGHỆ CỐT LÕI

### 4.1. Cỗ Máy Toán Kinh Tế Vi Mô (Economic Loss Engine - F03)
- Hạch toán độc lập dòng tiền thực tế theo chuẩn kế toán quản trị:
  $$TEEL = C_{\text{logistics}} + C_{\text{inventory}} + C_{\text{opportunity}}$$
  $$\text{Gross Avoided Loss} = TEEL_{\text{baseline}} - TEEL_{\text{optimized}}$$
  $$\text{NEB} = \text{Gross Avoided Loss} - C_{\text{mitigation}}$$
  $$\text{Gross Avoided Loss Rate} = \frac{\text{Gross Avoided Loss}}{TEEL_{\text{baseline}}} \times 100\% = \mathbf{81,5\%}$$
  $$\text{Net Savings Rate} = \frac{\text{NEB}}{TEEL_{\text{baseline}}} \times 100\% = \mathbf{80,6\%}$$
  $$\text{ROI Multiplier} = \frac{\text{Gross Avoided Loss}}{C_{\text{mitigation}}} = \mathbf{88,51\text{x}}$$
- Nguyên tắc chống trừ hai lần: $C_{\text{mitigation}}$ chỉ được trừ một lần duy nhất trong hàm NEB.

### 4.2. Cỗ Máy Tối Ưu Hóa Vận Trù Học (Google OR-Tools - F04 & F05)
- **VRPTW-F Né Ngập (F04):** Sử dụng `ortools.constraint_solver.pywrapcp`. Cung đường ngập $> 15\text{cm}$ bị phạt lũy tiến $100.000\text{ đ/cm}$; cung đường ngập vượt quá `wading_depth` của phương tiện bị khóa hoàn toàn. Áp dụng chiến lược dịch chuyển thời gian: Xuất sớm (Pre-dispatch) hoặc Chờ nước rút (Hold & Wait).
- **MILP EROE Phân Bổ Nguồn Lực Kho (F05):** Sử dụng `ortools.linear_solver.pywraplp` với solver SCIP. Tối đa hóa NEB dưới ràng buộc số máy bơm sẵn có, số công nhân và trần ngân sách can thiệp.
- **Giao thức An toàn Hold & Protect:** Tự động kích hoạt khi bộ giải trả về `INFEASIBLE`: khóa toàn bộ đội xe nhẹ, bảo toàn kho trọng điểm và gửi thông báo Force Majeure miễn phạt SLA.

### 4.3. Cỗ Máy Trợ Lý Ngữ Nghĩa (Semantic AI Compiler - F06)
- **Cơ chế chính:** Google Gemini 1.5 Flash thông qua Tool Calling / Structured Outputs với schema Pydantic chặt chẽ, trích xuất mục tiêu, deadline, ngân sách, giới hạn lội nước.
- **Cơ chế dự phòng cục bộ (Local Fallback):** Regex-based intent & entity parser nội bộ, đảm bảo hệ thống phản hồi $< 200\text{ms}$ khi offline không có kết nối internet.
- **Safety Guardrails:** Chặn các câu lệnh vượt quá ngân sách cho phép hoặc deadline không tưởng; yêu cầu người dùng xác nhận trước khi nạp solver.

---

## 5. THỰC THI KIẾN TRÚC ML-READY

Hệ thống thiết kế một lớp trừu tượng hóa nhà cung cấp dự báo (Prediction Provider Abstraction):
- Interface chuẩn: `PredictionProvider` với phương thức `predict_flood_depth(segment_ids, horizon_min, dynamic_streams)`.
- Triển khai MVP:
  1. `BaselineHydrostaticProvider`: Mô hình thủy lực quy tắc $Depth = \max(0, Tide - DEM)$ dựa trên trạm triều Phú An.
  2. `SyntheticFixtureProvider`: Nạp dữ liệu chuỗi thời gian ngập lịch sử ngày 20/10/2023 có gắn nhãn `[SYNTHETIC_LABEL]`.
- Điểm mở rộng ML thật: `LightGBMModelProvider` được chuẩn bị sẵn cấu trúc vector đặc trưng đầu vào (DEM, khoảng cách sông, mưa tích lũy 1h/3h/6h, mực nước triều, lag depth) để cắm mô hình thật khi có dữ liệu cảm biến đo sâu tự động.
