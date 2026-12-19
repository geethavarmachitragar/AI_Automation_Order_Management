from flask import Blueprint, jsonify, request
from app.extensions import db
from app.models import Product, OrderStatus
from app.services.pricing_service import calculate_price_estimate

catalog_bp = Blueprint("catalog_api", __name__, url_prefix="/api/catalog")


@catalog_bp.get("/products")
def list_products():
    q = Product.query.filter_by(is_active=True)

    search = (request.args.get("q") or "").strip()
    if search:
        like = f"%{search}%"
        q = q.filter(
            db.or_(
                Product.name.ilike(like),
                Product.sku.ilike(like),
                Product.material_type.ilike(like),
                Product.grade.ilike(like),
                Product.category.ilike(like),
                Product.description.ilike(like),
            )
        )

    material = (request.args.get("material_type") or "").strip()
    if material:
        q = q.filter(Product.material_type == material)

    category = (request.args.get("category") or "").strip()
    if category:
        q = q.filter(Product.category == category)

    grade = (request.args.get("grade") or "").strip()
    if grade:
        q = q.filter(Product.grade == grade)

    products = q.order_by(Product.material_type.asc(), Product.name.asc()).all()
    stock_filter = (request.args.get("stock_status") or "").strip()
    serialized = [p.to_dict(include_rules=False) for p in products]
    if stock_filter:
        serialized = [p for p in serialized if p["inventory"]["stock_status"] == stock_filter]

    return jsonify({"ok": True, "products": serialized, "count": len(serialized)})


@catalog_bp.get("/filters")
def get_filters():
    rows = Product.query.filter_by(is_active=True).all()
    materials = sorted({r.material_type for r in rows})
    categories = sorted({r.category for r in rows})
    grades = sorted({r.grade for r in rows})
    statuses = [s.to_dict() for s in OrderStatus.query.order_by(OrderStatus.sort_order.asc()).all()]
    return jsonify({
        "ok": True,
        "materials": materials,
        "categories": categories,
        "grades": grades,
        "statuses": statuses,
    })


@catalog_bp.get("/products/<int:product_id>")
def get_product(product_id: int):
    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product:
        return jsonify({"ok": False, "error": "Product not found."}), 404
    return jsonify({"ok": True, "product": product.to_dict(include_rules=True)})


@catalog_bp.post("/estimate")
def quick_estimate():
    data = request.get_json(silent=True) or {}
    try:
        pid = int(data.get("product_id"))
        qty = float(data.get("quantity"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Valid product_id and quantity are required."}), 400
    if qty <= 0:
        return jsonify({"ok": False, "error": "Quantity must be greater than zero."}), 400

    product = Product.query.filter_by(id=pid, is_active=True).first()
    if not product:
        return jsonify({"ok": False, "error": "Product not found."}), 404

    thickness = data.get("thickness_mm")
    est = calculate_price_estimate(
        product=product,
        quantity=qty,
        thickness_mm=float(thickness) if thickness not in (None, "") else None,
        dimensions=data.get("dimensions"),
    )
    return jsonify({"ok": True, "estimate": est})
