from app.models import Product, Inventory


def check_product_inventory(product_id: int, requested_qty: float | None = None) -> dict:
    product = Product.query.get(product_id)
    if not product or not product.is_active:
        return {"found": False, "error": f"Product ID {product_id} was not found or is inactive."}

    inv: Inventory | None = product.inventory
    available = float(inv.available_qty) if inv else 0.0
    reserved = float(inv.reserved_qty) if inv else 0.0
    net_available = max(0.0, available - reserved)
    reorder = float(inv.reorder_level) if inv else 0.0
    uom = inv.unit_of_measure if inv else product.unit_of_measure

    sufficient = True
    shortfall = 0.0
    if requested_qty is not None:
        req = float(requested_qty)
        sufficient = net_available >= req
        shortfall = max(0.0, req - net_available)

    stock_status = "out_of_stock" if net_available <= 0 else ("low_stock" if net_available <= reorder else "in_stock")
    return {
        "found": True,
        "product_id": product.id,
        "sku": product.sku,
        "product_name": product.name,
        "available_qty": available,
        "reserved_qty": reserved,
        "net_available_qty": net_available,
        "reorder_level": reorder,
        "unit_of_measure": uom,
        "warehouse_location": inv.warehouse_location if inv else "Main Yard",
        "stock_status": stock_status,
        "requested_qty": float(requested_qty) if requested_qty is not None else None,
        "sufficient_stock": sufficient,
        "shortfall_qty": shortfall,
        "lead_time_days": product.lead_time_days,
        "last_updated": inv.last_updated.isoformat() if inv and inv.last_updated else None,
    }
