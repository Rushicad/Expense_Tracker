"""Tests for transactions, categories, monthly budgets, and savings goals."""
from __future__ import annotations

from apps.finance.services import (
    create_transaction,
    delete_user_category,
    get_month_budgets_with_progress,
    query_transactions,
    update_user_category,
)
from core.db import categories_col, transactions_col
from core.utils import local_now


def test_transaction_crud_and_filtering(user_a):
    c = user_a["client"]
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})
    sal = categories_col().find_one({"type": "income", "name": "Salary"})
    today_str = local_now().date().isoformat()

    # Create income & expense via web POST
    r1 = c.post(
        "/app/transactions/",
        {
            "action": "create",
            "type": "income",
            "amount": "4000",
            "title": "Monthly Salary",
            "category_id": str(sal["_id"]),
            "payment_method": "Bank Transfer",
            "date": today_str,
            "tags": "payroll, monthly",
        },
        follow=True,
    )
    assert r1.status_code == 200

    r2 = c.post(
        "/app/transactions/",
        {
            "action": "create",
            "type": "expense",
            "amount": "75.50",
            "title": "Bistro Dinner",
            "category_id": str(food["_id"]),
            "payment_method": "Credit Card",
            "date": today_str,
            "tags": "dining",
        },
        follow=True,
    )
    assert r2.status_code == 200

    # Filter by search and type
    res = query_transactions(user_a["doc"]["_id"], {"type": "expense", "search": "Bistro"})
    assert res["summary"]["total_count"] == 1
    assert res["summary"]["filtered_expense"] == 75.50
    tx_id = res["items"][0]["id"]

    # Edit via DRF API
    put_resp = c.put(
        f"/api/transactions/{tx_id}/",
        data={
            "type": "expense",
            "amount": 90.00,
            "title": "Bistro Dinner Updated",
            "category_id": str(food["_id"]),
            "payment_method": "UPI",
            "date": today_str,
        },
        content_type="application/json",
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["amount"] == 90.0

    # Delete via web POST
    del_resp = c.post(
        "/app/transactions/",
        {"action": "delete", "tx_id": tx_id},
        follow=True,
    )
    assert del_resp.status_code == 200
    assert transactions_col().count_documents({"user_id": user_a["doc"]["_id"], "type": "expense"}) == 0


def test_custom_category_rename_and_safe_delete(user_a):
    c = user_a["client"]
    resp = c.post(
        "/app/categories/",
        {
            "action": "create",
            "name": "Pet Wellness",
            "type": "expense",
            "icon": "bi-heart-pulse",
            "color": "#ec4899",
        },
        follow=True,
    )
    assert resp.status_code == 200
    custom_cat = categories_col().find_one(
        {"user_id": user_a["doc"]["_id"], "name": "Pet Wellness"}
    )
    assert custom_cat is not None

    today_str = local_now().date().isoformat()
    tx = create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 60.0,
            "category_id": custom_cat["_id"],
            "title": "Vet Checkup",
            "payment_method": "Debit Card",
            "date": today_str,
        },
    )
    assert tx["category_name"] == "Pet Wellness"

    # Rename updates transaction snapshot
    update_user_category(
        user_a["doc"]["_id"],
        str(custom_cat["_id"]),
        name="Pet Care & Vet",
        icon="bi-heart-pulse",
        color="#ec4899",
    )
    tx_after_rename = transactions_col().find_one({"_id": tx["_id"]})
    assert tx_after_rename["category_name"] == "Pet Care & Vet"

    # Delete reassigns transaction cleanly to Other Expense
    delete_user_category(user_a["doc"]["_id"], str(custom_cat["_id"]))
    tx_after_del = transactions_col().find_one({"_id": tx["_id"]})
    assert tx_after_del["category_name"] == "Other Expense"


def test_monthly_budgets_and_savings_goals(user_a):
    c = user_a["client"]
    now_l = local_now()
    month_str = f"{now_l.year:04d}-{now_l.month:02d}"
    food = categories_col().find_one({"type": "expense", "name": "Food & Dining"})

    # Set overall monthly budget = 500 and Food budget = 100
    c.post(
        f"/app/budgets/?month={month_str}",
        {"action": "upsert", "category_id": "", "amount": "500", "alert_threshold": "80"},
        follow=True,
    )
    c.post(
        f"/app/budgets/?month={month_str}",
        {"action": "upsert", "category_id": str(food["_id"]), "amount": "100", "alert_threshold": "80"},
        follow=True,
    )

    # Spend 120 in Food (exceeds Food budget, 24% of Overall budget)
    create_transaction(
        user_a["doc"]["_id"],
        {
            "type": "expense",
            "amount": 120.0,
            "category_id": food["_id"],
            "title": "Team Feast",
            "payment_method": "Credit Card",
            "date": now_l.date().isoformat(),
        },
    )
    prog = get_month_budgets_with_progress(user_a["doc"]["_id"], month_str)
    assert prog["effective_monthly_budget"] == 500.0
    assert prog["effective_remaining_budget"] == 380.0
    assert prog["category_budgets"][0]["status"] == "exceeded"

    # Savings Goal creation & completion
    c.post(
        "/app/savings/",
        {
            "action": "create",
            "title": "Laptop Fund",
            "target_amount": "1000",
            "current_amount": "700",
            "category_tag": "Tech",
        },
        follow=True,
    )
    from core.db import savings_goals_col
    goal = savings_goals_col().find_one({"user_id": user_a["doc"]["_id"], "title": "Laptop Fund"})
    assert goal["status"] == "active"

    c.post(
        "/app/savings/",
        {"action": "contribute", "goal_id": str(goal["_id"]), "amount": "350"},
        follow=True,
    )
    goal_after = savings_goals_col().find_one({"_id": goal["_id"]})
    assert goal_after["current_amount"] == 1050.0
    assert goal_after["status"] == "completed"
