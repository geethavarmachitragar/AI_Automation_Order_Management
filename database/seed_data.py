r"""Seed script for MetalWorks dedicated MySQL database (metalworks_db).

Usage:
    .\venv\Scripts\python.exe database/seed_data.py

Idempotent: safe to run multiple times without creating duplicate records.
"""
import os
import sys
from datetime import datetime, timedelta, timezone, date
from decimal import Decimal

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from app.extensions import db
from app.models import (
    User,
    Product,
    PricingRule,
    Inventory,
    OrderStatus,
    Order,
    OrderItem,
    OrderStatusHistory,
    SupportRequest,
    Notification,
)


STATUS_DEFS = [
    {
        "code": "pending_review",
        "label": "Pending Review",
        "description": "Order confirmed by customer and awaiting engineering/sales review.",
        "sort_order": 1,
        "color_hex": "#f59e0b",
        "is_default": True,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["confirmed", "on_hold", "cancelled"],
    },
    {
        "code": "confirmed",
        "label": "Confirmed",
        "description": "Specifications verified and order accepted for manufacturing.",
        "sort_order": 2,
        "color_hex": "#38bdf8",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["processing", "on_hold", "cancelled"],
    },
    {
        "code": "processing",
        "label": "Processing",
        "description": "Material cutting, forming, machining, or rolling is underway.",
        "sort_order": 3,
        "color_hex": "#818cf8",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["quality_check", "on_hold"],
    },
    {
        "code": "quality_check",
        "label": "Quality Check",
        "description": "Dimensional tolerance, surface finish, and metallurgy inspection.",
        "sort_order": 4,
        "color_hex": "#c084fc",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["ready_for_dispatch", "processing", "on_hold"],
    },
    {
        "code": "ready_for_dispatch",
        "label": "Ready for Dispatch",
        "description": "Passed QC, packed, crated, and staged at loading bay.",
        "sort_order": 5,
        "color_hex": "#22d3ee",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["shipped", "on_hold"],
    },
    {
        "code": "shipped",
        "label": "Shipped",
        "description": "Handed over to freight carrier for customer delivery.",
        "sort_order": 6,
        "color_hex": "#14b8a6",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": False,
        "allowed_next_codes": ["delivered"],
    },
    {
        "code": "delivered",
        "label": "Delivered",
        "description": "Shipment received and signed off by customer.",
        "sort_order": 7,
        "color_hex": "#10b981",
        "is_default": False,
        "is_terminal": True,
        "is_side_state": False,
        "allowed_next_codes": [],
    },
    {
        "code": "on_hold",
        "label": "On Hold",
        "description": "Temporarily paused pending clarification, stock, or payment confirmation.",
        "sort_order": 8,
        "color_hex": "#fb7185",
        "is_default": False,
        "is_terminal": False,
        "is_side_state": True,
        "allowed_next_codes": ["pending_review", "confirmed", "processing", "quality_check", "cancelled"],
    },
    {
        "code": "cancelled",
        "label": "Cancelled",
        "description": "Order cancelled per customer request or administrative policy.",
        "sort_order": 9,
        "color_hex": "#64748b",
        "is_default": False,
        "is_terminal": True,
        "is_side_state": True,
        "allowed_next_codes": [],
    },
]


