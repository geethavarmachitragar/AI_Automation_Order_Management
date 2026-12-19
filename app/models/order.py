from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class OrderStatus(db.Model):
    __tablename__ = "order_statuses"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    label = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=10)
    color_hex = db.Column(db.String(20), nullable=False, default="#22d3ee")
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    is_terminal = db.Column(db.Boolean, nullable=False, default=False)
    is_side_state = db.Column(db.Boolean, nullable=False, default=False)
    allowed_next_codes = db.Column(db.JSON, nullable=False, default=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "label": self.label,
            "description": self.description or "",
            "sort_order": self.sort_order,
            "color_hex": self.color_hex,
            "is_default": self.is_default,
            "is_terminal": self.is_terminal,
            "is_side_state": self.is_side_state,
            "allowed_next_codes": list(self.allowed_next_codes or []),
        }


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    status_id = db.Column(db.Integer, db.ForeignKey("order_statuses.id", ondelete="RESTRICT"), nullable=False, index=True)
    total_estimate = db.Column(db.Numeric(14, 2), nullable=False, default=0)
    currency = db.Column(db.String(10), nullable=False, default="USD")
    delivery_address = db.Column(db.Text, nullable=True)
    requested_delivery_date = db.Column(db.Date, nullable=True)
    customer_confirmed_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    confirmation_source = db.Column(db.String(40), nullable=False, default="ai_chat_card")
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    customer = db.relationship("User", back_populates="orders")
    status = db.relationship("OrderStatus")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    status_history = db.relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at.asc()",
    )
    notifications = db.relationship("Notification", back_populates="order", lazy="dynamic")

    def to_dict(self, include_details: bool = True, include_customer: bool = False) -> dict:
        data = {
            "id": self.id,
            "order_code": self.order_code,
            "customer_id": self.customer_id,
            "status": self.status.to_dict() if self.status else None,
            "current_status_code": self.status.code if self.status else None,
            "current_status_label": self.status.label if self.status else None,
            "total_estimate": float(self.total_estimate or 0),
            "currency": self.currency,
            "delivery_address": self.delivery_address or "",
            "requested_delivery_date": self.requested_delivery_date.isoformat() if self.requested_delivery_date else None,
            "customer_confirmed_at": self.customer_confirmed_at.isoformat() if self.customer_confirmed_at else None,
            "confirmation_source": self.confirmation_source,
            "notes": self.notes or "",
            "item_count": len(self.items),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_customer and self.customer:
            data["customer"] = self.customer.to_dict(include_private=True)
        if include_details:
            data["items"] = [i.to_dict() for i in self.items]
            data["status_history"] = [h.to_dict() for h in self.status_history]
        return data


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    product_name = db.Column(db.String(160), nullable=False)
    material_type = db.Column(db.String(80), nullable=False)
    grade = db.Column(db.String(60), nullable=False)
    dimensions = db.Column(db.String(120), nullable=False)
    thickness_mm = db.Column(db.Float, nullable=True)
    quantity = db.Column(db.Float, nullable=False)
    unit_of_measure = db.Column(db.String(40), nullable=False, default="sheet")
    unit_price_snapshot = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    line_total = db.Column(db.Numeric(14, 2), nullable=False, default=0)
    is_custom = db.Column(db.Boolean, nullable=False, default=False)
    item_notes = db.Column(db.Text, nullable=True)

    order = db.relationship("Order", back_populates="items")
    product = db.relationship("Product")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "material_type": self.material_type,
            "grade": self.grade,
            "dimensions": self.dimensions,
            "thickness_mm": self.thickness_mm,
            "quantity": float(self.quantity),
            "unit_of_measure": self.unit_of_measure,
            "unit_price_snapshot": float(self.unit_price_snapshot or 0),
            "line_total": float(self.line_total or 0),
            "is_custom": self.is_custom,
            "item_notes": self.item_notes or "",
        }


class OrderStatusHistory(db.Model):
    __tablename__ = "order_status_history"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_status = db.Column(db.String(80), nullable=True)
    new_status = db.Column(db.String(80), nullable=False)
    actor_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_name = db.Column(db.String(120), nullable=False, default="System")
    actor_role = db.Column(db.String(30), nullable=False, default="system")
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    order = db.relationship("Order", back_populates="status_history")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_id": self.order_id,
            "previous_status": self.previous_status,
            "new_status": self.new_status,
            "actor_user_id": self.actor_user_id,
            "actor_name": self.actor_name,
            "actor_role": self.actor_role,
            "comment": self.comment or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
