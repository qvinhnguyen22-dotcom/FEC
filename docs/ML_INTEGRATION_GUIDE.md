# HƯỚNG DẪN TÍCH HỢP MÔ HÌNH HỌC MÁY THỰC TẾ (ML INTEGRATION GUIDE)

> **Dự án:** FLOOD ECONOMIC COMMANDER (FEC 2.1)  
> **Nguyên tắc nền tảng:** Kiến trúc sẵn sàng cho Machine Learning (ML-Ready Decoupled Architecture).  
> **Mục tiêu:** Hướng dẫn kỹ sư Data Science & MLOps cắm mô hình LightGBM thật (hoặc GNN/LSTM) vào hệ thống mà không cần sửa đổi bất kỳ dòng code nghiệp vụ tối ưu hóa (F04/F05) hay giao diện API nào.

---

## 1. Cơ Chế Phân Tầng Nhà Cung Cấp Dự Báo (Hierarchical Fallback)

Hệ thống quản trị dự báo ngập lụt (`FloodPredictionManager`) vận hành theo cơ chế phân cấp 3 tầng:

```
[Level 1: Production ML Engine] LightGBMModelProvider
       │
       ▼ (Nếu chưa có trọng số model binary hoặc inference timeout >200ms)
[Level 2: Calibrated Benchmark] SyntheticPredictionProvider
       │
       ▼ (Nếu mất radar thời gian thực hoặc trạm đo mất kết nối)
[Level 3: Hydrostatic Physics] RuleBasedHydrostaticProvider (DEM Fallback)
```

---

## 2. Quy Trình 4 Bước Tích Hợp Mô Hình Thật

### Bước 1: Huấn Luyện & Đóng Gói Trọng Số Mô Hình
Mô hình LightGBM hồi quy cây quyết định (Gradient Boosted Decision Trees) được huấn luyện trên chuỗi thời gian khí tượng thủy văn không gian.
Sau khi huấn luyện xong, lưu trọng số dưới định dạng text hoặc booster binary:
```python
import lightgbm as lgb

# Lưu mô hình đã huấn luyện
booster = model.booster_
booster.save_model("ml_registry/models/lightgbm_model.txt")
```

### Bước 2: Cập Nhật Thẻ Mô Hình (Model Card)
Chỉnh sửa tệp tin `ml_registry/models/lightgbm_v2_1.json`:
```json
{
  "model_id": "FEC_LIGHTGBM_NOWCASTING_Q7_V2.1",
  "model_type": "LightGBM Regressor (GBDT)",
  "framework": "LightGBM 4.5+",
  "trained_at": "2026-11-10T12:00:00Z",
  "readiness_status": "PRODUCTION_ACTIVE",
  "metrics": {
    "rmse_cm": 3.82,
    "mae_cm": 2.45,
    "r2_score": 0.942
  },
  "features_order": [
    "rainfall_accum_3h_mm",
    "peak_tide_level_m",
    "elevation_m",
    "distance_to_canal_m",
    "horizon_min",
    "drainage_density",
    "impervious_surface_ratio",
    "past_1h_tide_slope",
    "past_30m_rainfall_intensity",
    "v_factor_prior"
  ]
}
```

### Bước 3: Kích Hoạt Inference Trong `LightGBMModelProvider`
Tại tệp tin `app/services/flood_intelligence/lightgbm_stub_provider.py`:
Đổi `self.model_loaded = True` và nạp model:
```python
import lightgbm as lgb

class LightGBMModelProvider(BasePredictionProvider):
    def __init__(self):
        super().__init__()
        model_path = os.path.join(self.registry_dir, "lightgbm_model.txt")
        if os.path.exists(model_path):
            self.model = lgb.Booster(model_file=model_path)
            self.model_loaded = True
```

Khi suy luận:
```python
features = [
    rainfall_accum_3h_mm,
    peak_tide_level_m,
    elevation_m,
    canal_distance,
    horizon_min,
    # ...
]
predicted_depth = float(self.model.predict([features])[0])
# Tự động qua lớp clamp vật lý [0.0, 200.0] cm
```

### Bước 4: Chạy Kiểm Thử Chống Hồi Quy (Regression Testing)
Sau khi nạp mô hình, chạy lại toàn bộ test suite để xác nhận tính tương thích 100%:
```powershell
pytest tests/test_flood_intelligence.py tests/test_edge_cases.py -v
```

---

## 3. Rào Chắn An Toàn (Safety Guardrails) Bắt Buộc

Khi mô hình ML thật được nạp vào hệ thống, các rào chắn sau được tự động thực thi tại tầng `FloodPredictionManager`:
1. **Physical Clamping:** Độ sâu dự báo luôn được clamp `max(0.0, min(200.0, depth_cm))`. Mô hình ML tuyệt đối không thể đưa ra số âm làm sai lệch bộ giải OR-Tools.
2. **Speed Adjustment Factor:** Vận tốc di chuyển $v_{factor}$ được tự động tính theo công thức:
   $$v_{factor} = \max\left(0.15, 1.0 - \frac{depth}{45.0}\right)$$
3. **Lineage & Provenance Tracking:** Nhãn nguồn dữ liệu chuyển từ `[SYNTHETIC]` sang `[FORECAST]` minh bạch trong mọi response API và báo cáo xuất bản.