PRODUCT_DEFS = [
    {
        "sku": "MW-SS304-SHT",
        "name": "Stainless Steel 304 Sheet",
        "category": "Sheet",
        "material_type": "Stainless Steel",
        "grade": "304",
        "available_dimensions": "4x8 ft, 4x10 ft, 5x10 ft",
        "thickness_min_mm": 0.5,
        "thickness_max_mm": 6.0,
        "standard_thickness_mm": 2.0,
        "unit_of_measure": "sheet",
        "base_price": Decimal("145.00"),
        "lead_time_days": 3,
        "qty": 180,
        "reorder": 30,
        "location": "Bay A-01",
        "description": "Corrosion-resistant austenitic stainless steel sheet ideal for food processing, enclosures, architecture, and laser-cut fabrication.",
        "specs": {"finish": "2B / #4 Brushed", "density_g_cm3": 8.0, "tensile_mpa": 515, "standard": "ASTM A240"},
        "tiers": [
            ("Standard (1-19 sheets)", 1, 19, Decimal("145.00"), Decimal("28.00")),
            ("Bulk Tier (20-99 sheets)", 20, 99, Decimal("132.00"), Decimal("25.00")),
            ("Industrial (100+ sheets)", 100, None, Decimal("119.00"), Decimal("22.00")),
        ],
    },
    {
        "sku": "MW-SS316L-PLT",
        "name": "Stainless Steel 316L Marine Plate",
        "category": "Plate",
        "material_type": "Stainless Steel",
        "grade": "316L",
        "available_dimensions": "4x8 ft, 5x10 ft, 6x12 ft",
        "thickness_min_mm": 4.0,
        "thickness_max_mm": 50.0,
        "standard_thickness_mm": 10.0,
        "unit_of_measure": "plate",
        "base_price": Decimal("420.00"),
        "lead_time_days": 5,
        "qty": 65,
        "reorder": 15,
        "location": "Bay A-04",
        "description": "Molybdenum-alloyed low-carbon stainless plate engineered for marine, chemical processing, and high-chloride environments.",
        "specs": {"finish": "No.1 Hot Rolled", "density_g_cm3": 8.0, "tensile_mpa": 485, "standard": "ASTM A240"},
        "tiers": [
            ("Standard (1-9 plates)", 1, 9, Decimal("420.00"), Decimal("36.00")),
            ("Bulk Tier (10-49 plates)", 10, 49, Decimal("388.00"), Decimal("32.00")),
            ("Industrial (50+ plates)", 50, None, Decimal("355.00"), Decimal("29.00")),
        ],
    },
    {
        "sku": "MW-CS-A36-PLT",
        "name": "Carbon Steel A36 Structural Plate",
        "category": "Plate",
        "material_type": "Carbon Steel",
        "grade": "A36",
        "available_dimensions": "4x8 ft, 5x10 ft, 8x20 ft",
        "thickness_min_mm": 6.0,
        "thickness_max_mm": 60.0,
        "standard_thickness_mm": 12.0,
        "unit_of_measure": "plate",
        "base_price": Decimal("210.00"),
        "lead_time_days": 3,
        "qty": 240,
        "reorder": 40,
        "location": "Bay B-02",
        "description": "Versatile weldable low-carbon structural steel plate suited for baseplates, brackets, bridges, and heavy machinery frames.",
        "specs": {"finish": "Mill Scale", "density_g_cm3": 7.85, "yield_mpa": 250, "standard": "ASTM A36"},
        "tiers": [
            ("Standard (1-14 plates)", 1, 14, Decimal("210.00"), Decimal("16.00")),
            ("Bulk Tier (15-59 plates)", 15, 59, Decimal("192.00"), Decimal("14.50")),
            ("Industrial (60+ plates)", 60, None, Decimal("175.00"), Decimal("13.00")),
        ],
    },
    {
        "sku": "MW-CS-CR-SHT",
        "name": "Cold Rolled Carbon Steel Sheet",
        "category": "Sheet",
        "material_type": "Carbon Steel",
        "grade": "1018",
        "available_dimensions": "4x8 ft, 4x10 ft",
        "thickness_min_mm": 0.8,
        "thickness_max_mm": 3.5,
        "standard_thickness_mm": 1.5,
        "unit_of_measure": "sheet",
        "base_price": Decimal("72.00"),
        "lead_time_days": 2,
        "qty": 320,
        "reorder": 50,
        "location": "Bay B-05",
        "description": "Smooth-finish cold rolled steel sheet offering tight dimensional tolerances for stamping, panels, cabinets, and automotive parts.",
        "specs": {"finish": "Matte Oiled", "density_g_cm3": 7.87, "tensile_mpa": 440, "standard": "ASTM A1008"},
        "tiers": [
            ("Standard (1-29 sheets)", 1, 29, Decimal("72.00"), Decimal("14.00")),
            ("Bulk Tier (30-149 sheets)", 30, 149, Decimal("64.00"), Decimal("12.50")),
            ("Industrial (150+ sheets)", 150, None, Decimal("57.00"), Decimal("11.00")),
        ],
    },
    {
        "sku": "MW-AL6061-PLT",
        "name": "Aluminum 6061-T6 Aerospace Plate",
        "category": "Plate",
        "material_type": "Aluminum",
        "grade": "6061-T6",
        "available_dimensions": "4x8 ft, 4x12 ft",
        "thickness_min_mm": 3.0,
        "thickness_max_mm": 40.0,
        "standard_thickness_mm": 6.0,
        "unit_of_measure": "plate",
        "base_price": Decimal("235.00"),
        "lead_time_days": 4,
        "qty": 95,
        "reorder": 20,
        "location": "Bay C-01",
        "description": "Lightweight heat-treated aluminum alloy plate prized for CNC machining, aerospace fixtures, robotics frames, and jigs.",
        "specs": {"finish": "Mill Finish / PVC Film", "density_g_cm3": 2.7, "yield_mpa": 276, "standard": "ASTM B209"},
        "tiers": [
            ("Standard (1-14 plates)", 1, 14, Decimal("235.00"), Decimal("24.00")),
            ("Bulk Tier (15-49 plates)", 15, 49, Decimal("216.00"), Decimal("21.50")),
            ("Industrial (50+ plates)", 50, None, Decimal("198.00"), Decimal("19.00")),
        ],
    },
    {
        "sku": "MW-AL5052-SHT",
        "name": "Aluminum 5052-H32 Sheet",
        "category": "Sheet",
        "material_type": "Aluminum",
        "grade": "5052-H32",
        "available_dimensions": "4x8 ft, 4x10 ft",
        "thickness_min_mm": 0.8,
        "thickness_max_mm": 6.0,
        "standard_thickness_mm": 2.0,
        "unit_of_measure": "sheet",
        "base_price": Decimal("112.00"),
        "lead_time_days": 3,
        "qty": 18,
        "reorder": 25,
        "location": "Bay C-03",
        "description": "Superior formability and saltwater corrosion resistance; ideal for bent enclosures, marine panels, and fuel tanks.",
        "specs": {"finish": "Mill Finish", "density_g_cm3": 2.68, "tensile_mpa": 228, "standard": "ASTM B209"},
        "tiers": [
            ("Standard (1-19 sheets)", 1, 19, Decimal("112.00"), Decimal("18.00")),
            ("Bulk Tier (20+ sheets)", 20, None, Decimal("98.00"), Decimal("16.00")),
        ],
    },
    {
        "sku": "MW-SS304-PIP",
        "name": "Stainless Steel 304 Seamless Pipe",
        "category": "Pipe",
        "material_type": "Stainless Steel",
        "grade": "304",
        "available_dimensions": "2 in x 20 ft, 3 in x 20 ft, 4 in x 20 ft",
        "thickness_min_mm": 2.0,
        "thickness_max_mm": 8.5,
        "standard_thickness_mm": 3.9,
        "unit_of_measure": "length",
        "base_price": Decimal("165.00"),
        "lead_time_days": 4,
        "qty": 110,
        "reorder": 20,
        "location": "Rack D-02",
        "description": "Schedule 40/80 seamless stainless steel piping for high-pressure process lines, sanitary transport, and exhaust systems.",
        "specs": {"schedule": "SCH 40 / SCH 80", "finish": "Pickled & Passivated", "standard": "ASTM A312"},
        "tiers": [
            ("Standard (1-19 lengths)", 1, 19, Decimal("165.00"), Decimal("15.00")),
            ("Bulk Tier (20+ lengths)", 20, None, Decimal("148.00"), Decimal("13.00")),
        ],
    },
    {
        "sku": "MW-BR-C360-ROD",
        "name": "Brass C360 Free-Machining Round Rod",
        "category": "Rod",
        "material_type": "Brass",
        "grade": "C360",
        "available_dimensions": "12 mm x 12 ft, 25 mm x 12 ft, 50 mm x 12 ft",
        "thickness_min_mm": 10.0,
        "thickness_max_mm": 75.0,
        "standard_thickness_mm": 25.0,
        "unit_of_measure": "bar",
        "base_price": Decimal("88.00"),
        "lead_time_days": 4,
        "qty": 14,
        "reorder": 20,
        "location": "Rack E-01",
        "description": "High-speed machinable brass round bar stock suited for valves, precision fittings, bushings, gears, and screw machine parts.",
        "specs": {"temper": "H02 Half Hard", "density_g_cm3": 8.5, "machinability": "100%", "standard": "ASTM B16"},
        "tiers": [
            ("Standard (1-24 bars)", 1, 24, Decimal("88.00"), Decimal("2.10")),
            ("Bulk Tier (25+ bars)", 25, None, Decimal("79.00"), Decimal("1.85")),
        ],
    },
    {
        "sku": "MW-CU-C110-BUS",
        "name": "Copper C110 Electrolytic Busbar / Strip",
        "category": "Coil",
        "material_type": "Copper",
        "grade": "C110",
        "available_dimensions": "50x1000 mm, 100x2000 mm, custom coil",
        "thickness_min_mm": 1.0,
        "thickness_max_mm": 15.0,
        "standard_thickness_mm": 5.0,
        "unit_of_measure": "bar",
        "base_price": Decimal("195.00"),
        "lead_time_days": 6,
        "qty": 48,
        "reorder": 12,
        "location": "Vault F-02",
        "description": "High-conductivity 99.9% pure ETP copper strip and busbar for electrical switchgear, grounding grids, EV power distribution, and heat sinks.",
        "specs": {"conductivity_iacs": "101%", "density_g_cm3": 8.94, "standard": "ASTM B187"},
        "tiers": [
            ("Standard (1-14 bars)", 1, 14, Decimal("195.00"), Decimal("22.00")),
            ("Bulk Tier (15+ bars)", 15, None, Decimal("178.00"), Decimal("19.50")),
        ],
    },
    {
        "sku": "MW-CS-A992-BM",
        "name": "Structural Steel W-Beam A992",
        "category": "Beam",
        "material_type": "Carbon Steel",
        "grade": "A992",
        "available_dimensions": "W8x31 (20 ft), W10x49 (20 ft), W12x65 (30 ft)",
        "thickness_min_mm": 7.0,
        "thickness_max_mm": 22.0,
        "standard_thickness_mm": 12.0,
        "unit_of_measure": "beam",
        "base_price": Decimal("540.00"),
        "lead_time_days": 7,
        "qty": 32,
        "reorder": 10,
        "location": "Outdoor Yard G-01",
        "description": "Wide-flange structural I-beam engineered for heavy industrial frameworks, mezzanines, crane runways, and modular buildings.",
        "specs": {"yield_mpa": 345, "finish": "Primed / Mill", "standard": "ASTM A992"},
        "tiers": [
            ("Standard (1-9 beams)", 1, 9, Decimal("540.00"), Decimal("18.00")),
            ("Project (10+ beams)", 10, None, Decimal("495.00"), Decimal("15.50")),
        ],
    },
]


