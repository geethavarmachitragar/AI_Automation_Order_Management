import os
import sys
from decimal import Decimal
import pytest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import create_app
from app.extensions import db
from app.models import User, Product, Inventory, PricingRule, OrderStatus
from database.seed_data import STATUS_DEFS


@pytest.fixture()
def app():
    application = create_app("testing")
    with application.app_context():
        db.create_all()

        # Seed statuses
        for s in STATUS_DEFS:
            db.session.add(OrderStatus(**s))

        # Seed users
        admin = User(
            full_name="Test Admin",
            email="admin@test.local",
            role="admin",
            default_address="100 Foundry Blvd",
        )
        admin.set_password("AdminPass123!")

        alice = User(
            full_name="Alice Fabricator",
            email="alice@test.local",
            role="customer",
            default_address="12 Alloy Way, Sector 4",
        )
        alice.set_password("AlicePass123!")

        bob = User(
            full_name="Bob Metals",
            email="bob@test.local",
            role="customer",
            default_address="99 Steel Lane, Sector 2",
        )
        bob.set_password("BobPass123!")

        db.session.add_all([admin, alice, bob])

        # Seed one product with pricing tiers & stock
        prod = Product(
            sku="MW-SS304-SHT",
            name="Stainless Steel 304 Sheet",
            category="Sheet",
            material_type="Stainless Steel",
            grade="304",
            available_dimensions="4x8 ft, 5x10 ft",
            thickness_min_mm=0.5,
            thickness_max_mm=6.0,
            standard_thickness_mm=2.0,
            unit_of_measure="sheet",
            base_price=Decimal("145.00"),
            supports_custom=True,
            lead_time_days=3,
            is_active=True,
        )
        db.session.add(prod)
        db.session.flush()
        db.session.add(Inventory(product_id=prod.id, available_qty=100, reserved_qty=0, unit_of_measure="sheet", reorder_level=20, warehouse_location="Bay A-01"))
        db.session.add(PricingRule(product_id=prod.id, rule_name="Standard", min_qty=1, max_qty=19, unit_price=Decimal("145.00"), thickness_factor_per_mm=Decimal("28.00"), is_active=True))
        db.session.add(PricingRule(product_id=prod.id, rule_name="Bulk Tier", min_qty=20, max_qty=None, unit_price=Decimal("130.00"), thickness_factor_per_mm=Decimal("25.00"), is_active=True))

        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})
