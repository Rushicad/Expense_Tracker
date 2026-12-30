"""Shared helpers for ObjectIds, dates, currencies, pagination, and IP extraction."""
from __future__ import annotations

import math
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings


def get_app_tz() -> ZoneInfo:
    """Return configured application ZoneInfo (defaults to Asia/Kolkata or UTC)."""
    try:
        return ZoneInfo(settings.APP_TIMEZONE)
    except Exception:
        return ZoneInfo("UTC")


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def local_now() -> datetime:
    """Return current datetime in the application timezone."""
    return datetime.now(get_app_tz())


def to_object_id(value: Any) -> ObjectId | None:
    """Safely convert a string or ObjectId into ObjectId, returning None if invalid."""
    if isinstance(value, ObjectId):
        return value
    if not value or not isinstance(value, str):
        return None
    try:
        return ObjectId(value.strip())
    except (InvalidId, TypeError, ValueError):
        return None


def parse_date_start(date_str: str) -> datetime | None:
    """Parse YYYY-MM-DD into UTC start-of-day datetime in the app timezone."""
    if not date_str:
        return None
    try:
        parsed = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        local_dt = datetime.combine(parsed, time.min, tzinfo=get_app_tz())
        return local_dt.astimezone(timezone.utc)
    except ValueError:
        return None


def parse_date_end_exclusive(date_str: str) -> datetime | None:
    """Parse YYYY-MM-DD into exclusive UTC end-of-day (next day 00:00) in app timezone."""
    start = parse_date_start(date_str)
    if start is None:
        return None
    return start + timedelta(days=1)


def parse_transaction_date(date_str: str) -> datetime | None:
    """Parse YYYY-MM-DD into midday local timezone converted to UTC to avoid date-shift bugs."""
    if not date_str:
        return None
    try:
        parsed = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        local_dt = datetime.combine(parsed, time(12, 0, 0), tzinfo=get_app_tz())
        return local_dt.astimezone(timezone.utc)
    except ValueError:
        return None


def month_bounds_utc(month_str: str | None = None) -> tuple[str, datetime, datetime]:
    """Return (YYYY-MM, start_utc, next_month_start_utc) for the given or current month."""
    tz = get_app_tz()
    if month_str:
        year, month = map(int, month_str.split("-"))
    else:
        now_local = datetime.now(tz)
        year, month = now_local.year, now_local.month
        month_str = f"{year:04d}-{month:02d}"

    start_local = datetime(year, month, 1, 0, 0, 0, tzinfo=tz)
    if month == 12:
        next_local = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=tz)
    else:
        next_local = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=tz)
    return month_str, start_local.astimezone(timezone.utc), next_local.astimezone(timezone.utc)


def previous_month_str(month_str: str) -> str:
    """Return previous YYYY-MM string."""
    year, month = map(int, month_str.split("-"))
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def period_boundaries_utc(now_local: datetime | None = None) -> dict[str, Any]:
    """Return exact UTC range boundaries for today, this week, this month, last month, and this year."""
    tz = get_app_tz()
    ref = now_local.astimezone(tz) if now_local else datetime.now(tz)

    today_start_local = datetime.combine(ref.date(), time.min, tzinfo=tz)
    tomorrow_start_local = today_start_local + timedelta(days=1)

    # ISO week starts on Monday (weekday() == 0)
    week_start_local = today_start_local - timedelta(days=ref.weekday())
    next_week_start_local = week_start_local + timedelta(days=7)

    curr_month_str = f"{ref.year:04d}-{ref.month:02d}"
    _, this_month_start, this_month_end = month_bounds_utc(curr_month_str)

    prev_month_str = previous_month_str(curr_month_str)
    _, last_month_start, last_month_end = month_bounds_utc(prev_month_str)

    year_start_local = datetime(ref.year, 1, 1, 0, 0, 0, tzinfo=tz)
    next_year_start_local = datetime(ref.year + 1, 1, 1, 0, 0, 0, tzinfo=tz)

    return {
        "local_date": ref.date(),
        "current_month": curr_month_str,
        "previous_month": prev_month_str,
        "today": (today_start_local.astimezone(timezone.utc), tomorrow_start_local.astimezone(timezone.utc)),
        "this_week": (week_start_local.astimezone(timezone.utc), next_week_start_local.astimezone(timezone.utc)),
        "this_month": (this_month_start, this_month_end),
        "last_month": (last_month_start, last_month_end),
        "this_year": (year_start_local.astimezone(timezone.utc), next_year_start_local.astimezone(timezone.utc)),
    }


