"""Authentication, password reset, profile, and session management services."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from typing import Any

from bson import ObjectId
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from pymongo.errors import DuplicateKeyError

from core.audit import log_audit_event
from core.db import password_resets_col, sessions_col, users_col
from core.preferences import create_notification, get_system_settings, get_user_theme, set_user_theme
from core.utils import get_client_ip, to_object_id, utc_now

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,32}$")


class AuthError(ValueError):
    """Domain error raised for authentication and account operations."""


def validate_password_strength(password: str) -> list[str]:
    errors: list[str] = []
    if len(password or "") < 8:
        errors.append("Password must be at least 8 characters long.")
    if not re.search(r"[A-Z]", password or ""):
        errors.append("Password must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", password or ""):
        errors.append("Password must contain at least one lowercase letter.")
    if not re.search(r"\d", password or ""):
        errors.append("Password must contain at least one digit.")
    return errors


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def register_user(
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    currency: str = "USD",
    request=None,
) -> dict[str, Any]:
    """Create a new normal user account in MongoDB with secure password hashing."""
    sys_cfg = get_system_settings()
    if not sys_cfg.get("allow_registrations", True):
        raise AuthError("New user registrations are currently paused by the administrator.")

    username_clean = username.strip().lower()
    email_clean = email.strip().lower()
    full_name_clean = full_name.strip()

    if not USERNAME_RE.match(username_clean):
        raise AuthError(
            "Username must be 3-32 characters using letters, numbers, or underscores."
        )

    pw_errors = validate_password_strength(password)
    if pw_errors:
        raise AuthError(" ".join(pw_errors))

    if currency not in settings.SUPPORTED_CURRENCIES:
        currency = settings.DEFAULT_CURRENCY

    if users_col().find_one({"email": email_clean}):
        raise AuthError("An account with this email already exists.")
    if users_col().find_one({"username": username_clean}):
        raise AuthError("This username is already taken.")

    now = utc_now()
    doc = {
        "username": username_clean,
        "email": email_clean,
        "full_name": full_name_clean,
        "password_hash": make_password(password),
        "role": "user",  # Never allow self-registration as admin
        "is_active": True,
        "currency": currency,
        "monthly_savings_target": 0.0,
        "phone": "",
        "bio": "",
        "avatar_color": "#4f46e5",
        "last_login": None,
        "created_at": now,
        "updated_at": now,
    }
    try:
        res = users_col().insert_one(doc)
        doc["_id"] = res.inserted_id
    except DuplicateKeyError as exc:
        raise AuthError("Email or username is already registered.") from exc

    set_user_theme(doc["_id"], sys_cfg.get("theme", "light"))
    create_notification(
        doc["_id"],
        title="Welcome to ExpenseIQ!",
        message="Start by recording your daily income and expenses or setting a monthly budget.",
        level="success",
        link="/app/budgets/",
    )

    log_audit_event(
        "USER_REGISTER",
        actor_user_id=doc["_id"],
        actor_username=doc["username"],
        target_user_id=doc["_id"],
        target_type="user",
        target_id=str(doc["_id"]),
        description=f"New user registered: @{doc['username']} ({email_clean})",
        details={"email": email_clean, "currency": currency},
        request=request,
    )
    return doc


def authenticate_user(identifier: str, password: str, request=None) -> dict[str, Any]:
    """Authenticate by email or username and return user document."""
    ident = (identifier or "").strip().lower()
    if not ident or not password:
        raise AuthError("Please enter both your email/username and password.")

    doc = users_col().find_one({"$or": [{"email": ident}, {"username": ident}]})
    if not doc or not check_password(password, doc.get("password_hash", "")):
        log_audit_event(
            "LOGIN_FAILED",
            actor_username=ident[:60],
            target_type="auth",
            details={"reason": "invalid_credentials"},
            request=request,
        )
        raise AuthError("Invalid email/username or password.")

    if not doc.get("is_active", False):
        log_audit_event(
            "LOGIN_BLOCKED_INACTIVE",
            actor_user_id=doc["_id"],
            actor_username=doc["username"],
            target_type="user",
            target_id=str(doc["_id"]),
            request=request,
        )
        raise AuthError(
            "Your account has been suspended by an administrator. Please contact support."
        )

    return doc


def login_user(request, user_doc: dict[str, Any]) -> None:
    """Bind authenticated user to a newly rotated MongoDB session and load theme preference."""
    request.session.cycle_key()
    request.session["_auth_user_id"] = str(user_doc["_id"])
    request.session["_auth_role"] = user_doc.get("role", "user")
    request.session["_session_ip"] = get_client_ip(request)
    request.session["_session_ua"] = (request.META.get("HTTP_USER_AGENT") or "Browser")[:300]
    request.session["_user_theme"] = get_user_theme(user_doc["_id"])
    request.session.modified = True

    users_col().update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"last_login": utc_now(), "updated_at": utc_now()}},
    )
    log_audit_event(
        "USER_LOGIN",
        actor_user_id=user_doc["_id"],
        actor_username=user_doc.get("username", ""),
        target_user_id=user_doc["_id"],
        target_type="session",
        description=f"User @{user_doc.get('username', '')} signed in",
        details={"role": user_doc.get("role", "user")},
        request=request,
    )


def logout_user(request) -> None:
    """Terminate current session and write logout audit entry."""
    user = getattr(request, "mongo_user", None)
    if user and getattr(user, "is_authenticated", False):
        log_audit_event(
            "USER_LOGOUT",
            actor_user_id=user.object_id,
            actor_username=user.username,
            target_type="session",
            request=request,
        )
    request.session.flush()


def initiate_password_reset(email: str, reset_url_builder, request=None) -> str | None:
    """
    Create a single-use 30-minute password reset token and dispatch email.
    Returns the reset URL in DEBUG mode for local testing convenience, else None.
    """
    email_clean = (email or "").strip().lower()
    if not email_clean:
        return None

    user_doc = users_col().find_one({"email": email_clean, "is_active": True})
    if not user_doc:
        return None

    # Invalidate prior unused tokens for this user
    password_resets_col().update_many(
        {"user_id": user_doc["_id"], "used": False},
        {"$set": {"used": True}},
    )

    raw_token = secrets.token_urlsafe(32)
    now = utc_now()
    password_resets_col().insert_one(
        {
            "user_id": user_doc["_id"],
            "email": email_clean,
            "token_hash": _hash_reset_token(raw_token),
            "expires_at": now + timedelta(minutes=30),
            "used": False,
            "created_at": now,
        }
    )

    reset_url = reset_url_builder(raw_token)
    subject = "ExpenseIQ Password Reset Instructions"
    body = (
        f"Hello {user_doc.get('full_name', user_doc['username'])},\n\n"
        f"We received a request to reset your ExpenseIQ password.\n"
        f"Open the link below within 30 minutes to choose a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this message.\n"
    )
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [email_clean], fail_silently=True)
    except Exception:
        pass

    log_audit_event(
        "PASSWORD_RESET_REQUESTED",
        actor_user_id=user_doc["_id"],
        actor_username=user_doc["username"],
        target_type="user",
        target_id=str(user_doc["_id"]),
        request=request,
    )
    return reset_url if settings.DEBUG else None


def verify_reset_token(raw_token: str) -> dict[str, Any] | None:
    """Return reset document if token exists, is unused, and has not expired."""
    if not raw_token or len(raw_token) < 16:
        return None
    token_hash = _hash_reset_token(raw_token.strip())
    return password_resets_col().find_one(
        {
            "token_hash": token_hash,
            "used": False,
            "expires_at": {"$gt": utc_now()},
        }
    )


def complete_password_reset(raw_token: str, new_password: str, request=None) -> None:
    """Validate token, update user's password hash, and revoke existing sessions."""
    reset_doc = verify_reset_token(raw_token)
    if not reset_doc:
        raise AuthError("This password reset link is invalid or has expired.")

    pw_errors = validate_password_strength(new_password)
    if pw_errors:
        raise AuthError(" ".join(pw_errors))

    user_doc = users_col().find_one({"_id": reset_doc["user_id"], "is_active": True})
    if not user_doc:
        raise AuthError("User account is no longer active.")

    users_col().update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"password_hash": make_password(new_password), "updated_at": utc_now()}},
    )
    password_resets_col().update_one(
        {"_id": reset_doc["_id"]},
        {"$set": {"used": True}},
    )
    # Revoke all active sessions for security
    sessions_col().delete_many({"user_id": user_doc["_id"]})

    log_audit_event(
        "PASSWORD_RESET_COMPLETED",
        actor_user_id=user_doc["_id"],
        actor_username=user_doc["username"],
        target_type="user",
        target_id=str(user_doc["_id"]),
        request=request,
    )


