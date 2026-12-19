from flask import Blueprint, g, jsonify, request
from app.models import Order, OrderStatus
from app.routes.auth_utils import login_required_api
from app.services.order_service import transition_order_status

orders_bp = Blueprint("orders_api", __name__, url_prefix="/api/orders")


@orders_bp.get("")
@login_required_api
def list_my_orders():
    q = Order.query.filter_by(customer_id=g.current_user.id)
    status_code = (request.args.get("status") or "").strip()
    if status_code:
        st = OrderStatus.query.filter_by(code=status_code).first()
        if st:
            q = q.filter(Order.status_id == st.id)
    orders = q.order_by(Order.created_at.desc()).all()
    return jsonify({"ok": True, "orders": [o.to_dict(include_details=True) for o in orders]})


@orders_bp.get("/<order_code>")
@login_required_api
def get_order_detail(order_code: str):
    order = Order.query.filter_by(order_code=order_code.strip().upper()).first()
    if not order:
        return jsonify({"ok": False, "error": f"Order '{order_code}' not found."}), 404
    if order.customer_id != g.current_user.id and not g.current_user.is_admin:
        return jsonify({"ok": False, "error": "Access denied: you can only view your own orders."}), 403

    pipeline = [
        s.to_dict()
        for s in OrderStatus.query.filter_by(is_side_state=False).order_by(OrderStatus.sort_order.asc()).all()
    ]
    data = order.to_dict(include_details=True, include_customer=g.current_user.is_admin)
    data["pipeline"] = pipeline
    return jsonify({"ok": True, "order": data})


@orders_bp.post("/<order_code>/cancel")
@login_required_api
def cancel_my_order(order_code: str):
    data = request.get_json(silent=True) or {}
    if not bool(data.get("explicit_confirmation", False)):
        return jsonify({"ok": False, "error": "Explicit confirmation is required to cancel an order."}), 400

    order = Order.query.filter_by(order_code=order_code.strip().upper()).first()
    if not order:
        return jsonify({"ok": False, "error": "Order not found."}), 404
    if order.customer_id != g.current_user.id and not g.current_user.is_admin:
        return jsonify({"ok": False, "error": "Access denied."}), 403

    if not g.current_user.is_admin and order.status.code not in ("pending_review", "confirmed"):
        return jsonify({
            "ok": False,
            "error": f"Orders in '{order.status.label}' cannot be cancelled online. Please contact staff support.",
        }), 400

    reason = str(data.get("reason") or "Cancelled by customer.").strip()
    res = transition_order_status(order, "cancelled", g.current_user, comment=reason)
    if not res.get("ok"):
        return jsonify(res), res.get("code", 400)
    return jsonify(res)