def get_currency_symbol(currency_code: str | None) -> str:
    """Resolve symbol for a supported currency code."""
    code = (currency_code or settings.DEFAULT_CURRENCY).upper()
    info = settings.SUPPORTED_CURRENCIES.get(code)
    return info["symbol"] if info else "$"


def format_currency(amount: float | int | None, currency_code: str | None = None) -> str:
    """Format numeric value with currency symbol and comma separators."""
    val = float(amount or 0.0)
    symbol = get_currency_symbol(currency_code)
    if val < 0:
        return f"-{symbol}{abs(val):,.2f}"
    return f"{symbol}{val:,.2f}"


def get_client_ip(request) -> str:
    """Extract client IP address from Django request headers or REMOTE_ADDR."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (request.META.get("REMOTE_ADDR") or "127.0.0.1")[:64]


def paginate_meta(total_count: int, page: int, per_page: int) -> dict[str, int | bool]:
    """Compute pagination metadata."""
    per_page = max(1, min(per_page, 100))
    total_pages = max(1, math.ceil(total_count / per_page))
    page = max(1, min(page, total_pages))
    return {
        "total_count": total_count,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1 if page > 1 else 1,
        "next_page": page + 1 if page < total_pages else total_pages,
        "skip": (page - 1) * per_page,
    }


def safe_round(val: float | int | None) -> float:
    return round(float(val or 0.0), 2)


def resolve_admin_date_range(
    quick_range: str = "",
    start_date: str = "",
    end_date: str = "",
) -> tuple[datetime | None, datetime | None, str]:
    """
    Resolve admin date filters (`today`, `last_7_days`, `last_30_days`, `current_month`,
    `previous_month`, `current_year`, `custom`, or `all`) into (start_utc, end_utc_exclusive, label).
    """
    tz = get_app_tz()
    now_local = datetime.now(tz)
    today_start_local = datetime.combine(now_local.date(), time.min, tzinfo=tz)
    tomorrow_start_local = today_start_local + timedelta(days=1)

    qr = (quick_range or "").strip().lower()
    if qr == "today":
        return today_start_local.astimezone(timezone.utc), tomorrow_start_local.astimezone(timezone.utc), "Today"
    if qr == "last_7_days":
        start_l = today_start_local - timedelta(days=6)
        return start_l.astimezone(timezone.utc), tomorrow_start_local.astimezone(timezone.utc), "Last 7 Days"
    if qr == "last_30_days":
        start_l = today_start_local - timedelta(days=29)
        return start_l.astimezone(timezone.utc), tomorrow_start_local.astimezone(timezone.utc), "Last 30 Days"
    if qr == "current_month":
        m_str = f"{now_local.year:04d}-{now_local.month:02d}"
        _, s_utc, e_utc = month_bounds_utc(m_str)
        return s_utc, e_utc, f"Current Month ({m_str})"
    if qr == "previous_month":
        curr_m = f"{now_local.year:04d}-{now_local.month:02d}"
        prev_m = previous_month_str(curr_m)
        _, s_utc, e_utc = month_bounds_utc(prev_m)
        return s_utc, e_utc, f"Previous Month ({prev_m})"
    if qr == "current_year":
        y_start = datetime(now_local.year, 1, 1, 0, 0, 0, tzinfo=tz)
        y_end = datetime(now_local.year + 1, 1, 1, 0, 0, 0, tzinfo=tz)
        return y_start.astimezone(timezone.utc), y_end.astimezone(timezone.utc), f"Year {now_local.year}"
    if qr == "custom" or start_date or end_date:
        s_utc = parse_date_start(start_date)
        e_utc = parse_date_end_exclusive(end_date)
        if s_utc or e_utc:
            label = f"{start_date or '...'} to {end_date or '...'}"
            return s_utc, e_utc, label

    return None, None, "All Time"