def update_user_profile(user_oid: ObjectId, data: dict[str, Any], request=None) -> dict[str, Any]:
    """Update authenticated user's own profile preferences."""
    email_clean = data["email"].strip().lower()
    existing_email = users_col().find_one({"email": email_clean, "_id": {"$ne": user_oid}})
    if existing_email:
        raise AuthError("Another account is already using that email address.")

    currency = data.get("currency", settings.DEFAULT_CURRENCY)
    if currency not in settings.SUPPORTED_CURRENCIES:
        currency = settings.DEFAULT_CURRENCY

    update_fields = {
        "full_name": data["full_name"].strip()[:100],
        "email": email_clean[:120],
        "currency": currency,
        "monthly_savings_target": round(max(0.0, float(data.get("monthly_savings_target") or 0.0)), 2),
        "phone": (data.get("phone") or "").strip()[:30],
        "bio": (data.get("bio") or "").strip()[:300],
        "avatar_color": (data.get("avatar_color") or "#4f46e5").strip()[:20],
        "updated_at": utc_now(),
    }
    updated = users_col().find_one_and_update(
        {"_id": user_oid},
        {"$set": update_fields},
        return_document=True,
    )
    log_audit_event(
        "PROFILE_UPDATED",
        actor_user_id=user_oid,
        actor_username=updated.get("username", "") if updated else "",
        target_type="user",
        target_id=str(user_oid),
        request=request,
    )
    return updated


