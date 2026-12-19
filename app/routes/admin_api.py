from decimal import Decimal
from flask import Blueprint, g, jsonify, request
from sqlalchemy import func
from app.extensions import db
from app.models import (
    User,
    Product,
    PricingRule,
    Inventory,
    Order,
    OrderStatus,
    SupportRequest,
    Notification,
)
from app.routes.auth_utils import admin_required_api
from app.services.order_service import transition_order_status
from app.services.notification_service import dispatch_notification

admin_bp = Blueprint("admin_api", __name__, url_prefix="/api/admin")


@admin_bp.get("/overview")
@admin_required_api
def overview():
    total_orders = Order.query.count()
    pending_status = OrderStatus.query.filter_by(code="pending_review").first()
    pending_orders = Order.query.filter_by(status_id=pending_status.id).count() if pending_status else 0
    total_customers = User.query.filter_by(role="customer").count()
    open_tickets = SupportRequest.query.filter(SupportRequest.status != "resolved").count()
    total_revenue = db.session.query(func.coalesce(func.sum(Order.total_estimate), 0)).scalar() or 0

    products = Product.query.filter_by(is_active=True).all()
    low_stock_items = [
        p.to_dict()
        for p in products
        if p.inventory and p.inventory.net_available_qty <= float(p.inventory.reorder_level)
    ]

    statuses = OrderStatus.query.order_by(OrderStatus.sort_order.asc()).all()
    status_breakdown = []
    for st in statuses:
        cnt = Order.query.filter_by(status_id=st.id).count()
        status_breakdown.append({
            "code": st.code,
            "label": st.label,
            "color_hex": st.color_hex,
            "count": cnt,
        })

    recent_orders = [
        o.to_dict(include_details=False, include_customer=True)
        for o in Order.query.order_by(Order.created_at.desc()).limit(6).all()
    ]
    recent_notifications = [
        n.to_dict() for n in Notification.query.order_by(Notification.created_at.desc()).limit(8).all()
    ]

    return jsonify({
        "ok": True,
        "kpis": {
            "total_orders": total_orders,
            "pending_review": pending_orders,
            "total_customers": total_customers,
            "open_support_tickets": open_tickets,
            "low_stock_count": len(low_stock_items),
            "estimated_pipeline_value": float(total_revenue),
        },
        "status_breakdown": status_breakdown,
        "low_stock_items": low_stock_items,
        "recent_orders": recent_orders,
        "recent_notifications": recent_notifications,
    })


@admin_bp.get("/orders")
@admin_required_api
def list_all_orders():
    q = Order.query
    status_code = (request.args.get("status") or "").strip()
    if status_code:
        st = OrderStatus.query.filter_by(code=status_code).first()
        if st:
            q = q.filter(Order.status_id == st.id)
    search = (request.args.get("q") or "").strip()
    if search:
        like = f"%{search}%"
        q = q.join(User, Order.customer_id == User.id).filter(
            db.or_(Order.order_code.ilike(like), User.full_name.ilike(like), User.email.ilike(like))
        )
    orders = q.order_by(Order.created_at.desc()).all()
    statuses = [s.to_dict() for s in OrderStatus.query.order_by(OrderStatus.sort_order.asc()).all()]
    return jsonify({
        "ok": True,
        "orders": [o.to_dict(include_details=True, include_customer=True) for o in orders],
        "statuses": statuses,
    })


@admin_bp.post("/orders/<order_code>/status")
@admin_required_api
def update_order_status(order_code: str):
    data = request.get_json(silent=True) or {}
    new_code = str(data.get("status_code") or "").strip()
    comment = str(data.get("comment") or "").strip()
    force = bool(data.get("force", False))

    order = Order.query.filter_by(order_code=order_code.strip().upper()).first()
    if not order:
        return jsonify({"ok": False, "error": "Order not found."}), 404

    res = transition_order_status(order, new_code, g.current_user, comment=comment, force=force)
    if not res.get("ok"):
        return jsonify(res), res.get("code", 400)
    return jsonify(res)


# ---------- Products & Inventory ----------

@admin_bp.get("/products")
@admin_required_api
def admin_list_products():
    products = Product.query.order_by(Product.is_active.desc(), Product.material_type.asc(), Product.name.asc()).all()
    return jsonify({"ok": True, "products": [p.to_dict(include_rules=True) for p in products]})


