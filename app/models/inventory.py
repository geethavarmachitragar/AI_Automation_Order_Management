from datetime import datetime, timezone
from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Inventory(db.Model):
    __tablename__ = "inventory"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False)
    available_qty = db.Column(db.Float, nullable=False, default=0.0)
    reserved_qty = db.Column(db.Float, nullable=False, default=0.0)
    unit_of_measure = db.Column(db.String(40), nullable=False, default="sheet")
    reorder_level = db.Column(db.Float, nullable=False, default=15.0)
    warehouse_location = db.Column(db.String(100), nullable=False, default="Bay A-01")
    last_updated = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    product = db.relationship("Product", back_populates="inventory")

    @property
    def net_available_qty(self) -> float:
        return max(0.0, float(self.available_qty) - float(self.reserved_qty))