def change_user_password(
    request,
    user_oid: ObjectId,
    current_password: str,
    new_password: str,
) -> None:
    """Verify current password, set new hash, rotate session key, and revoke other sessions."""
    user_doc = users_col().find_one({"_id": user_oid})
    if not user_doc or not check_password(current_password, user_doc.get("password_hash", "")):
        raise AuthError("Current password is incorrect.")

    pw_errors = validate_password_strength(new_password)
    if pw_errors:
        raise AuthError(" ".join(pw_errors))

    if check_password(new_password, user_doc.get("password_hash", "")):
        raise AuthError("New password must be different from your current password.")

    users_col().update_one(
        {"_id": user_oid},
        {"$set": {"password_hash": make_password(new_password), "updated_at": utc_now()}},
    )
    request.session.cycle_key()
    current_key = request.session.session_key
    sessions_col().delete_many(
        {"user_id": user_oid, "session_key": {"$ne": current_key}}
    )
    log_audit_event(
        "PASSWORD_CHANGED",
        actor_user_id=user_oid,
        actor_username=user_doc.get("username", ""),
        target_type="user",
        target_id=str(user_oid),
        request=request,
    )


def list_user_sessions(user_oid: ObjectId, current_session_key: str | None) -> list[dict[str, Any]]:
    """Return active non-expired sessions owned by the current user."""
    cursor = sessions_col().find(
        {"user_id": user_oid, "expire_date": {"$gt": utc_now()}}
    ).sort("created_at", -1)
    items = []
    for doc in cursor:
        items.append(
            {
                "id": str(doc["_id"]),
                "ip_address": doc.get("ip_address") or "Unknown",
                "user_agent": doc.get("user_agent") or "Browser Session",
                "created_at": doc.get("created_at"),
                "expire_date": doc.get("expire_date"),
                "is_current": doc.get("session_key") == current_session_key,
            }
        )
    return items


def revoke_user_session(user_oid: ObjectId, session_id: str, current_session_key: str | None) -> bool:
    """Delete a specific session strictly owned by `user_oid` (cannot delete non-owned sessions)."""
    oid = to_object_id(session_id)
    if oid is None:
        return False
    res = sessions_col().delete_one(
        {"_id": oid, "user_id": user_oid, "session_key": {"$ne": current_session_key}}
    )
    return res.deleted_count > 0
