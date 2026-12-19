from flask import Blueprint, g, render_template, abort
from app.models import Product, OrderStatus
from app.routes.auth_utils import login_required_page, admin_required_page

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def home_page():
    featured = Product.query.filter_by(is_active=True).order_by(Product.id.asc()).limit(6).all()
    statuses = OrderStatus.query.filter_by(is_side_state=False).order_by(OrderStatus.sort_order.asc()).all()
    return render_template("home.html", featured=featured, statuses=statuses)


@pages_bp.get("/catalog")
def catalog_page():
    return render_template("catalog.html")


@pages_bp.get("/catalog/<int:product_id>")
def product_detail_page(product_id: int):
    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product:
        abort(404)
    return render_template("product_detail.html", product=product.to_dict(include_rules=True))


@pages_bp.get("/assistant")
def assistant_page():
    return render_template("assistant.html")


@pages_bp.get("/track")
def track_page():
    return render_template("track.html")


@pages_bp.get("/orders")
@login_required_page
def orders_page():
    return render_template("orders.html")


@pages_bp.get("/orders/<order_code>")
@login_required_page
def order_detail_page(order_code: str):
    return render_template("order_detail.html", order_code=order_code.upper())


@pages_bp.get("/profile")
@login_required_page
def profile_page():
    return render_template("profile.html")


@pages_bp.get("/login")
def login_page():
    return render_template("login.html")


@pages_bp.get("/register")
def register_page():
    return render_template("register.html")


# ---------- Admin Pages ----------

@pages_bp.get("/admin")
@admin_required_page
def admin_dashboard_page():
    return render_template("admin/dashboard.html", admin_section="overview")


@pages_bp.get("/admin/orders")
@admin_required_page
def admin_orders_page():
    return render_template("admin/orders.html", admin_section="orders")


@pages_bp.get("/admin/inventory")
@admin_required_page
def admin_inventory_page():
    return render_template("admin/inventory.html", admin_section="inventory")


@pages_bp.get("/admin/statuses")
@admin_required_page
def admin_statuses_page():
    return render_template("admin/statuses.html", admin_section="statuses")


@pages_bp.get("/admin/support")
@admin_required_page
def admin_support_page():
    return render_template("admin/support.html", admin_section="support")


@pages_bp.get("/admin/notifications")
@admin_required_page
def admin_notifications_page():
    return render_template("admin/notifications.html", admin_section="notifications")
