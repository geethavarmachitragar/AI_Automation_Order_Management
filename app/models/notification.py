from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    message_type = db.Column(db.String(60), nullable=False)  # ORDER_CONFIRMED, STATUS_UPDATED, SUPPORT_ESCALATED, ORDER_CANCELLED
    channel = db.Column(db.String(30), nullable=False, default="in_app")  # in_app | email | n8n_webhook
    recipient = db.Column(db.String(255), nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="sent", index=True)  # pending | sent | failed | skipped | read
    error_message = db.Column(db.Text, nullable=True)
    sent_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")
    order = db.relationship("Order", back_populates="notifications")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "order_id": self.order_id,
            "order_code": self.order.order_code if self.order else None,
            "message_type": self.message_type,
            "channel": self.channel,
            "recipient": self.recipient or "",
            "subject": self.subject,
            "body": self.body,
            "status": self.status,
            "error_message": self.error_message or "",
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
