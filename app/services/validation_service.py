from datetime import date, datetime


def validate_positive_number(value, field_name: str, allow_zero: bool = False, max_value: float = 1_000_000) -> tuple[float | None, str | None]:
    if value is None or value == "":
        return None, f"{field_name} is required."
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be a valid number."
    if allow_zero:
        if num < 0:
            return None, f"{field_name} cannot be negative."
    else:
        if num <= 0:
            return None, f"{field_name} must be greater than zero."
    if num > max_value:
        return None, f"{field_name} exceeds allowed limit ({max_value})."
    return num, None


def validate_delivery_date(date_str: str | None) -> tuple[date | None, str | None]:
    if not date_str:
        return None, None
    try:
        parsed = datetime.strptime(str(date_str).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None, "Delivery date must use YYYY-MM-DD format."
    if parsed < date.today():
        return None, "Requested delivery date cannot be in the past."
    return parsed, None


def validate_order_item_spec(item: dict, product=None) -> tuple[dict | None, list[str], list[str]]:
    """Validates a single metal order item specification.

    Returns (normalized_item, errors, warnings).
    """
    errors: list[str] = []
    warnings: list[str] = []

    material_type = str(item.get("material_type") or (product.material_type if product else "")).strip()
    grade = str(item.get("grade") or (product.grade if product else "")).strip()
    dimensions = str(item.get("dimensions") or "").strip()
    item_notes = str(item.get("item_notes") or "").strip()
    is_custom = bool(item.get("is_custom", False))

    if not material_type:
        errors.append("Material type is required.")
    if not grade:
        errors.append("Material grade is required.")
    if not dimensions:
        errors.append("Dimensions are required (e.g., 4x8 ft, 100x2000 mm, 2 in x 20 ft).")

    qty, qty_err = validate_positive_number(item.get("quantity"), "Quantity", max_value=100_000)
    if qty_err:
        errors.append(qty_err)

    thickness = item.get("thickness_mm")
    thickness_val = None
    if thickness is not None and str(thickness).strip() != "":
        thickness_val, t_err = validate_positive_number(thickness, "Thickness (mm)", max_value=500)
        if t_err:
            errors.append(t_err)
    elif product and product.category in ("Sheet", "Plate"):
        errors.append("Thickness (mm) is required for sheets and plates.")

    if product and thickness_val is not None:
        if product.thickness_min_mm is not None and thickness_val < product.thickness_min_mm:
            if product.supports_custom:
                warnings.append(
                    f"Requested thickness {thickness_val} mm is below standard minimum ({product.thickness_min_mm} mm) — flagged as custom specification."
                )
                is_custom = True
            else:
                errors.append(f"Thickness must be at least {product.thickness_min_mm} mm for {product.name}.")
        if product.thickness_max_mm is not None and thickness_val > product.thickness_max_mm:
            if product.supports_custom:
                warnings.append(
                    f"Requested thickness {thickness_val} mm exceeds standard maximum ({product.thickness_max_mm} mm) — flagged as custom specification."
                )
                is_custom = True
            else:
                errors.append(f"Thickness cannot exceed {product.thickness_max_mm} mm for {product.name}.")

    if product and dimensions:
        avail_lower = (product.available_dimensions or "").lower()
        if avail_lower and dimensions.lower() not in avail_lower:
            warnings.append(
                f"Dimension '{dimensions}' is non-standard (standard: {product.available_dimensions}) — flagged for cutting/custom review."
            )
            is_custom = True

    if errors:
        return None, errors, warnings

    normalized = {
        "product_id": product.id if product else item.get("product_id"),
        "product_name": product.name if product else str(item.get("product_name") or f"{material_type} {grade}"),
        "sku": product.sku if product else None,
        "material_type": material_type,
        "grade": grade,
        "dimensions": dimensions,
        "thickness_mm": thickness_val if thickness_val is not None else (product.standard_thickness_mm if product else None),
        "quantity": qty,
        "unit_of_measure": product.unit_of_measure if product else str(item.get("unit_of_measure") or "unit"),
        "is_custom": is_custom,
        "item_notes": item_notes,
    }
    return normalized, [], warnings
