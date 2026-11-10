# KNOWN ISSUES & RISK REGISTER (FEC 2.1)

Tài liệu này theo dõi toàn bộ các vấn đề kỹ thuật chưa xử lý, các giả định cần kiểm chứng và danh mục rủi ro trước khi bước vào triển khai mã nguồn:

## 1. Danh Mục Vấn Đề Chờ Xác Nhận (Unresolved Issues / TBDs)

| Mã TBD | Nội Dung Vấn Đề Cần Quyết Định | Tác Động Kỹ Thuật | Phương Án Mặc Định Cho MVP | Trạng Thái |
|---|---|---|---|---|
| **TBD-01** | Chọn React 18 + Vite hay Next.js 14 cho Frontend MVP? | Cấu trúc thư mục frontend và cơ chế routing. | Mặc định: React 18 + Vite (SPA nhẹ nhàng, nạp nhanh, zero server-side latency). | CHỜ USER XÁC NHẬN |
| **TBD-02** | Cơ sở dữ liệu ngày demo chạy SQLite offline hay Supabase Cloud? | Rủi ro đường truyền mạng 4G khi thuyết trình trước Ban Giám khảo. | Mặc định: SQLite offline cục bộ, cấu hình chuyển đổi qua biến `DATABASE_URL`. | CHỜ USER XÁC NHẬN |
| **TBD-03** | Nhà cung cấp LLM API cho Semantic Compiler (Gemini Flash vs GPT-4o-mini)? | Chi phí token và tốc độ phản hồi lệnh chat tiếng Việt. | Mặc định: Google Gemini 1.5 Flash (tốc độ $<1.0\text{s}$, miễn phí quota). | CHỜ USER XÁC NHẬN |
| **TBD-04** | Quy mô đơn hàng mẫu trong kịch bản demo (15 hay 30 điểm giao hàng)? | Thời gian thực thi thuật toán Google OR-Tools. | Mặc định: 15-20 điểm giao hàng để đảm bảo solver chạy $< 3.0\text{s}$. | CHỜ USER XÁC NHẬN |
| **TBD-05** | Hệ số phạt chi phí ngập $\alpha$ trong hàm chi phí VRPTW là bao nhiêu? | Độ nhạy của xe khi quyết định chọn chạy đường vòng. | Mặc định: $\alpha = 100.000\text{ VNĐ/cm}$ ngập khi độ sâu $> 15\text{cm}$. | CHỜ USER XÁC NHẬN |
| **TBD-06** | Doanh nghiệp thí điểm có cung cấp API GPS xe thời gian thực không? | Khả năng hiển thị vệt di chuyển xe live trên bản đồ GIS. | Mặc định: Sử dụng bộ giả lập GPS (`[SYNTHETIC_GPS_STREAM]`) cho bài demo. | CHỜ USER XÁC NHẬN |

## 2. Danh Mục Rủi Ro Kỹ Thuật & Biện Pháp Giảm Thiểu

| Mã Rủi Ro | Mô Tả Nguy Cơ Kỹ Thuật | Mức Độ | Biện Pháp Kiểm Soát & Dự Phòng (Mitigation Strategy) |
|---|---|---|---|
| **RSK-01** | Hết quota hoặc mất kết nối API LLM khi demo tính năng Chat AI. | Cao | Xây dựng bộ quy tắc Rule-based Regex Parser dự phòng; nếu LLM timeout quá 2s thì tự động chuyển sang parser cục bộ. |
| **RSK-02** | Đồ thị mạng lưới đường sá OpenStreetMap bị đứt đoạn (không liên thông). | Trung bình | Tích hợp thuật toán kiểm tra tính liên thông mạnh (Strongly Connected Components) ngay tại bước nạp dữ liệu hạ tầng. |
| **RSK-03** | Bài toán OR-Tools bị vô nghiệm (Infeasible) do ngập toàn bộ các cung đường. | Trung bình | Đã thiết kế giao thức phòng vệ khẩn cấp Hold & Protect; hệ thống tự động bắt trạng thái vô nghiệm và kích hoạt quy trình an toàn. |
| **RSK-04** | Tệp tin Excel nạp vào bị sai định dạng, thiếu cột hoặc sai đơn vị. | Cao | Thiết kế Data Center Wizard 4 bước với chức năng Column Mapping trực quan và 4 tầng Data Quality Rules loại bỏ dòng lỗi. |