def seed_all():
    app = create_app(os.getenv("FLASK_ENV", "development"))
    with app.app_context():
        db.create_all()

        # 1. Order Statuses
        status_map = {}
        for s in STATUS_DEFS:
            obj = OrderStatus.query.filter_by(code=s["code"]).first()
            if not obj:
                obj = OrderStatus(**s)
                db.session.add(obj)
                db.session.flush()
            status_map[s["code"]] = obj

        # 2. Demo Admin & Customer Users
        admin = User.query.filter_by(email=app.config["DEFAULT_ADMIN_EMAIL"]).first()
        if not admin:
            admin = User(
                full_name="Elena Vance (Operations Admin)",
                email=app.config["DEFAULT_ADMIN_EMAIL"],
                phone="+1-555-0100",
                company_name="MetalWorks Manufacturing",
                default_address="100 Foundry Boulevard, Industrial Park",
                role="admin",
            )
            admin.set_password(app.config["DEFAULT_ADMIN_PASSWORD"])
            db.session.add(admin)

        customer = User.query.filter_by(email=app.config["DEFAULT_CUSTOMER_EMAIL"]).first()
        if not customer:
            customer = User(
                full_name="Alex Mercer",
                email=app.config["DEFAULT_CUSTOMER_EMAIL"],
                phone="+1-555-0148",
                company_name="Apex Fabrication Ltd",
                default_address="42 Steelworks Drive, Sector 7, Metro Industrial Zone",
                role="customer",
            )
            customer.set_password(app.config["DEFAULT_CUSTOMER_PASSWORD"])
            db.session.add(customer)

        db.session.flush()

        # 3. Products, Inventory & Pricing Rules
        product_map = {}
        for p in PRODUCT_DEFS:
            prod = Product.query.filter_by(sku=p["sku"]).first()
            if not prod:
                prod = Product(
                    sku=p["sku"],
                    name=p["name"],
                    category=p["category"],
                    material_type=p["material_type"],
                    grade=p["grade"],
                    available_dimensions=p["available_dimensions"],
                    thickness_min_mm=p["thickness_min_mm"],
                    thickness_max_mm=p["thickness_max_mm"],
                    standard_thickness_mm=p["standard_thickness_mm"],
                    unit_of_measure=p["unit_of_measure"],
                    base_price=p["base_price"],
                    description=p["description"],
                    specs_json=p["specs"],
                    supports_custom=True,
                    lead_time_days=p["lead_time_days"],
                    is_active=True,
                )
                db.session.add(prod)
                db.session.flush()

                db.session.add(
                    Inventory(
                        product_id=prod.id,
                        available_qty=p["qty"],
                        reserved_qty=0,
                        unit_of_measure=p["unit_of_measure"],
                        reorder_level=p["reorder"],
                        warehouse_location=p["location"],
                    )
                )

                for rname, mn, mx, uprice, tfac in p["tiers"]:
                    db.session.add(
                        PricingRule(
                            product_id=prod.id,
                            rule_name=rname,
                            min_qty=mn,
                            max_qty=mx,
                            unit_price=uprice,
                            thickness_factor_per_mm=tfac,
                            is_active=True,
                        )
                    )
            product_map[p["sku"]] = prod

        db.session.flush()

        # 4. Sample Orders for immediate dashboard & tracking experience
        now = datetime.now(timezone.utc)
        if not Order.query.filter_by(order_code="MW-2026-0001").first():
            ss304 = product_map["MW-SS304-SHT"]
            o1 = Order(
                order_code="MW-2026-0001",
                customer_id=customer.id,
                status_id=status_map["processing"].id,
                total_estimate=Decimal("3300.00"),
                currency="USD",
                delivery_address=customer.default_address,
                requested_delivery_date=date.today() + timedelta(days=7),
                customer_confirmed_at=now - timedelta(days=3),
                confirmation_source="ai_chat_card",
                notes="Laser-cut protection film required on both sides.",
                created_at=now - timedelta(days=3),
            )
            db.session.add(o1)
            db.session.flush()
            db.session.add(
                OrderItem(
                    order_id=o1.id,
                    product_id=ss304.id,
                    product_name=ss304.name,
                    material_type=ss304.material_type,
                    grade=ss304.grade,
                    dimensions="4x8 ft",
                    thickness_mm=2.0,
                    quantity=25,
                    unit_of_measure="sheet",
                    unit_price_snapshot=Decimal("132.00"),
                    line_total=Decimal("3300.00"),
                    is_custom=False,
                    item_notes="2B finish",
                )
            )
            db.session.add_all([
                OrderStatusHistory(order_id=o1.id, previous_status=None, new_status="Pending Review", actor_user_id=customer.id, actor_name=customer.full_name, actor_role="customer", comment="Order confirmed via MetalWorks AI Assistant.", created_at=now - timedelta(days=3)),
                OrderStatusHistory(order_id=o1.id, previous_status="Pending Review", new_status="Confirmed", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Specs verified and inventory allocated from Bay A-01.", created_at=now - timedelta(days=2)),
                OrderStatusHistory(order_id=o1.id, previous_status="Confirmed", new_status="Processing", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Cutting and surface film application in progress.", created_at=now - timedelta(days=1)),
            ])
            ss304.inventory.reserved_qty = float(ss304.inventory.reserved_qty) + 25
            db.session.add(Notification(
                user_id=customer.id,
                order_id=o1.id,
                message_type="STATUS_UPDATED",
                channel="in_app",
                recipient=customer.email,
                subject="Order MW-2026-0001 moved to Processing",
                body="Your order MW-2026-0001 (25x Stainless Steel 304 Sheet) is now in Processing.",
                status="sent",
                sent_at=now - timedelta(days=1),
            ))

        if not Order.query.filter_by(order_code="MW-2026-0002").first():
            al6061 = product_map["MW-AL6061-PLT"]
            o2 = Order(
                order_code="MW-2026-0002",
                customer_id=customer.id,
                status_id=status_map["ready_for_dispatch"].id,
                total_estimate=Decimal("2350.00"),
                currency="USD",
                delivery_address=customer.default_address,
                requested_delivery_date=date.today() + timedelta(days=2),
                customer_confirmed_at=now - timedelta(days=6),
                confirmation_source="ai_chat_card",
                notes="Include mill test certificate (MTC).",
                created_at=now - timedelta(days=6),
            )
            db.session.add(o2)
            db.session.flush()
            db.session.add(
                OrderItem(
                    order_id=o2.id,
                    product_id=al6061.id,
                    product_name=al6061.name,
                    material_type=al6061.material_type,
                    grade=al6061.grade,
                    dimensions="4x8 ft",
                    thickness_mm=6.0,
                    quantity=10,
                    unit_of_measure="plate",
                    unit_price_snapshot=Decimal("235.00"),
                    line_total=Decimal("2350.00"),
                    is_custom=False,
                    item_notes="Include MTC certificate",
                )
            )
            db.session.add_all([
                OrderStatusHistory(order_id=o2.id, previous_status=None, new_status="Pending Review", actor_user_id=customer.id, actor_name=customer.full_name, actor_role="customer", comment="Order confirmed via AI Assistant.", created_at=now - timedelta(days=6)),
                OrderStatusHistory(order_id=o2.id, previous_status="Pending Review", new_status="Confirmed", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Accepted for dispatch prep.", created_at=now - timedelta(days=5)),
                OrderStatusHistory(order_id=o2.id, previous_status="Confirmed", new_status="Processing", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Plates trimmed and deburred.", created_at=now - timedelta(days=3)),
                OrderStatusHistory(order_id=o2.id, previous_status="Processing", new_status="Quality Check", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Micrometer thickness verified ±0.05 mm.", created_at=now - timedelta(days=2)),
                OrderStatusHistory(order_id=o2.id, previous_status="Quality Check", new_status="Ready for Dispatch", actor_user_id=admin.id, actor_name=admin.full_name, actor_role="admin", comment="Crated at Dock 3 with MTC attached.", created_at=now - timedelta(hours=14)),
            ])
            al6061.inventory.reserved_qty = float(al6061.inventory.reserved_qty) + 10

        if not SupportRequest.query.filter_by(ticket_code="SUP-2026-0001").first():
            db.session.add(
                SupportRequest(
                    ticket_code="SUP-2026-0001",
                    customer_id=customer.id,
                    customer_email=customer.email,
                    topic="Custom Perforated Titanium Sheet Enquiry",
                    details="Customer asked for Grade 5 Titanium 3mm sheets with 5mm hexagonal perforation pattern (non-catalogue specialty alloy).",
                    extracted_specs_json={"material_type": "Titanium", "grade": "Grade 5", "thickness_mm": 3, "pattern": "hexagonal perforation"},
                    priority="high",
                    status="open",
                )
            )

        db.session.commit()
        print("MetalWorks seed completed successfully.")
        print(f"  Admin account:    {admin.email}")
        print(f"  Customer account: {customer.email}")
        print(f"  Products seeded:  {Product.query.count()}")
        print(f"  Statuses seeded:  {OrderStatus.query.count()}")


if __name__ == "__main__":
    seed_all()
