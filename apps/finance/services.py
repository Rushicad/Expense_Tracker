"""Personal finance CRUD services: transactions, categories, budgets, and savings goals."""
from __future__ import annotations

import re
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from core.audit import log_audit_event
from core.db import budgets_col, categories_col, savings_goals_col, transactions_col
from core.preferences import create_notification
from core.utils import (
    get_app_tz,
    month_bounds_utc,
    paginate_meta,
    parse_date_end_exclusive,
    parse_date_start,
    parse_transaction_date,
    period_boundaries_utc,
    previous_month_str,
    safe_round,
    to_object_id,
    utc_now,
)

PAYMENT_METHODS = [
    "Cash",
    "UPI",
    "Credit Card",
    "Debit Card",
    "Bank Transfer",
    "Wallet",
    "Other",
]

RECURRING_FREQUENCIES = ["none", "daily", "weekly", "monthly", "yearly"]


class FinanceError(ValueError):
    """Domain validation error for transactions, categories, budgets, and savings."""


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

def list_user_categories(
    user_oid: ObjectId,
    cat_type: str | None = None,
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    """Return active global default categories plus the current user's custom categories."""
    query: dict[str, Any] = {
        "$or": [
            {"user_id": None, "is_system": True},
            {"user_id": user_oid},
        ]
    }
    if cat_type in ("income", "expense"):
        query["type"] = cat_type
    if not include_inactive:
        query["is_active"] = True

    docs = list(categories_col().find(query).sort([("is_system", -1), ("name", 1)]))
    for d in docs:
        d["id"] = str(d["_id"])
        d["is_custom"] = d.get("user_id") == user_oid
    return docs


def get_category_lookup(user_oid: ObjectId) -> dict[ObjectId, dict[str, Any]]:
    """Map category ObjectId -> category metadata for fast enrichment."""
    cats = list_user_categories(user_oid, include_inactive=True)
    return {c["_id"]: c for c in cats}


def resolve_category_for_user(
    user_oid: ObjectId,
    category_id: str | ObjectId,
    expected_type: str | None = None,
) -> dict[str, Any]:
    """Resolve and authorize a category owned by user or active system category."""
    cat_oid = to_object_id(category_id)
    if cat_oid is None:
        raise FinanceError("Invalid category selection.")

    cat = categories_col().find_one(
        {
            "_id": cat_oid,
            "is_active": True,
            "$or": [{"user_id": None, "is_system": True}, {"user_id": user_oid}],
        }
    )
    if not cat:
        raise FinanceError("Selected category was not found or is unavailable.")
    if expected_type and cat["type"] != expected_type:
        raise FinanceError(
            f"Category '{cat['name']}' is for {cat['type']} entries, not {expected_type}."
        )
    return cat


def create_user_category(
    user_oid: ObjectId,
    *,
    name: str,
    cat_type: str,
    icon: str = "bi-tag",
    color: str = "#4f46e5",
    request=None,
) -> dict[str, Any]:
    """Create a custom category scoped strictly to `user_oid`."""
    clean_name = (name or "").strip()[:50]
    if not clean_name:
        raise FinanceError("Category name is required.")
    if cat_type not in ("income", "expense"):
        raise FinanceError("Category type must be 'income' or 'expense'.")

    name_lower = clean_name.lower()
    duplicate = categories_col().find_one(
        {
            "type": cat_type,
            "name_lower": name_lower,
            "$or": [{"user_id": None, "is_system": True}, {"user_id": user_oid}],
        }
    )
    if duplicate:
        raise FinanceError(f"A {cat_type} category named '{clean_name}' already exists.")

    doc = {
        "user_id": user_oid,
        "name": clean_name,
        "name_lower": name_lower,
        "type": cat_type,
        "icon": (icon or "bi-tag").strip()[:60],
        "color": (color or "#4f46e5").strip()[:20],
        "is_system": False,
        "is_active": True,
        "created_at": utc_now(),
    }
    try:
        res = categories_col().insert_one(doc)
        doc["_id"] = res.inserted_id
    except DuplicateKeyError as exc:
        raise FinanceError("Category already exists.") from exc

    doc["id"] = str(doc["_id"])
    log_audit_event(
        "CREATE_CUSTOM_CATEGORY",
        actor_user_id=user_oid,
        target_type="category",
        target_id=doc["id"],
        details={"name": clean_name, "type": cat_type},
        request=request,
    )
    return doc


def update_user_category(
    user_oid: ObjectId,
    category_id: str,
    *,
    name: str,
    icon: str,
    color: str,
) -> dict[str, Any]:
    """Update a user's own custom category (system categories cannot be edited here)."""
    cat_oid = to_object_id(category_id)
    if cat_oid is None:
        raise FinanceError("Invalid category ID.")

    existing = categories_col().find_one({"_id": cat_oid, "user_id": user_oid, "is_system": False})
    if not existing:
        raise FinanceError("Custom category not found or cannot be modified.")

    clean_name = (name or "").strip()[:50]
    if not clean_name:
        raise FinanceError("Category name cannot be empty.")

    name_lower = clean_name.lower()
    dup = categories_col().find_one(
        {
            "_id": {"$ne": cat_oid},
            "type": existing["type"],
            "name_lower": name_lower,
            "$or": [{"user_id": None, "is_system": True}, {"user_id": user_oid}],
        }
    )
    if dup:
        raise FinanceError(f"Another category named '{clean_name}' already exists.")

    updated = categories_col().find_one_and_update(
        {"_id": cat_oid, "user_id": user_oid},
        {
            "$set": {
                "name": clean_name,
                "name_lower": name_lower,
                "icon": (icon or existing["icon"]).strip()[:60],
                "color": (color or existing["color"]).strip()[:20],
            }
        },
        return_document=True,
    )
    # Keep denormalized category_name synced in user's transactions and budgets
    transactions_col().update_many(
        {"user_id": user_oid, "category_id": cat_oid},
        {"$set": {"category_name": clean_name}},
    )
    budgets_col().update_many(
        {"user_id": user_oid, "category_id": cat_oid},
        {"$set": {"category_name": clean_name}},
    )
    return updated


def delete_user_category(user_oid: ObjectId, category_id: str) -> None:
    """Delete user's custom category and safely reassign linked records to 'Other'."""
    cat_oid = to_object_id(category_id)
    if cat_oid is None:
        raise FinanceError("Invalid category ID.")

    existing = categories_col().find_one({"_id": cat_oid, "user_id": user_oid, "is_system": False})
    if not existing:
        raise FinanceError("Custom category not found or system categories cannot be deleted.")

    fallback_name = "Other Expense" if existing["type"] == "expense" else "Other Income"
    fallback = categories_col().find_one(
        {"user_id": None, "is_system": True, "type": existing["type"], "name": fallback_name}
    )
    if fallback:
        transactions_col().update_many(
            {"user_id": user_oid, "category_id": cat_oid},
            {"$set": {"category_id": fallback["_id"], "category_name": fallback["name"]}},
        )
    # Remove any category-specific budgets tied to the deleted custom category
    budgets_col().delete_many({"user_id": user_oid, "category_id": cat_oid})
    categories_col().delete_one({"_id": cat_oid, "user_id": user_oid})


# ---------------------------------------------------------------------------
# Transactions (Income & Expenses)
# ---------------------------------------------------------------------------

def _parse_tags(raw_tags: Any) -> list[str]:
    if isinstance(raw_tags, list):
        items = [str(t).strip().lower() for t in raw_tags if str(t).strip()]
    elif isinstance(raw_tags, str):
        items = [t.strip().lower() for t in raw_tags.split(",") if t.strip()]
    else:
        items = []
    # Deduplicate preserving order, max 10 tags
    seen: set[str] = set()
    clean: list[str] = []
    for item in items:
        if item[:24] not in seen:
            seen.add(item[:24])
            clean.append(item[:24])
    return clean[:10]


def create_transaction(user_oid: ObjectId, data: dict[str, Any], request=None) -> dict[str, Any]:
    """Validate and insert a new income or expense transaction for `user_oid`."""
    tx_type = data.get("type")
    if tx_type not in ("income", "expense"):
        raise FinanceError("Transaction type must be 'income' or 'expense'.")

    try:
        amount = safe_round(float(data.get("amount", 0)))
    except (TypeError, ValueError) as exc:
        raise FinanceError("Please enter a valid numeric amount.") from exc
    if amount <= 0:
        raise FinanceError("Amount must be greater than zero.")

    cat = resolve_category_for_user(user_oid, data.get("category_id"), expected_type=tx_type)

    title = (data.get("title") or "").strip()[:120]
    if not title:
        raise FinanceError("Transaction title is required.")

    pm = data.get("payment_method") or "Other"
    if pm not in PAYMENT_METHODS:
        raise FinanceError("Invalid payment method.")

    tx_date = data.get("date")
    if isinstance(tx_date, str):
        parsed_dt = parse_transaction_date(tx_date)
    else:
        parsed_dt = tx_date
    if parsed_dt is None:
        raise FinanceError("Please provide a valid date (YYYY-MM-DD).")

    freq = data.get("recurring_frequency") or "none"
    if freq not in RECURRING_FREQUENCIES:
        freq = "none"
    is_recurring = bool(data.get("is_recurring", False)) or freq != "none"
    if not is_recurring:
        freq = "none"

    now = utc_now()
    doc = {
        "user_id": user_oid,
        "type": tx_type,
        "amount": amount,
        "category_id": cat["_id"],
        "category_name": cat["name"],
        "title": title,
        "description": (data.get("description") or "").strip()[:500],
        "payment_method": pm,
        "date": parsed_dt,
        "tags": _parse_tags(data.get("tags")),
        "is_recurring": is_recurring,
        "recurring_frequency": freq,
        "created_at": now,
        "updated_at": now,
    }
    res = transactions_col().insert_one(doc)
    doc["_id"] = res.inserted_id
    doc["id"] = str(doc["_id"])

    log_audit_event(
        "CREATE_TRANSACTION",
        actor_user_id=user_oid,
        target_user_id=user_oid,
        target_type="transaction",
        target_id=doc["id"],
        description=f"Recorded {tx_type} '{title}' ({amount})",
        details={"type": tx_type, "amount": amount, "category": cat["name"]},
        request=request,
    )

    if tx_type == "expense":
        _check_budget_alert_notification(user_oid, parsed_dt, cat["_id"])

    return doc


def _check_budget_alert_notification(user_oid: ObjectId, tx_dt, cat_oid: ObjectId) -> None:
    """Create a real notification in `notifications` if an expense hits a budget threshold."""
    try:
        local_m = tx_dt.astimezone(get_app_tz()).strftime("%Y-%m")
        progress = get_month_budgets_with_progress(user_oid, local_m)
        candidates = []
        if progress.get("overall_budget"):
            candidates.append(progress["overall_budget"])
        for cb in progress.get("category_budgets", []):
            if cb.get("category_id") == str(cat_oid):
                candidates.append(cb)
        for b in candidates:
            if b["status"] == "exceeded":
                create_notification(
                    user_oid,
                    title=f"Budget Exceeded: {b['category_name']}",
                    message=f"You have spent {b['percent_used']}% of your {local_m} budget for {b['category_name']}.",
                    level="danger",
                    link=f"/app/budgets/?month={local_m}",
                )
            elif b["status"] == "warning":
                create_notification(
                    user_oid,
                    title=f"Budget Alert: {b['category_name']}",
                    message=f"You have reached {b['percent_used']}% of your {local_m} budget for {b['category_name']}.",
                    level="warning",
                    link=f"/app/budgets/?month={local_m}",
                )
    except Exception:
        pass


def get_user_transaction(user_oid: ObjectId, tx_id: str) -> dict[str, Any] | None:
    """Fetch a single transaction strictly owned by `user_oid`."""
    oid = to_object_id(tx_id)
    if oid is None:
        return None
    doc = transactions_col().find_one({"_id": oid, "user_id": user_oid})
    if doc:
        doc["id"] = str(doc["_id"])
    return doc


def update_transaction(
    user_oid: ObjectId,
    tx_id: str,
    data: dict[str, Any],
    request=None,
) -> dict[str, Any]:
    """Update an existing transaction owned by `user_oid`."""
    existing = get_user_transaction(user_oid, tx_id)
    if not existing:
        raise FinanceError("Transaction not found or access denied.")

    tx_type = data.get("type", existing["type"])
    if tx_type not in ("income", "expense"):
        raise FinanceError("Transaction type must be 'income' or 'expense'.")

    try:
        amount = safe_round(float(data.get("amount", existing["amount"])))
    except (TypeError, ValueError) as exc:
        raise FinanceError("Please enter a valid numeric amount.") from exc
    if amount <= 0:
        raise FinanceError("Amount must be greater than zero.")

    cat = resolve_category_for_user(
        user_oid,
        data.get("category_id", existing["category_id"]),
        expected_type=tx_type,
    )

    title = (data.get("title") or "").strip()[:120]
    if not title:
        raise FinanceError("Transaction title is required.")

    pm = data.get("payment_method", existing["payment_method"])
    if pm not in PAYMENT_METHODS:
        raise FinanceError("Invalid payment method.")

    tx_date = data.get("date")
    if isinstance(tx_date, str):
        parsed_dt = parse_transaction_date(tx_date)
    else:
        parsed_dt = tx_date or existing["date"]
    if parsed_dt is None:
        raise FinanceError("Please provide a valid date (YYYY-MM-DD).")

    freq = data.get("recurring_frequency", existing.get("recurring_frequency", "none"))
    if freq not in RECURRING_FREQUENCIES:
        freq = "none"
    is_recurring = bool(data.get("is_recurring", existing.get("is_recurring", False))) or freq != "none"
    if not is_recurring:
        freq = "none"

    updated = transactions_col().find_one_and_update(
        {"_id": existing["_id"], "user_id": user_oid},
        {
            "$set": {
                "type": tx_type,
                "amount": amount,
                "category_id": cat["_id"],
                "category_name": cat["name"],
                "title": title,
                "description": (data.get("description") or "").strip()[:500],
                "payment_method": pm,
                "date": parsed_dt,
                "tags": _parse_tags(data.get("tags")),
                "is_recurring": is_recurring,
                "recurring_frequency": freq,
                "updated_at": utc_now(),
            }
        },
        return_document=True,
    )
    if not updated:
        raise FinanceError("Transaction update failed.")
    updated["id"] = str(updated["_id"])
    log_audit_event(
        "UPDATE_TRANSACTION",
        actor_user_id=user_oid,
        target_type="transaction",
        target_id=updated["id"],
        details={"type": tx_type, "amount": amount},
        request=request,
    )
    return updated


def delete_transaction(user_oid: ObjectId, tx_id: str, request=None) -> bool:
    """Delete a transaction strictly owned by `user_oid`."""
    oid = to_object_id(tx_id)
    if oid is None:
        return False
    res = transactions_col().delete_one({"_id": oid, "user_id": user_oid})
    if res.deleted_count > 0:
        log_audit_event(
            "DELETE_TRANSACTION",
            actor_user_id=user_oid,
            target_type="transaction",
            target_id=str(oid),
            request=request,
        )
        return True
    return False


def bulk_delete_transactions(user_oid: ObjectId, tx_ids: list[str], request=None) -> int:
    """Bulk delete transactions owned by `user_oid`."""
    oids = [oid for oid in (to_object_id(tid) for tid in tx_ids) if oid is not None]
    if not oids:
        return 0
    res = transactions_col().delete_many({"_id": {"$in": oids}, "user_id": user_oid})
    if res.deleted_count > 0:
        log_audit_event(
            "BULK_DELETE_TRANSACTIONS",
            actor_user_id=user_oid,
            target_type="transaction",
            details={"deleted_count": res.deleted_count},
            request=request,
        )
    return res.deleted_count


def build_transaction_filter_query(user_oid: ObjectId, filters: dict[str, Any]) -> dict[str, Any]:
    """Construct a strict user-scoped MongoDB query dictionary from request filters."""
    query: dict[str, Any] = {"user_id": user_oid}

    tx_type = (filters.get("type") or "").strip().lower()
    if tx_type in ("income", "expense"):
        query["type"] = tx_type

    cat_oid = to_object_id(filters.get("category_id"))
    if cat_oid is not None:
        query["category_id"] = cat_oid

    pm = (filters.get("payment_method") or "").strip()
    if pm in PAYMENT_METHODS:
        query["payment_method"] = pm

    quick_range = (filters.get("quick_range") or "").strip()
    date_filter: dict[str, Any] = {}
    if quick_range in ("today", "this_week", "this_month", "last_month", "this_year"):
        bounds = period_boundaries_utc()
        start_dt, end_dt = bounds[quick_range]
        date_filter["$gte"] = start_dt
        date_filter["$lt"] = end_dt
    else:
        start_dt = parse_date_start(filters.get("start_date", ""))
        end_dt = parse_date_end_exclusive(filters.get("end_date", ""))
        if start_dt is not None:
            date_filter["$gte"] = start_dt
        if end_dt is not None:
            date_filter["$lt"] = end_dt
    if date_filter:
        query["date"] = date_filter

    amount_filter: dict[str, Any] = {}
    for key, op in (("min_amount", "$gte"), ("max_amount", "$lte")):
        raw = filters.get(key)
        if raw not in (None, ""):
            try:
                amount_filter[op] = float(raw)
            except (TypeError, ValueError):
                pass
    if amount_filter:
        query["amount"] = amount_filter

    search = (filters.get("search") or "").strip()
    if search:
        escaped = re.escape(search)
        regex = {"$regex": escaped, "$options": "i"}
        query["$or"] = [
            {"title": regex},
            {"description": regex},
            {"category_name": regex},
            {"tags": regex},
        ]

    return query


def query_transactions(
    user_oid: ObjectId,
    filters: dict[str, Any],
    *,
    page: int = 1,
    per_page: int = 15,
) -> dict[str, Any]:
    """Query paginated, sorted transactions with live MongoDB aggregation summary."""
    query = build_transaction_filter_query(user_oid, filters)

    sort_key = filters.get("sort") or "date_desc"
    sort_spec = {
        "date_desc": [("date", -1), ("created_at", -1)],
        "date_asc": [("date", 1), ("created_at", 1)],
        "amount_desc": [("amount", -1), ("date", -1)],
        "amount_asc": [("amount", 1), ("date", -1)],
    }.get(sort_key, [("date", -1), ("created_at", -1)])

    col = transactions_col()
    total_count = col.count_documents(query)
    page_meta = paginate_meta(total_count, page, per_page)

    items = list(
        col.find(query)
        .sort(sort_spec)
        .skip(page_meta["skip"])
        .limit(page_meta["per_page"])
    )

    cat_lookup = get_category_lookup(user_oid)
    for item in items:
        item["id"] = str(item["_id"])
        cat_info = cat_lookup.get(item.get("category_id"), {})
        item["category_icon"] = cat_info.get("icon", "bi-tag")
        item["category_color"] = cat_info.get("color", "#64748b")

    # Filtered summary via aggregation
    agg = list(
        col.aggregate(
            [
                {"$match": query},
                {"$group": {"_id": "$type", "total": {"$sum": "$amount"}}},
            ]
        )
    )
    totals = {r["_id"]: safe_round(r["total"]) for r in agg}
    filtered_income = totals.get("income", 0.0)
    filtered_expense = totals.get("expense", 0.0)

    return {
        "items": items,
        "pagination": page_meta,
        "summary": {
            "filtered_income": filtered_income,
            "filtered_expense": filtered_expense,
            "filtered_net": safe_round(filtered_income - filtered_expense),
            "total_count": total_count,
        },
    }


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------

def upsert_budget(
    user_oid: ObjectId,
    *,
    month: str,
    category_id: str | None,
    amount: float,
    alert_threshold: int = 80,
    notes: str = "",
    request=None,
) -> dict[str, Any]:
    """Create or update an overall or category-specific monthly budget."""
    if not re.match(r"^[0-9]{4}-(0[1-9]|1[0-2])$", (month or "").strip()):
        raise FinanceError("Month must be in YYYY-MM format.")

    try:
        amt = safe_round(float(amount))
    except (TypeError, ValueError) as exc:
        raise FinanceError("Budget amount must be a valid number.") from exc
    if amt < 1:
        raise FinanceError("Budget amount must be at least 1.")

    threshold = max(10, min(100, int(alert_threshold or 80)))

    if category_id:
        cat = resolve_category_for_user(user_oid, category_id, expected_type="expense")
        cat_oid: ObjectId | None = cat["_id"]
        cat_name = cat["name"]
    else:
        cat_oid = None
        cat_name = "Overall Monthly Budget"

    now = utc_now()
    doc = budgets_col().find_one_and_update(
        {"user_id": user_oid, "month": month, "category_id": cat_oid},
        {
            "$set": {
                "category_name": cat_name,
                "amount": amt,
                "alert_threshold": threshold,
                "notes": (notes or "").strip()[:300],
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
        return_document=True,
    )
    doc["id"] = str(doc["_id"])
    log_audit_event(
        "UPSERT_BUDGET",
        actor_user_id=user_oid,
        target_type="budget",
        target_id=doc["id"],
        details={"month": month, "category": cat_name, "amount": amt},
        request=request,
    )
    return doc


def delete_budget(user_oid: ObjectId, budget_id: str) -> bool:
    oid = to_object_id(budget_id)
    if oid is None:
        return False
    res = budgets_col().delete_one({"_id": oid, "user_id": user_oid})
    return res.deleted_count > 0


def copy_previous_month_budgets(user_oid: ObjectId, target_month: str) -> int:
    """Copy budgets from the previous month into `target_month` without overwriting existing ones."""
    prev_m = previous_month_str(target_month)
    prev_budgets = list(budgets_col().find({"user_id": user_oid, "month": prev_m}))
    copied = 0
    now = utc_now()
    for pb in prev_budgets:
        exists = budgets_col().find_one(
            {
                "user_id": user_oid,
                "month": target_month,
                "category_id": pb.get("category_id"),
            }
        )
        if not exists:
            try:
                budgets_col().insert_one(
                    {
                        "user_id": user_oid,
                        "month": target_month,
                        "category_id": pb.get("category_id"),
                        "category_name": pb["category_name"],
                        "amount": pb["amount"],
                        "alert_threshold": pb.get("alert_threshold", 80),
                        "notes": pb.get("notes", ""),
                        "created_at": now,
                        "updated_at": now,
                    }
                )
                copied += 1
            except DuplicateKeyError:
                pass
    return copied


def get_month_budgets_with_progress(user_oid: ObjectId, month_str: str | None = None) -> dict[str, Any]:
    """Compute overall and category monthly budget progress against actual expenses."""
    month_str, start_utc, end_utc = month_bounds_utc(month_str)

    # Aggregate actual expenses for the selected month
    cat_agg = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "type": "expense",
                        "date": {"$gte": start_utc, "$lt": end_utc},
                    }
                },
                {"$group": {"_id": "$category_id", "spent": {"$sum": "$amount"}}},
            ]
        )
    )
    spent_by_cat: dict[ObjectId, float] = {
        r["_id"]: safe_round(r["spent"]) for r in cat_agg if r["_id"] is not None
    }
    total_month_spent = safe_round(sum(spent_by_cat.values()))

    budget_docs = list(budgets_col().find({"user_id": user_oid, "month": month_str}))
    cat_lookup = get_category_lookup(user_oid)

    overall_budget: dict[str, Any] | None = None
    category_budgets: list[dict[str, Any]] = []

    for b in budget_docs:
        b_amt = safe_round(b["amount"])
        threshold = int(b.get("alert_threshold", 80))
        cid = b.get("category_id")
        spent = total_month_spent if cid is None else spent_by_cat.get(cid, 0.0)
        remaining = safe_round(b_amt - spent)
        pct = round((spent / b_amt * 100.0) if b_amt > 0 else 0.0, 1)
        if pct >= 100:
            status = "exceeded"
        elif pct >= threshold:
            status = "warning"
        else:
            status = "healthy"

        cat_info = cat_lookup.get(cid, {}) if cid else {}
        enriched = {
            "id": str(b["_id"]),
            "month": month_str,
            "category_id": str(cid) if cid else "",
            "category_name": b["category_name"],
            "icon": cat_info.get("icon", "bi-wallet2"),
            "color": cat_info.get("color", "#4f46e5"),
            "amount": b_amt,
            "spent": spent,
            "remaining": remaining,
            "percent_used": pct,
            "progress_bar_pct": min(100.0, pct),
            "alert_threshold": threshold,
            "status": status,
            "notes": b.get("notes", ""),
        }
        if cid is None:
            overall_budget = enriched
        else:
            category_budgets.append(enriched)

    category_budgets.sort(key=lambda x: x["percent_used"], reverse=True)
    effective_limit = (
        overall_budget["amount"]
        if overall_budget is not None
        else safe_round(sum(cb["amount"] for cb in category_budgets))
    )
    effective_remaining = safe_round(effective_limit - total_month_spent) if effective_limit > 0 else 0.0

    return {
        "month": month_str,
        "overall_budget": overall_budget,
        "category_budgets": category_budgets,
        "total_month_spent": total_month_spent,
        "effective_monthly_budget": effective_limit,
        "effective_remaining_budget": effective_remaining,
        "budget_source": (
            "overall"
            if overall_budget is not None
            else ("categories_sum" if category_budgets else "unset")
        ),
    }


