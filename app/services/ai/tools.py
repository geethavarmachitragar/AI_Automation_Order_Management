import secrets
from datetime import datetime, timezone
from app.extensions import db
from app.models import Product, Order, SupportRequest, User, OrderDraft
from app.services.inventory_service import check_product_inventory
from app.services.pricing_service import calculate_price_estimate
from app.services.order_service import build_and_save_order_draft, confirm_draft_and_create_order
from app.services.notification_service import dispatch_notification


TOOL_DECLARATIONS = [
    {
        "name": "search_products",
        "description": "Find matching metal products, grades, standard dimensions, thickness ranges, and base prices in the MetalWorks catalogue database.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Free-text search term like '304 sheet', 'aluminum plate', 'copper busbar', 'pipe'."},
                "material_type": {"type": "string", "description": "Material filter such as Stainless Steel, Carbon Steel, Aluminum, Brass, Copper."},
                "grade": {"type": "string", "description": "Grade filter such as 304, 316L, A36, 1018, 6061-T6, 5052-H32, C360, C110, A992."},
                "category": {"type": "string", "description": "Product form such as Sheet, Plate, Pipe, Rod, Coil, Beam."},
            },
        },
    },
    {
        "name": "check_inventory",
        "description": "Retrieve live available quantity, reserved quantity, net stock, unit of measure, and warehouse location from the database.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "integer", "description": "Database product ID."},
                "requested_qty": {"type": "number", "description": "Optional quantity requested by the customer to verify stock sufficiency."},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "get_price_estimate",
        "description": "Calculate a price estimate using company-approved pricing rules stored in the database.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "integer", "description": "Database product ID."},
                "quantity": {"type": "number", "description": "Order quantity."},
                "thickness_mm": {"type": "number", "description": "Requested thickness in millimeters."},
                "dimensions": {"type": "string", "description": "Requested dimensions string (e.g., 4x8 ft)."},
            },
            "required": ["product_id", "quantity"],
        },
    },
    {
        "name": "prepare_order_summary",
        "description": "Validate specifications, look up live DB stock and approved pricing rules, and save a pending order draft summary awaiting explicit customer confirmation.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": {"type": "integer"},
                            "material_type": {"type": "string"},
                            "grade": {"type": "string"},
                            "category": {"type": "string"},
                            "dimensions": {"type": "string"},
                            "thickness_mm": {"type": "number"},
                            "quantity": {"type": "number"},
                            "item_notes": {"type": "string"},
                        },
                        "required": ["dimensions", "quantity"],
                    },
                },
                "delivery_address": {"type": "string"},
                "requested_delivery_date": {"type": "string", "description": "YYYY-MM-DD format."},
                "notes": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "create_order",
        "description": "Create an actual order in the database ONLY AFTER validation and explicit customer confirmation of a pending draft.",
        "parameters": {
            "type": "object",
            "properties": {
                "draft_code": {"type": "string", "description": "Pending draft code (e.g., DRF-XXXXXXXX)."},
                "explicit_confirmation": {"type": "boolean", "description": "True ONLY if the customer unmistakably confirmed placing the order."},
            },
            "required": ["draft_code", "explicit_confirmation"],
        },
    },
    {
        "name": "get_order_status",
        "description": "Retrieve the latest recorded status and history for an authorized customer order from the database.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_code": {"type": "string", "description": "Unique order ID such as MW-2026-0001."},
            },
        },
    },
    {
        "name": "request_human_support",
        "description": "Route unusual, custom/non-catalogue alloys, pricing disputes, or unresolved requests to authorized MetalWorks staff.",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Short summary of the custom/support request."},
                "details": {"type": "string", "description": "Detailed description of the customer requirement."},
                "order_code": {"type": "string", "description": "Optional related order code."},
                "extracted_specs": {"type": "object", "description": "Structured specs extracted so far."},
                "priority": {"type": "string", "enum": ["low", "normal", "high"]},
            },
            "required": ["topic", "details"],
        },
    },
]


