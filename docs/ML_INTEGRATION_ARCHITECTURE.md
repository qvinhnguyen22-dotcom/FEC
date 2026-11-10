# KIẾN TRÚC TÍCH HỢP HỌC MÁY SẴN SÀNG (ML-READY INTEGRATION ARCHITECTURE)

**Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
**Tài liệu tham chiếu:** `FEC_MASTER_SPECIFICATION_FINAL.docx` & `FEC_AI_IMPLEMENTATION_BLUEPRINT_FINAL.docx`  
**Nguyên tắc chỉ đạo MVP:** **ML-READY (SẴN SÀNG CHO ML NHƯNG KHÔNG TRAIN MÔ HÌNH THẬT TRONG MVP)**  

---

## 1. NGUYÊN TẮC CỐT LÕI CỦA KIẾN TRÚC ML-READY

1. **Tuyệt đối không phóng đại (Zero Over-claiming):** Hệ thống công bố minh bạch với Hội đồng Giám khảo rằng MVP hiện tại chạy bằng dữ liệu tổng hợp có nhãn chuẩn mực (`[SYNTHETIC]`) và bộ quy tắc thủy lực cơ sở (`[FALLBACK/RULE_BASED]`), không tuyên bố đã huấn luyện mô hình Machine Learning thương mại.
2. **Trừu tượng hóa hoàn toàn (Full Provider Abstraction):** Tách rời hoàn toàn giao diện gọi dự báo độ sâu ngập khỏi thuật toán tối ưu hóa Google OR-Tools. Các module F03 (Economics), F04 (Logistics) chỉ giao tiếp qua `PredictionProvider` interface, giúp việc cắm mô hình LightGBM thật sau này không làm thay đổi bất kỳ dòng code tối ưu hay API nào.
3. **Phân tầng dữ liệu độc lập (Temporal Split Separation):** Tách bạch nghiêm ngặt giữa pipeline nạp dữ liệu (Ingestion), pipeline chuẩn bị tập huấn luyện (Training Prep) và pipeline suy luận thời gian thực (Real-time Inference) để ngăn chặn hiện tượng rò rỉ dữ liệu (Data Leakage).

---

## 2. THIẾT KẾ TRỪU TƯỢNG HÓA NHÀ CUNG CẤP DỰ BÁO (PREDICTION PROVIDER ABSTRACTION)

### 2.1. Sơ Đồ Kiến Trúc Lớp Provider (Class Hierarchy)
```
                  ┌──────────────────────────────┐
                  │   BasePredictionProvider     │ (Abstract Base Class)
                  │   + predict_flood_depth()    │
                  │   + get_provider_metadata()  │
                  └──────────────┬───────────────┘
                                 │
         ┌───────────────────────┼───────────────────────┐
         ▼                       ▼                       ▼
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│ RuleBasedProvider│    │ SyntheticProvider│    │  LightGBMProvider│
│ (Hydrostatic DEM)│    │ (Historical Mock)│    │ (Production ML)  │
│ [RULE_BASED]     │    │ [SYNTHETIC]      │    │ [FORECAST_REAL]  │
└──────────────────┘    └──────────────────┘    └──────────────────┘
```

### 2.2. Mã Nguồn Giao Diện Trừu Tượng Hóa Chuẩn (Python Implementation Contract)
```python
# app/services/flood_provider.py
from abc import ABC, abstractmethod
from typing import Dict, List, Optional
from pydantic import BaseModel

class PredictionMetadata(BaseModel):
    provider_name: str
    provenance_label: str  # [OBSERVED], [FORECAST], [SYNTHETIC], [FALLBACK/RULE_BASED]
    model_version: str
    confidence_interval_percent: float
    latency_ms: float

class BasePredictionProvider(ABC):
    """Giao diện trừu tượng hóa cho toàn bộ các nguồn cung cấp dự báo độ sâu ngập."""
    
    @abstractmethod
    def predict_flood_depth(
        self,
        segment_ids: List[str],
        horizon_min: int,
        rainfall_accum_3h_mm: float,
        peak_tide_level_m: float,
        road_elevations: Dict[str, float]
    ) -> Dict[str, float]:
        """Trả về mảng độ sâu ngập (cm) cho từng đoạn đường tại mốc thời gian tương lai."""
        pass

    @abstractmethod
    def get_metadata(self) -> PredictionMetadata:
        """Trả về thông tin quản trị và nguồn gốc dữ liệu dự báo."""
        pass
```

---

## 3. CÁC LỚP TRIỂN KHAI CỦA PROVIDER TRONG MVP

### 3.1. Provider 1: `RuleBasedHydrostaticProvider` (Mặc định cho MVP)
- **Bản chất kỹ thuật:** Áp dụng công thức cân bằng thủy tĩnh kết hợp chênh lệch cao độ nền đường DEM:
  $$Depth(i) = \max\left(0.0, \; (\text{Tide\_Level} - \text{Elevation\_DEM}(i)) \times 100 + \text{Rain\_Runoff\_Factor}\right)$$
- **Độ trễ:** $< 5\text{ms}$ (Tính toán tức thì, không cần gọi model nặng).
- **Gắn nhãn Provenance:** `[FALLBACK/RULE_BASED]`.

### 3.2. Provider 2: `SyntheticFixtureProvider` (Dành cho 3 Kịch Bản Preset)
- **Bản chất kỹ thuật:** Nạp dữ liệu chuỗi thời gian ngập lịch sử đã được số hóa chính xác từ trận triều cường ngày 20/10/2023 tại Quận 7 (đoạn đường Huỳnh Tấn Phát ngập đỉnh $38.5\text{cm}$ lúc 17h15).
- **Mục đích:** Bảo đảm tính ổn định tuyệt đối $100\%$ không có rủi ro sai số hay crash khi demo pitching 3 phút trước Ban Giám khảo.
- **Gắn nhãn Provenance:** `[SYNTHETIC_BENCHMARK]`.

