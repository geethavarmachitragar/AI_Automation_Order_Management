from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from flask import current_app
from app.extensions import db
from app.models import (
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    OrderDraft,
    Product,
    User,
)
from app.services.validation_service import validate_order_item_spec, validate_delivery_date
from app.services.pricing_service import calculate_price_estimate
from app.services.inventory_service import check_product_inventory
from app.services.notification_service import dispatch_notification


def _utcnow():
    return datetime.now(timezone.utc)


def _generate_order_code() -> str:
    year = _utcnow().year
    prefix = f"MW-{year}-"
    last = Order.query.filter(Order.order_code.like(f"{prefix}%")).order_by(Order.id.desc()).first()
    if last:
        try:
            seq = int(last.order_code.split("-")[-1]) + 1
        except ValueError:
            seq = Order.query.count() + 1
    else:
        seq = 1
    candidate = f"{prefix}{seq:04d}"
    while Order.query.filter_by(order_code=candidate).first():
        seq += 1
        candidate = f"{prefix}{seq:04d}"
    return candidate


def _generate_draft_code() -> str:
    return f"DRF-{secrets.token_hex(4).upper()}"


def get_default_status() -> OrderStatus:
    st = OrderStatus.query.filter_by(is_default=True).first()
    if not st:
        st = OrderStatus.query.order_by(OrderStatus.sort_order.asc()).first()
    if not st:
        raise ValueError("Order statuses are not configured. Run database/seed_data.py first.")
    return st


def build_and_save_order_draft(
    session_id: int,
    user: User | None,
    raw_items: list[dict],
    delivery_address: str | None = None,
    requested_delivery_date: str | None = None,
    notes: str | None = None,
) -> dict:
    """Validates items, fetches live DB stock & approved prices, and stores a pending draft."""
    if not raw_items or not isinstance(raw_items, list):
        return {"ok": False, "errors": ["At least one metal product item is required to prepare an order summary."]}

    parsed_date, date_err = validate_delivery_date(requested_delivery_date)
    if date_err:
        return {"ok": False, "errors": [date_err]}

    validated_items = []
    all_errors = []
    all_warnings = []
    total_estimate = Decimal("0.00")

    for idx, raw in enumerate(raw_items, start=1):
        product = None
        pid = raw.get("product_id")
        if pid:
            product = Product.query.get(int(pid))
        elif raw.get("sku"):
            product = Product.query.filter_by(sku=str(raw["sku"]).strip()).first()
        elif raw.get("material_type") or raw.get("grade"):
            q = Product.query.filter_by(is_active=True)
            if raw.get("material_type"):
                q = q.filter(Product.material_type.ilike(f"%{raw['material_type']}%"))
            if raw.get("grade"):
                q = q.filter(Product.grade.ilike(f"%{raw['grade']}%"))
            if raw.get("category"):
                q = q.filter(Product.category.ilike(f"%{raw['category']}%"))
            product = q.first()

        norm, errs, warns = validate_order_item_spec(raw, product=product)
        if errs:
            all_errors.extend([f"Item {idx}: {e}" for e in errs])
            continue
        all_warnings.extend([f"Item {idx}: {w}" for w in warns])

        if product:
            est = calculate_price_estimate(
                product=product,
                quantity=norm["quantity"],
                thickness_mm=norm["thickness_mm"],
                dimensions=norm["dimensions"],
            )
            inv = check_product_inventory(product.id, requested_qty=norm["quantity"])
            norm["unit_price_snapshot"] = est["estimated_unit_price"]
            norm["line_total"] = est["estimated_line_total"]
            norm["pricing_rule"] = est["rule_applied"]
            norm["available_qty"] = inv["net_available_qty"]
            norm["sufficient_stock"] = inv["sufficient_stock"]
            norm["stock_status"] = inv["stock_status"]
            if not inv["sufficient_stock"]:
                all_warnings.append(
                    f"Item {idx} ({product.name}): only {inv['net_available_qty']} {product.unit_of_measure} currently available (requested {norm['quantity']}). Staff review required for restock/custom lead time."
                )
            total_estimate += Decimal(str(est["estimated_line_total"]))
        else:
            norm["unit_price_snapshot"] = 0.0
            norm["line_total"] = 0.0
            norm["pricing_rule"] = "Custom Quote Required"
            norm["available_qty"] = 0.0
            norm["sufficient_stock"] = False
            norm["stock_status"] = "custom"
            norm["is_custom"] = True
            all_warnings.append(f"Item {idx} is a custom/unlisted material — staff will provide an approved quote.")

        validated_items.append(norm)

    if all_errors:
        return {"ok": False, "errors": all_errors, "warnings": all_warnings}

    # Supersede older pending drafts in this session
    OrderDraft.query.filter_by(session_id=session_id, status="pending").update({"status": "cancelled"})

    expiry_mins = current_app.config.get("DRAFT_EXPIRY_MINUTES", 60)
    final_address = (delivery_address or (user.default_address if user else "") or "").strip()

    draft = OrderDraft(
        draft_code=_generate_draft_code(),
        session_id=session_id,
        user_id=user.id if user else None,
        items_json=validated_items,
        total_estimate=total_estimate,
        currency=current_app.config.get("CURRENCY", "USD"),
        delivery_address=final_address,
        requested_delivery_date=parsed_date.isoformat() if parsed_date else None,
        notes=(notes or "").strip(),
        warnings_json=all_warnings,
        status="pending",
        expires_at=_utcnow() + timedelta(minutes=expiry_mins),
    )
    db.session.add(draft)
    db.session.commit()
    return {"ok": True, "draft": draft.to_dict(), "warnings": all_warnings}