def _tool_search_products(args: dict, ctx: dict) -> dict:
    q = Product.query.filter_by(is_active=True)
    if args.get("material_type"):
        q = q.filter(Product.material_type.ilike(f"%{args['material_type'].strip()}%"))
    if args.get("grade"):
        q = q.filter(Product.grade.ilike(f"%{args['grade'].strip()}%"))
    if args.get("category"):
        q = q.filter(Product.category.ilike(f"%{args['category'].strip()}%"))
    text = (args.get("query") or "").strip()
    if text:
        for token in text.split():
            if len(token) >= 2:
                like = f"%{token}%"
                q = q.filter(
                    db.or_(
                        Product.name.ilike(like),
                        Product.material_type.ilike(like),
                        Product.grade.ilike(like),
                        Product.category.ilike(like),
                        Product.sku.ilike(like),
                        Product.description.ilike(like),
                    )
                )
    products = q.order_by(Product.material_type.asc(), Product.name.asc()).limit(8).all()
    return {
        "count": len(products),
        "products": [
            {
                "id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "material_type": p.material_type,
                "grade": p.grade,
                "available_dimensions": p.available_dimensions,
                "thickness_range_mm": f"{p.thickness_min_mm} - {p.thickness_max_mm} mm" if p.thickness_min_mm is not None else "Standard",
                "standard_thickness_mm": p.standard_thickness_mm,
                "unit_of_measure": p.unit_of_measure,
                "base_price": float(p.base_price),
                "net_available_qty": p.inventory.net_available_qty if p.inventory else 0,
                "lead_time_days": p.lead_time_days,
            }
            for p in products
        ],
    }


def _tool_check_inventory(args: dict, ctx: dict) -> dict:
    try:
        pid = int(args["product_id"])
    except (KeyError, TypeError, ValueError):
        return {"found": False, "error": "Valid integer product_id is required."}
    req = args.get("requested_qty")
    return check_product_inventory(pid, requested_qty=float(req) if req is not None else None)


def _tool_get_price_estimate(args: dict, ctx: dict) -> dict:
    try:
        pid = int(args["product_id"])
        qty = float(args["quantity"])
    except (KeyError, TypeError, ValueError):
        return {"ok": False, "error": "Valid product_id and positive quantity are required."}
    if qty <= 0:
        return {"ok": False, "error": "Quantity must be greater than zero."}
    product = Product.query.get(pid)
    if not product or not product.is_active:
        return {"ok": False, "error": f"Product ID {pid} not found."}
    est = calculate_price_estimate(
        product=product,
        quantity=qty,
        thickness_mm=float(args["thickness_mm"]) if args.get("thickness_mm") is not None else None,
        dimensions=args.get("dimensions"),
    )
    est["ok"] = True
    return est


def _tool_prepare_order_summary(args: dict, ctx: dict) -> dict:
    user: User | None = ctx.get("user")
    session_id: int = ctx["session_id"]
    result = build_and_save_order_draft(
        session_id=session_id,
        user=user,
        raw_items=args.get("items") or [],
        delivery_address=args.get("delivery_address"),
        requested_delivery_date=args.get("requested_delivery_date"),
        notes=args.get("notes"),
    )
    if result.get("ok"):
        ctx["active_draft"] = result["draft"]
    return result


def _tool_create_order(args: dict, ctx: dict) -> dict:
    user: User | None = ctx.get("user")
    if not user:
        return {
            "ok": False,
            "requires_auth": True,
            "error": "Please sign in or create an account before placing an order.",
        }
    draft_code = str(args.get("draft_code") or "").strip()
    confirmed = bool(args.get("explicit_confirmation", False))
    result = confirm_draft_and_create_order(
        draft_code=draft_code,
        user=user,
        explicit_confirmation=confirmed,
        source="ai_chat_text",
    )
    if result.get("ok"):
        ctx["created_order"] = result["order"]
        ctx["active_draft"] = None
    return result