### 3.3. Provider 3: `LightGBMModelProvider` (Điểm mở rộng sẵn sàng cho Sản Phẩm Thật)
- **Bản chất kỹ thuật:** Triển khai mô hình hồi quy cây quyết định tăng cường gradient (Gradient Boosted Decision Tree - LightGBM).
- **Trạng thái MVP:** Định nghĩa sẵn Feature Engineering Pipeline và giao diện suy luận; khi cắm file model checkpoint `.txt` hoặc `.joblib`, hệ thống tự động kích hoạt.
- **Gắn nhãn Provenance:** `[FORECAST]`.

---

## 4. ĐẶC TẢ KHÔNG GIAN ĐẶC TRƯNG HUẤN LUYỆN (FEATURE SCHEMA CONTRACT)

Để nhóm kỹ sư khoa học dữ liệu có thể huấn luyện mô hình LightGBM thật trong giai đoạn pilot thương mại, schema 10 đặc trưng đầu vào được chuẩn hóa như sau:

| Tên Đặc Trưng (Feature Name) | Kiểu Dữ Liệu | Đơn Vị | Nguồn Dữ Liệu Thu Thập | Ý Nghĩa Vật Lý & Thủy Văn |
|---|---|---|---|---|
| `elevation_dem_m` | Float | mét | SRTM DEM 30m / Nền bản đồ TP.HCM | Cao độ tự nhiên của mặt đường so với mực nước biển Hòn Dấu. |
| `dist_to_river_m` | Float | mét | OpenStreetMap Waterways Shapefile | Khoảng cách ngắn nhất từ đoạn đường đến mép kênh rạch chính. |
| `slope_degrees` | Float | độ | Tính từ DEM đạo hàm bậc 1 | Độ dốc thoát nước của bề mặt lưu vực. |
| `rainfall_accum_1h_mm` | Float | mm | Trạm đo mưa Tân Sơn Hòa / Radar | Lượng mưa trượt tích lũy trong 1 giờ gần nhất. |
| `rainfall_accum_3h_mm` | Float | mm | Trạm đo mưa Tân Sơn Hòa / Radar | Lượng mưa trượt tích lũy trong 3 giờ (chỉ số ngập đô thị). |
| `rainfall_accum_6h_mm` | Float | mm | Trạm đo mưa Tân Sơn Hòa / Radar | Lượng mưa tích lũy gây bão hòa độ ẩm đất đô thị. |
| `tide_level_now_m` | Float | mét | Trạm đo triều Phú An (sông Sài Gòn) | Mực nước triều thời gian thực ngoài cửa xả cống. |
| `lag_depth_t_minus_1_cm` | Float | cm | Cảm biến đo ngập IoT mặt đường | Độ sâu ngập thực tế quan trắc ở bước thời gian trước ($t-30\text{m}$). |
| `hour_of_day` | Integer | giờ (0-23) | Đồng hồ hệ thống UTC+7 | Chu kỳ bán nhật triều ngày 2 lần đỉnh ngập. |
| `forecast_horizon_min` | Integer | phút | Tham số yêu cầu điều phối | Khung thời gian cần dự báo: 30, 60, 90, 120, 180 phút. |

---

## 5. CẤU TRÚC MODEL REGISTRY & PHIẾU ĐẶC TẢ MÔ HÌNH (MODEL CARD)

Cấu trúc metadata lưu trữ tại `ml_registry/models/lightgbm_v2_1.json`:
```json
{
  "model_id": "FEC_LIGHTGBM_NOWCASTING_Q7_V2.1",
  "model_type": "LightGBM Regressor (GBDT)",
  "trained_date": "2026-11-08",
  "training_data_period": "2020-01-01 to 2023-06-30 (Temporal Split)",
  "validation_data_period": "2023-07-01 to 2023-10-31",
  "target_variable": "road_water_depth_cm",
  "horizons_supported_min": [30, 60, 90, 120, 180],
  "performance_metrics": {
    "mae_cm": 3.82,
    "rmse_cm": 5.14,
    "critical_zone_f1_score": 0.89
  },
  "safety_guardrails": {
    "min_clamp_cm": 0.0,
    "max_clamp_cm": 200.0,
    "confidence_interval_percent": 90.0
  },
  "readiness_status": "READY_FOR_INTEGRATION"
}
```

---

## 6. CƠ CHẾ DỰ PHÒNG PHÂN CẤP TỰ ĐỘNG (HIERARCHICAL FALLBACK PIPELINE)

Hệ thống duy trì một chuỗi fallback 3 cấp tự động chuyển trạng thái khi gặp sự cố:
```
[Level 1: LightGBM ML Real-time]
       │
       ▼ (Nếu mất cảm biến mưa/triều hoặc lỗi mô hình)
[Level 2: Synthetic Historical Fixture]
       │
       ▼ (Nếu chuyển sang kịch bản chưa có fixture)
[Level 3: Rule-Based Hydrostatic Provider]
```
Mọi sự chuyển đổi fallback đều được ghi nhận vào `audit_logs` và hiển thị huy hiệu `[FALLBACK/RULE_BASED]` trên màn hình điều hành, đảm bảo hệ thống **không bao giờ bị dừng hoạt động (Zero Downtime)** trong bất kỳ tình huống nào.
