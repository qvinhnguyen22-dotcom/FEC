# BÁO CÁO KHẢO SÁT DỰ ÁN & KIỂM TOÁN CODEBASE (PROJECT AUDIT REPORT)
**Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
**Giai đoạn:** Phase 0 – Project Discovery & Codebase Audit  
**Ngày thực hiện:** 10/11/2026  
**Chịu trách nhiệm:** AI Software Architect & Lead Engineer  

---

## I. TỔNG QUAN KHẢO SÁT HỒ SƠ TÀI LIỆU NỀN TẢNG

Hồ sơ tài liệu nền tảng gồm 2 văn kiện kỹ thuật tối cao tại `C:\FEC_PROJECT`:
1. `FEC_MASTER_SPECIFICATION_FINAL.docx` (SSOT - Nguồn Chân lý Duy nhất, 94.1 KB, 14.066 từ, 37 bảng).
2. `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx` (Hợp đồng Kỹ thuật Triển khai, 60.1 KB, 5.398 từ, 21 bảng).

### 1. Mục tiêu và Định vị Sản phẩm
- **Bản chất hệ thống:** Hệ thống hỗ trợ ra quyết định thông minh (Cyber-Physical Decision Support System) kết hợp dữ liệu khí tượng thủy văn thời gian thực (mưa, triều, cao độ DEM), mô hình lượng hóa tổn thất kinh tế dòng tiền vi mô (TEEL/NEB), và thuật toán vận trù học quy mô lớn (Google OR-Tools VRPTW-F & MILP EROE).
- **Mục tiêu định lượng MVP:**
  - Giảm thiểu $\ge 75\%$ tổn thất kinh tế kỳ vọng (TEEL reduction).
  - Bảo vệ tuyệt đối phương tiện vận tải: $0\%$ xe bị thủy kích chết máy.
  - Giảm thiểu $\ge 80\%$ đơn hàng trễ hạn SLA.
  - Thời gian giải bài toán tối ưu OR-Tools $< 5.0\text{s}$.
  - Thời gian phản hồi trợ lý AI Semantic Compiler $< 2.0\text{s}$.
  - Tỷ lệ dữ liệu sạch nạp qua Data Center $\ge 90\%$.

