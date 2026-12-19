from decimal import Decimal, ROUND_HALF_UP
from app.models import Product, PricingRule


def calculate_price_estimate(
    product: Product,
    quantity: float,
    thickness_mm: float | None = None,
    dimensions: str | None = None,
) -> dict:
    """Calculates an order line estimate strictly from company-approved DB pricing rules."""
    qty = float(quantity)
    rules = (
        PricingRule.query.filter_by(product_id=product.id, is_active=True)
        .order_by(PricingRule.min_qty.desc())
        .all()
    )

    applied_rule = None
    for r in rules:
        if qty >= float(r.min_qty) and (r.max_qty is None or qty <= float(r.max_qty)):
            applied_rule = r
            break

    base_unit = Decimal(str(applied_rule.unit_price)) if applied_rule else Decimal(str(product.base_price))
    thickness_factor = Decimal(str(applied_rule.thickness_factor_per_mm)) if applied_rule else Decimal("0")
    std_thickness = Decimal(str(product.standard_thickness_mm)) if product.standard_thickness_mm is not None else Decimal("0")

    thickness_adj = Decimal("0")
    effective_thickness = thickness_mm if thickness_mm is not None else product.standard_thickness_mm
    if effective_thickness is not None and product.standard_thickness_mm is not None and thickness_factor > 0:
        delta = Decimal(str(effective_thickness)) - std_thickness
        thickness_adj = (delta * thickness_factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    unit_price = max(Decimal("1.00"), base_unit + thickness_adj).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    line_total = (unit_price * Decimal(str(qty))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "product_id": product.id,
        "sku": product.sku,
        "product_name": product.name,
        "quantity": qty,
        "unit_of_measure": product.unit_of_measure,
        "thickness_mm": effective_thickness,
        "standard_thickness_mm": product.standard_thickness_mm,
        "dimensions": dimensions or product.available_dimensions.split(",")[0].strip(),
        "rule_applied": applied_rule.rule_name if applied_rule else "Standard Base Price",
        "base_unit_price": float(base_unit),
        "thickness_adjustment_per_unit": float(thickness_adj),
        "estimated_unit_price": float(unit_price),
        "estimated_line_total": float(line_total),
        "is_binding_quote": False,
        "note": "Estimate calculated from approved MetalWorks pricing rules stored in the database.",
    }
