"""Admin management services: system telemetry, user administration, global categories, audit logs."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from core.audit import log_audit_event
from core.db import (
    audit_logs_col,
    budgets_col,
    categories_col,
    get_db,
    password_resets_col,
    savings_goals_col,
    sessions_col,
    transactions_col,
    users_col,
)
from core.utils import get_app_tz, month_bounds_utc, paginate_meta, previous_month_str, to_object_id, utc_now


class AdminError(ValueError):
    """Domain validation error for Admin operations."""


def get_admin_overview() -> dict[str, Any]:
    """Return aggregated platform statistics, MongoDB health metrics, and chart datasets."""
    now = utc_now()
    thirty_days_ago = now - timedelta(days=30)

    total_users = users_col().count_documents({})
    active_users = users_col().count_documents({"is_active": True})
    suspended_users = users_col().count_documents({"is_active": False})
    admin_users = users_col().count_documents({"role": "admin"})
    new_users_30d = users_col().count_documents({"created_at": {"$gte": thirty_days_ago}})

    total_transactions = transactions_col().count_documents({})
    total_budgets = budgets_col().count_documents({})
    total_goals = savings_goals_col().count_documents({})
    active_sessions = sessions_col().count_documents({"expire_date": {"$gt": now}})
    total_categories = categories_col().count_documents({"is_system": True})

    tz = get_app_tz()
    now_local = datetime.now(tz)
    curr_m = f"{now_local.year:04d}-{now_local.month:02d}"
    months = [curr_m]
    cur = curr_m
    for _ in range(5):
        cur = previous_month_str(cur)
        months.append(cur)
    months.reverse()

    _, range_start, _ = month_bounds_utc(months[0])
    _, _, range_end = month_bounds_utc(months[-1])
    tz_name = str(tz)

    tx_trend_agg = list(
        transactions_col().aggregate(
            [
                {"$match": {"date": {"$gte": range_start, "$lt": range_end}}},
                {
                    "$group": {
                        "_id": {"$dateToString": {"format": "%Y-%m", "date": "$date", "timezone": tz_name}},
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
    )
    tx_count_map = {r["_id"]: int(r["count"]) for r in tx_trend_agg}

    user_signup_agg = list(
        users_col().aggregate(
            [
                {"$match": {"created_at": {"$gte": range_start, "$lt": range_end}}},
                {
                    "$group": {
                        "_id": {"$dateToString": {"format": "%Y-%m", "date": "$created_at", "timezone": tz_name}},
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
    )
    signup_map = {r["_id"]: int(r["count"]) for r in user_signup_agg}

    trend_labels = []
    trend_tx_counts = []
    trend_signups = []
    for m_str in months:
        y, mo = map(int, m_str.split("-"))
        trend_labels.append(datetime(y, mo, 1).strftime("%b %Y"))
        trend_tx_counts.append(tx_count_map.get(m_str, 0))
        trend_signups.append(signup_map.get(m_str, 0))

    cat_usage_agg = list(
        transactions_col().aggregate(
            [
                {"$match": {"type": "expense"}},
                {"$group": {"_id": "$category_name", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
                {"$limit": 6},
            ]
        )
    )
    popular_categories = {
        "labels": [r["_id"] for r in cat_usage_agg],
        "counts": [int(r["count"]) for r in cat_usage_agg],
    }

    db = get_db()
    collection_stats = []
    for name in [
        "users",
        "categories",
        "transactions",
        "budgets",
        "savings_goals",
        "user_settings",
        "sessions",
        "password_resets",
        "audit_logs",
    ]:
        collection_stats.append(
            {
                "name": name,
                "count": db[name].count_documents({}),
                "indexes": len(db[name].index_information()),
            }
        )

    recent_logs = list(audit_logs_col().find().sort("created_at", -1).limit(8))
    for log in recent_logs:
        log["id"] = str(log["_id"])

    return {
        "metrics": {
            "total_users": total_users,
            "active_users": active_users,
            "suspended_users": suspended_users,
            "admin_users": admin_users,
            "new_users_30d": new_users_30d,
            "total_transactions": total_transactions,
            "total_budgets": total_budgets,
            "total_goals": total_goals,
            "active_sessions": active_sessions,
            "total_categories": total_categories,
        },
        "charts": {
            "trend_labels": trend_labels,
            "trend_tx_counts": trend_tx_counts,
            "trend_signups": trend_signups,
            "popular_categories": popular_categories,
        },
        "collection_stats": collection_stats,
        "recent_logs": recent_logs,
    }


def list_users_admin(
    *,
    search: str = "",
    role: str = "",
    status: str = "",
    page: int = 1,
    per_page: int = 15,
) -> dict[str, Any]:
    query: dict[str, Any] = {}
    if role in ("user", "admin"):
        query["role"] = role
    if status == "active":
        query["is_active"] = True
    elif status == "suspended":
        query["is_active"] = False
    if search.strip():
        esc = re.escape(search.strip())
        rgx = {"$regex": esc, "$options": "i"}
        query["$or"] = [{"username": rgx}, {"email": rgx}, {"full_name": rgx}]

    col = users_col()
    total = col.count_documents(query)
    meta = paginate_meta(total, page, per_page)
    docs = list(col.find(query).sort("created_at", -1).skip(meta["skip"]).limit(meta["per_page"]))

    user_oids = [d["_id"] for d in docs]
    tx_counts: dict[ObjectId, int] = {}
    budget_counts: dict[ObjectId, int] = {}
    if user_oids:
        for r in transactions_col().aggregate(
            [
                {"$match": {"user_id": {"$in": user_oids}}},
                {"$group": {"_id": "$user_id", "count": {"$sum": 1}}},
            ]
        ):
            tx_counts[r["_id"]] = int(r["count"])
        for r in budgets_col().aggregate(
            [
                {"$match": {"user_id": {"$in": user_oids}}},
                {"$group": {"_id": "$user_id", "count": {"$sum": 1}}},
            ]
        ):
            budget_counts[r["_id"]] = int(r["count"])

    for d in docs:
        d["id"] = str(d["_id"])
        d["tx_count"] = tx_counts.get(d["_id"], 0)
        d["budget_count"] = budget_counts.get(d["_id"], 0)

    return {"items": docs, "pagination": meta}


def toggle_user_status(admin_oid: ObjectId, target_user_id: str, request=None) -> bool:
    target_oid = to_object_id(target_user_id)
    if target_oid is None:
        raise AdminError("Invalid user ID.")
    if target_oid == admin_oid:
        raise AdminError("You cannot suspend your own administrator account.")

    target = users_col().find_one({"_id": target_oid})
    if not target:
        raise AdminError("User account not found.")

    new_status = not bool(target.get("is_active", True))
    users_col().update_one(
        {"_id": target_oid},
        {"$set": {"is_active": new_status, "updated_at": utc_now()}},
    )
    if not new_status:
        sessions_col().delete_many({"user_id": target_oid})

    log_audit_event(
        "ADMIN_USER_STATUS_CHANGED",
        actor_user_id=admin_oid,
        target_type="user",
        target_id=str(target_oid),
        details={"username": target["username"], "is_active": new_status},
        request=request,
    )
    return new_status


def change_user_role(admin_oid: ObjectId, target_user_id: str, new_role: str, request=None) -> str:
    target_oid = to_object_id(target_user_id)
    if target_oid is None:
        raise AdminError("Invalid user ID.")
    if new_role not in ("user", "admin"):
        raise AdminError("Role must be 'user' or 'admin'.")
    if target_oid == admin_oid and new_role != "admin":
        raise AdminError("You cannot demote your own administrator role.")

    target = users_col().find_one({"_id": target_oid})
    if not target:
        raise AdminError("User account not found.")

    users_col().update_one(
        {"_id": target_oid},
        {"$set": {"role": new_role, "updated_at": utc_now()}},
    )
    log_audit_event(
        "ADMIN_USER_ROLE_CHANGED",
        actor_user_id=admin_oid,
        target_type="user",
        target_id=str(target_oid),
        details={"username": target["username"], "new_role": new_role},
        request=request,
    )
    return new_role


def delete_user_admin(admin_oid: ObjectId, target_user_id: str, request=None) -> None:
    target_oid = to_object_id(target_user_id)
    if target_oid is None:
        raise AdminError("Invalid user ID.")
    if target_oid == admin_oid:
        raise AdminError("You cannot delete your own administrator account.")

    target = users_col().find_one({"_id": target_oid})
    if not target:
        raise AdminError("User account not found.")
    if target.get("role") == "admin":
        raise AdminError("Demote an admin user to standard user before deletion.")

    transactions_col().delete_many({"user_id": target_oid})
    budgets_col().delete_many({"user_id": target_oid})
    categories_col().delete_many({"user_id": target_oid})
    savings_goals_col().delete_many({"user_id": target_oid})
    sessions_col().delete_many({"user_id": target_oid})
    password_resets_col().delete_many({"user_id": target_oid})
    users_col().delete_one({"_id": target_oid})

    log_audit_event(
        "ADMIN_USER_DELETED",
        actor_user_id=admin_oid,
        target_type="user",
        target_id=str(target_oid),
        details={"username": target["username"], "email": target["email"]},
        request=request,
    )


def list_system_categories_admin() -> list[dict[str, Any]]:
    docs = list(
        categories_col().find({"user_id": None, "is_system": True}).sort([("type", 1), ("name", 1)])
    )
    for d in docs:
        d["id"] = str(d["_id"])
    return docs


def create_system_category_admin(
    admin_oid: ObjectId,
    *,
    name: str,
    cat_type: str,
    icon: str = "bi-tag",
    color: str = "#4f46e5",
    request=None,
) -> dict[str, Any]:
    clean_name = (name or "").strip()[:50]
    if not clean_name:
        raise AdminError("Category name is required.")
    if cat_type not in ("income", "expense"):
        raise AdminError("Category type must be 'income' or 'expense'.")

    doc = {
        "user_id": None,
        "name": clean_name,
        "name_lower": clean_name.lower(),
        "type": cat_type,
        "icon": (icon or "bi-tag").strip()[:60],
        "color": (color or "#4f46e5").strip()[:20],
        "is_system": True,
        "is_active": True,
        "created_at": utc_now(),
    }
    try:
        res = categories_col().insert_one(doc)
        doc["_id"] = res.inserted_id
    except DuplicateKeyError as exc:
        raise AdminError(f"Global {cat_type} category '{clean_name}' already exists.") from exc

    doc["id"] = str(doc["_id"])
    log_audit_event(
        "ADMIN_CREATE_GLOBAL_CATEGORY",
        actor_user_id=admin_oid,
        target_type="category",
        target_id=doc["id"],
        details={"name": clean_name, "type": cat_type},
        request=request,
    )
    return doc


def toggle_system_category_admin(admin_oid: ObjectId, category_id: str, request=None) -> bool:
    cat_oid = to_object_id(category_id)
    if cat_oid is None:
        raise AdminError("Invalid category ID.")
    cat = categories_col().find_one({"_id": cat_oid, "is_system": True, "user_id": None})
    if not cat:
        raise AdminError("Global category not found.")

    new_active = not bool(cat.get("is_active", True))
    categories_col().update_one({"_id": cat_oid}, {"$set": {"is_active": new_active}})
    log_audit_event(
        "ADMIN_TOGGLE_GLOBAL_CATEGORY",
        actor_user_id=admin_oid,
        target_type="category",
        target_id=str(cat_oid),
        details={"name": cat["name"], "is_active": new_active},
        request=request,
    )
    return new_active


def list_audit_logs_admin(
    *,
    action: str = "",
    search: str = "",
    page: int = 1,
    per_page: int = 25,
) -> dict[str, Any]:
    query: dict[str, Any] = {}
    if action.strip():
        query["action"] = action.strip()
    if search.strip():
        esc = re.escape(search.strip())
        rgx = {"$regex": esc, "$options": "i"}
        query["$or"] = [{"actor_username": rgx}, {"action": rgx}, {"target_type": rgx}]

    col = audit_logs_col()
    total = col.count_documents(query)
    meta = paginate_meta(total, page, per_page)
    docs = list(col.find(query).sort("created_at", -1).skip(meta["skip"]).limit(meta["per_page"]))
    for d in docs:
        d["id"] = str(d["_id"])

    distinct_actions = sorted(col.distinct("action"))
    return {"items": docs, "pagination": meta, "actions": distinct_actions}


def list_active_sessions_admin(current_session_key: str | None) -> list[dict[str, Any]]:
    now = utc_now()
    docs = list(
        sessions_col().find({"expire_date": {"$gt": now}, "user_id": {"$ne": None}}).sort("created_at", -1).limit(50)
    )
    user_oids = [d["user_id"] for d in docs if d.get("user_id")]
    user_map = {}
    if user_oids:
        for u in users_col().find({"_id": {"$in": user_oids}}, {"username": 1, "email": 1, "role": 1}):
            user_map[u["_id"]] = u

    items = []
    for d in docs:
        u = user_map.get(d.get("user_id"), {})
        items.append(
            {
                "id": str(d["_id"]),
                "username": u.get("username", "Unknown"),
                "email": u.get("email", ""),
                "role": u.get("role", "user"),
                "ip_address": d.get("ip_address") or "Unknown",
                "user_agent": d.get("user_agent") or "Browser",
                "created_at": d.get("created_at"),
                "expire_date": d.get("expire_date"),
                "is_current": d.get("session_key") == current_session_key,
            }
        )
    return items


def revoke_session_admin(
    admin_oid: ObjectId, session_id: str, current_session_key: str | None, request=None
) -> bool:
    oid = to_object_id(session_id)
    if oid is None:
        return False
    res = sessions_col().delete_one({"_id": oid, "session_key": {"$ne": current_session_key}})
    if res.deleted_count > 0:
        log_audit_event(
            "ADMIN_REVOKE_SESSION",
            actor_user_id=admin_oid,
            target_type="session",
            target_id=str(oid),
            request=request,
        )
        return True
    return False
