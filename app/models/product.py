from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(60), unique=True, nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False, index=True)
    category = db.Column(db.String(80), nullable=False, index=True)  # Sheet, Plate, Pipe, Rod, Coil, Beam
    material_type = db.Column(db.String(80), nullable=False, index=True)  # Stainless Steel, Carbon Steel, Aluminum, Brass, Copper
    grade = db.Column(db.String(60), nullable=False, index=True)  # 304, 316L, A36, 6061-T6, C360, C110
    available_dimensions = db.Column(db.String(255), nullable=False)
    thickness_min_mm = db.Column(db.Float, nullable=True)
    thickness_max_mm = db.Column(db.Float, nullable=True)
    standard_thickness_mm = db.Column(db.Float, nullable=True)
    unit_of_measure = db.Column(db.String(40), nullable=False, default="sheet")
    base_price = db.Column(db.Numeric(12, 2), nullable=False)
    description = db.Column(db.Text, nullable=True)
    specs_json = db.Column(db.JSON, nullable=True)
    supports_custom = db.Column(db.Boolean, nullable=False, default=True)
    lead_time_days = db.Column(db.Integer, nullable=False, default=5)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    inventory = db.relationship("Inventory", back_populates="product", uselist=False, cascade="all, delete-orphan")
    pricing_rules = db.relationship("PricingRule", back_populates="product", cascade="all, delete-orphan", lazy="dynamic")

    def to_dict(self, include_rules: bool = False) -> dict:
        inv = self.inventory
        available = float(inv.available_qty) if inv else 0.0
        reserved = float(inv.reserved_qty) if inv else 0.0
        net_available = max(0.0, available - reserved)
        reorder = float(inv.reorder_level) if inv else 0.0
        stock_status = "out_of_stock" if net_available <= 0 else ("low_stock" if net_available <= reorder else "in_stock")
        data = {
            "id": self.id,
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "material_type": self.material_type,
            "grade": self.grade,
            "available_dimensions": self.available_dimensions,
            "thickness_min_mm": self.thickness_min_mm,
            "thickness_max_mm": self.thickness_max_mm,
            "standard_thickness_mm": self.standard_thickness_mm,
            "unit_of_measure": self.unit_of_measure,
            "base_price": float(self.base_price),
            "description": self.description or "",
            "specs": self.specs_json or {},
            "supports_custom": self.supports_custom,
            "lead_time_days": self.lead_time_days,
            "is_active": self.is_active,
            "inventory": {
                "available_qty": available,
                "reserved_qty": reserved,
                "net_available_qty": net_available,
                "reorder_level": reorder,
                "unit_of_measure": inv.unit_of_measure if inv else self.unit_of_measure,
                "warehouse_location": inv.warehouse_location if inv else "Main Yard",
                "stock_status": stock_status,
                "last_updated": inv.last_updated.isoformat() if inv and inv.last_updated else None,
            },
        }
        if include_rules:
            data["pricing_rules"] = [r.to_dict() for r in self.pricing_rules.order_by(PricingRule.min_qty.asc()).all()]
        return data


class PricingRule(db.Model):
    __tablename__ = "pricing_rules"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_name = db.Column(db.String(120), nullable=False)
    min_qty = db.Column(db.Float, nullable=False, default=1)
    max_qty = db.Column(db.Float, nullable=True)  # NULL = unlimited
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)
    thickness_factor_per_mm = db.Column(db.Numeric(8, 4), nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    product = db.relationship("Product", back_populates="pricing_rules")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "product_id": self.product_id,
            "rule_name": self.rule_name,
            "min_qty": float(self.min_qty),
            "max_qty": float(self.max_qty) if self.max_qty is not None else None,
            "unit_price": float(self.unit_price),
            "thickness_factor_per_mm": float(self.thickness_factor_per_mm or 0),
            "is_active": self.is_active,
        }
