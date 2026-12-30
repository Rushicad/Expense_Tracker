"""User settings (`user_settings`), theme persistence, and notifications service."""
from __future__ import annotations

from typing import Any

from bson import ObjectId

from core.db import notifications_col, user_settings_col
from core.utils import utc_now


def get_system_settings() -> dict[str, Any]:
    """Fetch global system settings stored in `user_settings` (`scope: 'system'`)."""
    doc = user_settings_col().find_one({"scope": "system", "user_id": None})
    if not doc:
        return {
            "scope": "system",
            "theme": "light",
            "default_currency": "USD",
            "maintenance_banner": "",
            "allow_registrations": True,
        }
    return doc


def update_system_settings(data: dict[str, Any]) -> dict[str, Any]:
    """Update global system settings document."""
    theme = data.get("theme", "light")
    if theme not in ("light", "dark"):
        theme = "light"
    default_currency = data.get("default_currency", "USD")
    if default_currency not in ("USD", "INR", "EUR", "GBP"):
        default_currency = "USD"
    banner = (data.get("maintenance_banner") or "").strip()[:250]
    allow_reg = bool(data.get("allow_registrations", True))

    return user_settings_col().find_one_and_update(
        {"scope": "system", "user_id": None},
        {
            "$set": {
                "theme": theme,
                "default_currency": default_currency,
                "maintenance_banner": banner,
                "allow_registrations": allow_reg,
                "updated_at": utc_now(),
            }
        },
        upsert=True,
        return_document=True,
    )


def get_user_theme(user_oid: ObjectId | None) -> str:
    """Return user's saved theme ('light' or 'dark') from MongoDB `user_settings`."""
    if user_oid is None:
        return "light"
    doc = user_settings_col().find_one({"scope": "user", "user_id": user_oid})
    if doc and doc.get("theme") in ("light", "dark"):
        return doc["theme"]
    return get_system_settings().get("theme", "light")


def set_user_theme(user_oid: ObjectId, theme: str) -> str:
    """Persist user's Light/Dark theme preference in MongoDB `user_settings`."""
    clean_theme = "dark" if str(theme).strip().lower() == "dark" else "light"
    now = utc_now()
    user_settings_col().update_one(
        {"scope": "user", "user_id": user_oid},
        {
            "$set": {"theme": clean_theme, "updated_at": now},
            "$setOnInsert": {
                "compact_sidebar": False,
                "notifications_enabled": True,
            },
        },
        upsert=True,
    )
    return clean_theme


def create_notification(
    user_oid: ObjectId,
    *,
    title: str,
    message: str,
    level: str = "info",
    link: str = "",
) -> None:
    """Create a user notification in MongoDB `notifications` collection."""
    if level not in ("info", "success", "warning", "danger"):
        level = "info"
    try:
        notifications_col().insert_one(
            {
                "user_id": user_oid,
                "title": title[:120],
                "message": message[:400],
                "level": level,
                "is_read": False,
                "link": link[:200],
                "created_at": utc_now(),
            }
        )
    except Exception:
        pass


def get_user_notifications(user_oid: ObjectId, limit: int = 8) -> dict[str, Any]:
    """Return recent notifications and unread count strictly for `user_oid`."""
    unread = notifications_col().count_documents({"user_id": user_oid, "is_read": False})
    docs = list(
        notifications_col()
        .find({"user_id": user_oid})
        .sort("created_at", -1)
        .limit(limit)
    )
    for d in docs:
        d["id"] = str(d["_id"])
    return {"unread_count": unread, "items": docs}


def mark_all_notifications_read(user_oid: ObjectId) -> int:
    res = notifications_col().update_many(
        {"user_id": user_oid, "is_read": False},
        {"$set": {"is_read": True}},
    )
    return int(res.modified_count)
