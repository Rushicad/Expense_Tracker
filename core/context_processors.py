"""Template context processors exposing user, currency, theme, notifications, and navigation state."""
from __future__ import annotations

from django.conf import settings

from core.middleware import AnonymousMongoUser
from core.preferences import get_system_settings, get_user_notifications, get_user_theme
from core.utils import local_now


def expenseiq_context(request) -> dict:
    user = getattr(request, "mongo_user", AnonymousMongoUser())
    now_local = local_now()
    sys_settings = get_system_settings()

    if user.is_authenticated:
        theme = request.session.get("_user_theme")
        if theme not in ("light", "dark"):
            theme = get_user_theme(user.object_id)
            request.session["_user_theme"] = theme
        notif_data = get_user_notifications(user.object_id, limit=6)
    else:
        theme = request.session.get("_user_theme")
        if theme not in ("light", "dark"):
            theme = sys_settings.get("theme", "light")
        notif_data = {"unread_count": 0, "items": []}

    return {
        "current_user": user,
        "currency_code": user.currency if user.is_authenticated else settings.DEFAULT_CURRENCY,
        "currency_symbol": (
            user.currency_symbol
            if user.is_authenticated
            else settings.SUPPORTED_CURRENCIES[settings.DEFAULT_CURRENCY]["symbol"]
        ),
        "supported_currencies": settings.SUPPORTED_CURRENCIES,
        "current_month": f"{now_local.year:04d}-{now_local.month:02d}",
        "today_iso": now_local.date().isoformat(),
        "app_name": "ExpenseIQ",
        "user_theme": theme,
        "unread_notifications_count": notif_data["unread_count"],
        "recent_notifications": notif_data["items"],
        "system_settings": sys_settings,
    }
