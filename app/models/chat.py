from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"

    id = db.Column(db.Integer, primary_key=True)
    session_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title = db.Column(db.String(160), nullable=False, default="New Order Enquiry")
    context_json = db.Column(db.JSON, nullable=True)  # Tracks live extracted spec checklist
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="chat_sessions")
    messages = db.relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at.asc()",
    )
    drafts = db.relationship(
        "OrderDraft",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="OrderDraft.created_at.desc()",
    )

    def to_dict(self, include_messages: bool = False) -> dict:
        data = {
            "id": self.id,
            "session_token": self.session_token,
            "user_id": self.user_id,
            "title": self.title,
            "context": self.context_json or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_messages:
            data["messages"] = [m.to_dict() for m in self.messages if m.role in ("user", "assistant")]
            active_draft = next((d for d in self.drafts if d.status == "pending"), None)
            data["active_draft"] = active_draft.to_dict() if active_draft else None
        return data


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)  # user | assistant | tool | system
    content = db.Column(db.Text, nullable=False)
    tool_name = db.Column(db.String(80), nullable=True)
    tool_payload_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    session = db.relationship("ChatSession", back_populates="messages")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "role": self.role,
            "content": self.content,
            "tool_name": self.tool_name,
            "meta": self.tool_payload_json or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OrderDraft(db.Model):
    __tablename__ = "order_drafts"

    id = db.Column(db.Integer, primary_key=True)
    draft_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    items_json = db.Column(db.JSON, nullable=False)
    total_estimate = db.Column(db.Numeric(14, 2), nullable=False, default=0)
    currency = db.Column(db.String(10), nullable=False, default="USD")
    delivery_address = db.Column(db.Text, nullable=True)
    requested_delivery_date = db.Column(db.String(40), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    warnings_json = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)  # pending | confirmed | cancelled | expired
    created_order_code = db.Column(db.String(40), nullable=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    session = db.relationship("ChatSession", back_populates="drafts")

    def to_dict(self) -> dict:
        return {
            "draft_code": self.draft_code,
            "session_token": self.session.session_token if self.session else None,
            "items": self.items_json or [],
            "total_estimate": float(self.total_estimate or 0),
            "currency": self.currency,
            "delivery_address": self.delivery_address or "",
            "requested_delivery_date": self.requested_delivery_date or "",
            "notes": self.notes or "",
            "warnings": self.warnings_json or [],
            "status": self.status,
            "created_order_code": self.created_order_code,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