def confirm_draft_and_create_order(
    draft_code: str,
    user: User,
    explicit_confirmation: bool,
    delivery_address: str | None = None,
    requested_delivery_date: str | None = None,
    notes: str | None = None,
    source: str = "ai_chat_card",
) -> dict:
    """Creates an order ONLY when explicitly confirmed by an authenticated user."""
    if not explicit_confirmation:
        return {"ok": False, "error": "Explicit customer confirmation is required before placing an order.", "code": 400}

    draft = OrderDraft.query.filter_by(draft_code=draft_code).first()
    if not draft:
        return {"ok": False, "error": "Order draft not found.", "code": 404}
    if draft.status != "pending":
        return {"ok": False, "error": f"Order draft is already {draft.status}.", "code": 409}
    if draft.user_id is not None and draft.user_id != user.id and not user.is_admin:
        return {"ok": False, "error": "You are not authorized to confirm this order draft.", "code": 403}

    expires = draft.expires_at
    if expires and expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires and expires < _utcnow():
        draft.status = "expired"
        db.session.commit()
        return {"ok": False, "error": "This order summary expired. Please generate an updated summary.", "code": 410}

    addr = (delivery_address if delivery_address is not None else (draft.delivery_address or user.default_address or "")).strip()
    if not addr:
        return {"ok": False, "error": "Please provide a delivery address before confirming the order.", "code": 400}

    date_input = requested_delivery_date if requested_delivery_date is not None else draft.requested_delivery_date
    parsed_date, date_err = validate_delivery_date(date_input)
    if date_err:
        return {"ok": False, "error": date_err, "code": 400}

    default_status = get_default_status()
    order_code = _generate_order_code()

    # Re-validate pricing & reserve stock atomically from DB
    total_estimate = Decimal("0.00")
    order_items: list[OrderItem] = []

    for item in draft.items_json or []:
        prod = Product.query.get(item["product_id"]) if item.get("product_id") else None
        qty = float(item["quantity"])
        if prod:
            est = calculate_price_estimate(
                product=prod,
                quantity=qty,
                thickness_mm=item.get("thickness_mm"),
                dimensions=item.get("dimensions"),
            )
            unit_price = Decimal(str(est["estimated_unit_price"]))
            line_total = Decimal(str(est["estimated_line_total"]))
            if prod.inventory:
                reserve_amount = min(qty, prod.inventory.net_available_qty)
                if reserve_amount > 0:
                    prod.inventory.reserved_qty = float(prod.inventory.reserved_qty) + reserve_amount
        else:
            unit_price = Decimal("0.00")
            line_total = Decimal("0.00")

        total_estimate += line_total
        order_items.append(
            OrderItem(
                product_id=prod.id if prod else None,
                product_name=item.get("product_name") or (prod.name if prod else "Custom Metal Product"),
                material_type=item["material_type"],
                grade=item["grade"],
                dimensions=item["dimensions"],
                thickness_mm=item.get("thickness_mm"),
                quantity=qty,
                unit_of_measure=item.get("unit_of_measure") or "unit",
                unit_price_snapshot=unit_price,
                line_total=line_total,
                is_custom=bool(item.get("is_custom", False)),
                item_notes=item.get("item_notes") or "",
            )
        )

    order = Order(
        order_code=order_code,
        customer_id=user.id,
        status_id=default_status.id,
        total_estimate=total_estimate,
        currency=draft.currency,
        delivery_address=addr,
        requested_delivery_date=parsed_date,
        customer_confirmed_at=_utcnow(),
        confirmation_source=source,
        notes=(notes if notes is not None else draft.notes or "").strip(),
    )
    db.session.add(order)
    db.session.flush()

    for oi in order_items:
        oi.order_id = order.id
        db.session.add(oi)

    db.session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=default_status.label,
            actor_user_id=user.id,
            actor_name=user.full_name,
            actor_role=user.role,
            comment="Order explicitly confirmed by customer and recorded in system.",
        )
    )

    draft.user_id = user.id
    draft.status = "confirmed"
    draft.created_order_code = order.order_code

    dispatch_notification(
        message_type="ORDER_CONFIRMED",
        subject=f"Order Confirmed: {order.order_code}",
        body=(
            f"Hello {user.full_name}, your MetalWorks order {order.order_code} has been confirmed "
            f"with status '{default_status.label}'. Estimated total: {order.currency} {float(total_estimate):,.2f}."
        ),
        user=user,
        order=order,
        extra_payload={"source": source},
    )

    db.session.commit()
    return {"ok": True, "order": order.to_dict(include_details=True)}


