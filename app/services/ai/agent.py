import secrets
from app.extensions import db
from app.models import ChatSession, ChatMessage, OrderDraft, User
from app.services.ai.llm_adapter import run_llm_turn


def get_or_create_session(session_token: str | None, user: User | None) -> ChatSession:
    if session_token:
        chat = ChatSession.query.filter_by(session_token=session_token).first()
        if chat:
            # Bind guest session to user once they log in
            if user and chat.user_id is None:
                chat.user_id = user.id
                db.session.commit()
            return chat

    chat = ChatSession(
        session_token=secrets.token_hex(16),
        user_id=user.id if user else None,
        title="New Order Enquiry",
        context_json={},
    )
    db.session.add(chat)
    db.session.commit()
    return chat


def process_chat_message(session: ChatSession, user_message: str, user: User | None) -> dict:
    clean_msg = (user_message or "").strip()
    if not clean_msg:
        return {"ok": False, "error": "Message cannot be empty."}

    # Auto-title new session from first user message
    if session.title == "New Order Enquiry":
        session.title = clean_msg[:56] + ("..." if len(clean_msg) > 56 else "")

    history = [
        {"role": m.role, "content": m.content}
        for m in session.messages
        if m.role in ("user", "assistant")
    ]

    user_msg_row = ChatMessage(session_id=session.id, role="user", content=clean_msg)
    db.session.add(user_msg_row)
    db.session.commit()

    active_draft_row = (
        OrderDraft.query.filter_by(session_id=session.id, status="pending")
        .order_by(OrderDraft.created_at.desc())
        .first()
    )

    ctx = {
        "session_id": session.id,
        "user": user,
        "extracted_specs": dict(session.context_json or {}),
        "active_draft": active_draft_row.to_dict() if active_draft_row else None,
        "order_tracking": None,
        "created_order": None,
        "support_ticket": None,
    }

    reply, tool_log, provider_used = run_llm_turn(clean_msg, history, ctx)

    # Persist updated extracted specs
    session.context_json = ctx.get("extracted_specs") or {}
    meta_payload = {
        "provider": provider_used,
        "tools_used": [t["tool"] for t in tool_log if not t["tool"].startswith("_")],
    }
    if ctx.get("order_tracking"):
        meta_payload["order_tracking"] = ctx["order_tracking"]
    if ctx.get("created_order"):
        meta_payload["created_order"] = ctx["created_order"]
    if ctx.get("support_ticket"):
        meta_payload["support_ticket"] = ctx["support_ticket"]

    assistant_msg_row = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=reply,
        tool_name=",".join(meta_payload["tools_used"]) if meta_payload["tools_used"] else None,
        tool_payload_json=meta_payload,
    )
    db.session.add(assistant_msg_row)
    db.session.commit()

    return {
        "ok": True,
        "session_token": session.session_token,
        "session_title": session.title,
        "provider_used": provider_used,
        "message": assistant_msg_row.to_dict(),
        "extracted_specs": session.context_json,
        "active_draft": ctx.get("active_draft"),
        "order_tracking": ctx.get("order_tracking"),
        "created_order": ctx.get("created_order"),
        "support_ticket": ctx.get("support_ticket"),
        "tools_used": meta_payload["tools_used"],
    }