def _tool_get_order_status(args: dict, ctx: dict) -> dict:
    user: User | None = ctx.get("user")
    if not user:
        return {
            "ok": False,
            "requires_auth": True,
            "error": "For security and customer ownership verification, please sign in to track your order status.",
        }

    order_code = str(args.get("order_code") or "").strip().upper()
    if order_code:
        order = Order.query.filter_by(order_code=order_code).first()
        if not order:
            return {"ok": False, "error": f"No order found with ID '{order_code}'."}
        if order.customer_id != user.id and not user.is_admin:
            return {"ok": False, "error": "Access denied: you can only view orders belonging to your own account."}
        data = order.to_dict(include_details=True)
        ctx["order_tracking"] = data
        return {"ok": True, "order": data}

    # No specific order_code -> list latest orders for authenticated customer
    recent = (
        Order.query.filter_by(customer_id=user.id)
        .order_by(Order.created_at.desc())
        .limit(5)
        .all()
    )
    if not recent:
        return {"ok": True, "orders": [], "message": "You have not placed any orders yet."}
    ctx["order_tracking"] = recent[0].to_dict(include_details=True)
    return {
        "ok": True,
        "orders": [o.to_dict(include_details=False) for o in recent],
        "latest_order": ctx["order_tracking"],
    }


def _tool_request_human_support(args: dict, ctx: dict) -> dict:
    user: User | None = ctx.get("user")
    topic = str(args.get("topic") or "Custom / Unresolved Enquiry").strip()[:160]
    details = str(args.get("details") or "").strip()
    if not details:
        return {"ok": False, "error": "Please provide details for the support request."}
    priority = str(args.get("priority") or "normal").lower()
    if priority not in ("low", "normal", "high"):
        priority = "normal"

    ticket_code = f"SUP-{datetime.now(timezone.utc).year}-{secrets.token_hex(2).upper()}"
    while SupportRequest.query.filter_by(ticket_code=ticket_code).first():
        ticket_code = f"SUP-{datetime.now(timezone.utc).year}-{secrets.token_hex(2).upper()}"

    req = SupportRequest(
        ticket_code=ticket_code,
        customer_id=user.id if user else None,
        customer_email=user.email if user else None,
        order_code=str(args.get("order_code") or "").strip().upper() or None,
        topic=topic,
        details=details,
        extracted_specs_json=args.get("extracted_specs") or {},
        priority=priority,
        status="open",
    )
    db.session.add(req)
    db.session.flush()

    dispatch_notification(
        message_type="SUPPORT_ESCALATED",
        subject=f"Support Ticket Opened: {ticket_code} ({topic})",
        body=f"Your request '{topic}' has been routed to MetalWorks staff under ticket {ticket_code}.",
        user=user,
        extra_payload={"ticket_code": ticket_code, "priority": priority},
    )
    db.session.commit()
    ctx["support_ticket"] = req.to_dict()
    return {"ok": True, "ticket": ctx["support_ticket"]}


TOOL_HANDLERS = {
    "search_products": _tool_search_products,
    "check_inventory": _tool_check_inventory,
    "get_price_estimate": _tool_get_price_estimate,
    "prepare_order_summary": _tool_prepare_order_summary,
    "create_order": _tool_create_order,
    "get_order_status": _tool_get_order_status,
    "request_human_support": _tool_request_human_support,
}


def execute_tool(name: str, args: dict, ctx: dict) -> dict:
    handler = TOOL_HANDLERS.get(name)
    if not handler:
        return {"ok": False, "error": f"Unknown tool '{name}'."}
    try:
        return handler(args or {}, ctx)
    except Exception as exc:
        db.session.rollback()
        return {"ok": False, "error": f"Tool execution error: {exc}"}
