"""Security & activity logging service backed by MongoDB `activity_logs` and mirrored to `audit_logs`."""
from __future__ import annotations

from typing import Any

from core.db import activity_logs_col, audit_logs_col
from core.utils import get_client_ip, to_object_id, utc_now


def log_audit_event(
    action: str,
    *,
    actor_user_id: Any = None,
    actor_username: str = "system",
    target_user_id: Any = None,
    target_type: str = "",
    target_id: str = "",
    description: str = "",
    details: dict[str, Any] | None = None,
    request=None,
) -> None:
    """Persist a structured activity entry into `activity_logs` and legacy `audit_logs`."""
    now = utc_now()
    actor_oid = to_object_id(str(actor_user_id)) if actor_user_id else None
    target_uid = to_object_id(str(target_user_id)) if target_user_id else None
    if target_uid is None and target_type == "user" and target_id:
        target_uid = to_object_id(str(target_id))

    ip_addr = get_client_ip(request) if request is not None else ""
    clean_desc = (description or action.replace("_", " ").title())[:400]
    clean_details = details or {}

    activity_doc = {
        "actor_id": actor_oid,
        "actor_user_id": actor_oid,
        "actor_username": (actor_username or "anonymous")[:60],
        "action": action[:80],
        "target_user_id": target_uid,
        "target_type": (target_type or "")[:60],
        "target_id": str(target_id or "")[:80],
        "description": clean_desc,
        "details": clean_details,
        "ip_address": ip_addr,
        "timestamp": now,
        "created_at": now,
    }
    try:
        res = activity_logs_col().insert_one(activity_doc)
        audit_logs_col().insert_one(
            {
                "_id": res.inserted_id,
                "actor_user_id": actor_oid,
                "actor_username": activity_doc["actor_username"],
                "action": activity_doc["action"],
                "target_type": activity_doc["target_type"],
                "target_id": activity_doc["target_id"],
                "details": clean_details,
                "ip_address": ip_addr,
                "created_at": now,
            }
        )
    except Exception:
        # Logging failures must never crash core user workflows.
        pass
