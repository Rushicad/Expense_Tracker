"""Custom Django template tags and filters for ExpenseIQ."""
from __future__ import annotations

from django import template

from core.utils import format_currency, get_app_tz

register = template.Library()


@register.filter
def money(value, currency_code="USD"):
    """Format numeric value using user's currency symbol."""
    return format_currency(value, currency_code)


@register.filter
def abs_val(value):
    try:
        return abs(float(value))
    except (TypeError, ValueError):
        return 0.0


@register.filter
def local_dt(dt, fmt="%d %b %Y"):
    if not dt:
        return ""
    try:
        return dt.astimezone(get_app_tz()).strftime(fmt)
    except Exception:
        return str(dt)


@register.filter
def get_item(mapping, key):
    if isinstance(mapping, dict):
        return mapping.get(key)
    return None
