"""Comprehensive tests for ExpenseIQ Upgrade: Theme persistence, Admin Dashboard, Analytics, Reports & Logs."""
from __future__ import annotations

import io
from datetime import timedelta

import openpyxl
from django.test import Client

from apps.admin_panel.services import get_admin_overview
from apps.finance.services import create_transaction
from core.db import activity_logs_col, categories_col, notifications_col, user_settings_col
from core.utils import local_now, previous_month_str


def test_theme_persistence_and_logout_login_reload(user_a, admin_user):
    c = user_a["client"]

    # Default light mode on dashboard
    r_dash = c.get("/app/dashboard/")
    assert r_dash.status_code == 200
    assert b'data-theme="light"' in r_dash.content
    assert b'data-theme-toggle' in r_dash.content

    # Toggle to dark mode via theme endpoint
    r_set = c.post(
        "/accounts/theme/",
        data='{"theme": "dark"}',
        content_type="application/json",
    )
    assert r_set.status_code == 200
    assert r_set.json() == {"theme": "dark", "saved": True}

    # Verify saved in MongoDB `user_settings`
    setting_doc = user_settings_col().find_one(
        {"scope": "user", "user_id": user_a["doc"]["_id"]}
    )
    assert setting_doc is not None
    assert setting_doc["theme"] == "dark"

    # Refresh dashboard -> still dark with zero flash attribute
    r_dash2 = c.get("/app/dashboard/")
    assert b'data-theme="dark"' in r_dash2.content

    # Logout and login with a brand-new Client (simulating fresh session/browser)
    c.post("/accounts/logout/")
    c_fresh = Client()
    c_fresh.post(
        "/accounts/login/",
        {"identifier": "alpha@example.com", "password": "TestPass123"},
    )
    r_reloaded = c_fresh.get("/app/dashboard/")
    assert r_reloaded.status_code == 200
    assert b'data-theme="dark"' in r_reloaded.content

    # Admin dashboard also honors theme preference
    admin_user["client"].post(
        "/accounts/theme/",
        data='{"theme": "dark"}',
        content_type="application/json",
    )
    r_adm = admin_user["client"].get("/admin-dashboard/")
    assert r_adm.status_code == 200
    assert b'data-theme="dark"' in r_adm.content


def test_admin_routes_authorization_and_overview_kpis(user_a, user_b, admin_user):
    # Normal user blocked from all new /admin-dashboard/ endpoints
    for path in (
        "/admin-dashboard/",
        "/admin-dashboard/users/",
        f"/admin-dashboard/users/{user_a['doc']['_id']}/analytics/",
        "/admin-dashboard/expense-analytics/",
        "/admin-dashboard/income-analytics/",
        "/admin-dashboard/transactions/",
        "/admin-dashboard/category-analytics/",
        "/admin-dashboard/reports/",
        "/admin-dashboard/activity-logs/",
        "/admin-dashboard/settings/",
    ):
        assert user_a["client"].get(path).status_code == 403

    # Seed real transactions for user_a and user_b
    now_l = local_now()
    today_date = now_l.date()
    curr_m = f"{now_l.year:04d}-{now_l.month:02d}"
    prev_m = previous_month_str(curr_m)
    py, pm = map(int, prev_m.split("-"))

    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    sal = categories_col().find_one({"type": "income", "name": "Salary"})

    create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 100.0,
            "category_id": food["_id"],
            "title": "Alpha Today Spend",
            "payment_method": "UPI",
            "date": today_date.isoformat(),
        },
    )
    create_transaction(
        user_b["doc"]["_id"],
        {
            "type": "income",
            "amount": 2400.0,
            "category_id": sal["_id"],
            "title": "Beta Salary",
            "payment_method": "Bank Transfer",
            "date": today_date.isoformat(),
        },
    )
    create_transaction(
        user_b["doc"]["_id"],
        {
            "type": "expense",
            "amount": 350.0,
            "category_id": food["_id"],
            "title": "Beta Last Month Spend",
            "payment_method": "Credit Card",
            "date": f"{py:04d}-{pm:02d}-10",
        },
    )

    # Overview all-time
    ov_all = get_admin_overview(quick_range="all")
    assert ov_all["metrics"]["total_users"] == 3  # user_a, user_b, admin_user
    assert ov_all["metrics"]["active_users"] == 3
    assert ov_all["metrics"]["total_expenses"] == 450.0
    assert ov_all["metrics"]["total_income"] == 2400.0
    assert ov_all["metrics"]["total_transactions"] == 3
    assert ov_all["metrics"]["avg_expense_per_user"] == 150.0

    # Overview date filter = today
    ov_today = get_admin_overview(quick_range="today")
    assert ov_today["metrics"]["total_expenses"] == 100.0
    assert ov_today["metrics"]["total_income"] == 2400.0
    assert ov_today["metrics"]["total_transactions"] == 2

    # Overview date filter = previous_month
    ov_prev = get_admin_overview(quick_range="previous_month")
    assert ov_prev["metrics"]["total_expenses"] == 350.0
    assert ov_prev["metrics"]["total_income"] == 0.0

    # HTML check on /admin-dashboard/
    resp = admin_user["client"].get("/admin-dashboard/?quick_range=last_30_days")
    assert resp.status_code == 200
    assert b"Total Registered Users" in resp.content
    assert b"Average Expense Per User" in resp.content or b"Avg Expense Per User" in resp.content