# ---------------------------------------------------------------------------
# Savings Goals
# ---------------------------------------------------------------------------

def list_savings_goals(user_oid: ObjectId) -> list[dict[str, Any]]:
    docs = list(
        savings_goals_col().find({"user_id": user_oid}).sort([("status", 1), ("created_at", -1)])
    )
    for d in docs:
        d["id"] = str(d["_id"])
        target = float(d["target_amount"] or 1)
        curr = float(d["current_amount"] or 0)
        d["percent_complete"] = min(100.0, round(curr / target * 100.0, 1))
        d["remaining"] = max(0.0, safe_round(target - curr))
    return docs


def create_savings_goal(user_oid: ObjectId, data: dict[str, Any]) -> dict[str, Any]:
    title = (data.get("title") or "").strip()[:100]
    if not title:
        raise FinanceError("Goal title is required.")
    try:
        target = safe_round(float(data.get("target_amount", 0)))
        current = safe_round(float(data.get("current_amount") or 0))
    except (TypeError, ValueError) as exc:
        raise FinanceError("Goal amounts must be valid numbers.") from exc
    if target < 1:
        raise FinanceError("Target amount must be at least 1.")
    if current < 0:
        raise FinanceError("Current saved amount cannot be negative.")

    target_dt = None
    if data.get("target_date"):
        target_dt = parse_transaction_date(str(data["target_date"]))

    status = "completed" if current >= target else "active"
    now = utc_now()
    doc = {
        "user_id": user_oid,
        "title": title,
        "target_amount": target,
        "current_amount": current,
        "target_date": target_dt,
        "category_tag": (data.get("category_tag") or "Savings").strip()[:50],
        "status": status,
        "created_at": now,
        "updated_at": now,
    }
    res = savings_goals_col().insert_one(doc)
    doc["_id"] = res.inserted_id
    doc["id"] = str(doc["_id"])
    return doc


