"""Tests for Dashboard KPIs, Spending Periods, Analytics API, Pandas, OpenPyXL, and ReportLab."""
from __future__ import annotations

import io
from datetime import timedelta

import openpyxl

from apps.finance.analytics import get_analytics_payload, get_dashboard_summary
from apps.finance.services import create_transaction, upsert_budget
from core.db import categories_col
from core.utils import local_now, previous_month_str


def test_dashboard_cards_and_spending_periods(user_a):
    uid = user_a["doc"]["_id"]
    now_l = local_now()
    today_date = now_l.date()
    curr_m = f"{now_l.year:04d}-{now_l.month:02d}"
    prev_m = previous_month_str(curr_m)
    py, pm = map(int, prev_m.split("-"))

    sal = categories_col().find_one({"type": "income", "name": "Salary"})
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    rent = categories_col().find_one({"type": "expense", "name": "Housing & Rent"})

    # Current month salary: 3000
    create_transaction(
        uid,
        {
            "type": "income",
            "amount": 3000.0,
            "category_id": sal["_id"],
            "title": "Current Salary",
            "payment_method": "Bank Transfer",
            "date": today_date.isoformat(),
        },
    )
    # Today spending: 45
    create_transaction(
        uid,
        {
            "type": "expense",
            "amount": 45.0,
            "category_id": food["_id"],
            "title": "Today Lunch",
            "payment_method": "UPI",
            "date": today_date.isoformat(),
        },
    )
    # Earlier in week (or same month) spending: 155
    earlier_date = today_date - timedelta(days=1) if today_date.weekday() > 0 else today_date
    create_transaction(
        uid,
        {
            "type": "expense",
            "amount": 155.0,
            "category_id": rent["_id"],
            "title": "Utility Share",
            "payment_method": "Debit Card",
            "date": earlier_date.isoformat(),
        },
    )
    # Last month spending: 600, Last month income: 2500
    create_transaction(
        uid,
        {
            "type": "income",
            "amount": 2500.0,
            "category_id": sal["_id"],
            "title": "Last Month Salary",
            "payment_method": "Bank Transfer",
            "date": f"{py:04d}-{pm:02d}-05",
        },
    )
    create_transaction(
        uid,
        {
            "type": "expense",
            "amount": 600.0,
            "category_id": rent["_id"],
            "title": "Last Month Rent",
            "payment_method": "Bank Transfer",
            "date": f"{py:04d}-{pm:02d}-10",
        },
    )

    upsert_budget(uid, month=curr_m, category_id=None, amount=1000.0, alert_threshold=80)

    summary = get_dashboard_summary(uid)
    cards = summary["cards"]
    periods = summary["periods"]

    assert cards["total_income"] == 5500.0
    assert cards["total_expenses"] == 800.0
    assert cards["current_balance"] == 4700.0
    assert cards["monthly_budget"] == 1000.0

    # Check periods & current month savings
    assert periods["today_spending"] == 45.0
    assert periods["last_month_spending"] == 600.0

    if earlier_date.month == today_date.month:
        assert periods["this_month_spending"] == 200.0
        assert cards["monthly_savings"] == 2800.0
        assert cards["remaining_budget"] == 800.0

    # Verify HTML dashboard renders all 6 card labels & 4 period labels
    dash_html = user_a["client"].get("/app/dashboard/")
    assert dash_html.status_code == 200
    for text in (
        b"Total Income",
        b"Total Expenses",
        b"Current Balance",
        b"Monthly Savings",
        b"Monthly Budget",
        b"Remaining Budget",
        b"Today's Spending",
        b"This Week's Spending",
        b"This Month's Spending",
        b"Last Month's Spending",
    ):
        assert text in dash_html.content


def test_analytics_and_pandas_excel_pdf_exports(user_a):
    uid = user_a["doc"]["_id"]
    today_str = local_now().date().isoformat()
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    sal = categories_col().find_one({"type": "income", "name": "Salary"})

    create_transaction(
        uid,
        {
            "type": "income",
            "amount": 2000.0,
            "category_id": sal["_id"],
            "title": "Paycheck",
            "payment_method": "Bank Transfer",
            "date": today_str,
        },
    )
    create_transaction(
        uid,
        {
            "type": "expense",
            "amount": 125.75,
            "category_id": food["_id"],
            "title": "Dinner Club",
            "payment_method": "Credit Card",
            "date": today_str,
        },
    )

    # Analytics endpoint across periods
    for period in ("daily", "weekly", "monthly", "yearly"):
        resp = user_a["client"].get(f"/api/analytics/?period={period}")
        assert resp.status_code == 200
        payload = resp.json()
        assert len(payload["period_series"]["labels"]) > 0
        assert payload["highest_categories"][0]["name"] == "Food & Dining"

    # Reports page HTML
    rep_page = user_a["client"].get("/reports/")
    assert rep_page.status_code == 200
    assert b"Dinner Club" in rep_page.content

    # Excel export via OpenPyXL + Pandas
    xlsx_resp = user_a["client"].get("/reports/export/excel/")
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp["Content-Type"]
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Executive Summary" in wb.sheetnames
    assert "Category Analysis" in wb.sheetnames
    assert "Transactions" in wb.sheetnames
    ws_tx = wb["Transactions"]
    assert ws_tx["D2"].value == "Dinner Club" or ws_tx["D3"].value == "Dinner Club"

    # PDF export via ReportLab
    pdf_resp = user_a["client"].get("/reports/export/pdf/")
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")
    assert len(pdf_resp.content) > 1000

    # CSV export
    csv_resp = user_a["client"].get("/reports/export/csv/")
    assert csv_resp.status_code == 200
    assert b"Dinner Club" in csv_resp.content


def test_inr_pdf_and_excel_export(user_b):
    uid = user_b["doc"]["_id"]
    today_str = local_now().date().isoformat()
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    create_transaction(
        uid,
        {
            "type": "expense",
            "amount": 450.0,
            "category_id": food["_id"],
            "title": "Masala Dosa & Filter Coffee",
            "payment_method": "UPI",
            "date": today_str,
        },
    )
    pdf_resp = user_b["client"].get("/reports/export/pdf/")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    xlsx_resp = user_b["client"].get("/reports/export/excel/")
    assert xlsx_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Executive Summary" in wb.sheetnames

