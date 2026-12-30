"""Tests for authentication, password reset, sessions, role enforcement, and multi-user isolation."""
from __future__ import annotations

from django.test import Client

from apps.accounts.services import initiate_password_reset, verify_reset_token
from apps.finance.services import create_transaction
from core.db import categories_col, sessions_col, users_col
from core.utils import utc_now
from tests.conftest import create_test_user


def test_registration_and_login_flow():
    c = Client()
    resp = c.post(
        "/accounts/register/",
        {
            "full_name": "Jane Doe",
            "username": "jane_doe",
            "email": "jane@example.com",
            "currency": "EUR",
            "password": "StrongPass99",
            "confirm_password": "StrongPass99",
            "role": "admin",  # attempt privilege escalation must be ignored
        },
        follow=True,
    )
    assert resp.status_code == 200
    user_doc = users_col().find_one({"email": "jane@example.com"})
    assert user_doc is not None
    assert user_doc["role"] == "user"
    assert user_doc["currency"] == "EUR"
    assert not user_doc["password_hash"].startswith("StrongPass99")

    # Logout via POST
    logout_resp = c.post("/accounts/logout/", follow=True)
    assert logout_resp.status_code == 200

    # Protected dashboard redirects to login after logout
    dash_resp = c.get("/app/dashboard/")
    assert dash_resp.status_code == 302
    assert "/accounts/login/" in dash_resp["Location"]

    # Login by username works
    login_resp = c.post(
        "/accounts/login/",
        {"identifier": "jane_doe", "password": "StrongPass99"},
        follow=True,
    )
    assert login_resp.status_code == 200
    assert b"Jane Doe" in login_resp.content


def test_forgot_and_reset_password_flow(settings):
    settings.DEBUG = True
    create_test_user(username="resetme", email="resetme@example.com", password="OldPass123")

    reset_url = initiate_password_reset(
        "resetme@example.com",
        reset_url_builder=lambda tok: f"http://testserver/accounts/reset-password/{tok}/",
    )
    assert reset_url is not None
    token = reset_url.rstrip("/").split("/")[-1]
    assert verify_reset_token(token) is not None

    c = Client()
    resp = c.post(
        f"/accounts/reset-password/{token}/",
        {"new_password": "NewStrongPass99", "confirm_password": "NewStrongPass99"},
        follow=True,
    )
    assert resp.status_code == 200
    # Token is single-use
    assert verify_reset_token(token) is None

    # Old password fails, new password works
    bad = c.post("/accounts/login/", {"identifier": "resetme@example.com", "password": "OldPass123"})
    assert b"Invalid email/username or password" in bad.content

    good = c.post("/accounts/login/", {"identifier": "resetme@example.com", "password": "NewStrongPass99"})
    assert good.status_code == 302


def test_profile_and_change_password_revokes_other_sessions(user_a):
    c1 = user_a["client"]
    # Create second session for same user
    c2 = Client()
    c2.post("/accounts/login/", {"identifier": "alpha@example.com", "password": "TestPass123"})
    assert sessions_col().count_documents({"user_id": user_a["doc"]["_id"]}) >= 2

    # Update profile
    prof_resp = c1.post(
        "/accounts/profile/",
        {
            "action": "update_profile",
            "full_name": "Alpha Updated",
            "email": "alpha@example.com",
            "currency": "INR",
            "monthly_savings_target": "5000",
            "phone": "9999999999",
            "bio": "Track every rupee",
            "avatar_color": "#059669",
        },
        follow=True,
    )
    assert prof_resp.status_code == 200
    assert b"Alpha Updated" in prof_resp.content

    # Change password revokes c2 session
    pw_resp = c1.post(
        "/accounts/profile/",
        {
            "action": "change_password",
            "current_password": "TestPass123",
            "new_password": "UpdatedPass456",
            "confirm_password": "UpdatedPass456",
        },
        follow=True,
    )
    assert pw_resp.status_code == 200
    assert sessions_col().count_documents({"user_id": user_a["doc"]["_id"]}) == 1
    # c2 is now unauthorized
    assert c2.get("/app/dashboard/").status_code == 302


def test_multi_user_data_isolation_and_role_guards(user_a, user_b, admin_user):
    food_cat = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    tx_b = create_transaction(
        user_b["doc"]["_id"],
        {
            "type": "expense",
            "amount": 999.99,
            "category_id": food_cat["_id"],
            "title": "Secret Beta Expense",
            "payment_method": "UPI",
            "date": utc_now().date().isoformat(),
        },
    )

    # User A cannot see User B's transaction in UI or API
    resp_list = user_a["client"].get("/app/transactions/")
    assert b"Secret Beta Expense" not in resp_list.content

    resp_json = user_a["client"].get(f"/app/transactions/{tx_b['id']}/json/")
    assert resp_json.status_code == 404

    api_detail = user_a["client"].get(f"/api/transactions/{tx_b['id']}/")
    assert api_detail.status_code == 404

    api_del = user_a["client"].delete(f"/api/transactions/{tx_b['id']}/")
    assert api_del.status_code == 404

    # User A's dashboard must show $0.00 expenses, not Beta's 999.99
    api_dash = user_a["client"].get("/api/dashboard/")
    assert api_dash.status_code == 200
    assert api_dash.json()["cards"]["total_expenses"] == 0.0

    # Normal users cannot access Admin Portal
    assert user_a["client"].get("/admin-portal/").status_code == 403
    assert user_a["client"].get("/admin-portal/users/").status_code == 403
    # Admin user CAN access Admin Portal
    assert admin_user["client"].get("/admin-portal/").status_code == 200
