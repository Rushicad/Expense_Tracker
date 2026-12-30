"""Database seed utilities for default system categories and realistic demo records."""
from __future__ import annotations

import random
from datetime import datetime, time, timedelta, timezone

from django.contrib.auth.hashers import make_password
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from core.preferences import create_notification, set_user_theme
from core.utils import get_app_tz, month_bounds_utc, previous_month_str, utc_now

DEFAULT_EXPENSE_CATEGORIES = [
    ("Food & Dining", "bi-cup-hot", "#f97316"),
    ("Groceries", "bi-basket2", "#22c55e"),
    ("Housing & Rent", "bi-house-door", "#6366f1"),
    ("Utilities & Bills", "bi-lightning-charge", "#eab308"),
    ("Transportation & Fuel", "bi-car-front", "#0ea5e9"),
    ("Healthcare & Medical", "bi-heart-pulse", "#ef4444"),
    ("Shopping & Apparel", "bi-bag-check", "#ec4899"),
    ("Entertainment & Subscriptions", "bi-film", "#8b5cf6"),
    ("Education & Learning", "bi-book", "#14b8a6"),
    ("Travel & Vacation", "bi-airplane", "#06b6d4"),
    ("Personal Care", "bi-stars", "#f43f5e"),
    ("Investments & EMI", "bi-graph-up-arrow", "#3b82f6"),
    ("Other Expense", "bi-three-dots", "#64748b"),
]

DEFAULT_INCOME_CATEGORIES = [
    ("Salary", "bi-briefcase", "#10b981"),
    ("Freelance & Consulting", "bi-laptop", "#059669"),
    ("Business Revenue", "bi-shop", "#0d9488"),
    ("Dividends & Returns", "bi-piggy-bank", "#22c55e"),
    ("Rental Income", "bi-building", "#16a34a"),
    ("Gifts & Refunds", "bi-gift", "#34d399"),
    ("Other Income", "bi-cash-coin", "#6ee7b7"),
]


def ensure_default_categories(db: Database | None = None) -> int:
    """Idempotently seed global default expense and income categories."""
    if db is None:
        from core.db import get_db
        db = get_db(auto_init=False)

    col = db["categories"]
    now = utc_now()
    inserted = 0

    for cat_type, items in (
        ("expense", DEFAULT_EXPENSE_CATEGORIES),
        ("income", DEFAULT_INCOME_CATEGORIES),
    ):
        for name, icon, color in items:
            name_lower = name.lower()
            existing = col.find_one(
                {"user_id": None, "type": cat_type, "name_lower": name_lower}
            )
            if not existing:
                try:
                    col.insert_one(
                        {
                            "user_id": None,
                            "name": name,
                            "name_lower": name_lower,
                            "type": cat_type,
                            "icon": icon,
                            "color": color,
                            "is_system": True,
                            "is_active": True,
                            "created_at": now,
                        }
                    )
                    inserted += 1
                except DuplicateKeyError:
                    pass
    return inserted


def _upsert_demo_user(
    db: Database,
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    role: str,
    currency: str = "USD",
    monthly_savings_target: float = 1200.0,
    avatar_color: str = "#4f46e5",
) -> tuple[dict, bool]:
    users = db["users"]
    existing = users.find_one({"email": email.lower()})
    if existing:
        return existing, False

    now = utc_now()
    doc = {
        "username": username.lower(),
        "email": email.lower(),
        "full_name": full_name,
        "password_hash": make_password(password),
        "role": role,
        "is_active": True,
        "currency": currency,
        "monthly_savings_target": float(monthly_savings_target),
        "phone": "",
        "bio": "ExpenseIQ Demo Account",
        "avatar_color": avatar_color,
        "last_login": None,
        "created_at": now - timedelta(days=120),
        "updated_at": now,
    }
    res = users.insert_one(doc)
    doc["_id"] = res.inserted_id
    set_user_theme(doc["_id"], "light")
    return doc, True