@admin_bp.post("/products")
@admin_required_api
def create_product():
    data = request.get_json(silent=True) or {}
    required = ("sku", "name", "category", "material_type", "grade", "available_dimensions", "base_price")
    for field in required:
        if not str(data.get(field) or "").strip():
            return jsonify({"ok": False, "error": f"'{field}' is required."}), 400
    sku = str(data["sku"]).strip().upper()
    if Product.query.filter_by(sku=sku).first():
        return jsonify({"ok": False, "error": f"SKU '{sku}' already exists."}), 409

    prod = Product(
        sku=sku,
        name=str(data["name"]).strip(),
        category=str(data["category"]).strip(),
        material_type=str(data["material_type"]).strip(),
        grade=str(data["grade"]).strip(),
        available_dimensions=str(data["available_dimensions"]).strip(),
        thickness_min_mm=float(data["thickness_min_mm"]) if data.get("thickness_min_mm") not in (None, "") else None,
        thickness_max_mm=float(data["thickness_max_mm"]) if data.get("thickness_max_mm") not in (None, "") else None,
        standard_thickness_mm=float(data["standard_thickness_mm"]) if data.get("standard_thickness_mm") not in (None, "") else None,
        unit_of_measure=str(data.get("unit_of_measure") or "sheet").strip(),
        base_price=Decimal(str(data["base_price"])),
        description=str(data.get("description") or "").strip(),
        lead_time_days=int(data.get("lead_time_days") or 5),
        supports_custom=bool(data.get("supports_custom", True)),
        is_active=True,
    )
    db.session.add(prod)
    db.session.flush()

    inv = Inventory(
        product_id=prod.id,
        available_qty=float(data.get("available_qty") or 0),
        reserved_qty=0,
        unit_of_measure=prod.unit_of_measure,
        reorder_level=float(data.get("reorder_level") or 15),
        warehouse_location=str(data.get("warehouse_location") or "Bay A-01").strip(),
    )
    db.session.add(inv)
    db.session.add(
        PricingRule(
            product_id=prod.id,
            rule_name="Standard Base Tier",
            min_qty=1,
            max_qty=None,
            unit_price=prod.base_price,
            thickness_factor_per_mm=Decimal("0"),
            is_active=True,
        )
    )
    db.session.commit()
    return jsonify({"ok": True, "product": prod.to_dict(include_rules=True)}), 201


@admin_bp.put("/products/<int:product_id>")
@admin_required_api
def update_product_and_inventory(product_id: int):
    prod = Product.query.get(product_id)
    if not prod:
        return jsonify({"ok": False, "error": "Product not found."}), 404
    data = request.get_json(silent=True) or {}

    for field in ("name", "category", "material_type", "grade", "available_dimensions", "unit_of_measure", "description"):
        if field in data and data[field] is not None:
            setattr(prod, field, str(data[field]).strip())
    if data.get("base_price") is not None:
        prod.base_price = Decimal(str(data["base_price"]))
    if "lead_time_days" in data and data["lead_time_days"] not in (None, ""):
        prod.lead_time_days = int(data["lead_time_days"])
    if "is_active" in data:
        prod.is_active = bool(data["is_active"])

    if not prod.inventory:
        prod.inventory = Inventory(product_id=prod.id, unit_of_measure=prod.unit_of_measure)
    inv = prod.inventory
    if "available_qty" in data and data["available_qty"] not in (None, ""):
        qty = float(data["available_qty"])
        if qty < 0:
            return jsonify({"ok": False, "error": "Stock quantity cannot be negative."}), 400
        inv.available_qty = qty
    if "reserved_qty" in data and data["reserved_qty"] not in (None, ""):
        inv.reserved_qty = max(0.0, float(data["reserved_qty"]))
    if "reorder_level" in data and data["reorder_level"] not in (None, ""):
        inv.reorder_level = max(0.0, float(data["reorder_level"]))
    if "warehouse_location" in data and data["warehouse_location"] is not None:
        inv.warehouse_location = str(data["warehouse_location"]).strip()

    db.session.commit()
    return jsonify({"ok": True, "product": prod.to_dict(include_rules=True)})


