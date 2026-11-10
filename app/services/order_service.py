# -*- coding: utf-8 -*-
"""Logistics Orders Management Service (F04/F03 Operations)."""

import hashlib
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from app.models.schema import LogisticsOrder
from app.schemas.orders import (
    LogisticsOrderCreate,
    LogisticsOrderUpdate,
    OrderStatus,
    OrderPriority,
    OrdersBatchSummary,
)


def anonymize_customer(name: str) -> str:
    """Pseudonymize customer name to CUST_XXXX format (Decree 13/2023/ND-CP)."""
    clean_name = name.strip().lower()
    short_hash = hashlib.sha256(clean_name.encode("utf-8")).hexdigest()[:6].upper()
    return f"CUST_{short_hash}"


class OrderService:
    def __init__(self, db: Session):
        self.db = db

    def get_orders(
        self,
        dataset_version_id: Optional[str] = None,
        status: Optional[OrderStatus] = None,
        priority: Optional[OrderPriority] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[LogisticsOrder]:
        """Fetch logistics delivery orders with filters."""
        query = self.db.query(LogisticsOrder)
        if dataset_version_id:
            query = query.filter(LogisticsOrder.dataset_version_id == dataset_version_id)
        if status:
            query = query.filter(LogisticsOrder.order_status == status.value)
        if priority:
            query = query.filter(LogisticsOrder.priority == priority.value)
        return query.offset(skip).limit(limit).all()

    def get_order_by_id(self, order_id: str) -> Optional[LogisticsOrder]:
        """Fetch a single order by ID."""
        return self.db.query(LogisticsOrder).filter(LogisticsOrder.id == order_id).first()

    def create_order(self, data: LogisticsOrderCreate) -> LogisticsOrder:
        """Create a new delivery order with anonymized customer code."""
        if data.customer_name:
            cust_code = anonymize_customer(data.customer_name)
        elif data.customer_node_code:
            cust_code = data.customer_node_code
        else:
            cust_code = anonymize_customer("GENERAL_CUSTOMER")

        order = LogisticsOrder(
            dataset_version_id=data.dataset_version_id,
            destination_node=data.destination_node,
            customer_node_code=cust_code,
            order_value_vnd=data.order_value_vnd,
            deadline_hour=data.deadline_hour,
            sla_penalty_rate_vnd_per_hour=data.sla_penalty_rate_vnd_per_hour,
            priority=data.priority.value if hasattr(data.priority, "value") else str(data.priority),
            delivery_lat=data.delivery_lat,
            delivery_lng=data.delivery_lng,
            time_window_start_hour=data.time_window_start_hour,
            time_window_end_hour=data.time_window_end_hour,
            order_status=data.order_status.value if hasattr(data.order_status, "value") else str(data.order_status),
            weight_kg=data.weight_kg,
            volume_m3=data.volume_m3,
        )
        self.db.add(order)
        self.db.commit()
        self.db.refresh(order)
        return order

    def update_order(self, order_id: str, data: LogisticsOrderUpdate) -> Optional[LogisticsOrder]:
        """Update order properties."""
        order = self.get_order_by_id(order_id)
        if not order:
            return None

        update_dict = data.model_dump(exclude_unset=True)

        # TC-ERR-10: If destination node is updated after optimization, invalidate active plans
        if "destination_node" in update_dict and update_dict["destination_node"] != getattr(order, "destination_node"):
            from app.models.schema import OptimizationRun
            active_runs = self.db.query(OptimizationRun).filter(
                OptimizationRun.approval_status.in_(["PENDING_APPROVAL", "APPROVED"])
            ).all()
            for r in active_runs:
                r.approval_status = "STALE_REOPTIMIZE_REQUIRED"
                r.approval_notes = f"Kế hoạch bị hủy do đơn hàng {order_id} đổi đích đến {update_dict['destination_node']}. Cần chạy lại OR-Tools."

        for key, val in update_dict.items():
            if hasattr(val, "value"):
                setattr(order, key, val.value)
            else:
                setattr(order, key, val)

        self.db.commit()
        self.db.refresh(order)
        return order

    def delete_order(self, order_id: str) -> bool:
        """Delete an order."""
        order = self.get_order_by_id(order_id)
        if not order:
            return False
        self.db.delete(order)
        self.db.commit()
        return True

    def get_orders_summary(self, dataset_version_id: Optional[str] = None) -> OrdersBatchSummary:
        """Aggregate delivery order statistics and risk exposure."""
        query = self.db.query(LogisticsOrder)
        if dataset_version_id:
            query = query.filter(LogisticsOrder.dataset_version_id == dataset_version_id)

        orders = query.all()
        total = len(orders)
        if total == 0:
            return OrdersBatchSummary(
                total_orders=0,
                total_revenue_vnd=0,
                pending_count=0,
                dispatched_count=0,
                delivered_count=0,
                delayed_count=0,
                cancelled_count=0,
                critical_priority_count=0,
                high_priority_count=0,
                normal_priority_count=0,
                potential_sla_penalty_vnd=0,
                total_weight_kg=0.0,
                total_volume_m3=0.0,
            )

        tot_rev = sum(o.order_value_vnd for o in orders)
        pending = sum(1 for o in orders if o.order_status == OrderStatus.PENDING.value)
        dispatched = sum(1 for o in orders if o.order_status == OrderStatus.DISPATCHED.value)
        delivered = sum(1 for o in orders if o.order_status == OrderStatus.DELIVERED.value)
        delayed = sum(1 for o in orders if o.order_status == OrderStatus.DELAYED.value)
        cancelled = sum(1 for o in orders if o.order_status == OrderStatus.CANCELLED.value)

        critical = sum(1 for o in orders if o.priority == OrderPriority.CRITICAL.value)
        high = sum(1 for o in orders if o.priority == OrderPriority.HIGH.value)
        normal = sum(1 for o in orders if o.priority == OrderPriority.NORMAL.value)

        # Estimate potential SLA penalty (assume 1h breach for delayed orders)
        potential_sla = sum(o.sla_penalty_rate_vnd_per_hour for o in orders if o.order_status == OrderStatus.DELAYED.value)
        tot_weight = sum(o.weight_kg for o in orders)
        tot_vol = sum(o.volume_m3 for o in orders)

        return OrdersBatchSummary(
            total_orders=total,
            total_revenue_vnd=tot_rev,
            pending_count=pending,
            dispatched_count=dispatched,
            delivered_count=delivered,
            delayed_count=delayed,
            cancelled_count=cancelled,
            critical_priority_count=critical,
            high_priority_count=high,
            normal_priority_count=normal,
            potential_sla_penalty_vnd=potential_sla,
            total_weight_kg=round(tot_weight, 1),
            total_volume_m3=round(tot_vol, 1),
        )
