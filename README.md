<div align="center">

# FLOOD ECONOMIC COMMANDER (FEC 3.0)

### Hệ Điều Hành Kinh Tế Phòng Vệ Ngập Lụt & Sàn Điều Phối Cứu Hộ 3 Mặt Thời Gian Thực
*Real-Time Climate-Resilient Financial Operating System & Tri-Sided Urban Rescue Marketplace*

> **“Không bán dự báo thời tiết — Không bán nỗi sợ hãi — Không trục lợi thiên tai.”**  
> *Dùng toán học tối ưu bảo vệ bảng cân đối kế toán của doanh nghiệp, và dùng chính dòng tiền doanh nghiệp dựng nên tấm khiên sinh mạng `0 VNĐ` cho người dân.*

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Google OR-Tools](https://img.shields.io/badge/OR--Tools-9.15%20MILP%2FVRPTW-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![LightGBM](https://img.shields.io/badge/LightGBM-4.7%20Flood%20AI-059669?style=for-the-badge)](https://lightgbm.readthedocs.io/)
[![4-Portal SSE](https://img.shields.io/badge/4--Portal%20Sync-SSE%20%3C%2050ms-1D4ED8?style=for-the-badge)](#-2-kiến-trúc-4-cổng-hợp-nhất--bảo-mật-dữ-liệu-2-cấp)
[![API](https://img.shields.io/badge/OpenAPI-107%20Endpoints-6366F1?style=for-the-badge)](#-9-hướng-dẫn-cài-đặt--demo-4-cổng-trong-3-phút)
[![Tests](https://img.shields.io/badge/Pytest-165%2F165%20PASSED-16A34A?style=for-the-badge)](#-7-kiến-trúc-kỹ-thuật-kiểm-thử-tự-động--chuẩn-minh-bạch-khoa-học)
[![Competition](https://img.shields.io/badge/AI%20in%20Economics-2026%20Round%202-EA580C?style=for-the-badge)](https://github.com/qvinhnguyen22-dotcom/FEC)
[![License](https://img.shields.io/badge/License-MIT-0F172A?style=for-the-badge)](LICENSE)

</div>

---

### Ảnh Chụp Chỉ Số Kinh Tế & Vận Hành Thực Tế (`LIVE FEC 3.0` — 10 Doanh Nghiệp Mẫu)

| Doanh Thu Định Kỳ B2B (Live) | Lợi Ích Ròng 1 Trận Ngập ($\Sigma \text{NEB}$) | Tự Hoàn Vốn Bảo Hiểm (`SHA-256`) | Hoa Hồng Nghịch Chu Kỳ | Tường Lửa Đạo Đức `MILP` |
| :---: | :---: | :---: | :---: | :---: |
| **`1,788 Tỷ VNĐ/năm`**<br>*(149 tr/th • 97,04% DT • ARPU 14,9tr)* | **`+7,89 Tỷ VNĐ`**<br>*(Cắt TEEL 11,64 tỷ → 3,69 tỷ • **ROI 139,0x**)* | **`6 / 10 Doanh Nghiệp`**<br>*(Chi phí ròng âm • Tổng dư **+414 tr/năm**)* | **`15% → 12% → 8%`**<br>*(Ngập ≥50cm: nhường **92%** cho đội cứu hộ)* | **`+100.000 điểm`**<br>*(Cứu người **0đ** • Quỹ CSR trả **350k/ca**)* |

---

## Mục Lục
1. [Bối Cảnh Kinh Tế Vĩ Mô & Hai Thất Bại Thị Trường](#-1-bối-cảnh-kinh-tế-vĩ-mô--hai-thất-bại-thị-trường)
2. [Kiến Trúc 4 Cổng Hợp Nhất (`SSE < 50ms`) & Bảo Mật Dữ Liệu 2 Cấp (`NĐ 13/2023`)](#-2-kiến-trúc-4-cổng-hợp-nhất--bảo-mật-dữ-liệu-2-cấp)
3. [Ba Trụ Cột Kinh Tế Học Cơ Chế (*Mechanism Design Core*)](#-3-ba-trụ-cột-kinh-tế-học-cơ-chế-mechanism-design-core)
4. [Hệ Sinh Thái 3 Mặt, Bánh Đà `CAC ≈ 0đ`, Bảo Hiểm `SHA-256` & `Mutual-Aid B2B`](#-4-hệ-sinh-thái-3-mặt-bánh-đà-cac--0đ-bảo-hiểm-sha-256--mutual-aid-b2b)
5. [Định Lượng Kinh Tế Vi Mô (`TEEL / NEB / ROI`) & Chiến Lược 7 Gói Dịch Vụ (`B2B + B2C`)](#-5-định-lượng-kinh-tế-vi-mô-teel--neb--roi--chiến-lược-7-gói-dịch-vụ)
6. [Phân Tích Tài Chính, Sổ Cái Live, Điểm Hòa Vốn & 4 Van Khóa Thương Mại Hóa (`FEC 4.0`)](#-6-phân-tích-tài-chính-sổ-cái-live-điểm-hòa-vốn--4-van-khóa-thương-mại-hóa)
7. [Kiến Trúc Kỹ Thuật, Kiểm Thử Tự Động & Chuẩn Minh Bạch Khoa Học](#-7-kiến-trúc-kỹ-thuật-kiểm-thử-tự-động--chuẩn-minh-bạch-khoa-học)
8. [Cấu Trúc Mã Nguồn (Repository Structure)](#-8-cấu-trúc-mã-nguồn-repository-structure)
9. [Hướng Dẫn Cài Đặt & Demo 4 Cổng Trong 3 Phút Cho Ban Giám Khảo](#-9-hướng-dẫn-cài-đặt--demo-4-cổng-trong-3-phút)
10. [Lộ Trình Phát Triển & Đội Ngũ Tác Giả (HCMUTE)](#-10-lộ-trình-phát-triển--đội-ngũ-tác-giả-hcmute)

---

## 1. Bối Cảnh Kinh Tế Vĩ Mô & Hai Thất Bại Thị Trường

### 1.1. "Khoảng Trống Phối Hợp 10 Năm" của Kinh Tế Đô Thị TP.HCM
Ngập lụt tại TP.HCM không còn là bài toán hạ tầng kỹ thuật thuần túy mà là **rủi ro hệ thống đối với tăng trưởng GDP và chuỗi cung ứng quốc gia**:

| Chỉ Tiêu Vĩ Mô – Hạ Tầng | Quy Mô Thực Tế / Dự Báo | Ý Nghĩa Chiến Lược Đối Với FEC 3.0 |
| :--- | :--- | :--- |
| **Thiệt hại trực tiếp do ngập tại TP.HCM** | **~1,3 tỷ USD/năm** (`> 30.000 tỷ VNĐ/năm`) | Tổng thị trường tổn thất kinh tế cần cắt giảm (TAM) khổng lồ và cấp bách. |
| **Vị thế kinh tế của TP.HCM** | Đóng góp **gần 23% GDP Việt Nam** | Gián đoạn chuỗi cung ứng tại KCX Tân Thuận, Cát Lái, Tân Tạo gây hiệu ứng domino toàn quốc. |
| **Dự báo dài hạn (McKinsey Global Institute)** | Tổn thất có thể tăng **5–10 lần vào năm 2050** | Nhu cầu quản trị rủi ro thủy văn mang tính cấu trúc dài hạn, không thời vụ. |
| **Kế hoạch hạ tầng cứng TP.HCM 2026–2030** | **142.340 tỷ VNĐ** cho **87 dự án** chống ngập | Hạ tầng bê tông cần **5–10 năm** hoàn thiện — FEC 3.0 lấp đầy khoảng trống bằng **hạ tầng phần mềm điều phối ngay hôm nay**. |

### 1.2. Hai Thất Bại Thị Trường Mà FEC 3.0 Giải Quyết Triệt Để
1. **Bất cân xứng Thông tin & Thất bại Phối hợp (Coordination Failure):** Doanh nghiệp có thể xem bản đồ dự báo mưa, nhưng không thể tự tính *tuyến đường nào vượt ngưỡng thủy kích của từng xe tải (`35 triệu VNĐ/xe`)*, *kho hàng nào vượt chiều cao pallet `15cm`*, hay *tổ máy bơm lưu động nào gần nhất còn sẵn sàng*.
2. **Thất bại Đạo đức & Khủng hoảng Cung Cầu trong Thiên tai:** Khi nước ngập `≥ 50cm`, thị trường cứu hộ tự phát bị ép giá hỗn loạn (*price gouging*), đội cứu hộ ngại vào tâm lũ vì rủi ro cao, trong khi người dân gặp nguy hiểm tính mạng lại bị cạnh tranh nguồn lực bởi các đơn cứu hộ tài sản.

---

## 2. Kiến Trúc 4 Cổng Hợp Nhất & Bảo Mật Dữ Liệu 2 Cấp

FEC 3.0 không phải bản thiết kế trên giấy mà là **hệ thống vận hành live đồng bộ thời gian thực 4 cổng dưới `50ms`** thông qua **Realtime SSE Event Bus** nội bộ không phụ thuộc hạ tầng trung gian nặng (`app/services/realtime_event_bus.py`):

```mermaid
flowchart LR
    SOS["Cong Nguoi Dan (/sos) - Cuu sinh mang 0d, Dat ho ban do, Bao gia OSM"]
    ENT["Cong Doanh Nghiep (/enterprise) - TEEL/NEB, Tu goi bom ULTRA, Mutual-Aid"]
    RES["Cong Doi Tac Cuu Ho (/rescue) - Ban do GIS 4 lop, CRUD Tram, Chia cuoc 85-92%"]
    CMD["Trung Tam Chi Huy (/dashboard) - LightGBM, OR-Tools MILP, Copilot HITL, So cai"]
    BUS["Realtime SSE Event Bus (< 50ms) - Dong bo khep kin 4 cong"]

    SOS --> BUS
    ENT --> BUS
    RES --> BUS
    CMD --> BUS
    BUS --> CMD
    BUS --> RES
    BUS --> ENT
    BUS --> SOS
```

### 2.1. Vai Trò Của 4 Cổng Trực Chiến (`LIVE FEC 3.0`)
| Cổng Giao Diện | Đường Dẫn | Đối Tượng Sử Dụng | Năng Lực Lõi Đã Triển Khai Live |
| :--- | :--- | :--- | :--- |
| **Trung Tâm Chỉ Huy AI** | `/dashboard` | Ban Điều hành FEC / Ban Chỉ huy PCTT | Dự báo ngập đa nguồn **LightGBM**, tối ưu định tuyến **OR-Tools VRPTW-F** & phân bổ bơm **SCIP MILP**, **AI Copilot (Human-in-the-Loop)**, Sổ cái Doanh thu & Báo cáo Kinh tế Vĩ mô. |
| **Cổng Doanh Nghiệp B2B** | `/enterprise` | CFO, Giám đốc Nhà máy, Đội vận tải | Cách ly dữ liệu từng doanh nghiệp, hạch toán vi mô **TEEL/NEB**, nạp Excel/CSV, gửi Ngoại lệ SLA, **tự điều động đội bơm lưu động (PRO/ULTRA)**, bật **Mutual-Aid**, xuất **Chứng chỉ Bảo hiểm `SHA-256`**. |
| **Cổng Đội Cứu Hộ** | `/rescue` | Trạm xe cẩu, Đội xuồng, Nhà máy Mutual-Aid | Giao diện kiểu *Grab Driver*: **Bản đồ chiến thuật 4 lớp GIS** (Ngập LightGBM, Ca SOS/B2B, Trạm & Mutual-Aid, Kho/Nhà máy), **RBAC CRUD + Upload Excel/CSV quân số trạm đồng bộ thẳng về MILP**, nhận cuốc & dẫn đường né ngập OSM. |
| **Cổng Người Dân Di Động** | `/sos` | Công nhân KCN, Tài xế, Hộ gia đình | Tìm vị trí OSM/Nominatim như Google Maps, **đặt cứu hộ dùm người thân**, gửi SOS sinh mạng **`0đ` ưu tiên #1**, xem báo giá minh bạch cứu hộ xe/bơm trước khi đặt, nâng cấp gói B2C & chat trực tiếp 1-1. |

### 2.2. Quản Trị & Bảo Mật Dữ Liệu 2 Cấp (Tuân Thủ Nghị Định `13/2023/NĐ-CP`)
Được cài đặt tại `app/services/business/economic_report_builder.py`:
- **Cấp 1 — Báo cáo Kinh tế Vi mô Độc lập (`/enterprise`):** Cách ly tuyệt đối theo từng `tenant_id`. Biển số xe và thông tin nhạy cảm được băm ẩn danh **`SHA-256`**. Xuất HTML/PDF in kiểm toán & CSV riêng cho CFO và Hãng Bảo hiểm.
- **Cấp 2 — Báo cáo Kinh tế Vĩ mô Hợp nhất (`/dashboard`):** Chỉ tổng hợp các chỉ tiêu toàn cụm ($\Sigma\text{TEEL}$, $\Sigma\text{NEB}$, $\Sigma\text{ROI}$, GMV, MRR, Quỹ CSR `2%`) phục vụ điều hành liên vùng và hợp tác B2G.

### 2.3. Ảnh Chụp Giao Diện Thực Tế Hệ Sinh Thái 4 Cổng (`LIVE FEC 3.0`)

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <strong>1. Trung Tâm Chỉ Huy AI (<code>/dashboard</code>)</strong><br/>
      <img src="docs/screenshots/01_dashboard_command.png" alt="Trung Tâm Chỉ Huy AI FEC 3.0" width="100%"/><br/>
      <sub><em>Bản đồ vệ tinh GIS ngập LightGBM, biểu đồ hạch toán TEEL/NEB, phân bổ bơm SCIP MILP & điều khiển kịch bản LIVE/What-If.</em></sub>
    </td>
    <td width="50%" align="center" valign="top">
      <strong>2. Sổ Cái Kinh Tế & Hoa Hồng Nghịch Chu Kỳ (<code>/dashboard</code> • F08)</strong><br/>
      <img src="docs/screenshots/02_dashboard_revenue_ledger.png" alt="Sổ cái Kinh tế Sàn Cứu hộ FEC 3.0" width="100%"/><br/>
      <sub><em>Theo dõi quân số trạm cứu hộ trực tuyến, GMV, Blended Take-Rate nghịch chu kỳ (8%–15%), chi trả đối tác 85%–92% & Quỹ CSR.</em></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <strong>3. Cổng Doanh Nghiệp & Nhà Máy B2B (<code>/enterprise</code>)</strong><br/>
      <img src="docs/screenshots/03_enterprise_b2b.png" alt="Cổng Doanh Nghiệp B2B FEC 3.0" width="100%"/><br/>
      <sub><em>Giao diện cách ly từng doanh nghiệp (Nidec ULTRA): NEB +578,6tr (ROI 135,7x), Chứng chỉ Bảo hiểm SHA-256 (-330tr/năm), Mutual-Aid & bản đồ tuyến né ngập.</em></sub>
    </td>
    <td width="50%" align="center" valign="top">
      <strong>4. Bàn Điều Hành Đội Cứu Hộ Tuyến Đầu (<code>/rescue</code>)</strong><br/>
      <img src="docs/screenshots/04_rescue_dispatch_console.png" alt="Bàn Điều Hành Đội Cứu Hộ FEC 3.0" width="100%"/><br/>
      <sub><em>Trạm Cứu Hộ Liên Hợp Nam Sài Gòn (Q7) nhận nhiệm vụ trực tuyến kiểu Grab Driver, hiển thị minh bạch thù lao thực nhận 85%–92% + CSR.</em></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <strong>5. Cổng Cứu Hộ Di Động Người Dân (<code>/sos</code>)</strong><br/>
      <img src="docs/screenshots/05_sos_mobile_portal.png" alt="Cổng Người Dân Di Động SOS FEC 3.0" width="100%"/><br/>
      <sub><em>Phân tách rạch ròi Cứu sinh mạng 0đ ưu tiên #1 khỏi Cứu hộ tài sản/xe cộ, tích hợp gói Rescue Pass & bản đồ định vị hiện trường.</em></sub>
    </td>
    <td width="50%" align="center" valign="top">
      <strong>6. Định Giá Cứu Hộ Minh Bạch Theo Đồ Thị OSM (<code>/sos</code>)</strong><br/>
      <img src="docs/screenshots/06_sos_transparent_quote.png" alt="Báo Giá Cứu Hộ Minh Bạch OSM FEC 3.0" width="100%"/><br/>
      <sub><em>Báo giá công khai trước khi đặt theo đúng quãng đường né ngập OSM, ETA dự kiến và phân chia rõ 88% Đối tác / 12% Phí sàn.</em></sub>
    </td>
  </tr>
</table>

---

## 3. Ba Trụ Cột Kinh Tế Học Cơ Chế (*Mechanism Design Core*)

Toàn bộ cơ chế thương mại Grab-for-Rescue và các gói `PLUS / PRO / ULTRA` **CHỈ áp dụng cho Cứu hộ Tài sản, Phương tiện & Hàng hóa** (`FLEET_STALL`, `FLOOD_HAZARD`). Với sinh mạng con người, FEC áp dụng **Định giá Ramsey (Ramsey Pricing)** và **Trợ giá Chéo (Cross-Subsidization)** thông qua 3 cơ chế toán học trong mã nguồn (`app/services/business/rescue_pricing_engine.py` & `app/services/rescue/sos_rescue_service.py`):

### Trụ cột 1 — Hoa Hồng Nghịch Chu Kỳ (*Counter-Cyclical Take-Rate*)
Trái ngược hoàn toàn với *Surge Pricing* (mưa càng to càng tăng giá gấp 2–3 lần), **nước càng ngập sâu, FEC càng chủ động hạ phần hoa hồng của chính sàn** để đẩy dòng tiền trực tiếp về đội cứu hộ tuyến đầu, tối đa hóa thanh khoản nguồn cung trong đỉnh bão:

| Ngưỡng Ngập Thực Tế (`eff_depth_cm`) | Mã Chế Độ Định Giá (`pricing_regime`) | Phí Sàn FEC (Xe cẩu / Bơm) | Đối Tác Cứu Hộ Thực Nhận | Hiệu Ứng Kinh Tế Học |
| :--- | :--- | :---: | :---: | :--- |
| **Cứu sinh mạng (`CITIZEN_RESCUE`)** | `HUMANITARIAN_ZERO_FEE` | **`0%`** | **`350.000đ/ca`** *(Quỹ CSR)* | Miễn phí 100% cho nạn nhân; bù nhiên liệu cho đội xuồng. |
| **Ngập tiêu chuẩn (`< 35 cm`)** | `STANDARD_RESCUE_15PCT` / `12PCT` | **`15%`** / **`12%`** | **`85% – 88%`** | Tích lũy biên lợi nhuận nền tảng trong điều kiện thường. |
| **Ngập nặng (`35 – < 50 cm`)** | `SEVERE_FLOOD_TOW_12PCT` / `10PCT` | **`12%`** / **`10%`** | **`88% – 90%`** | Nhường biên lợi nhuận để kích thích nguồn cung xe kéo/máy bơm. |
| **Báo động Đỏ (`≥ 50 cm`)** | `RED_ALERT_RELIEF_8PCT` | **`8%`** *(đồng nhất)* | **`92%`** | **Tối đa hóa huy động nguồn cung đỉnh lũ** mà không ép giá nạn nhân. |

### Trụ cột 2 — Tường Lửa Đạo Đức Toán Học (*Lexicographic Life Shield*)
Bộ giải `OR-Tools SCIP/CBC MILP` khóa cứng **Hàm mục tiêu Từ điển Phi-Archimedes**:

$$W_{i,s} = 100{,}000 \cdot \mathbb{1}_{\text{LifeSafety}_i} + 120 \cdot \text{TriageScore}_i + \Delta_{\text{Tier}}(\text{Tier}_i) \cdot \mathbb{1}_{\neg \text{LifeSafety}_i} - 5 \cdot \text{ETA}_{i,s}$$

- Trọng số sinh mạng **`+100.000`** áp đảo tuyệt đối mọi hạng VIP thương mại (`+400` PLUS, `+900` PRO, `+1.800` ULTRA). Ngay cả khi 10 khách hàng VIP nhất cùng lúc gọi cứu hộ xe sang, tổng trọng số tài sản tối đa (`~13.800`) vẫn nhỏ hơn **hơn 7 lần** một ca cứu sinh mạng `FREE (0đ)`.
- Nạn nhân trả **`0 VNĐ`**, sàn thu **`0%`**, nhưng đội xuồng vẫn nhận **`350.000 VNĐ/ca`** trích tự động từ **Quỹ CSR (2% doanh thu thuê bao B2B)**.

### Trụ cột 3 — Thanh Toán Sổ Cái Kép (*Dual-Ledger VIP Clearing*)
Đảm bảo **Tính Tương Thích Động Cơ (Incentive Compatibility)** trong Lý thuyết Trò chơi:
- **Sổ cái Khách hàng:** Khách VIP (`PLUS/PRO/ULTRA` & B2B) được miễn `100%` phụ phí ngập sâu (`250k–550k`), giảm thêm `5%–35%` hoặc dùng Voucher `0đ`.
- **Sổ cái Đối tác (`/rescue`):** Đội cứu hộ **luôn được chi trả trọn `85%–92%` trên Giá Chuẩn Gốc (`Gross Reference Fare`)** — phần chênh lệch được bù trực tiếp từ **Quỹ Thuê bao FEC**, đưa tỷ lệ hủy cuốc VIP về **`0%`**.

---

## 4. Hệ Sinh Thái 3 Mặt, Bánh Đà `CAC ≈ 0đ`, Bảo Hiểm `SHA-256` & `Mutual-Aid B2B`

### 4.1. Bánh Đà Tăng Trưởng B2B2C (`CAC ≈ 0 VNĐ`)
Mỗi hợp đồng doanh nghiệp B2B tặng kèm **`15 / 50 / 200` suất hội viên B2C** làm phúc lợi cho chính công nhân và tài xế — giúp FEC mở rộng người dùng đại chúng mà không đốt ngân sách quảng cáo B2C:

```mermaid
flowchart TD
    A["1. Doanh nghiep ky B2B SaaS (dong ~97% MRR)"] --> B["2. Tang 15 - 200 goi B2C cho cong nhan & tai xe (CAC = 0d)"]
    B --> C["3. Mat do nguoi dung /sos tang - Nguon viec on dinh"]
    C --> D["4. Thu hut Tram cuu ho (/rescue) & Nha may Mutual-Aid gia nhap"]
    D --> E["5. Thoi gian tiep can (ETA) giam - Du lieu thuc dia luyen AI chinh xac hon"]
    E --> F["6. Chung chi SHA-256 giam 5%-20% bao hiem & ROI 88x-173x"]
    F --> A
```

### 4.2. Đòn Bẩy Tự Hoàn Vốn Bảo Hiểm (`6/10 Doanh Nghiệp Đạt Chi Phí Ròng Âm`)
Chứng chỉ kiểm toán rủi ro bất biến **`FEC-SHA256-ISO31000-RESILIENCE`** (`app/services/business/tier_policy_engine.py`) làm cơ sở để doanh nghiệp đàm phán khấu trừ **`5% / 15% / 20%`** phí bảo hiểm tài sản hàng năm. Số liệu kiểm toán trực tiếp trên **10 doanh nghiệp mẫu trong `fec_local.db`**:

| Doanh Nghiệp (Live Ecosystem) | Gói | Phí BH/Năm | Chiết Khấu | Hoàn BH/Năm | Phí FEC/Năm | **Chênh Lệch Ròng BH** | **NEB 1 Trận Ngập** | ROI Can Thiệp |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **PouYuen Việt Nam (KCN Tân Tạo)** | `ENT_PRO` | `1.850 tr` | `15%` | `277,5 tr` | `142,8 tr` | **`+134,7 tr` (Lãi ròng)** | `+415,0 tr` | `147,6x` |
| **Tân Cảng Sài Gòn – Cát Lái** | `ENT_ULTRA` | `2.400 tr` | `20%` | `480,0 tr` | `358,8 tr` | **`+121,2 tr` (Lãi ròng)** | `+818,5 tr` | `112,0x` |
| **Samsung CE Complex (SHTP)** | `ENT_PLUS` | `3.100 tr` | `5%` | `155,0 tr` | `46,8 tr` | **`+108,2 tr` (Lãi ròng)** | `0 tr` *(gói PLUS)* | `N/A` |
| **Vinamilk Nam Sài Gòn** | `ENT_ULTRA` | `2.100 tr` | `20%` | `420,0 tr` | `358,8 tr` | **`+61,2 tr` (Lãi ròng)** | `+2.215,9 tr` | `173,4x` |
| **Thủy sản Minh Phú – Trà Nóc** | `ENT_PRO` | `1.280 tr` | `15%` | `192,0 tr` | `142,8 tr` | **`+49,2 tr` (Lãi ròng)** | `0 tr` *(cụm khô)* | `N/A` |
| **Dệt May Hòa Thọ (Đà Nẵng)** | `ENT_PRO` | `1.150 tr` | `15%` | `172,5 tr` | `142,8 tr` | **`+29,7 tr` (Lãi ròng)** | `+2.582,2 tr` | `152,4x` |
| **Lotte Cold-Chain Q7** | `ENT_PRO` | `920 tr` | `15%` | `138,0 tr` | `142,8 tr` | `-4,8 tr` *(gần hòa vốn)* | `+863,7 tr` | `87,8x` |
| **Nhất Tín Logistics Bình Tân** | `ENT_PLUS` | `420 tr` | `5%` | `21,0 tr` | `46,8 tr` | `-25,8 tr` | `+202,2 tr` | `Inf` |
| **Nidec (KCX Tân Thuận)** | `ENT_ULTRA` | `1.650 tr` | `20%` | `330,0 tr` | `358,8 tr` | `-28,8 tr` | `+729,8 tr` | `165,9x` |
| **Phú Thuận Express (SME)** | `ENT_PLUS` | `320 tr` | `5%` | `16,0 tr` | `46,8 tr` | `-30,8 tr` | `+61,1 tr` | `23,7x` |
| **TỔNG HỆ SINH THÁI (10 DN • 29 KHO • 57 XE)** | **Mix** | **`15.190 tr`** | — | **`2.202,0 tr`** | **`1.788,0 tr`** | **`+414,0 tr/năm`** | **`+7.888,3 tr`** | **`139,0x`** |

- **Kinh tế Chia sẻ Công nghiệp (`Mutual-Aid B2B`):** Nhà máy gói `PRO/ULTRA` ở vùng khô ráo bật chia sẻ máy bơm công nghiệp nhàn rỗi vào mạng lưới `/rescue` để ứng cứu nhà máy lân cận và hưởng **`85%–92%`** phí ca ứng cứu (sổ cái live đã ghi nhận **`39,29 triệu VNĐ`** trên 4 nhà máy) — chuyển hóa thiết bị dự phòng từ **Trung tâm Chi phí (Cost Center)** thành **Trung tâm Sinh Lợi (Profit Center)**.

---

## 5. Định Lượng Kinh Tế Vi Mô (`TEEL / NEB / ROI`) & Chiến Lược 7 Gói Dịch Vụ

### 5.1. Chuẩn Mực Hạch Toán Kinh Tế Sạch (`app/services/economic_engine/formulas.py`)
Tuân thủ **3 quy tắc kế toán quản trị nghiêm ngặt**: (1) Tách bạch tuyệt đối Tổn thất (`TEEL`) và Chi phí Can thiệp (`C_mitigation`) — **không tính trùng**; (2) Quy đổi dòng tiền VNĐ đối chiếu được bằng hóa đơn; (3) Chi phí cơ hội đơn hàng hủy chỉ tính trên **Biên lợi nhuận đóng góp (`Contribution Margin = 20%–30%`, mặc định `25%`)**:

$$\text{TEEL} = C_{\text{logistics}} + C_{\text{inventory}} + C_{\text{opportunity}}$$

$$\text{Gross Avoided Loss} = \max\left(0,\; \text{TEEL}_{\text{baseline}} - \text{TEEL}_{\text{optimized}}\right), \qquad \text{NEB} = \text{Gross Avoided Loss} - C_{\text{mitigation}}$$

- **Xác suất thủy kích $P(\text{stall}\mid d)$:** `≤20cm: 0%` • `20–30cm: 15%` • `30–40cm: 85%` • `>40cm` hoặc vượt gầm xe: `100%` (chi phí đại tu chuẩn **`35.000.000đ/xe`**).
- **Đường cong Hư hại Tồn kho $\Phi(d)$ (pallet `15cm`):** `0–15cm: 0%` • `15–30cm: 15%–30%` • `30–45cm: 70%–80%` • `>45cm: 100%`.
- **Chi phí can thiệp chuẩn Quận 7:** `2 bơm × 5h × 3 L/h × 22.500đ/L (675.000đ) + 4 nhân công × 4h × 65.000đ/h (1.040.000đ) = 1.715.000 VNĐ`.

### 5.2. Thang Giá Doanh Nghiệp B2B (`ENT_PLUS / ENT_PRO / ENT_ULTRA`)
Thiết kế theo nguyên lý **Tự Sàng Lọc Phân Khúc (*Second-Degree Price Discrimination / Screening*)**:

| Quyền Lợi | `ENT_PLUS` (SME) | `ENT_PRO ★` (Chuẩn KCN) | `ENT_ULTRA` (Tập Đoàn / KCX) |
| :--- | :---: | :---: | :---: |
| **Giá Thuê Bao** | **`3,9 tr/th`** (`46,8tr/năm`) | **`11,9 tr/th`** (`142,8tr/năm`) | **`29,9 tr/th`** (`358,8tr/năm`) |
| **Hạn Mức Cơ Sở & Đội Xe** | ≤ `2` kho • `15` xe | ≤ `8` kho • `50` xe | MVP không giới hạn *(TM: nền `15` kho / `100` xe)* |
| **AI Dự Báo & Tối Ưu Bơm** | `60` phút • Định tuyến né ngập | **`180` phút + SCIP MILP máy bơm** | **`180`p + MILP + Tự gọi đội bơm lưu động** |
| **Xử Lý Ngoại Lệ & SLA** | Theo lượt `1,5 tr/lượt` (`SLA ≤ 30p`) | **Miễn phí `0đ`** (`SLA ≤ 15p`) | **VIP Ghim Đỏ `0đ`** (`SLA ≤ 5p`) |
| **Chia Sẻ `Mutual-Aid` B2B** | Không | **Bật** (`85%–92%` phí ca) | **Bật** (`88%–92%` phí ca) |
| **Ưu Đãi Cứu Hộ & Bảo Hiểm** | `-5%` cứu hộ • `~5%` bảo hiểm | `-15%` cứu hộ • `~15%` bảo hiểm | `-25%` cứu hộ + `2` Voucher `0đ` • `~20%` BH |
| **Suất B2C Tặng Nhân Sự** | `15` suất `B2C PLUS` | `50` suất `B2C PRO` | **`200` suất `B2C ULTRA`** (`CAC ≈ 0đ`) |

### 5.3. Bốn Hạng Hội Viên Cá Nhân B2C & Biểu Phí Minh Bạch OSM
| Hạng B2C | Giá / Tháng | Quyền Lợi Cốt Lõi | Trọng Số Tài Sản (`MILP`) |
| :--- | :---: | :--- | :---: |
| **`FREE`** | **`0đ`** | **Cứu sinh mạng Ưu tiên #1 (`0đ`)**, bản đồ ngập, gọi kéo xe/bơm giá chuẩn OSM | `0` |
| **`B2C PLUS`** | **`29.000đ`** | **Miễn 100% phụ phí ngập sâu (`250k–550k`)**, giảm `15%`, cảnh báo đi làm `60p` | `+400` |
| **`B2C PRO`** | **`99.000đ`** | Fast-Track Matching, giảm `25%`, né thủy kích theo gầm xe, **BH vi mô `2.000.000đ`** | `+900` |
| **`B2C ULTRA`** | **`249.000đ`** | **Miễn phí `2` lượt cứu hộ/bơm `0đ`/năm**, giảm `35%`, **BH vi mô `5.000.000đ`** | `+1.800` *(sau `+100.000` sinh mạng)* |

- **Công thức Định giá Cứu hộ Minh bạch 3 Thành phần (Xóa sổ nạn chặt chém):**
  1. **Giá mở cửa niêm yết (`BASE_FARES_VND`):** Xe máy `350k` • Ô tô `900k` • Bán tải/Xe tải `1,2tr` • Xe tải nhẹ `1,8tr` • Bơm nhà/cửa hàng `1,2tr` • Bơm nhà máy B2B `3,8tr`.
  2. **Phí quãng đường né ngập thực tế trên đồ thị OSM:** `35.000đ/km` (xe cẩu kéo) • `40.000đ/km` (máy bơm lưu động).
  3. **Phụ phí độ sâu ngập rủi ro:** `≤ 25cm: 0đ` • `25–45cm: +250.000đ` • `> 45cm: +550.000đ` *(Miễn 100% cho mọi hội viên B2C `PLUS/PRO/ULTRA` và doanh nghiệp B2B)*.

---

## 6. Phân Tích Tài Chính, Sổ Cái Live, Điểm Hòa Vốn & 4 Van Khóa Thương Mại Hóa

### 6.1. Năm Dòng Doanh Thu (Phân Tách Minh Bạch Thực Tại vs Lộ Trình)
| # | Dòng Doanh Thu | Chỉ Số Live / Cơ Chế | Trạng Thái |
| :-: | :--- | :--- | :---: |
| **1** | **Thuê bao B2B SaaS (`PLUS/PRO/ULTRA`)** | **`149.000.000đ/th`** (`1,788 tỷ/năm` • `10 DN` • `ARPU 14,9tr` • chiếm **`97,04%`**) | **`● LIVE FEC 3.0`** |
| **2** | **Hoa hồng Sàn Cứu hộ & Phí Ngoại lệ** | GMV `35,16tr` • Hoa hồng ròng `4,06tr` (**Blended Take-Rate `11,56%`**) + Ngoại lệ `1,5tr/lượt` | **`● LIVE FEC 3.0`** |
| **3** | **Hội viên Cá nhân B2C Rescue Pass** | `4` hội viên trả phí mẫu (`476.000đ/th`) + phễu chuyển đổi B2B2C `15/50/200` suất | **`● LIVE FEC 3.0`** |
| **4** | **B2B2I — Chia sẻ Giảm Bồi Thường Bảo Hiểm** | Thu `10%–15%` phần giảm tổn thất bồi thường từ các Hãng Bảo hiểm nhờ kiểm toán `SHA-256` | **`◆ LỘ TRÌNH FEC 4.0`** |
| **5** | **B2G — Bản Quyền Trung Tâm Chỉ Huy Cụm** | Hợp đồng bản quyền `/dashboard` & dữ liệu ngập đám đông cho Ban QL KCN/KCX & Chính quyền | **`◆ LỘ TRÌNH FEC 4.0`** |

### 6.2. Cấu Trúc Chi Phí Asset-Light & Điểm Hòa Vốn
- **Hạ tầng Lõi Tinh gọn (`≈ 32 triệu VNĐ/tháng`):** Định phí `19tr` (Cloud `8tr`, GIS `6tr`, Pháp lý `3tr`, Bảo mật `2tr`) + Biến phí `13tr` (Sales `8tr`, AI `3tr`, SMS `2tr`) → **Hòa vốn chỉ tại `3` doanh nghiệp `ENT_PRO`** (`34,99tr` ròng sau `2%` CSR `> 32tr`).
- **Vận hành Thương mại Toàn phần 24/7 (`≈ 65 triệu VNĐ/tháng`):** Cộng đội trực điều phối 24/7 mùa mưa, CSKH B2B & quỹ dự phòng (`33tr`) → **Hòa vốn chỉ tại `5` doanh nghiệp** (`73,0tr` ròng tại `ARPU 14,9tr > 65tr`). Ở quy mô 10 DN hiện tại (`153,54tr/th`), **biên lợi nhuận hoạt động vượt `55%`**.

### 6.3. Bốn Van Khóa Quản Trị Dòng Tiền (`◆ LỘ TRÌNH THƯƠNG MẠI HÓA FEC 4.0`)
Qua kiểm toán trực tiếp trên sổ cái thật (`vip_subscription_subsidy = 19,52tr`, `csr_disbursed = 3,50tr vs budget 2,98tr`), nhóm chủ động thiết kế 4 van khóa tài chính cho giai đoạn mở rộng đại trà:
1. **Van 01 — Chống Lựa chọn ngược (*Anti-Adverse Selection*):** Yêu cầu gói Năm (hoặc `≥ 6` tháng) mới mở Voucher `0đ`; chỉ kích hoạt khi ngập thực tế **`≥ 25cm`** xác thực GIS; áp trần bù trừ **`1,2 triệu/lượt`** và chuyển rủi ro bảo hiểm vi mô `2–5tr` sang đối tác InsurTech.
2. **Van 02 — Chống Tự đặt – Tự hưởng (*Anti-Self-Dealing*):** Khóa cứng `partner_tenant_id != incident.tenant_id` ngăn nhà máy bật `Mutual-Aid` dùng Voucher `0đ` tự gọi máy bơm của chính mình rút tiền sàn.
3. **Van 03 — Định giá Mở rộng cho `ENT_ULTRA`:** Chuẩn hóa nền `29,9tr/th` cho tối đa **`15` kho & `100` xe**, vượt ngưỡng tính phụ phí mô-đun (`+1,5tr/nhà máy` hoặc `+150k/xe`) để bảo vệ biên lợi nhuận `SLA ≤ 5 phút`.
4. **Van 04 — Quỹ CSR Tích lũy Năm & Phí Trực chiến Mùa khô (*Standby Retainer*):** Tích lũy `2%` doanh thu B2B theo cả năm (`35,76tr/năm` cho `10` DN = **`102` ca cứu người `0đ`/năm**) kết hợp đồng tài trợ ESG/B2G mùa bão; trích `1%` trả phí duy trì trực chiến giữ chân đội `/rescue` suốt `6` tháng mùa khô.

---

## 7. Kiến Trúc Kỹ Thuật, Kiểm Thử Tự Động & Chuẩn Minh Bạch Khoa Học

### 7.1. Bảng Module Hệ Thống
| Mã | Phân Hệ | Công Nghệ Cốt Lõi | Tệp Triển Khai Chính |
| :-: | :--- | :--- | :--- |
| **F01** | Data Center & Ingestion 4 Tầng | Pandas, OpenPyXL, Pydantic v2, SHA-256 | `app/api/v1/data_center.py`, `app/services/data_profiler.py` |
| **F02** | Dự Báo Ngập Đa Nguồn | LightGBM `4.7` + Open-Meteo + Thủy văn DEM | `app/services/flood_intelligence/` |
| **F03** | Hạch Toán Kinh Tế Vi Mô | `TEEL`, `NEB`, `ROI`, Depth-Damage, Hydro-Lock | `app/services/economic_engine/formulas.py` |
| **F04** | Tối Ưu Lộ Trình & Bơm | Google OR-Tools `9.15` (`VRPTW-F` & `SCIP MILP`) | `app/services/optimization/` |
| **F05** | Hệ Sinh Thái Doanh Nghiệp B2B | Tier Quota, Bảo hiểm `SHA-256`, Mutual-Aid, Báo cáo 2 cấp | `app/services/business/` |
| **F06** | Semantic AI Copilot (HITL) | Google Gemini API + Deterministic Regex Fallback | `app/services/ai_compiler/` |
| **F07** | Sàn Cứu Hộ & Cơ Chế Định Giá | Ramsey Pricing, Counter-Cyclical Take-Rate, Sổ cái Kép | `app/services/business/rescue_pricing_engine.py` |
| **F08** | Điều Phối Cứu Nạn & Tường Lửa `+100.000` | OR-Tools MILP Triage, OSM Routing, Chat 2 chiều | `app/services/rescue/sos_rescue_service.py` |
| **F09** | Đồng Bộ 4 Cổng & Quản Lý Trạm `/rescue` | In-Memory SSE Event Bus (`<50ms`), 4-Layer GIS Feed | `app/services/realtime_event_bus.py`, `app/api/v1/rescue_resources.py` |

### 7.2. Kết Quả Kiểm Thử Tự Động, Bảo Mật, ML & LLM Benchmark (Bản Chung Kết)
- **Toàn bộ bộ kiểm thử hồi quy toàn dự án (`pytest tests/ -q`):** **`165 / 165` PASSED (`100%`)** — bao gồm **6 bài kiểm thử bảo mật tấn công** (`tests/test_security_hardening.py`: Fail-Closed Auth 21+ route B2B/Marketplace, không hardcoded JWT secret, khóa Auth Data Center & SSE, chặn lộ `/uploads` gốc, truyền `GEMINI_API_KEY` qua header `x-goog-api-key` + redaction log, chống Stored XSS bằng `html.escape` + CSP header) và **bộ kiểm chứng ML/LLM Benchmark** (`tests/test_bgk_ml_and_llm_benchmarks.py`).
- **Benchmark LightGBM v3.1 (`ml_registry/models/lightgbm_v2_1.json` — 21 đặc trưng thủy văn, 5-Fold GroupKFold theo ngày, Leave-One-Date-Out Bayesian Encoding):**
  - *123 sự kiện ngập đo thực:* **`MAE = 19,32 cm`** (giảm **`-4,24 cm`** so với Median `23,56 cm`, **Paired Bootstrap `p < 0,0001`**; vượt xa Ridge `28,21 cm` & Hydrostatic `55,45 cm`).
  - *723 mẫu đo thực + đối chứng khô:* **`MAE(q50) = 6,41 cm`** vs Median `8,56 cm` (`p < 0,0001`) & Ridge `11,87 cm` (`p < 0,0001`).
  - *Phân loại rủi ro (`n = 962`, Inner-OOF F1 Thresholding):* `>20cm` đạt **`ROC-AUC = 0,8561`** / **`F1 = 0,5080`** (vs Logistic `0,7804` / `0,4105`); `>=30cm` đạt **`ROC-AUC = 0,8831`** / **`F1 = 0,5369`** (vs Logistic `0,7858` / `0,3971`).
- **Benchmark Tầng Gemini LLM (`ml_registry/benchmarks/gemini_llm_benchmark.json` — 24 kịch bản tiếng Việt / 5 nhóm):**
  - **Tier 1 Gemini LLM (`gemini-flash-lite-latest`):** **`100,0%` Exact Match (`24/24`)** — `100%` Intent, `100%` Entity Grounding, `100%` Param Extraction, `100%` Guardrail/Anti-Hallucination, `100%` JSON Schema Validity (`P50 = 1,95s`, `P95 = 2,17s`).
  - **Tier 2 Regex Fallback:** `58,3%` (`14/24`) → **Gemini LLM vượt trội `+41,7%`** trên khẩu lệnh tiếng Việt phức tạp & phủ định hỗn hợp.
- **Toàn vẹn tĩnh:** `0` lỗi cú pháp Python (`compileall`), `0` lỗi cú pháp JS trên cả 6 giao diện (`node --check`).
- **Minh bạch học thuật (`MEASURED / SIMULATED / ROADMAP`):** Mọi kết quả định lượng trên 10 doanh nghiệp mẫu (`+7,89 tỷ NEB`, `ROI 139,0x`, `6/10 DN chi phí ròng âm`) và benchmark Quận 7 (`-81,5% TEEL`) là **kết quả mô phỏng trên kịch bản thủy văn hiệu chuẩn (`SIMULATED`)** chạy trực tiếp qua bộ giải thực (`MEASURED` latency `< 2s`), trong khi `B2B2I`, `B2G` và 4 Van khóa tài chính được gắn nhãn rõ ràng là **lộ trình thương mại hóa (`ROADMAP — FEC 4.0`)**.

---

## 8. Cấu Trúc Mã Nguồn (Repository Structure)

```text
FEC/
├── app/
│   ├── main.py                              # FastAPI entrypoint, Lifespan auto-seed & 6 UI routes
│   ├── api/
│   │   ├── dependencies.py                  # JWT RBAC (ADMIN, DISPATCHER, CFO, EMERGENCY, ENTERPRISE)
│   │   ├── router.py                        # Tổng hợp 17 v1 API routers (107 OpenAPI paths)
│   │   └── v1/
│   │       ├── enterprise.py                # Quản trị B2B, nâng gói, gọi bơm ULTRA, báo cáo vi mô
│   │       ├── marketplace.py               # Báo giá OSM, đặt cứu hộ, Sổ cái Doanh thu, Chat 2 chiều
│   │       ├── rescue_resources.py          # Bản đồ 4 lớp /rescue & RBAC CRUD/Excel trạm cứu hộ
│   │       ├── events.py                    # Kênh SSE Realtime Event Stream (/api/v1/events/stream)
│   │       ├── sos.py                       # SOS di động, định vị Nominatim/OSM, MILP AI Suggest
│   │       └── ...                          # auth, data_center, flood, optimization, ai, scenarios, reports
│   ├── services/
│   │   ├── realtime_event_bus.py            # Thread-safe SSE Pub/Sub đồng bộ 4 cổng < 50ms
│   │   ├── business/
│   │   │   ├── tier_policy_engine.py        # Single Source of Truth gói B2B/B2C, bảo hiểm SHA-256, Mutual-Aid
│   │   │   ├── rescue_pricing_engine.py     # Hoa hồng Nghịch chu kỳ 15%→8%, Sổ cái Kép & Revenue Ledger
│   │   │   ├── enterprise_portal_service.py # Điều phối đa doanh nghiệp, Ngoại lệ SLA, bơm lưu động
│   │   │   ├── economic_report_builder.py   # Xuất báo cáo kiểm toán 2 cấp (NĐ 13/2023) HTML/PDF & CSV
│   │   │   └── messaging_service.py         # Luồng tin nhắn 2 chiều Doanh nghiệp / SOS ↔ Chỉ huy
│   │   ├── economic_engine/formulas.py      # Công thức chuẩn TEEL, NEB, ROI, Hydro-Lock & Depth-Damage
│   │   ├── optimization/                    # Google OR-Tools VRPTW-F & SCIP MILP Resource Allocator
│   │   ├── flood_intelligence/              # LightGBM Flood AI & Live Weather Service
│   │   ├── rescue/sos_rescue_service.py     # Tường lửa Đạo đức +100.000 & điều động cứu hộ
│   │   └── ai_compiler/                     # Gemini Semantic Compiler & Regex Fallback
│   ├── static/js/fec3_platform.js           # Frontend client đồng bộ đa cổng
│   └── templates/                           # 6 Giao diện: dashboard, enterprise, rescue_partner, sos_mobile, datacenter, flood_map
├── sample_data/enterprise_demo_packs/       # 10 Bộ dữ liệu Excel mẫu (Nidec, Vinamilk, PouYuen, Tân Cảng...)
├── tests/                                   # 157 automated tests (test_four_portal_sync, test_fec3_business_platform, test_sos_rescue...)
├── docs/                                    # Tài liệu học thuật, kiến trúc & đặc tả CSDL
├── Dockerfile & docker-compose.yml          # Triển khai container hóa
├── .env.example & requirements.txt          # Cấu hình mẫu & khóa phiên bản thư viện
└── README.md
```

---

## 9. Hướng Dẫn Cài Đặt & Demo 4 Cổng Trong 3 Phút

### 9.1. Cài Đặt & Khởi Chạy Cục Bộ (Python 3.12)
```bash
# 1. Clone dự án
git clone https://github.com/qvinhnguyen22-dotcom/FEC.git
cd FEC

# 2. Tạo môi trường ảo & cài đặt thư viện
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

# 3. Tạo file cấu hình (tùy chọn bổ sung GEMINI_API_KEY; nếu để trống hệ thống tự dùng Regex Compiler nội bộ)
cp .env.example .env

# 4. Khởi tạo dữ liệu chuẩn & chạy máy chủ (tự động nạp 10 doanh nghiệp mẫu & 15 trạm cứu hộ)
python -m app.db.seed
uvicorn app.main:app --host 0.0.0.0 --port 8005
```

*(Hoặc chạy nhanh bằng Docker: `docker compose up --build -d`)*

### 9.2. Kịch Bản Kiểm Chứng Nhanh 4 Cổng Trong 3 Phút Dành Cho Ban Giám Khảo
Mở song song 4 tab trình duyệt để chứng kiến vòng lặp **SSE `< 50ms`** hoạt động trực tiếp:
1. **Trung Tâm Chỉ Huy (`/dashboard`):** Mở [http://localhost:8005/dashboard](http://localhost:8005/dashboard) → xem bản đồ ngập LightGBM, Sổ cái Doanh thu (`149tr B2B MRR`, `Blended Take-Rate 11,56%`) và Báo cáo Kinh tế Vĩ mô.
2. **Cổng Doanh Nghiệp (`/enterprise`):** Mở [http://localhost:8005/enterprise](http://localhost:8005/enterprise) → chọn **PouYuen** hoặc **Vinamilk / Nidec**, kiểm chứng **Chứng chỉ Bảo hiểm `SHA-256` chi phí ròng âm**, bật **Mutual-Aid** và bấm **Tự điều động đội bơm ULTRA**.
3. **Cổng Người Dân (`/sos`):** Mở [http://localhost:8005/sos](http://localhost:8005/sos) → thử **1 ca Cứu sinh mạng (`0đ`, ưu tiên `+100.000`)** và **1 ca Cứu hộ xe ngập sâu `≥ 50cm`** để thấy báo giá minh bạch OSM tự động kích hoạt **Hoa hồng Nghịch chu kỳ `8%` (nhường `92%` cho đội cứu hộ)**.
4. **Cổng Đội Cứu Hộ (`/rescue`):** Mở [http://localhost:8005/rescue](http://localhost:8005/rescue) → thấy nhiệm vụ vừa gửi xuất hiện tức thì trên **Bản đồ 4 lớp**, bấm **Nhận & Xuất đội**, theo dõi lộ trình né ngập đồng bộ ngược về `/dashboard` và `/enterprise`!

### 9.3. Chạy Bộ Kiểm Thử Tự Động
```bash
# Chạy 27 bài test lõi FEC 3.0 (4 cổng đồng bộ, mô hình kinh doanh, SOS & RBAC)
pytest tests/test_four_portal_sync.py tests/test_fec3_business_platform.py tests/test_sos_rescue.py tests/test_auth.py -v

# Chạy toàn bộ 157 bài test hồi quy
pytest tests/ -v
```

---

## 10. Lộ Trình Phát Triển & Đội Ngũ Tác Giả (HCMUTE)

### 10.1. Lộ Trình FEC 4.0 (Climate FinTech & Urban OS)
- **AI Thị giác đo độ sâu ngập từ ảnh chụp hiện trường (`/sos`):** Dùng vật chuẩn (bánh xe máy/ô tô, vỉa hè) đo mực nước `±3cm` không tốn chi phí cảm biến IoT, xác thực trực tiếp Van `≥ 25cm` và Báo động Đỏ `≥ 50cm`.
- **Bảo hiểm Tham số chi trả tức thì (*Parametric Flood Micro-Insurance*):** Tự động giải ngân trong 15 phút ngay khi mực nước vượt ngưỡng xác thực `SHA-256`.
- **Chỉ số Tín nhiệm Chống chịu Khí hậu (`CRCS 300–850`) & Phòng Thí nghiệm Stress-Test CapEx 5 Năm:** Mở khóa **Tín dụng Xanh Ngân hàng** và công cụ hoạch định đầu tư dùng đủ `12` tháng/năm (xóa bỏ tính mùa vụ).
- **Zalo Mini App & Đấu giá VCG cho `Mutual-Aid`:** Tiếp cận `75` triệu người dùng Việt không cần tải app và tối ưu hóa phân bổ máy bơm công nghiệp theo `ΔTEEL/phút`.

### 10.2. Đội Ngũ Phát Triển — Trường Đại học Sư phạm Kỹ thuật TP.HCM (HCMUTE)
Dự án tham dự **Cuộc thi AI in Economics 2026**:

| Thành Viên | MSSV | Chuyên Ngành | Vai Trò & Đóng Góp Chính |
| :--- | :---: | :--- | :--- |
| **Hồ Thị Hoàn Mỹ** | `24126140` | Thương mại Điện tử | **Trưởng nhóm:** Quản trị dự án, mô hình kinh tế vi mô `TEEL/NEB`, thiết kế cơ chế kinh doanh & chuẩn học thuật |
| **Nguyễn Thị Trà My** | `24126136` | Thương mại Điện tử | **Nghiên cứu Kinh tế:** Ma trận phạt SLA, đường cong hư hại kho bãi, cấu trúc gói `B2B/B2C` & bảo hiểm |
| **Nguyễn Thị Thu Thảo** | `24126206` | Thương mại Điện tử | **Phân tích Thị trường:** Khảo sát chuỗi cung ứng khu Nam TP.HCM, định mức thủy kích & thuyết trình |
| **Nguyễn Ngọc Thiện** | `24126216` | Kỹ thuật Dữ liệu | **Kỹ sư Dữ liệu & GIS:** Pipeline dữ liệu ngập, bản đồ OSM 4 lớp, chuẩn hóa dữ liệu & đánh giá mô hình ML |
| **Nguyễn Quang Vinh** | `24133074` | Kỹ thuật Dữ liệu | **Kiến trúc sư Hệ thống:** Kiến trúc FastAPI 4 cổng SSE, bộ giải OR-Tools `VRPTW-F`/`MILP`, AI Copilot & kiểm thử |

### Giấy Phép
Dự án phát hành theo giấy phép **MIT License** — xem chi tiết tại [LICENSE](LICENSE).

---
<div align="center">
  <sub><strong>Flood Economic Commander (FEC 3.0)</strong> • HCMUTE • AI in Economics 2026 • <em>Con Người Trước Tài Sản — Hoa Hồng Nghịch Chu Kỳ — Minh Bạch Kiểm Toán SHA-256</em></sub>
</div>