def contribute_savings_goal(user_oid: ObjectId, goal_id: str, amount: float) -> dict[str, Any]:
    oid = to_object_id(goal_id)
    if oid is None:
        raise FinanceError("Invalid goal ID.")
    goal = savings_goals_col().find_one({"_id": oid, "user_id": user_oid})
    if not goal:
        raise FinanceError("Savings goal not found.")
    try:
        delta = safe_round(float(amount))
    except (TypeError, ValueError) as exc:
        raise FinanceError("Contribution must be a valid number.") from exc
    if delta <= 0:
        raise FinanceError("Contribution must be greater than zero.")

    new_curr = safe_round(float(goal["current_amount"]) + delta)
    new_status = "completed" if new_curr >= float(goal["target_amount"]) else "active"
    updated = savings_goals_col().find_one_and_update(
        {"_id": oid, "user_id": user_oid},
        {"$set": {"current_amount": new_curr, "status": new_status, "updated_at": utc_now()}},
        return_document=True,
    )
    updated["id"] = str(updated["_id"])
    return updated


def delete_savings_goal(user_oid: ObjectId, goal_id: str) -> bool:
    oid = to_object_id(goal_id)
    if oid is None:
        return False
    res = savings_goals_col().delete_one({"_id": oid, "user_id": user_oid})
    return res.deleted_count > 0
