"""Tests for Admin Control Center, user management, global categories, and audit logs."""
from __future__ import annotations

from django.test import Client

from core.db import audit_logs_col, categories_col, users_col


def test_admin_user_management_and_guards(user_a, admin_user):
    admin_client = admin_user["client"]
    target_id = str(user_a["doc"]["_id"])
    admin_id = str(admin_user["doc"]["_id"])

    # Admin dashboard loads telemetry
    dash = admin_client.get("/admin-portal/")
    assert dash.status_code == 200
    assert b"MongoDB Collections" in dash.content

    # Admin suspends user_a -> user_a cannot stay logged in or sign in again
    susp = admin_client.post(
        "/admin-portal/users/",
        {"action": "toggle_status", "user_id": target_id},
        follow=True,
    )
    assert susp.status_code == 200
    assert users_col().find_one({"_id": user_a["doc"]["_id"]})["is_active"] is False

    # Suspended user gets logged out when hitting dashboard
    assert user_a["client"].get("/app/dashboard/").status_code == 302
    c_new = Client()
    login_blocked = c_new.post(
        "/accounts/login/",
        {"identifier": "alpha@example.com", "password": "TestPass123"},
    )
    assert b"suspended" in login_blocked.content

    # Admin cannot suspend themselves
    self_susp = admin_client.post(
        "/admin-portal/users/",
        {"action": "toggle_status", "user_id": admin_id},
        follow=True,
    )
    assert b"cannot suspend your own" in self_susp.content

    # Admin creates & toggles global category
    cat_resp = admin_client.post(
        "/admin-portal/categories/",
        {
            "action": "create",
            "name": "Charitable Giving",
            "type": "expense",
            "icon": "bi-gift",
            "color": "#10b981",
        },
        follow=True,
    )
    assert cat_resp.status_code == 200
    g_cat = categories_col().find_one({"is_system": True, "name": "Charitable Giving"})
    assert g_cat is not None and g_cat["is_active"] is True

    # Audit logs page renders recorded admin events
    audit_resp = admin_client.get("/admin-portal/audit-logs/")
    assert audit_resp.status_code == 200
    assert audit_logs_col().count_documents({"action": "ADMIN_USER_STATUS_CHANGED"}) >= 1