@admin_bp.post("/products/<int:product_id>/pricing-rules")
@admin_required_api
def add_pricing_rule(product_id: int):
    prod = Product.query.get(product_id)
    if not prod:
        return jsonify({"ok": False, "error": "Product not found."}), 404
    data = request.get_json(silent=True) or {}
    rule = PricingRule(
        product_id=prod.id,
        rule_name=str(data.get("rule_name") or "Volume Tier").strip(),
        min_qty=float(data.get("min_qty") or 1),
        max_qty=float(data["max_qty"]) if data.get("max_qty") not in (None, "") else None,
        unit_price=Decimal(str(data.get("unit_price") or prod.base_price)),
        thickness_factor_per_mm=Decimal(str(data.get("thickness_factor_per_mm") or 0)),
        is_active=True,
    )
    db.session.add(rule)
    db.session.commit()
    return jsonify({"ok": True, "rule": rule.to_dict()}), 201


@admin_bp.delete("/pricing-rules/<int:rule_id>")
@admin_required_api
def delete_pricing_rule(rule_id: int):
    rule = PricingRule.query.get(rule_id)
    if not rule:
        return jsonify({"ok": False, "error": "Rule not found."}), 404
    db.session.delete(rule)
    db.session.commit()
    return jsonify({"ok": True})


# ---------- Configurable Statuses ----------

@admin_bp.get("/statuses")
@admin_required_api
def list_statuses():
    rows = OrderStatus.query.order_by(OrderStatus.sort_order.asc()).all()
    return jsonify({"ok": True, "statuses": [s.to_dict() for s in rows]})


@admin_bp.put("/statuses/<int:status_id>")
@admin_required_api
def update_status_config(status_id: int):
    st = OrderStatus.query.get(status_id)
    if not st:
        return jsonify({"ok": False, "error": "Status not found."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("label"):
        st.label = str(data["label"]).strip()[:80]
    if "description" in data:
        st.description = str(data.get("description") or "").strip()[:255]
    if data.get("color_hex"):
        st.color_hex = str(data["color_hex"]).strip()[:20]
    if "sort_order" in data and data["sort_order"] not in (None, ""):
        st.sort_order = int(data["sort_order"])
    if "allowed_next_codes" in data and isinstance(data["allowed_next_codes"], list):
        st.allowed_next_codes = [str(c).strip() for c in data["allowed_next_codes"] if str(c).strip()]
    db.session.commit()
    return jsonify({"ok": True, "status": st.to_dict()})


# ---------- Support Escalations ----------

@admin_bp.get("/support")
@admin_required_api
def list_support():
    rows = SupportRequest.query.order_by(SupportRequest.created_at.desc()).all()
    return jsonify({"ok": True, "tickets": [t.to_dict() for t in rows]})


@admin_bp.put("/support/<int:ticket_id>")
@admin_required_api
def update_support(ticket_id: int):
    ticket = SupportRequest.query.get(ticket_id)
    if not ticket:
        return jsonify({"ok": False, "error": "Support ticket not found."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("status") in ("open", "in_progress", "resolved"):
        ticket.status = data["status"]
    if "staff_notes" in data:
        ticket.staff_notes = str(data.get("staff_notes") or "").strip()
    if data.get("priority") in ("low", "normal", "high"):
        ticket.priority = data["priority"]
    db.session.commit()
    return jsonify({"ok": True, "ticket": ticket.to_dict()})


# ---------- Notifications & Automation Logs ----------

@admin_bp.get("/notifications")
@admin_required_api
def list_notifications():
    rows = Notification.query.order_by(Notification.created_at.desc()).limit(100).all()
    return jsonify({"ok": True, "notifications": [n.to_dict() for n in rows]})


@admin_bp.post("/notifications/test")
@admin_required_api
def send_test_notification():
    res = dispatch_notification(
        message_type="TEST_EVENT",
        subject="MetalWorks Automation Test Ping",
        body="This is a test notification generated from the Admin Notifications console.",
        user=g.current_user,
        extra_payload={"triggered_by": g.current_user.email},
    )
    db.session.commit()
    return jsonify({"ok": True, "created": [n.to_dict() for n in res]})
