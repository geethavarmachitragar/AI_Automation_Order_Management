from app.models import Notification, Order, SupportRequest
from tests.conftest import login_as


def test_health_and_public_pages(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json()["ok"] is True

    for path in ("/", "/catalog", "/assistant", "/track", "/login", "/register"):
        res = client.get(path)
        assert res.status_code == 200, f"Expected 200 on {path}, got {res.status_code}"


def test_validation_rejects_invalid_specs(app):
    from app.services.validation_service import validate_order_item_spec
    from app.models import Product

    with app.app_context():
        prod = Product.query.first()
        norm, errs, _ = validate_order_item_spec({"quantity": -5, "dimensions": ""}, product=prod)
        assert norm is None
        assert any("Dimensions" in e for e in errs)
        assert any("greater than zero" in e for e in errs)
        assert any("Thickness" in e for e in errs)


def test_conversation_asks_followup_then_builds_draft(client):
    # Step 1: Missing dimensions & quantity -> assistant must ask follow-up questions
    r1 = client.post("/api/chat/message", json={"message": "I need Stainless Steel 304 sheets"})
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1["ok"] is True
    assert d1["active_draft"] is None
    assert "dimensions" in d1["message"]["content"].lower()
    assert "quantity" in d1["message"]["content"].lower()
    token = d1["session_token"]

    # Step 2: Provide remaining required specs -> draft summary created with DB Bulk Tier price (25 * 130 = 3250)
    r2 = client.post("/api/chat/message", json={"session_token": token, "message": "25 sheets, 2mm thick, 4x8 ft"})
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2["active_draft"] is not None
    assert d2["active_draft"]["total_estimate"] == 3250.0
    assert d2["active_draft"]["status"] == "pending"


def test_order_requires_explicit_confirmation_and_auth(client, app):
    # Build draft as guest
    r = client.post("/api/chat/message", json={"message": "I need 20 Stainless Steel 304 sheets, 2mm thick, 4x8 ft"})
    draft_code = r.get_json()["active_draft"]["draft_code"]

    # Guest cannot confirm
    r_guest = client.post(f"/api/chat/drafts/{draft_code}/confirm", json={"explicit_confirmation": True, "delivery_address": "123 Rd"})
    assert r_guest.status_code == 401

    # Authenticated without explicit confirmation must fail
    login_as(client, "alice@test.local", "AlicePass123!")
    r_no_confirm = client.post(f"/api/chat/drafts/{draft_code}/confirm", json={"explicit_confirmation": False, "delivery_address": "123 Rd"})
    assert r_no_confirm.status_code == 400

    with app.app_context():
        assert Order.query.count() == 0

    # Explicit confirmation creates order + notification + reserves stock
    r_ok = client.post(f"/api/chat/drafts/{draft_code}/confirm", json={"explicit_confirmation": True, "delivery_address": "12 Alloy Way"})
    assert r_ok.status_code == 201
    order = r_ok.get_json()["order"]
    assert order["order_code"].startswith("MW-")
    assert order["current_status_label"] == "Pending Review"
    assert order["total_estimate"] == 2600.0  # 20 * $130 bulk tier

    with app.app_context():
        assert Notification.query.filter_by(message_type="ORDER_CONFIRMED").count() == 1


def test_authorization_and_ownership_isolation(client, app):
    # Alice places an order
    login_as(client, "alice@test.local", "AlicePass123!")
    r = client.post("/api/chat/message", json={"message": "I need 5 Stainless Steel 304 sheets, 2mm thick, 4x8 ft"})
    draft_code = r.get_json()["active_draft"]["draft_code"]
    r_ok = client.post(f"/api/chat/drafts/{draft_code}/confirm", json={"explicit_confirmation": True, "delivery_address": "12 Alloy Way"})
    order_code = r_ok.get_json()["order"]["order_code"]
    client.post("/api/auth/logout")

    # Bob tries to view Alice's order via API and via chat tracking
    login_as(client, "bob@test.local", "BobPass123!")
    assert client.get(f"/api/orders/{order_code}").status_code == 403
    assert client.get("/api/admin/overview").status_code == 403

    r_chat = client.post("/api/chat/message", json={"message": f"Track {order_code}"})
    assert "access denied" in r_chat.get_json()["message"]["content"].lower()
    client.post("/api/auth/logout")

    # Admin updates status -> Bob still blocked, Alice sees latest status via chat & receives notification
    login_as(client, "admin@test.local", "AdminPass123!")
    r_bad = client.post(f"/api/admin/orders/{order_code}/status", json={"status_code": "delivered", "comment": "Skip"})
    assert r_bad.status_code == 400  # Invalid transition blocked by workflow rules

    r_step = client.post(f"/api/admin/orders/{order_code}/status", json={"status_code": "confirmed", "comment": "Verified specs"})
    assert r_step.status_code == 200
    client.post("/api/auth/logout")

    login_as(client, "alice@test.local", "AlicePass123!")
    r_track = client.post("/api/chat/message", json={"message": f"Track {order_code}"})
    assert "confirmed" in r_track.get_json()["message"]["content"].lower()
    with app.app_context():
        assert Notification.query.filter_by(message_type="STATUS_UPDATED").count() == 1


def test_custom_alloy_escalates_to_human_support(client, app):
    r = client.post("/api/chat/message", json={"message": "I need custom perforated Grade 5 Titanium sheets"})
    assert r.status_code == 200
    d = r.get_json()
    assert d["support_ticket"] is not None
    assert "request_human_support" in d["tools_used"]
    with app.app_context():
        assert SupportRequest.query.count() == 1
