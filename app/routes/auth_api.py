from flask import Blueprint, g, jsonify, request, session
from app.extensions import db
from app.models import User, Notification
from app.routes.auth_utils import login_required_api

auth_bp = Blueprint("auth_api", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    phone = str(data.get("phone") or "").strip()
    company_name = str(data.get("company_name") or "").strip()
    default_address = str(data.get("default_address") or "").strip()

    if len(full_name) < 2:
        return jsonify({"ok": False, "error": "Full name is required."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"ok": False, "error": "Please enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"ok": False, "error": "Password must be at least 6 characters long."}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"ok": False, "error": "An account with this email already exists."}), 409

    user = User(
        full_name=full_name,
        email=email,
        phone=phone,
        company_name=company_name,
        default_address=default_address,
        role="customer",  # Public registration always creates customer role
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    session["user_id"] = user.id
    session.permanent = True
    return jsonify({"ok": True, "user": user.to_dict(include_private=True)}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")

    user = User.query.filter_by(email=email).first()
    if not user or not user.is_active or not user.check_password(password):
        return jsonify({"ok": False, "error": "Invalid email or password."}), 401

    session["user_id"] = user.id
    session.permanent = True
    return jsonify({"ok": True, "user": user.to_dict(include_private=True)})


@auth_bp.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@auth_bp.get("/me")
def me():
    if not g.current_user:
        return jsonify({"ok": True, "authenticated": False, "user": None})
    unread = Notification.query.filter_by(user_id=g.current_user.id, channel="in_app", status="sent").count()
    return jsonify({
        "ok": True,
        "authenticated": True,
        "user": g.current_user.to_dict(include_private=True),
        "unread_notifications": unread,
    })


@auth_bp.put("/profile")
@login_required_api
def update_profile():
    data = request.get_json(silent=True) or {}
    user = g.current_user
    if data.get("full_name"):
        user.full_name = str(data["full_name"]).strip()[:120]
    if "phone" in data:
        user.phone = str(data.get("phone") or "").strip()[:40]
    if "company_name" in data:
        user.company_name = str(data.get("company_name") or "").strip()[:160]
    if "default_address" in data:
        user.default_address = str(data.get("default_address") or "").strip()
    db.session.commit()
    return jsonify({"ok": True, "user": user.to_dict(include_private=True)})


@auth_bp.get("/notifications")
@login_required_api
def my_notifications():
    items = (
        Notification.query.filter_by(user_id=g.current_user.id, channel="in_app")
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return jsonify({"ok": True, "notifications": [n.to_dict() for n in items]})


@auth_bp.post("/notifications/mark-read")
@login_required_api
def mark_notifications_read():
    Notification.query.filter_by(user_id=g.current_user.id, channel="in_app", status="sent").update({"status": "read"})
    db.session.commit()
    return jsonify({"ok": True})
