from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class SupportRequest(db.Model):
    __tablename__ = "support_requests"

    id = db.Column(db.Integer, primary_key=True)
    ticket_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    customer_email = db.Column(db.String(180), nullable=True)
    order_code = db.Column(db.String(40), nullable=True)
    topic = db.Column(db.String(160), nullable=False)
    details = db.Column(db.Text, nullable=False)
    extracted_specs_json = db.Column(db.JSON, nullable=True)
    priority = db.Column(db.String(20), nullable=False, default="normal")  # low | normal | high
    status = db.Column(db.String(30), nullable=False, default="open", index=True)  # open | in_progress | resolved
    staff_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    customer = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "ticket_code": self.ticket_code,
            "customer_id": self.customer_id,
            "customer_name": self.customer.full_name if self.customer else "Guest",
            "customer_email": self.customer_email or (self.customer.email if self.customer else ""),
            "order_code": self.order_code or "",
            "topic": self.topic,
            "details": self.details,
            "extracted_specs": self.extracted_specs_json or {},
            "priority": self.priority,
            "status": self.status,
            "staff_notes": self.staff_notes or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