def transition_order_status(
    order: Order,
    new_status_code: str,
    actor: User,
    comment: str = "",
    force: bool = False,
) -> dict:
    """Updates order status enforcing configurable allowed transitions & logs audit trail."""
    target = OrderStatus.query.filter_by(code=new_status_code).first()
    if not target:
        return {"ok": False, "error": f"Unknown status code '{new_status_code}'.", "code": 400}

    current = order.status
    if current and current.code == target.code:
        return {"ok": False, "error": f"Order is already in status '{target.label}'.", "code": 400}

    allowed = list(current.allowed_next_codes or []) if current else []
    if not force and current and target.code not in allowed:
        return {
            "ok": False,
            "error": f"Transition from '{current.label}' to '{target.label}' is not permitted by current workflow rules.",
            "allowed_next_codes": allowed,
            "code": 400,
        }

    prev_label = current.label if current else None
    order.status_id = target.id

    # Release reserved stock if cancelled
    if target.code == "cancelled":
        for oi in order.items:
            if oi.product and oi.product.inventory:
                oi.product.inventory.reserved_qty = max(
                    0.0, float(oi.product.inventory.reserved_qty) - float(oi.quantity)
                )

    db.session.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=prev_label,
            new_status=target.label,
            actor_user_id=actor.id,
            actor_name=actor.full_name,
            actor_role=actor.role,
            comment=(comment or f"Status updated from {prev_label} to {target.label}.").strip(),
        )
    )

    msg_type = "ORDER_CANCELLED" if target.code == "cancelled" else "STATUS_UPDATED"
    note_suffix = f" Note: {comment.strip()}" if comment and comment.strip() else ""
    dispatch_notification(
        message_type=msg_type,
        subject=f"Order {order.order_code} Update: {target.label}",
        body=(
            f"Hello {order.customer.full_name}, your order {order.order_code} status changed "
            f"from '{prev_label}' to '{target.label}'.{note_suffix}"
        ),
        user=order.customer,
        order=order,
        extra_payload={"previous_status": prev_label, "new_status": target.label},
    )

    db.session.commit()
    return {"ok": True, "order": order.to_dict(include_details=True, include_customer=True)}
