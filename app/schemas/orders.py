# -*- coding: utf-8 -*-
"""Pydantic schemas for Logistics Orders Management (F04/F03 entities)."""

from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    DELIVERED = "DELIVERED"
    DELAYED = "DELAYED"
    CANCELLED = "CANCELLED"


class OrderPriority(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    NORMAL = "NORMAL"


class LogisticsOrderBase(BaseModel):
    destination_node: str = Field(default="NODE_01", description="Mã nút giao hàng trên đồ thị GIS")
    customer_node_code: str = Field(default="CUST_HASHED", description="Mã khách hàng đã ẩn danh theo NĐ 13/2023")
    order_value_vnd: int = Field(default=10000000, ge=0, description="Giá trị đơn hàng bằng tiền mặt (VNĐ)")
    deadline_hour: float = Field(default=11.0, ge=0.0, le=24.0, description="Hạn chót cam kết giao hàng (giờ)")
    sla_penalty_rate_vnd_per_hour: int = Field(default=500000, ge=0, description="Đơn giá phạt vi phạm cam kết SLA (VNĐ/giờ trễ)")
    priority: OrderPriority = Field(default=OrderPriority.NORMAL, description="Mức độ ưu tiên của đơn hàng")
    delivery_lat: float = Field(default=10.7350, ge=10.0, le=11.5, description="Vĩ độ điểm giao hàng (WGS84)")
    delivery_lng: float = Field(default=106.7250, ge=106.0, le=107.5, description="Kinh độ điểm giao hàng (WGS84)")
    time_window_start_hour: float = Field(default=7.0, ge=0.0, le=24.0, description="Khung giờ bắt đầu nhận hàng")
    time_window_end_hour: float = Field(default=11.0, ge=0.0, le=24.0, description="Khung giờ kết thúc nhận hàng")
    order_status: OrderStatus = Field(default=OrderStatus.PENDING, description="Trạng thái đơn hàng")
    weight_kg: float = Field(default=50.0, ge=0.0, description="Khối lượng kiện hàng (kg)")
    volume_m3: float = Field(default=0.5, ge=0.0, description="Thể tích kiện hàng (m3)")

    @field_validator("time_window_end_hour")
    def validate_window(cls, v, values):
        return v


class LogisticsOrderCreate(LogisticsOrderBase):
    dataset_version_id: str = Field(description="ID phiên bản dataset")
    customer_name: Optional[str] = Field(default=None, description="Tên khách hàng thực tế (sẽ được tự động băm/ẩn danh)")


class LogisticsOrderUpdate(BaseModel):
    destination_node: Optional[str] = None
    order_value_vnd: Optional[int] = Field(default=None, ge=0)
    deadline_hour: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    sla_penalty_rate_vnd_per_hour: Optional[int] = Field(default=None, ge=0)
    priority: Optional[OrderPriority] = None
    delivery_lat: Optional[float] = Field(default=None, ge=10.0, le=11.5)
    delivery_lng: Optional[float] = Field(default=None, ge=106.0, le=107.5)
    time_window_start_hour: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    time_window_end_hour: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    order_status: Optional[OrderStatus] = None
    weight_kg: Optional[float] = Field(default=None, ge=0.0)
    volume_m3: Optional[float] = Field(default=None, ge=0.0)


class LogisticsOrderResponse(LogisticsOrderBase):
    id: str
    dataset_version_id: str

    model_config = {"from_attributes": True}


class OrdersBatchSummary(BaseModel):
    total_orders: int
    total_revenue_vnd: int
    pending_count: int
    dispatched_count: int
    delivered_count: int
    delayed_count: int
    cancelled_count: int
    critical_priority_count: int
    high_priority_count: int
    normal_priority_count: int
    potential_sla_penalty_vnd: int
    total_weight_kg: float
    total_volume_m3: float