def seed_demo_data(force_transactions: bool = False) -> dict[str, int]:
    """Seed demo admin, demo users, transactions across 5 months, budgets, and savings goals."""
    from core.db import get_db

    db = get_db(auto_init=True)
    ensure_default_categories(db)

    admin_doc, admin_created = _upsert_demo_user(
        db,
        username="admin",
        email="admin@expenseiq.local",
        full_name="System Administrator",
        password="Admin@12345",
        role="admin",
        currency="USD",
        monthly_savings_target=2500.0,
        avatar_color="#0f172a",
    )
    alex_doc, alex_created = _upsert_demo_user(
        db,
        username="alex_morgan",
        email="alex@expenseiq.local",
        full_name="Alex Morgan",
        password="User@12345",
        role="user",
        currency="USD",
        monthly_savings_target=1500.0,
        avatar_color="#4f46e5",
    )
    priya_doc, priya_created = _upsert_demo_user(
        db,
        username="priya_sharma",
        email="priya@expenseiq.local",
        full_name="Priya Sharma",
        password="User@12345",
        role="user",
        currency="INR",
        monthly_savings_target=25000.0,
        avatar_color="#059669",
    )

    cats = list(db["categories"].find({"user_id": None, "is_active": True}))
    cat_map = {(c["type"], c["name"]): c for c in cats}

    tx_col = db["transactions"]
    budgets_col = db["budgets"]
    goals_col = db["savings_goals"]

    tx_created = 0
    if force_transactions or tx_col.count_documents({"user_id": alex_doc["_id"]}) == 0:
        if force_transactions:
            tx_col.delete_many({"user_id": {"$in": [alex_doc["_id"], priya_doc["_id"]]}})
            budgets_col.delete_many({"user_id": {"$in": [alex_doc["_id"], priya_doc["_id"]]}})
            goals_col.delete_many({"user_id": {"$in": [alex_doc["_id"], priya_doc["_id"]]}})

        tz = get_app_tz()
        now_local = datetime.now(tz)
        rng = random.Random(42)

        def make_dt(day_date) -> datetime:
            return datetime.combine(day_date, time(12, 30), tzinfo=tz).astimezone(timezone.utc)

        sample_txs = []
        curr_month = f"{now_local.year:04d}-{now_local.month:02d}"
        months = [curr_month]
        m = curr_month
        for _ in range(4):
            m = previous_month_str(m)
            months.append(m)

        expense_templates = [
            ("Housing & Rent", "Monthly Apartment Rent", 1450.0, "Bank Transfer", 2),
            ("Utilities & Bills", "Electric & Fiber Internet", 148.50, "Credit Card", 5),
            ("Groceries", "Fresh Market Weekly Groceries", 132.40, "Debit Card", 6),
            ("Groceries", "Organic Mart Essentials", 94.80, "UPI", 15),
            ("Food & Dining", "Lunch & Coffee Bistro", 38.25, "Credit Card", 8),
            ("Food & Dining", "Weekend Dinner Out", 76.90, "Credit Card", 14),
            ("Transportation & Fuel", "City Transit & Fuel Pass", 112.00, "Debit Card", 9),
            ("Entertainment & Subscriptions", "Streaming & Cloud Suite", 44.99, "Credit Card", 11),
            ("Healthcare & Medical", "Pharmacy & Wellness Check", 64.00, "Debit Card", 17),
            ("Shopping & Apparel", "Everyday Essentials & Gear", 118.60, "Credit Card", 20),
            ("Investments & EMI", "Index Fund SIP Contribution", 350.00, "Bank Transfer", 4),
        ]

        for idx, m_str in enumerate(months):
            y, mo = map(int, m_str.split("-"))
            max_day = now_local.day if idx == 0 else 28

            # Monthly Salary
            sal_day = min(1, max_day)
            sal_cat = cat_map[("income", "Salary")]
            sample_txs.append(
                {
                    "user_id": alex_doc["_id"],
                    "type": "income",
                    "amount": 5200.0,
                    "category_id": sal_cat["_id"],
                    "category_name": sal_cat["name"],
                    "title": "Monthly TechCorp Salary",
                    "description": f"Payroll deposit for {m_str}",
                    "payment_method": "Bank Transfer",
                    "date": make_dt(datetime(y, mo, sal_day).date()),
                    "tags": ["salary", "recurring"],
                    "is_recurring": True,
                    "recurring_frequency": "monthly",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
            )

            # Freelance Income on alternate months + current month
            if idx in (0, 1, 3):
                fl_day = min(12, max_day)
                fl_cat = cat_map[("income", "Freelance & Consulting")]
                sample_txs.append(
                    {
                        "user_id": alex_doc["_id"],
                        "type": "income",
                        "amount": round(650.0 + idx * 120.0, 2),
                        "category_id": fl_cat["_id"],
                        "category_name": fl_cat["name"],
                        "title": "UI Consulting Sprint",
                        "description": "Client analytics dashboard advisory",
                        "payment_method": "Bank Transfer",
                        "date": make_dt(datetime(y, mo, fl_day).date()),
                        "tags": ["freelance"],
                        "is_recurring": False,
                        "recurring_frequency": "none",
                        "created_at": utc_now(),
                        "updated_at": utc_now(),
                    }
                )

            for cat_name, title, base_amt, pm, pref_day in expense_templates:
                if idx == 0 and pref_day > max_day:
                    continue
                cat = cat_map[("expense", cat_name)]
                jitter = 1.0 if cat_name in ("Housing & Rent", "Investments & EMI") else rng.uniform(0.88, 1.15)
                amt = round(base_amt * jitter, 2)
                d = min(pref_day, max_day)
                sample_txs.append(
                    {
                        "user_id": alex_doc["_id"],
                        "type": "expense",
                        "amount": amt,
                        "category_id": cat["_id"],
                        "category_name": cat["name"],
                        "title": title,
                        "description": f"{cat_name} entry for {m_str}",
                        "payment_method": pm,
                        "date": make_dt(datetime(y, mo, d).date()),
                        "tags": [cat_name.split()[0].lower()],
                        "is_recurring": cat_name in ("Housing & Rent", "Investments & EMI"),
                        "recurring_frequency": "monthly" if cat_name in ("Housing & Rent", "Investments & EMI") else "none",
                        "created_at": utc_now(),
                        "updated_at": utc_now(),
                    }
                )

        # Ensure Today and This Week spending exist cleanly for Alex!
        today_local = now_local.date()
        food_cat = cat_map[("expense", "Food & Dining")]
        trans_cat = cat_map[("expense", "Transportation & Fuel")]
        groc_cat = cat_map[("expense", "Groceries")]

        recent_entries = [
            (food_cat, "Artisan Coffee & Breakfast", 18.75, "UPI", today_local),
            (trans_cat, "EV Fast Charge & Parking", 24.50, "Debit Card", today_local),
            (groc_cat, "Midweek Fresh Produce", 56.20, "Credit Card", today_local - timedelta(days=1)),
        ]
        for cat, title, amt, pm, d_val in recent_entries:
            sample_txs.append(
                {
                    "user_id": alex_doc["_id"],
                    "type": "expense",
                    "amount": amt,
                    "category_id": cat["_id"],
                    "category_name": cat["name"],
                    "title": title,
                    "description": "Recent daily transaction",
                    "payment_method": pm,
                    "date": make_dt(d_val),
                    "tags": ["daily"],
                    "is_recurring": False,
                    "recurring_frequency": "none",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
            )

        # Priya sample transactions (INR) so second account is non-empty and isolated
        priya_sal = cat_map[("income", "Salary")]
        priya_food = cat_map[("expense", "Food & Dining")]
        priya_rent = cat_map[("expense", "Housing & Rent")]
        sample_txs.extend(
            [
                {
                    "user_id": priya_doc["_id"],
                    "type": "income",
                    "amount": 95000.0,
                    "category_id": priya_sal["_id"],
                    "category_name": priya_sal["name"],
                    "title": "Monthly Engineering Salary",
                    "description": "Monthly payroll credit",
                    "payment_method": "Bank Transfer",
                    "date": make_dt(today_local.replace(day=1)),
                    "tags": ["salary"],
                    "is_recurring": True,
                    "recurring_frequency": "monthly",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                },
                {
                    "user_id": priya_doc["_id"],
                    "type": "expense",
                    "amount": 22000.0,
                    "category_id": priya_rent["_id"],
                    "category_name": priya_rent["name"],
                    "title": "Bengaluru Apartment Rent",
                    "description": "Monthly housing rent",
                    "payment_method": "UPI",
                    "date": make_dt(today_local.replace(day=min(3, today_local.day))),
                    "tags": ["rent"],
                    "is_recurring": True,
                    "recurring_frequency": "monthly",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                },
                {
                    "user_id": priya_doc["_id"],
                    "type": "expense",
                    "amount": 1450.0,
                    "category_id": priya_food["_id"],
                    "category_name": priya_food["name"],
                    "title": "Team Lunch & Filter Coffee",
                    "description": "Dining out",
                    "payment_method": "UPI",
                    "date": make_dt(today_local),
                    "tags": ["food"],
                    "is_recurring": False,
                    "recurring_frequency": "none",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                },
            ]
        )

        tx_col.insert_many(sample_txs)
        tx_created = len(sample_txs)

        # Budgets for Alex (Overall + 5 key categories for current & previous month)
        budget_docs = []
        for m_str in [curr_month, previous_month_str(curr_month)]:
            budget_docs.append(
                {
                    "user_id": alex_doc["_id"],
                    "month": m_str,
                    "category_id": None,
                    "category_name": "Overall Monthly Budget",
                    "amount": 3200.0,
                    "alert_threshold": 80,
                    "notes": "Target monthly spending cap across all categories",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
            )
            cat_budgets = [
                ("Housing & Rent", 1500.0),
                ("Groceries", 350.0),
                ("Food & Dining", 220.0),
                ("Transportation & Fuel", 180.0),
                ("Shopping & Apparel", 200.0),
            ]
            for cname, b_amt in cat_budgets:
                cat = cat_map[("expense", cname)]
                budget_docs.append(
                    {
                        "user_id": alex_doc["_id"],
                        "month": m_str,
                        "category_id": cat["_id"],
                        "category_name": cname,
                        "amount": b_amt,
                        "alert_threshold": 80,
                        "notes": f"Monthly cap for {cname}",
                        "created_at": utc_now(),
                        "updated_at": utc_now(),
                    }
                )
        for bdoc in budget_docs:
            try:
                budgets_col.insert_one(bdoc)
            except DuplicateKeyError:
                pass

        # Savings Goals for Alex
        goals_col.insert_many(
            [
                {
                    "user_id": alex_doc["_id"],
                    "title": "6-Month Emergency Fund",
                    "target_amount": 15000.0,
                    "current_amount": 9800.0,
                    "target_date": utc_now() + timedelta(days=180),
                    "category_tag": "Safety Net",
                    "status": "active",
                    "created_at": utc_now() - timedelta(days=90),
                    "updated_at": utc_now(),
                },
                {
                    "user_id": alex_doc["_id"],
                    "title": "Japan Autumn Trip",
                    "target_amount": 4500.0,
                    "current_amount": 2650.0,
                    "target_date": utc_now() + timedelta(days=270),
                    "category_tag": "Travel",
                    "status": "active",
                    "created_at": utc_now() - timedelta(days=45),
                    "updated_at": utc_now(),
                },
                {
                    "user_id": alex_doc["_id"],
                    "title": "Workstation Upgrade",
                    "target_amount": 1800.0,
                    "current_amount": 1800.0,
                    "target_date": utc_now() - timedelta(days=10),
                    "category_tag": "Tech",
                    "status": "completed",
                    "created_at": utc_now() - timedelta(days=120),
                    "updated_at": utc_now(),
                },
            ]
        )

    for udoc in (admin_doc, alex_doc, priya_doc):
        if db["user_settings"].count_documents({"scope": "user", "user_id": udoc["_id"]}) == 0:
            set_user_theme(udoc["_id"], "light")

    if db["notifications"].count_documents({"user_id": alex_doc["_id"]}) == 0:
        create_notification(
            alex_doc["_id"],
            title="Monthly Budget Tracking Active",
            message="Your monthly budget limits and spending alerts are active for this cycle.",
            level="info",
            link="/app/budgets/",
        )
        create_notification(
            alex_doc["_id"],
            title="Savings Goal Milestone",
            message="You have completed your Workstation Upgrade savings goal!",
            level="success",
            link="/app/savings/",
        )

    return {
        "admin_created": int(admin_created),
        "users_created": int(alex_created) + int(priya_created),
        "transactions_created": tx_created,
    }