### 2. Kiến trúc Hệ thống 5 Phân Tầng (Event-Driven C4 Level 2)
1. **Client Tier:** React 18 + Vite, Tailwind CSS, MapLibre GL JS (Dark Mode #0F172A), WebSocket client.
2. **API & Orchestration Tier:** FastAPI (Python 3.12 async), Pydantic v2 schemas, Redis cache, JWT RBAC middleware.
3. **Intelligence Tier:** Predictive ML (LightGBM Nowcasting time-series) và Semantic AI Compiler (LLM Tool Calling / Structured JSON mode).
4. **Optimization Tier:** Google OR-Tools 9.8+ (`pywrapcp` giải VRPTW-F và `pywraplp` giải MILP SCIP/CBC).
5. **Persistence Tier:** SQLAlchemy 2.0 quản lý lược đồ kép: SQLite (cho demo offline/local) và PostgreSQL 16 + PostGIS (cho cloud staging/production), Append-only Audit Trail.

### 3. Chuẩn Hóa Tám (08) Phân Hệ Chức Năng (Subsystems)
- **F01. Data Center:** Tiếp nhận file Excel/CSV 7-sheet, nhận diện cấu trúc, kiểm định 4 tầng (Schema, Temporal, Spatial, Value Range), lưu Dataset Version bất biến với Checksum SHA-256.
- **F02. Flood Intelligence:** Bản đồ GIS rủi ro ngập, phân tích mưa radar và đỉnh triều Phú An, dự báo độ sâu ngập động (cm) theo bước nhảy 30-180 phút, phân loại 4 cấp rủi ro (Xanh, Vàng, Cam, Đỏ).
- **F03. Economic Loss Engine:** Hạch toán kinh tế vi mô độc lập: tính $TEEL_{\text{base}}$, $TEEL_{\text{opt}}$, Gross Avoided Loss, Mitigation Cost, Net Economic Benefit (NEB), ROI Multiplier, Gross Avoided Loss Rate (81.5%) và Net Savings Rate (80.6%).
- **F04. Logistics Optimization:** Định tuyến né ngập VRPTW-F, xuất bến sớm (Pre-dispatch), chờ nước rút (Hold & Wait), tái định tuyến (Dynamic Rerouting), thực thi ràng buộc cứng cấm xe đi vào vùng vượt quá wading depth.
- **F05. Warehouse & Resource Response:** Đánh giá nguy cơ tràn ngạch kho, quy hoạch nguyên MILP phân bổ máy bơm di động và nhân lực theo BCR biên > 1.0, kích hoạt giao thức phòng vệ cực đoan Hold & Protect khi ngập diện rộng.
- **F06. Semantic AI Compiler:** Khung chat tiếp nhận tiếng Việt tự nhiên, LLM Tool Calling trích xuất thực thể và ràng buộc, Pydantic validation, safety guardrails và yêu cầu xác nhận con người.
- **F07. Scenario Builder:** Sandbox What-If, slider chỉnh lượng mưa (0-200mm), đỉnh triều (1.2-2.0m), ngân sách và đội xe; phân tích độ nhạy và so sánh đa kịch bản đồng thời.
- **F08. Economic Command Dashboard:** Bảng chỉ huy hợp nhất 4 vùng tác chiến, hiển thị thẻ KPI tài chính, thanh trượt thời gian động (Time-Slider 15:00 - 19:00), nút bấm phê duyệt Human-in-the-Loop và xuất báo cáo PDF/CSV.

### 4. Mô Hình Toán Kinh Tế Vi Mô & Kiểm Định Số Học
- Tổng tổn thất kinh tế: $TEEL = C_{\text{logistics}} + C_{\text{inventory}} + C_{\text{opportunity}}$.
- Chi phí logistics: $C_{\text{logistics}} = C_{\text{extra\_fuel}} + C_{\text{SLA\_delay}} + C_{\text{stall\_expected}}$.
- Xác suất thủy kích $P(\text{stall})$ theo hàm bước nhảy 4 đoạn: $\le 20\text{cm} (0.0)$, $20-30\text{cm} (0.15)$, $30-40\text{cm} (0.85)$, $>40\text{cm} (1.0)$. Chi phí đại tu bình quân $35.000.000\text{ VNĐ/xe}$.
- Đường cong tổn thất kho bãi Depth-Damage Curve: $\le 15\text{cm} (0\%)$, $15-30\text{cm} (25\%)$, $30-45\text{cm} (75\%)$, $>45\text{cm} (100\%)$.
- Kiểm toán số học kịch bản Quận 7 (20/10/2023):
  - $TEEL_{\text{base}} = 186.200.000\text{ VNĐ}$ | $TEEL_{\text{opt}} = 34.400.000\text{ VNĐ}$.
  - $\text{Gross Avoided Loss} = 151.800.000\text{ VNĐ}$.
  - $C_{\text{mitigation}} = 1.715.000\text{ VNĐ}$.
  - $\text{NEB} = 150.085.000\text{ VNĐ}$.
  - $\text{Gross Avoided Loss Rate} = 81,525\% \approx \mathbf{81,5\%}$.
  - $\text{Net Savings Rate} = 80,604\% \approx \mathbf{80,6\%}$.
  - $\text{ROI Multiplier} = \mathbf{88,51\text{x}}$.

### 5. Nguyên Tắc Kiến Trúc ML-Ready
- MVP không yêu cầu huấn luyện mô hình ML thật; sử dụng bộ dữ liệu tổng hợp có nhãn chuẩn mực (`[SYNTHETIC]`, `[SYNTHETIC_LABEL]`).
- Thiết kế trừu tượng hóa giao diện dự báo: `PredictionProvider` interface với triển khai `BaselineHydrostaticProvider` ($Depth = \max(0, Tide - DEM)$) và `SyntheticFixtureProvider`.
- Chuẩn bị đầy đủ schema đặc trưng (Feature vector: DEM, Dist_to_River, Rain_1h/3h/6h, Tide_Level, Lag_depth) sẵn sàng cắm LightGBM thật mà không thay đổi bất kỳ dòng mã nào của bộ giải tối ưu hay API.

---

## II. KẾT QUẢ KIỂM TOÁN CODEBASE & MÔI TRƯỜNG THỰC TẾ

### 1. Hiện trạng Codebase trong `C:\FEC_PROJECT`
- **Mã nguồn ứng dụng:** **0% IMPLEMENTED** (Chưa có source code Python hoặc JavaScript/TypeScript nào).
- **Cấu trúc thư mục hiện có:**
  - `FEC_MASTER_SPECIFICATION_FINAL.docx` (94.1 KB)
  - `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx` (60.1 KB)
  - `docs/project-control/` (5 tệp tin quản trị dự án đã khởi tạo).
- **Hệ thống quản lý phiên bản:** Thư mục `C:\FEC_PROJECT` chưa khởi tạo Git repository (`.git` = False).

### 2. Kiểm toán Môi trường Thực thi (Runtime & Tooling)
- **Python Runtime:** Python `3.12.7` (64-bit AMD64 trên Windows).
- **Node.js Runtime:** Node.js `v24.19.0`, npm `11.17.0` (Sẵn sàng khởi tạo React 18 / Vite).
- **Git Version:** Git `2.55.0.windows.4`.
- **Thư viện Python đã có sẵn:**
  - `fastapi`: 0.110.0
  - `uvicorn`: 0.54.0
  - `pydantic`: 2.12.5 (Pydantic v2 chuẩn hóa)
  - `sqlalchemy`: 2.0.28 (SQLAlchemy 2.0 chuẩn hóa)
  - `openpyxl`: 3.1.5
  - `pandas`: 3.0.6
  - `python-docx`: 1.2.0
- **Thư viện Python còn thiếu (cần cài đặt ở Phase thiết lập môi trường):**
  - `ortools` (Google OR-Tools cho VRPTW và MILP).
  - `lightgbm`, `geopandas`, `shapely`, `alembic`, `pytest`.

---

## III. BẢNG ĐỐI CHIẾU YÊU CẦU (REQUIREMENT MAPPING)

| Mã Yêu Cầu | Tên Yêu Cầu Chức Năng | Phân Hệ | Trạng Thái Codebase Hiện Tại | Khối Lượng Công Việc Còn Thiếu (Missing Work) | Mức Ưu Tiên |
|---|---|---|---|---|---|
| **REQ-01** | Upload & Kiểm định file Excel 7-sheet | F01. Data Center | `NOT IMPLEMENTED` | Xây dựng Excel parser (openpyxl), bộ kiểm định 4 tầng, schema registry, dataset versioning. | **CAO (P1)** |
| **REQ-02** | Dự báo độ sâu ngập động (Nowcasting) | F02. Flood Intelligence | `NOT IMPLEMENTED` | Xây dựng `PredictionProvider` abstraction, rule-based hydrostatic provider, fixture provider. | **CAO (P1)** |
| **REQ-03** | Lượng hóa tổn thất TEEL & Lợi ích ròng NEB | F03. Economic Engine | `NOT IMPLEMENTED` | Cài đặt các hàm toán kinh tế: fuel, SLA penalty, hydro-lock $P(\text{stall})$, Depth-Damage curve. | **TỐI CAO (P0)** |
| **REQ-04** | Định tuyến né ngập VRPTW-F (Google OR-Tools) | F04. Logistics Optimization | `NOT IMPLEMENTED` | Cài đặt `ortools`, xây dựng arc cost callback, flood penalty, wading depth hard limit, time-shifting. | **TỐI CAO (P0)** |
| **REQ-05** | Phân bổ máy bơm kho bãi MILP EROE | F05. Resource Response | `NOT IMPLEMENTED` | Cài đặt `pywraplp` SCIP solver, lập mô hình tối đa hóa NEB, ràng buộc máy bơm và ngân sách. | **CAO (P1)** |
| **REQ-06** | Phòng vệ khẩn cấp cực đoan Hold & Protect | F04 & F05 | `NOT IMPLEMENTED` | Bắt trạng thái `INFEASIBLE` của solver, tự động khóa xe, dồn bơm bảo vệ kho, phát lệnh bất khả kháng. | **CAO (P1)** |
| **REQ-07** | Biên dịch khẩu lệnh tiếng Việt qua AI Tool Calling | F06. Semantic AI Compiler | `NOT IMPLEMENTED` | Tích hợp Google Gemini Flash client, prompt template tiếng Việt, local regex fallback parser. | **TRUNG BÌNH (P2)** |
| **REQ-08** | Môi trường Sandbox What-If Scenario Builder | F07. Scenario Builder | `NOT IMPLEMENTED` | Bộ quản lý kịch bản, clone dataset, áp dụng tham số override (mưa, triều, ngân sách, đội xe). | **TRUNG BÌNH (P2)** |
| **REQ-09** | Giao diện Executive Command Dashboard | F08. Command Dashboard | `NOT IMPLEMENTED` | Khởi tạo React 18 + Vite, MapLibre GL JS, Time-Slider widget, KPI cards, waterfall chart. | **CAO (P1)** |
| **REQ-10** | Cơ chế phê duyệt Human-in-the-Loop & Audit Log | F08 & Security | `NOT IMPLEMENTED` | API endpoint phê duyệt, ghi nhật ký kiểm toán append-only vào bảng `audit_logs`. | **CAO (P1)** |
| **REQ-11** | Bảo vệ dữ liệu cá nhân (Nghị định 13/2023) | Governance & Schema | `NOT IMPLEMENTED` | Ẩn danh hóa/giả danh hóa PII trong Pydantic schemas và SQLite/PostgreSQL DDL. | **TỐI CAO (P0)** |
| **REQ-12** | Bộ kiểm thử tự động (Unit, Integration, Edge Cases) | QA / QC Suite | `NOT IMPLEMENTED` | Viết bộ kiểm thử Pytest bao phủ 10 Edge Cases và kiểm tra toàn vẹn công thức kinh tế. | **CAO (P1)** |

---

## IV. BẢN ĐỒ PHỤ THUỘC (DEPENDENCY MAPPING) & THỨ TỰ TRIỂN KHAI ĐỀ XUẤT

### 1. Sơ Đồ Phụ Thuộc Giữa Các Phân Hệ (Module Dependency Graph)
```
       [Foundation & Core Contracts: Pydantic Schemas + DB Entities]
                                    |
          +-------------------------+-------------------------+
          |                                                   |
          v                                                   v
[F03. Economic Loss Engine]                       [F02. Flood Intelligence]
(Toán kinh tế vi mô độc lập)                      (Baseline Hydrostatic Provider)
          |                                                   |
          +-------------------------+-------------------------+
                                    |
                                    v
     +-------------------------------------------------------------+
     |   [F04. Logistics Optimization]  &  [F05. Resource Response]|
     |      (Google OR-Tools VRPTW-F)       (Google OR-Tools MILP) |
     |      (Chiến lược Pre-dispatch)       (Giao thức Hold&Protect|
     +-------------------------------------------------------------+
                                    |
          +-------------------------+-------------------------+
          |                                                   |
          v                                                   v
[F01. Data Center Service]                       [F07. Scenario Builder]
(Excel 7-sheet & Data Quality)                   (Mô phỏng kịch bản What-If)
          |                                                   |
          +-------------------------+-------------------------+
                                    |
                                    v
                       [F06. Semantic AI Compiler]
                       (LLM Tool Calling & Fallback)
                                    |
                                    v
                    [F08. Command Dashboard Backend]
                    (WebSocket, Ledger & Audit Trail)
                                    |
                                    v
                    [Frontend: React 18 + MapLibre GL]
                    (Mission Control Dark Mode Dashboard)
```

### 2. Đề Xuất Thứ Tự Triển Khai Tuần Tự (Phase Roadmap)
1. **Phase 1 – Architecture Alignment & Core Contracts:**
   - Khởi tạo Git repository trong `C:\FEC_PROJECT`.
   - Thiết lập cấu trúc source tree chuẩn mực (`app/api/`, `app/services/`, `app/models/`, `app/schemas/`, `tests/`, `frontend/`).
   - Cài đặt `app/schemas/contracts.py` (Pydantic v2) và `app/models/schema.py` (SQLAlchemy 2.0 DDL 16 bảng).
2. **Phase 2 – Foundation & Runtime Setup:**
   - Cài đặt các dependencies còn thiếu vào virtualenv (`ortools`, `pytest`).
   - Khởi tạo FastAPI application, CORS middleware, database engine (SQLite local + migration scaffolding).
3. **Phase 3 – Core Calculation & Optimization Engines:**
   - Triển khai `F03. Economic Engine` (Toán vi mô TEEL/NEB hoàn toàn độc lập, unit test khớp 100% số liệu 186.2tr vs 34.4tr).
   - Triển khai `F02. Flood Intelligence` với `PredictionProvider` abstraction và `BaselineHydrostaticProvider`.
   - Triển khai `F04. Logistics Optimization` (Google OR-Tools VRPTW-F) và `F05. Resource Response` (Google OR-Tools MILP EROE + Hold & Protect).
4. **Phase 4 – Data Center & Scenario Builder:**
   - Triển khai `F01. Data Center` (Parser 7 sheet Excel mẫu, kiểm định 4 tầng, tính mã băm SHA-256).
   - Triển khai `F07. Scenario Builder` (Nạp 3 kịch bản preset cho bài demo 3 phút).
5. **Phase 5 – AI Integration, Real-Time Sync & Dashboard API:**
   - Triển khai `F06. Semantic AI Compiler` (Gemini Flash Tool Calling với local regex fallback).
   - Triển khai `F08. Command Dashboard Aggregator` và WebSocket live state broadcaster.
6. **Phase 6 – Frontend UI & MapLibre GIS Visualization:**
   - Khởi tạo React 18 + Vite SPA, tích hợp MapLibre GL JS vector maps, thanh trượt thời gian Time-Slider (15h-19h) và Dark Mode UI.
7. **Phase 7 – QA/QC Verification & Packaging:**
   - Chạy toàn diện bộ kiểm thử 10 Edge Cases (`TC-ERR-01` đến `TC-ERR-10`), kiểm chứng Definition of Done, đóng gói Docker compose.

---

## V. CÁC RỦI RO KỸ THUẬT LỚN & BIỆN PHÁP PHÒNG NGỪA

1. **Rủi ro phụ thuộc OR-Tools trên Windows:** Thư viện `ortools` cần được cài đặt đúng phiên bản tương thích với Python 3.12 (bản 9.8+ hỗ trợ native wheels cho Windows AMD64).
2. **Rủi ro Infeasible khi giải tối ưu:** Nếu ngập cực đoan, solver có thể vô nghiệm. Đã có cơ chế phòng vệ `Hold & Protect` bắt ngoại lệ `ROUTING_FAIL` để chuyển sang chế độ bảo toàn tài sản.
3. **Rủi ro AI Compiler bị timeout/mất mạng:** Cung cấp sẵn Local Rule-based Regex Parser để bài thuyết trình pitching 3 phút luôn phản hồi $<500\text{ms}$ mà không phụ thuộc Internet.
4. **Rủi ro vi phạm Nghị định 13:** Dữ liệu mẫu (fixtures) tuyệt đối không chứa họ tên thật hoặc số điện thoại; toàn bộ được mã hóa định danh kỹ thuật (`NODE_ID`, `VEHICLE_ID`).

---

## VI. KẾT LUẬN GIAI ĐOẠN PHASE 0

- Đã hoàn thành 100% việc đọc, phân tích và kiểm toán 2 tài liệu DOCX nền tảng.
- Đã kiểm tra thực địa codebase: khẳng định trạng thái hiện tại là `SPECIFICATION_LOCKED (0% CODE)`.
- Đã lập Bảng đối chiếu yêu cầu (Requirement Mapping) và Bảng phụ thuộc (Dependency Mapping).
- Đã tạo và cập nhật đầy đủ các tài liệu kiểm soát dự án trong `docs/project-control/`.
- **Tuyệt đối tuân thủ kỷ luật: Chưa viết mã nguồn ứng dụng, dừng lại đúng ranh giới của Phase 0.**
