from flask import Blueprint, current_app, g, jsonify, request
from app.extensions import db
from app.models import ChatSession, OrderDraft
from app.routes.auth_utils import login_required_api
from app.services.ai.agent import get_or_create_session, process_chat_message
from app.services.order_service import confirm_draft_and_create_order

chat_bp = Blueprint("chat_api", __name__, url_prefix="/api/chat")


@chat_bp.get("/sessions")
def list_sessions():
    token = (request.args.get("session_token") or "").strip()
    if g.current_user:
        sessions = (
            ChatSession.query.filter_by(user_id=g.current_user.id)
            .order_by(ChatSession.updated_at.desc())
            .limit(20)
            .all()
        )
        return jsonify({
            "ok": True,
            "provider": current_app.config.get("LLM_PROVIDER", "demo"),
            "sessions": [s.to_dict(include_messages=False) for s in sessions],
        })
    if token:
        chat = ChatSession.query.filter_by(session_token=token, user_id=None).first()
        return jsonify({
            "ok": True,
            "provider": current_app.config.get("LLM_PROVIDER", "demo"),
            "sessions": [chat.to_dict(include_messages=False)] if chat else [],
        })
    return jsonify({"ok": True, "provider": current_app.config.get("LLM_PROVIDER", "demo"), "sessions": []})


@chat_bp.post("/sessions")
def create_session():
    chat = get_or_create_session(None, g.current_user)
    return jsonify({"ok": True, "session": chat.to_dict(include_messages=True)}), 201


@chat_bp.get("/sessions/<session_token>")
def get_session(session_token: str):
    chat = ChatSession.query.filter_by(session_token=session_token).first()
    if not chat:
        return jsonify({"ok": False, "error": "Chat session not found."}), 404
    if chat.user_id is not None:
        if not g.current_user or (chat.user_id != g.current_user.id and not g.current_user.is_admin):
            return jsonify({"ok": False, "error": "Not authorized to view this conversation."}), 403
    return jsonify({
        "ok": True,
        "provider": current_app.config.get("LLM_PROVIDER", "demo"),
        "session": chat.to_dict(include_messages=True),
    })


@chat_bp.post("/message")
def send_message():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    token = str(data.get("session_token") or "").strip() or None
    if not message:
        return jsonify({"ok": False, "error": "Message cannot be empty."}), 400

    chat = get_or_create_session(token, g.current_user)
    if chat.user_id is not None and (not g.current_user or (chat.user_id != g.current_user.id and not g.current_user.is_admin)):
        return jsonify({"ok": False, "error": "Not authorized to post in this session."}), 403

    result = process_chat_message(chat, message, g.current_user)
    status_code = 200 if result.get("ok") else 400
    return jsonify(result), status_code


@chat_bp.post("/drafts/<draft_code>/confirm")
@login_required_api
def confirm_draft(draft_code: str):
    data = request.get_json(silent=True) or {}
    explicit = bool(data.get("explicit_confirmation", False))
    res = confirm_draft_and_create_order(
        draft_code=draft_code,
        user=g.current_user,
        explicit_confirmation=explicit,
        delivery_address=data.get("delivery_address"),
        requested_delivery_date=data.get("requested_delivery_date"),
        notes=data.get("notes"),
        source="ai_chat_card",
    )
    if not res.get("ok"):
        return jsonify(res), res.get("code", 400)
    return jsonify(res), 201


@chat_bp.post("/drafts/<draft_code>/cancel")
def cancel_draft(draft_code: str):
    draft = OrderDraft.query.filter_by(draft_code=draft_code).first()
    if not draft:
        return jsonify({"ok": False, "error": "Draft not found."}), 404
    if draft.user_id is not None:
        if not g.current_user or (draft.user_id != g.current_user.id and not g.current_user.is_admin):
            return jsonify({"ok": False, "error": "Not authorized."}), 403
    if draft.status != "pending":
        return jsonify({"ok": False, "error": f"Draft is already {draft.status}."}), 409
    draft.status = "cancelled"
    db.session.commit()
    return jsonify({"ok": True, "draft": draft.to_dict()})