def test_individual_user_analytics_and_activity_log(user_a, admin_user):
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    groc = categories_col().find_one({"type": "expense", "name": "Groceries"})
    sal = categories_col().find_one({"type": "income", "name": "Salary"})
    today_str = local_now().date().isoformat()

    create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "income",
            "amount": 5000.0,
            "category_id": sal["_id"],
            "title": "Alpha Income",
            "payment_method": "Bank Transfer",
            "date": today_str,
        },
    )
    create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 400.0,
            "category_id": groc["_id"],
            "title": "Alpha Groceries",
            "payment_method": "Debit Card",
            "date": today_str,
        },
    )
    create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 80.0,
            "category_id": food["_id"],
            "title": "Alpha Snack",
            "payment_method": "UPI",
            "date": today_str,
        },
    )

    url = f"/admin-dashboard/users/{user_a['doc']['_id']}/analytics/"
    resp = admin_user["client"].get(url)
    assert resp.status_code == 200
    assert b"Alpha User" in resp.content
    assert b"Groceries" in resp.content
    assert b"Food &amp; Dining" in resp.content

    # Must log administrative access in `activity_logs`
    log_entry = activity_logs_col().find_one(
        {
            "action": "ADMIN_VIEW_USER_ANALYTICS",
            "actor_id": admin_user["doc"]["_id"],
            "target_user_id": user_a["doc"]["_id"],
        }
    )
    assert log_entry is not None
    assert "alpha" in log_entry["description"].lower()


