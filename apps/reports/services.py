"""Pandas-powered financial report builder strictly scoped to the authenticated user."""
from __future__ import annotations

from typing import Any

import pandas as pd
from bson import ObjectId

from apps.finance.services import (
    build_transaction_filter_query,
    get_month_budgets_with_progress,
)
from core.db import transactions_col
from core.utils import get_app_tz, local_now, safe_round


def build_pandas_report(user_oid: ObjectId, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Fetch user's MongoDB transactions and process summary/breakdowns via Pandas."""
    filters = filters or {}
    query = build_transaction_filter_query(user_oid, filters)
    tz = get_app_tz()

    cursor = transactions_col().find(query).sort([("date", -1), ("created_at", -1)])
    rows = []
    for doc in cursor:
        dt_local = doc["date"].astimezone(tz)
        rows.append(
            {
                "id": str(doc["_id"]),
                "date": dt_local.strftime("%Y-%m-%d"),
                "month": dt_local.strftime("%Y-%m"),
                "type": doc["type"],
                "category": doc.get("category_name", "Other"),
                "title": doc.get("title", ""),
                "payment_method": doc.get("payment_method", "Other"),
                "amount": float(doc["amount"]),
                "description": doc.get("description", ""),
                "tags": ", ".join(doc.get("tags", [])),
            }
        )

    columns = [
        "id",
        "date",
        "month",
        "type",
        "category",
        "title",
        "payment_method",
        "amount",
        "description",
        "tags",
    ]
    df = pd.DataFrame(rows, columns=columns)

    if df.empty:
        summary = {
            "total_income": 0.0,
            "total_expense": 0.0,
            "net_savings": 0.0,
            "savings_rate_pct": 0.0,
            "transaction_count": 0,
            "income_count": 0,
            "expense_count": 0,
            "avg_expense": 0.0,
            "highest_category": "N/A",
            "highest_category_amount": 0.0,
        }
        category_rows: list[dict[str, Any]] = []
        monthly_rows: list[dict[str, Any]] = []
        payment_rows: list[dict[str, Any]] = []
    else:
        inc_df = df[df["type"] == "income"]
        exp_df = df[df["type"] == "expense"]

        total_income = safe_round(inc_df["amount"].sum())
        total_expense = safe_round(exp_df["amount"].sum())
        net_savings = safe_round(total_income - total_expense)
        savings_rate = (
            round((net_savings / total_income) * 100.0, 1) if total_income > 0 else 0.0
        )
        avg_expense = safe_round(exp_df["amount"].mean()) if not exp_df.empty else 0.0

        # Category Breakdown via Pandas
        cat_grouped = (
            df.groupby(["type", "category"], as_index=False)["amount"]
            .agg(count="count", total="sum", average="mean", maximum="max")
            .sort_values(by=["type", "total"], ascending=[True, False])
        )
        category_rows = []
        for _, r in cat_grouped.iterrows():
            denom = total_expense if r["type"] == "expense" else total_income
            share = round((float(r["total"]) / denom) * 100.0, 1) if denom > 0 else 0.0
            category_rows.append(
                {
                    "type": r["type"],
                    "category": r["category"],
                    "count": int(r["count"]),
                    "total": safe_round(r["total"]),
                    "average": safe_round(r["average"]),
                    "maximum": safe_round(r["maximum"]),
                    "share_pct": share,
                }
            )

        highest_cat = "N/A"
        highest_amt = 0.0
        if not exp_df.empty:
            top_exp = (
                exp_df.groupby("category")["amount"].sum().sort_values(ascending=False)
            )
            highest_cat = str(top_exp.index[0])
            highest_amt = safe_round(top_exp.iloc[0])

        summary = {
            "total_income": total_income,
            "total_expense": total_expense,
            "net_savings": net_savings,
            "savings_rate_pct": savings_rate,
            "transaction_count": int(len(df)),
            "income_count": int(len(inc_df)),
            "expense_count": int(len(exp_df)),
            "avg_expense": avg_expense,
            "highest_category": highest_cat,
            "highest_category_amount": highest_amt,
        }

        # Monthly Summary via Pandas Pivot
        piv = (
            df.pivot_table(
                index="month",
                columns="type",
                values="amount",
                aggfunc="sum",
                fill_value=0.0,
            )
            .sort_index(ascending=False)
        )
        monthly_rows = []
        for month_idx, r in piv.iterrows():
            m_inc = safe_round(r.get("income", 0.0))
            m_exp = safe_round(r.get("expense", 0.0))
            m_sav = safe_round(m_inc - m_exp)
            m_rate = round((m_sav / m_inc) * 100.0, 1) if m_inc > 0 else 0.0
            monthly_rows.append(
                {
                    "month": str(month_idx),
                    "income": m_inc,
                    "expense": m_exp,
                    "net_savings": m_sav,
                    "savings_rate_pct": m_rate,
                }
            )

        # Payment Method Breakdown
        pm_grouped = (
            df.groupby("payment_method", as_index=False)["amount"]
            .agg(count="count", total="sum")
            .sort_values(by="total", ascending=False)
        )
        payment_rows = [
            {
                "payment_method": str(r["payment_method"]),
                "count": int(r["count"]),
                "total": safe_round(r["total"]),
            }
            for _, r in pm_grouped.iterrows()
        ]

    # Budget Performance for current/selected month
    now_local = local_now()
    budget_month = filters.get("budget_month") or f"{now_local.year:04d}-{now_local.month:02d}"
    budget_data = get_month_budgets_with_progress(user_oid, budget_month)

    return {
        "filters": filters,
        "df": df,
        "transactions": rows,
        "summary": summary,
        "category_rows": category_rows,
        "monthly_rows": monthly_rows,
        "payment_rows": payment_rows,
        "budget_data": budget_data,
        "generated_at": now_local.strftime("%Y-%m-%d %H:%M %Z"),
    }
