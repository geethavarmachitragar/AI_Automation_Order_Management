from functools import wraps
from flask import g, jsonify, redirect, request, session, url_for
from app.models import User


def load_current_user() -> User | None:
    uid = session.get("user_id")
    if not uid:
        g.current_user = None
        return None
    user = User.query.get(uid)
    if not user or not user.is_active:
        session.pop("user_id", None)
        g.current_user = None
        return None
    g.current_user = user
    return user


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.current_user:
            return jsonify({"ok": False, "error": "Authentication required. Please sign in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.current_user:
            return jsonify({"ok": False, "error": "Authentication required."}), 401
        if not g.current_user.is_admin:
            return jsonify({"ok": False, "error": "Administrator access required."}), 403
        return fn(*args, **kwargs)
    return wrapper


def login_required_page(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.current_user:
            return redirect(url_for("pages.login_page", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def admin_required_page(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.current_user:
            return redirect(url_for("pages.login_page", next=request.path))
        if not g.current_user.is_admin:
            return redirect(url_for("pages.home_page"))
        return fn(*args, **kwargs)
    return wrapper