def test_global_analytics_transactions_oversight_reports_and_settings(user_a, admin_user):
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    today_str = local_now().date().isoformat()
    tx = create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 215.50,
            "category_id": food["_id"],
            "title": "Client Summit Lunch",
            "payment_method": "Credit Card",
            "date": today_str,
        },
    )

    ac = admin_user["client"]

    # Global Expense & Income Analytics pages
    exp_resp = ac.get("/admin-dashboard/expense-analytics/")
    assert exp_resp.status_code == 200
    assert b"Top 10 Users by Total Spending" in exp_resp.content
    assert b"@user_alpha" in exp_resp.content

    inc_resp = ac.get("/admin-dashboard/income-analytics/")
    assert inc_resp.status_code == 200

    # Admin Transactions Overview + Audit-Logged Correction Flag
    tx_resp = ac.get("/admin-dashboard/transactions/?sort=amount_desc")
    assert tx_resp.status_code == 200
    assert b"Client Summit Lunch" in tx_resp.content

    flag_resp = ac.post(
        "/admin-dashboard/transactions/",
        {
            "action": "flag_correction",
            "tx_id": tx["id"],
            "reason": "Duplicate merchant receipt verified with finance audit.",
            "confirm_audit": "on",
        },
        follow=True,
    )
    assert flag_resp.status_code == 200
    assert activity_logs_col().count_documents({"action": "ADMIN_TRANSACTION_CORRECTION_FLAGGED"}) == 1
    assert notifications_col().count_documents({"user_id": user_a["doc"]["_id"]}) >= 1

    # Admin Downloadable Reports (all 7 types & PDF/Excel/CSV)
    for rtype in (
        "all_users",
        "monthly_expenses",
        "monthly_income",
        "category_expenses",
        "user_summary",
        "registrations",
        "transactions",
    ):
        prev_r = ac.get(f"/admin-dashboard/reports/?report_type={rtype}")
        assert prev_r.status_code == 200

    pdf_r = ac.get("/admin-dashboard/reports/export/?report_type=user_summary&format=pdf")
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF")

    xlsx_r = ac.get("/admin-dashboard/reports/export/?report_type=category_expenses&format=excel")
    assert xlsx_r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_r.content))
    assert len(wb.sheetnames) == 1

    csv_r = ac.get("/admin-dashboard/reports/export/?report_type=transactions&format=csv")
    assert csv_r.status_code == 200
    assert b"Client Summit Lunch" in csv_r.content
    assert activity_logs_col().count_documents({"action": "ADMIN_REPORT_GENERATED"}) == 3

    # System Settings: disable registrations and verify registration is blocked
    ac.post(
        "/admin-dashboard/settings/",
        {
            "action": "update_settings",
            "theme": "dark",
            "default_currency": "INR",
            "maintenance_banner": "Scheduled maintenance tonight",
        },
        follow=True,
    )
    reg_blocked = Client().post(
        "/accounts/register/",
        {
            "full_name": "Blocked User",
            "username": "blocked_user",
            "email": "blocked@example.com",
            "currency": "USD",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert b"paused by the administrator" in reg_blocked.content

    # Activity Logs page renders logged events
    logs_resp = ac.get("/admin-dashboard/activity-logs/")
    assert logs_resp.status_code == 200
    assert b"ADMIN_REPORT_GENERATED" in logs_resp.content


def test_all_user_and_admin_pages_render_in_light_and_dark_themes(user_a, admin_user):
    user_pages = [
        "/app/dashboard/",
        "/app/transactions/",
        "/app/analytics/",
        "/app/budgets/",
        "/app/savings/",
        "/app/categories/",
        "/reports/",
        "/accounts/profile/",
    ]
    admin_pages = [
        "/admin-dashboard/",
        "/admin-dashboard/users/",
        f"/admin-dashboard/users/{user_a['doc']['_id']}/analytics/",
        "/admin-dashboard/expense-analytics/",
        "/admin-dashboard/income-analytics/",
        "/admin-dashboard/transactions/",
        "/admin-dashboard/category-analytics/",
        "/admin-dashboard/reports/",
        "/admin-dashboard/activity-logs/",
        "/admin-dashboard/settings/",
    ]
    public_pages = [
        "/accounts/login/",
        "/accounts/register/",
        "/accounts/forgot-password/",
    ]

    for p in public_pages:
        assert Client().get(p).status_code == 200

    for theme in ("light", "dark"):
        user_a["client"].post(
            "/accounts/theme/",
            data=f'{{"theme": "{theme}"}}',
            content_type="application/json",
        )
        admin_user["client"].post(
            "/accounts/theme/",
            data=f'{{"theme": "{theme}"}}',
            content_type="application/json",
        )
        expected_attr = f'data-theme="{theme}"'.encode("utf-8")
        for p in user_pages:
            r = user_a["client"].get(p)
            assert r.status_code == 200, (theme, p)
            assert expected_attr in r.content, (theme, p)
        for p in admin_pages:
            r = admin_user["client"].get(p)
            assert r.status_code == 200, (theme, p)
            assert expected_attr in r.content, (theme, p)
