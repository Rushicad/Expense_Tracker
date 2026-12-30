"""MongoDB aggregation-driven analytics engine for dashboard & spending intelligence."""
from __future__ import annotations

import calendar
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId

from apps.finance.services import get_category_lookup, get_month_budgets_with_progress
from core.db import transactions_col
from core.utils import (
    get_app_tz,
    local_now,
    month_bounds_utc,
    period_boundaries_utc,
    previous_month_str,
    safe_round,
)


def _sum_range(
    user_oid: ObjectId,
    tx_type: str,
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
) -> float:
    match: dict[str, Any] = {"user_id": user_oid, "type": tx_type}
    if start_dt is not None or end_dt is not None:
        date_q: dict[str, Any] = {}
        if start_dt is not None:
            date_q["$gte"] = start_dt
        if end_dt is not None:
            date_q["$lt"] = end_dt
        match["date"] = date_q

    res = list(
        transactions_col().aggregate(
            [{"$match": match}, {"$group": {"_id": None, "total": {"$sum": "$amount"}}}]
        )
    )
    return safe_round(res[0]["total"]) if res else 0.0


def get_dashboard_summary(user_oid: ObjectId) -> dict[str, Any]:
    """Compute all 6 dashboard KPI cards, 4 spending windows, top categories, and alerts."""
    bounds = period_boundaries_utc()
    curr_m = bounds["current_month"]

    # All-time totals
    all_totals = list(
        transactions_col().aggregate(
            [
                {"$match": {"user_id": user_oid}},
                {"$group": {"_id": "$type", "total": {"$sum": "$amount"}, "count": {"$sum": 1}}},
            ]
        )
    )
    totals_map = {r["_id"]: safe_round(r["total"]) for r in all_totals}
    counts_map = {r["_id"]: int(r["count"]) for r in all_totals}

    total_income = totals_map.get("income", 0.0)
    total_expenses = totals_map.get("expense", 0.0)
    current_balance = safe_round(total_income - total_expenses)

    # Period spending windows
    today_spending = _sum_range(user_oid, "expense", *bounds["today"])
    week_spending = _sum_range(user_oid, "expense", *bounds["this_week"])
    this_month_spending = _sum_range(user_oid, "expense", *bounds["this_month"])
    last_month_spending = _sum_range(user_oid, "expense", *bounds["last_month"])
    this_year_spending = _sum_range(user_oid, "expense", *bounds["this_year"])

    this_month_income = _sum_range(user_oid, "income", *bounds["this_month"])
    last_month_income = _sum_range(user_oid, "income", *bounds["last_month"])
    monthly_savings = safe_round(this_month_income - this_month_spending)
    savings_rate_pct = (
        round((monthly_savings / this_month_income) * 100.0, 1)
        if this_month_income > 0
        else 0.0
    )

    if last_month_spending > 0:
        mom_change_pct = round(
            ((this_month_spending - last_month_spending) / last_month_spending) * 100.0, 1
        )
    else:
        mom_change_pct = 100.0 if this_month_spending > 0 else 0.0

    budget_data = get_month_budgets_with_progress(user_oid, curr_m)
    monthly_budget = budget_data["effective_monthly_budget"]
    remaining_budget = budget_data["effective_remaining_budget"]
    budget_used_pct = (
        round((this_month_spending / monthly_budget) * 100.0, 1)
        if monthly_budget > 0
        else 0.0
    )

    # Top spending categories this month
    m_start, m_end = bounds["this_month"]
    cat_lookup = get_category_lookup(user_oid)
    top_cat_raw = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "type": "expense",
                        "date": {"$gte": m_start, "$lt": m_end},
                    }
                },
                {
                    "$group": {
                        "_id": "$category_id",
                        "category_name": {"$first": "$category_name"},
                        "total": {"$sum": "$amount"},
                        "count": {"$sum": 1},
                    }
                },
                {"$sort": {"total": -1}},
                {"$limit": 6},
            ]
        )
    )
    top_categories = []
    for row in top_cat_raw:
        cinfo = cat_lookup.get(row["_id"], {})
        amt = safe_round(row["total"])
        share = round((amt / this_month_spending) * 100.0, 1) if this_month_spending > 0 else 0.0
        top_categories.append(
            {
                "category_id": str(row["_id"]),
                "name": cinfo.get("name") or row.get("category_name", "Other"),
                "icon": cinfo.get("icon", "bi-tag"),
                "color": cinfo.get("color", "#64748b"),
                "total": amt,
                "count": int(row["count"]),
                "share_pct": share,
            }
        )

    # Recent transactions
    recent_docs = list(
        transactions_col()
        .find({"user_id": user_oid})
        .sort([("date", -1), ("created_at", -1)])
        .limit(8)
    )
    for tx in recent_docs:
        tx["id"] = str(tx["_id"])
        cinfo = cat_lookup.get(tx.get("category_id"), {})
        tx["category_icon"] = cinfo.get("icon", "bi-tag")
        tx["category_color"] = cinfo.get("color", "#64748b")

    # Budget alerts
    alerts = []
    if budget_data["overall_budget"] and budget_data["overall_budget"]["status"] in ("warning", "exceeded"):
        alerts.append(budget_data["overall_budget"])
    for cb in budget_data["category_budgets"]:
        if cb["status"] in ("warning", "exceeded"):
            alerts.append(cb)

    return {
        "cards": {
            "total_income": total_income,
            "total_expenses": total_expenses,
            "current_balance": current_balance,
            "monthly_savings": monthly_savings,
            "monthly_budget": monthly_budget,
            "remaining_budget": remaining_budget,
            "savings_rate_pct": savings_rate_pct,
            "budget_used_pct": budget_used_pct,
            "budget_source": budget_data["budget_source"],
            "is_over_budget": monthly_budget > 0 and remaining_budget < 0,
            "income_count": counts_map.get("income", 0),
            "expense_count": counts_map.get("expense", 0),
        },
        "periods": {
            "today_spending": today_spending,
            "week_spending": week_spending,
            "this_month_spending": this_month_spending,
            "last_month_spending": last_month_spending,
            "this_year_spending": this_year_spending,
            "this_month_income": this_month_income,
            "last_month_income": last_month_income,
            "mom_change_pct": mom_change_pct,
            "mom_direction": "up" if mom_change_pct > 0 else ("down" if mom_change_pct < 0 else "flat"),
        },
        "top_categories": top_categories,
        "budget_data": budget_data,
        "budget_alerts": alerts[:5],
        "recent_transactions": recent_docs,
        "current_month": curr_m,
    }


