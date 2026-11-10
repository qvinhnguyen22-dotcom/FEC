# PROJECT CONTEXT: FLOOD ECONOMIC COMMANDER (FEC 2.1)

## 1. Thông Tin & Định Vị Dự Án
- **Tên dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)
- **Định vị giải pháp:** Nền tảng Trí tuệ Kinh tế Đô thị, Quản trị Rủi ro Tài chính & Điều phối Ứng phó Ngập lụt (Cyber-Physical Decision Support System).
- **Phạm vi địa lý trọng điểm:** TP. Hồ Chí Minh (khu vực trũng ngập phía Nam: Quận 7, Nhà Bè, Bình Chánh, Thủ Đức).
- **Tài liệu căn cứ tối cao:**
  1. `FEC_MASTER_SPECIFICATION_FINAL.docx` (Nguồn chân lý duy nhất - SSOT).
  2. `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx` (Hợp đồng kỹ thuật triển khai).

## 2. Mục Tiêu MVP
- Xây dựng một MVP FEC hoàn chỉnh, có khả năng khởi chạy thực tế và trình diễn end-to-end với bộ dữ liệu tổng hợp chuẩn mực.
- Hệ thống giải quyết trọn vẹn 3 "nỗi đau" kinh tế: Thủy kích động cơ xe tải (~35 triệu/xe), Thiệt hại hàng kho bãi (Depth-Damage Curve), Phạt vi phạm cam kết giao hàng SLA.
- Đạt được các KPI định lượng: Giảm $\ge 75\%$ tổn thất kinh tế (TEEL reduction), $0\%$ xe bị thủy kích, thời gian giải OR-Tools $< 5.0\text{s}$, thời gian biên dịch lệnh AI $< 2.0\text{s}$.

## 3. Nguyên Tắc ML-Ready (Dành Cho MVP Hiện Tại)
- **Không yêu cầu huấn luyện mô hình ML thật** trong phạm vi MVP hiện tại.
- **Sử dụng dữ liệu tổng hợp có nhãn** chuẩn mực (`[SYNTHETIC]`, `[SYNTHETIC_LABEL]`).
- **Sử dụng Rule-based / Baseline provider** khi thực hiện dự báo độ sâu ngập ($Depth_{fallback} = \max(0, Tide - Elevation)$).
- **Thiết kế Prediction Interface & Provider Abstraction:** Tách biệt hoàn toàn tầng gọi dự báo và tầng thuật toán tối ưu, sẵn sàng cắm mô hình LightGBM thật sau này mà không cần sửa core logic.
- **Minh bạch hóa tuyệt đối:** Tuyệt đối không tuyên bố mô hình demo là mô hình ML đã huấn luyện ngoài đời thực.

## 4. Ngăn Xếp Công Nghệ Chuẩn Hóa
- **Backend Core:** Python 3.12, FastAPI, Pydantic v2 (Serialization & Validation).
- **Optimization Engine:** Google OR-Tools 9.8+ (`pywrapcp` cho VRPTW-F và `pywraplp` cho MILP EROE).
- **Database Layer:** SQLAlchemy 2.0 hỗ trợ cấu hình kép: SQLite (cho demo offline/local) và PostgreSQL 16 + PostGIS (cho cloud staging/production).
- **Frontend UI:** React 18 + Vite / Next.js 14, Tailwind CSS, MapLibre GL JS vector maps (Dark Mode).
- **AI Integration:** Google Gemini 1.5 Flash (hoặc OpenAI structured outputs) với Tool Calling biên dịch khẩu lệnh tiếng Việt thành JSON constraints.

## 5. Kiến Trúc Tác Chiến Hai Chế Độ (Dual-Mode Operations)
- **MODE 1 (Quick Preset Scenarios):** Thao diễn nhanh 3 phút với 3 kịch bản cài sẵn (Triều cường Q7 ngày 20/10/2023, Mưa dông Thủ Đức, Ứng cứu khẩn cấp qua Chat AI).
- **MODE 2 (Custom Enterprise Ingestion):** Data Center Wizard 4 bước nạp tệp Excel/CSV 7-sheet thực tế của doanh nghiệp, kiểm định chất lượng và sinh kế hoạch điều phối riêng.
