# HƯỚNG DẪN THAO DIỄN SẢN PHẨM (FEC 2.1 DEMO GUIDE)

> **Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
> **Mục tiêu:** Trình diễn trọn vẹn giá trị kinh tế vi mô và năng lực điều hành thực chiến của hệ thống trong 3 phút (Pitching) hoặc 7 phút (Kỹ thuật chuyên sâu).

---

## 1. Kịch Bản Pitching 3 Phút Chinh Phục Ban Giám Khảo (3-Minute Winning Pitch)

### Phút 01: Nỗi Đau Doanh Nghiệp & Con Số Tổn Thất Đỏ Rực (Baseline Loss)
1. **Mở trình duyệt:** Truy cập [http://localhost:8000/dashboard](http://localhost:8000/dashboard).
2. **Chỉ tay vào màn hình:**
   - *"Kính thưa Ban Giám khảo, đây là tình hình thực tế ngày 20/10/2023 tại Quận 7: Triều cường 1.68m kết hợp mưa lớn 85mm."*
   - *"Nếu doanh nghiệp vận hành theo cách truyền thống, thẻ KPI màu đỏ cho thấy tổn thất kinh tế vi mô (**Baseline TEEL**) lên tới **186.200.000 VNĐ**."*
   - *"Trong đó: 2 xe tải nhẹ bị ngập sâu thủy kích gây thiệt hại 70 triệu VNĐ; phạt hợp đồng do giao chậm 22 đơn hàng là 14.2 triệu VNĐ; và nước tràn vào kho Huỳnh Tấn Phát hủy hoại 102 triệu VNĐ hàng tồn kho."*

### Phút 02: Ra Lệnh Bằng Tiếng Việt Tự Nhiên (Semantic AI Directive)
1. **Tại thanh khẩu lệnh AI (Directive Input):**
   Gõ nguyên văn hoặc chọn mẫu:
   ```text
   Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, cấp thêm ngân sách làm thêm 10 triệu đồng, nếu ngập sâu quá 25cm cho xe dừng chờ nước rút.
   ```
2. **Bấm "Phân Tích & Điều Phối":**
   - *"Không cần cấu hình phức tạp, Trợ lý AI Compiler của FEC tự động bóc tách: Ý định điều phối né ngập, lọc đơn hàng giá trị cao, đặt trần ngân sách 10 triệu, và áp dụng chiến lược 'Dừng chờ nước rút' (Hold & Wait). Mọi tham số đều đi qua lớp kiểm duyệt an toàn (Safety Guardrails) trước khi nạp vào bộ giải."*

### Phút 03: Phép Màu Vận Trù Học Google OR-Tools & Con Số Tiết Kiệm (Prescriptive Economics)
1. **Quan sát kết quả tức thì trên Dashboard:**
   - Bộ giải OR-Tools định tuyến lại 4 xe tải: Xe chuyển cung đường né điểm ngập sâu Huỳnh Tấn Phát, xe điều chỉnh giờ xuất bến sớm hơn 45 phút.
   - Bộ giải MILP SCIP cấp 2 máy bơm di động và 4 nhân sự bảo vệ kho Huỳnh Tấn Phát với chi phí can thiệp chỉ **1.715.000 VNĐ**.
2. **Chỉ tay vào các con số xanh rực:**
   - *"Tổn thất tối ưu (**Optimized TEEL**) giảm từ 186.2 triệu xuống chỉ còn **34.400.000 VNĐ**!"*
   - *"Tổn thất phòng ngừa được (**Avoided Loss**) đạt **151.800.000 VNĐ**."*
   - *"Lợi ích kinh tế ròng (**NEB**) sau khi trừ sạch chi phí can thiệp đạt **150.085.000 VNĐ**."*
   - *"Hệ số hoàn vốn đầu tư ứng phó (**ROI Multiplier**) đạt kỷ lục **88.5x** — Mỗi 1 đồng chi ra cho máy bơm cứu lại được 88.5 đồng tài sản!"*
3. **Kết bài vang dội:**
   - *"FEC 2.1 không phải là phần mềm xem thời tiết. FEC 2.1 là cỗ máy bảo vệ dòng tiền cho chuỗi cung ứng đô thị!"*

---

## 2. Kịch Bản Thao Diễn Chi Tiết 15 Bước (Screen-by-Screen Walkthrough)

| Bước | Hành Động Trên Giao Diện | Thao Tác Cụ Thể | Kết Quả Kỳ Vọng |
|---|---|---|---|
| **01** | Kiểm tra dịch vụ | Truy cập [http://localhost:8000/health](http://localhost:8000/health) | Trả về `{"status": "success", "data": {"status": "HEALTHY", "database": "CONNECTED"}}` |
| **02** | Đăng nhập hệ thống | Mở `/dashboard`, đăng nhập `dispatcher_q7` / `Dispatcher@2026` | Đăng nhập thành công, lưu JWT Token |
| **03** | Chọn Dataset | Mở `/datacenter`, chọn dataset `DSV_Q7_HISTORICAL_OCT2023` | Hiển thị 7 sheet dữ liệu logistics |
| **04** | Kiểm định 4 tầng | Bấm "Kiểm định chất lượng dữ liệu" | Báo cáo đạt 98.4%, không lỗi schema, băm biển số PII SHA-256 |
| **05** | Bản đồ ngập GIS | Mở `/flood-map`, kéo thanh trượt Time-Slider từ +30m đến +180m | Mực nước đổi màu động; các trạm Huỳnh Tấn Phát, Trần Xuân Soạn báo động Đỏ |
| **06** | Kiểm tra an toàn đội xe | Chuyển tab "Đội xe" trên Dashboard | Xe tải 2.5T có wading depth 30cm báo `REROUTE_MANDATORY` với ngập 38cm |
| **07** | Xem tổn thất Baseline | Quan sát thẻ KPI đỏ tại Dashboard | Baseline TEEL: 186.200.000 VNĐ (Logistics: 84.2M, Kho: 102M) |
| **08** | Nhập khẩu lệnh tiếng Việt | Nhập chỉ thị vào ô "Khẩu Lệnh AI" | Hiển thị tóm tắt ý định: Trích xuất ngân sách, đơn ưu tiên, giờ deadline |
| **09** | Tạo phương án điều phối | Bấm "Biên dịch & Sinh kế hoạch" | Hệ thống đóng gói Payload chuẩn Pydantic |
| **10** | Chạy tối ưu hóa OR-Tools | Bấm "Chạy tối ưu hóa toàn diện" | OR-Tools tìm ra nghiệm OPTIMAL dưới 3.5 giây |
| **11** | Đối chuẩn hiệu quả | Xem bảng so sánh tài chính | Tổn thất giảm 81.5%, NEB đạt 150.085M VNĐ, ROI 88.5x |
| **12** | Mô phỏng What-If | Chọn preset "Siêu ngập kỷ lục 1.80m" | Mô phỏng lại toàn trình, so sánh đa kịch bản song song |
| **13** | Phê duyệt phương án | Bấm "Phê duyệt kế hoạch" kèm ghi chú giải trình | Trạng thái chuyển thành `APPROVED`, sau đó bấm `Ban hành lệnh` chuyển `EXECUTED` |
| **14** | Xem nhật ký kiểm toán | Mở modal "Lịch sử kiểm toán" | Bản ghi bất biến ghi nhận: Người duyệt, thời gian UTC+7, snapshot trước/sau |
| **15** | Xuất báo cáo chuyên nghiệp | Bấm "Xuất Báo Cáo In Ấn" hoặc "Tải CSV" | Tải file CSV điều vận, file CSV sổ cái và mở trang HTML chuẩn in A4 (`@media print`) |

---

## 3. Bộ Khẩu Lệnh Tiếng Việt Mẫu Dành Cho Trợ Lý AI (F06)

Người thao diễn có thể sao chép trực tiếp các câu lệnh sau vào ô chỉ thị trên Dashboard:

### Mẫu 1: Ưu tiên đơn hàng & Giới hạn ngân sách
```text
Ưu tiên đơn hàng giá trị cao tại vùng ngập nặng, không vượt ngân sách 20 triệu.
```
*Kết quả bóc tách:* Intent `LOGISTICS_DISPATCH_OVERRIDE`, Priority `HIGH_VALUE`, Overtime Budget `20,000,000 VNĐ`.

### Mẫu 2: Giao hàng bệnh viện & Khung giờ hạn chót
```text
Ưu tiên giao đơn hàng Bệnh viện Quận 7 trước 16h30, cấp ngân sách làm thêm 5 triệu đồng, nếu đường ngập quá 25cm thì cho xe dừng chờ nước rút.
```
*Kết quả bóc tách:* Priority `ORD_MED_HOSP_Q7`, Deadline `16.5h`, Wading depth `25.0cm`, Strategy `HOLD_AND_WAIT`.

### Mẫu 3: Điều phối nguồn lực bảo vệ kho bãi
```text
Điều phối máy bơm di động và nhân sự ứng cứu các kho xung yếu, trần ngân sách can thiệp 15 triệu.
```
*Kết quả bóc tách:* Intent `EMERGENCY_RESOURCE_ALLOCATION`, Mitigation budget `15,000,000 VNĐ`.

### Mẫu 4: Kích hoạt phòng vệ khẩn cấp cực đoan (Hold & Protect)
```text
Tình hình ngập sâu nguy hiểm, kích hoạt khẩn cấp hold and protect khóa toàn bộ xe xuất bến.
```
*Kết quả bóc tách:* Intent `TRIGGER_EMERGENCY_HOLD`, `force_contingency = True`, khóa xe tại bãi, miễn trừ phạt SLA Force Majeure.

---

## 4. Bảng Số Liệu Đối Chuẩn Kiểm Chuẩn Quận 7 (20/10/2023)

Để chứng minh cỗ máy tính toán thực tế, người thuyết trình sử dụng bảng số liệu kiểm chuẩn độc lập sau:

| Chỉ số kinh tế vi mô | Phương án Thụ động (Baseline) | Phương án Tối ưu (FEC Optimized) | Hiệu quả Đạt Được |
|---|---|---|---|
| **Xe chết máy / thủy kích** | 2 xe (70.000.000 VNĐ) | **0 xe (0 VNĐ)** | **Né ngập 100%** |
| **Đơn hàng trễ hạn SLA** | 22 đơn (14.200.000 VNĐ) | **2 đơn (2.400.000 VNĐ)** | **Giảm 83.1% vi phạm** |
| **Thiệt hại kho bãi (hàng ướt)** | 102.000.000 VNĐ | **32.000.000 VNĐ** | **Cứu được 70.000.000 VNĐ** |
| **Tổng tổn thất kinh tế (TEEL)** | **186.200.000 VNĐ** | **34.400.000 VNĐ** | **Tiết kiệm 81.5%** |
| **Chi phí can thiệp ứng phó** | 0 VNĐ | **1.715.000 VNĐ** | 2 bơm (5h) + 4 nhân sự (4h) |
| **Lợi ích kinh tế ròng (NEB)** | -186.200.000 VNĐ | **+150.085.000 VNĐ** | **Dương 150 triệu VNĐ** |
| **Hệ số sinh lời đầu tư (ROI)** | N/A | **88.5x** | **Đầu tư siêu hiệu quả** |