def get_analytics_payload(
    user_oid: ObjectId,
    *,
    period: str = "monthly",
    months_back: int = 6,
    target_month: str | None = None,
) -> dict[str, Any]:
    """Build complete analytics dataset for Dashboard & Analytics Chart.js visualizations."""
    tz = get_app_tz()
    tz_name = str(tz)
    now_local = local_now()

    if not target_month:
        target_month = f"{now_local.year:04d}-{now_local.month:02d}"
    prev_month = previous_month_str(target_month)

    # 1. Multi-month Income vs Expense vs Savings Trend (last N months)
    months_list: list[str] = [target_month]
    cur = target_month
    for _ in range(max(1, min(months_back, 24)) - 1):
        cur = previous_month_str(cur)
        months_list.append(cur)
    months_list.reverse()

    _, range_start, _ = month_bounds_utc(months_list[0])
    _, _, range_end = month_bounds_utc(months_list[-1])

    monthly_agg = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "date": {"$gte": range_start, "$lt": range_end},
                    }
                },
                {
                    "$group": {
                        "_id": {
                            "month": {"$dateToString": {"format": "%Y-%m", "date": "$date", "timezone": tz_name}},
                            "type": "$type",
                        },
                        "total": {"$sum": "$amount"},
                    }
                },
            ]
        )
    )
    monthly_map: dict[tuple[str, str], float] = {
        (r["_id"]["month"], r["_id"]["type"]): safe_round(r["total"]) for r in monthly_agg
    }

    trend_labels = []
    trend_income = []
    trend_expense = []
    trend_savings = []
    for m_str in months_list:
        y, mo = map(int, m_str.split("-"))
        trend_labels.append(datetime(y, mo, 1).strftime("%b %Y"))
        inc = monthly_map.get((m_str, "income"), 0.0)
        exp = monthly_map.get((m_str, "expense"), 0.0)
        trend_income.append(inc)
        trend_expense.append(exp)
        trend_savings.append(safe_round(inc - exp))

    # 2. Daily / Weekly / Yearly Time Series according to selected `period`
    period_labels: list[str] = []
    period_expense: list[float] = []
    period_income: list[float] = []

    if period == "daily":
        # Current target_month day-by-day
        _, m_start, m_end = month_bounds_utc(target_month)
        y, mo = map(int, target_month.split("-"))
        days_in_m = calendar.monthrange(y, mo)[1]
        day_agg = list(
            transactions_col().aggregate(
                [
                    {"$match": {"user_id": user_oid, "date": {"$gte": m_start, "$lt": m_end}}},
                    {
                        "$group": {
                            "_id": {
                                "day": {"$dateToString": {"format": "%Y-%m-%d", "date": "$date", "timezone": tz_name}},
                                "type": "$type",
                            },
                            "total": {"$sum": "$amount"},
                        }
                    },
                ]
            )
        )
        day_map = {(r["_id"]["day"], r["_id"]["type"]): safe_round(r["total"]) for r in day_agg}
        for d_num in range(1, days_in_m + 1):
            d_key = f"{y:04d}-{mo:02d}-{d_num:02d}"
            period_labels.append(f"{d_num:02d}")
            period_expense.append(day_map.get((d_key, "expense"), 0.0))
            period_income.append(day_map.get((d_key, "income"), 0.0))
    elif period == "weekly":
        # Last 8 weeks
        today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        curr_week_start = today_start - timedelta(days=today_start.weekday())
        for w_idx in range(7, -1, -1):
            w_start = curr_week_start - timedelta(days=w_idx * 7)
            w_end = w_start + timedelta(days=7)
            period_labels.append(w_start.strftime("%d %b"))
            period_expense.append(
                _sum_range(
                    user_oid,
                    "expense",
                    w_start.astimezone(timezone.utc),
                    w_end.astimezone(timezone.utc),
                )
            )
            period_income.append(
                _sum_range(
                    user_oid,
                    "income",
                    w_start.astimezone(timezone.utc),
                    w_end.astimezone(timezone.utc),
                )
            )
    elif period == "yearly":
        # Last 5 years
        curr_year = now_local.year
        for yr in range(curr_year - 4, curr_year + 1):
            y_start = datetime(yr, 1, 1, tzinfo=tz).astimezone(timezone.utc)
            y_end = datetime(yr + 1, 1, 1, tzinfo=tz).astimezone(timezone.utc)
            period_labels.append(str(yr))
            period_expense.append(_sum_range(user_oid, "expense", y_start, y_end))
            period_income.append(_sum_range(user_oid, "income", y_start, y_end))
    else:
        # monthly (reuse trend series)
        period_labels = list(trend_labels)
        period_expense = list(trend_expense)
        period_income = list(trend_income)

    # 3. Category Breakdown & Current vs Previous Month Comparison
    _, curr_s, curr_e = month_bounds_utc(target_month)
    _, prev_s, prev_e = month_bounds_utc(prev_month)
    cat_lookup = get_category_lookup(user_oid)

    def _cat_map_for_range(s_dt, e_dt) -> dict[ObjectId, dict[str, Any]]:
        rows = list(
            transactions_col().aggregate(
                [
                    {
                        "$match": {
                            "user_id": user_oid,
                            "type": "expense",
                            "date": {"$gte": s_dt, "$lt": e_dt},
                        }
                    },
                    {
                        "$group": {
                            "_id": "$category_id",
                            "name": {"$first": "$category_name"},
                            "total": {"$sum": "$amount"},
                            "count": {"$sum": 1},
                        }
                    },
                ]
            )
        )
        return {
            r["_id"]: {
                "name": r["name"],
                "total": safe_round(r["total"]),
                "count": int(r["count"]),
            }
            for r in rows
            if r["_id"] is not None
        }

    curr_cats = _cat_map_for_range(curr_s, curr_e)
    prev_cats = _cat_map_for_range(prev_s, prev_e)
    all_cat_ids = set(curr_cats.keys()) | set(prev_cats.keys())

    curr_total_exp = safe_round(sum(v["total"] for v in curr_cats.values()))
    prev_total_exp = safe_round(sum(v["total"] for v in prev_cats.values()))
    curr_total_inc = _sum_range(user_oid, "income", curr_s, curr_e)
    prev_total_inc = _sum_range(user_oid, "income", prev_s, prev_e)

    category_comparison = []
    for cid in all_cat_ids:
        cinfo = cat_lookup.get(cid, {})
        c_val = curr_cats.get(cid, {}).get("total", 0.0)
        c_cnt = curr_cats.get(cid, {}).get("count", 0)
        p_val = prev_cats.get(cid, {}).get("total", 0.0)
        diff = safe_round(c_val - p_val)
        pct_change = round((diff / p_val) * 100.0, 1) if p_val > 0 else (100.0 if c_val > 0 else 0.0)
        share_pct = round((c_val / curr_total_exp) * 100.0, 1) if curr_total_exp > 0 else 0.0
        avg_tx = safe_round(c_val / c_cnt) if c_cnt > 0 else 0.0
        category_comparison.append(
            {
                "category_id": str(cid),
                "name": cinfo.get("name") or curr_cats.get(cid, prev_cats.get(cid, {})).get("name", "Other"),
                "icon": cinfo.get("icon", "bi-tag"),
                "color": cinfo.get("color", "#64748b"),
                "current": c_val,
                "previous": p_val,
                "diff": diff,
                "pct_change": pct_change,
                "count": c_cnt,
                "avg_transaction": avg_tx,
                "share_pct": share_pct,
            }
        )
    category_comparison.sort(key=lambda x: (x["current"], x["previous"]), reverse=True)

    highest_categories = [c for c in category_comparison if c["current"] > 0]

    # 4. Day-of-week Spending Pattern (last 90 days)
    ninety_days_ago = (now_local - timedelta(days=90)).astimezone(timezone.utc)
    weekday_agg = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "type": "expense",
                        "date": {"$gte": ninety_days_ago},
                    }
                },
                {
                    "$group": {
                        "_id": {"$isoDayOfWeek": {"date": "$date", "timezone": tz_name}},
                        "total": {"$sum": "$amount"},
                        "count": {"$sum": 1},
                    }
                },
            ]
        )
    )
    wk_map = {int(r["_id"]): safe_round(r["total"]) for r in weekday_agg}
    weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    weekday_totals = [wk_map.get(i, 0.0) for i in range(1, 8)]

    # 5. Payment Method Breakdown (target month)
    pm_agg = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "type": "expense",
                        "date": {"$gte": curr_s, "$lt": curr_e},
                    }
                },
                {
                    "$group": {
                        "_id": "$payment_method",
                        "total": {"$sum": "$amount"},
                        "count": {"$sum": 1},
                    }
                },
                {"$sort": {"total": -1}},
            ]
        )
    )
    payment_methods = [
        {"method": r["_id"], "total": safe_round(r["total"]), "count": int(r["count"])}
        for r in pm_agg
    ]

    # 6. Daily Cumulative Burn vs Budget Pace (target_month)
    y, mo = map(int, target_month.split("-"))
    days_in_target = calendar.monthrange(y, mo)[1]
    daily_exp_agg = list(
        transactions_col().aggregate(
            [
                {
                    "$match": {
                        "user_id": user_oid,
                        "type": "expense",
                        "date": {"$gte": curr_s, "$lt": curr_e},
                    }
                },
                {
                    "$group": {
                        "_id": {"$dayOfMonth": {"date": "$date", "timezone": tz_name}},
                        "total": {"$sum": "$amount"},
                    }
                },
            ]
        )
    )
    daily_exp_map = {int(r["_id"]): safe_round(r["total"]) for r in daily_exp_agg}
    budget_info = get_month_budgets_with_progress(user_oid, target_month)
    monthly_budget_amt = budget_info["effective_monthly_budget"]

    burn_labels = []
    burn_cumulative = []
    burn_budget_pace = []
    running = 0.0
    for d in range(1, days_in_target + 1):
        running = safe_round(running + daily_exp_map.get(d, 0.0))
        burn_labels.append(f"Day {d}")
        burn_cumulative.append(running)
        burn_budget_pace.append(
            safe_round((monthly_budget_amt / days_in_target) * d) if monthly_budget_amt > 0 else 0.0
        )

    return {
        "target_month": target_month,
        "previous_month": prev_month,
        "period": period,
        "trend": {
            "labels": trend_labels,
            "income": trend_income,
            "expense": trend_expense,
            "savings": trend_savings,
        },
        "period_series": {
            "labels": period_labels,
            "expense": period_expense,
            "income": period_income,
        },
        "month_comparison": {
            "current_month": target_month,
            "previous_month": prev_month,
            "current_expense": curr_total_exp,
            "previous_expense": prev_total_exp,
            "expense_diff": safe_round(curr_total_exp - prev_total_exp),
            "expense_pct_change": (
                round(((curr_total_exp - prev_total_exp) / prev_total_exp) * 100.0, 1)
                if prev_total_exp > 0
                else (100.0 if curr_total_exp > 0 else 0.0)
            ),
            "current_income": curr_total_inc,
            "previous_income": prev_total_inc,
            "current_savings": safe_round(curr_total_inc - curr_total_exp),
            "previous_savings": safe_round(prev_total_inc - prev_total_exp),
        },
        "highest_categories": highest_categories,
        "category_comparison": category_comparison,
        "weekday_pattern": {"labels": weekday_names, "totals": weekday_totals},
        "payment_methods": payment_methods,
        "burn_rate": {
            "labels": burn_labels,
            "cumulative_spend": burn_cumulative,
            "budget_pace": burn_budget_pace,
            "monthly_budget": monthly_budget_amt,
        },
    }
