"""User-facing personal finance views: Dashboard, Transactions, Categories, Budgets, Savings, Analytics."""
from __future__ import annotations

import json

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.finance.analytics import get_analytics_payload, get_dashboard_summary
from apps.finance.forms import ICON_CHOICES
from apps.finance.services import (
    PAYMENT_METHODS,
    RECURRING_FREQUENCIES,
    FinanceError,
    bulk_delete_transactions,
    contribute_savings_goal,
    copy_previous_month_budgets,
    create_savings_goal,
    create_transaction,
    create_user_category,
    delete_budget,
    delete_savings_goal,
    delete_transaction,
    delete_user_category,
    get_month_budgets_with_progress,
    get_user_transaction,
    list_savings_goals,
    list_user_categories,
    query_transactions,
    update_transaction,
    update_user_category,
    upsert_budget,
)
from core.decorators import login_required_mongo
from core.utils import local_now


@login_required_mongo
def dashboard_view(request):
    user = request.mongo_user
    summary = get_dashboard_summary(user.object_id)
    analytics = get_analytics_payload(user.object_id, period="monthly", months_back=6)
    categories = list_user_categories(user.object_id)
    goals = list_savings_goals(user.object_id)[:3]

    return render(
        request,
        "finance/dashboard.html",
        {
            "summary": summary,
            "analytics_json": json.dumps(analytics),
            "expense_categories": [c for c in categories if c["type"] == "expense"],
            "income_categories": [c for c in categories if c["type"] == "income"],
            "payment_methods": PAYMENT_METHODS,
            "recurring_frequencies": RECURRING_FREQUENCIES,
            "goals": goals,
        },
    )


@login_required_mongo
def transactions_view(request):
    user = request.mongo_user
    categories = list_user_categories(user.object_id)

    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "create":
            try:
                create_transaction(user.object_id, request.POST, request=request)
                messages.success(request, "Transaction recorded successfully.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:transactions")
        elif action == "edit":
            tx_id = request.POST.get("tx_id", "")
            try:
                update_transaction(user.object_id, tx_id, request.POST, request=request)
                messages.success(request, "Transaction updated successfully.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:transactions")
        elif action == "delete":
            tx_id = request.POST.get("tx_id", "")
            if delete_transaction(user.object_id, tx_id, request=request):
                messages.success(request, "Transaction deleted.")
            else:
                messages.error(request, "Transaction not found or cannot be deleted.")
            return redirect("finance:transactions")
        elif action == "bulk_delete":
            tx_ids = request.POST.getlist("selected_ids")
            deleted = bulk_delete_transactions(user.object_id, tx_ids, request=request)
            if deleted:
                messages.success(request, f"Deleted {deleted} selected transaction(s).")
            else:
                messages.warning(request, "No transactions selected.")
            return redirect("finance:transactions")

    filters = {
        "type": request.GET.get("type", ""),
        "category_id": request.GET.get("category_id", ""),
        "payment_method": request.GET.get("payment_method", ""),
        "quick_range": request.GET.get("quick_range", ""),
        "start_date": request.GET.get("start_date", ""),
        "end_date": request.GET.get("end_date", ""),
        "min_amount": request.GET.get("min_amount", ""),
        "max_amount": request.GET.get("max_amount", ""),
        "search": request.GET.get("search", ""),
        "sort": request.GET.get("sort", "date_desc"),
    }
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1

    result = query_transactions(user.object_id, filters, page=page, per_page=15)

    return render(
        request,
        "finance/transactions.html",
        {
            "tx_result": result,
            "filters": filters,
            "categories": categories,
            "expense_categories": [c for c in categories if c["type"] == "expense"],
            "income_categories": [c for c in categories if c["type"] == "income"],
            "payment_methods": PAYMENT_METHODS,
            "recurring_frequencies": RECURRING_FREQUENCIES,
        },
    )


@login_required_mongo
def transaction_detail_json(request, tx_id: str):
    """Fetch a single owned transaction for edit modal population."""
    doc = get_user_transaction(request.mongo_user.object_id, tx_id)
    if not doc:
        return JsonResponse({"error": "Transaction not found."}, status=404)
    from core.utils import get_app_tz

    local_d = doc["date"].astimezone(get_app_tz()).date().isoformat()
    return JsonResponse(
        {
            "id": doc["id"],
            "type": doc["type"],
            "title": doc["title"],
            "amount": doc["amount"],
            "category_id": str(doc["category_id"]),
            "payment_method": doc["payment_method"],
            "date": local_d,
            "description": doc.get("description", ""),
            "tags": ", ".join(doc.get("tags", [])),
            "is_recurring": doc.get("is_recurring", False),
            "recurring_frequency": doc.get("recurring_frequency", "none"),
        }
    )


@login_required_mongo
def categories_view(request):
    user = request.mongo_user
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "create":
            try:
                create_user_category(
                    user.object_id,
                    name=request.POST.get("name", ""),
                    cat_type=request.POST.get("type", "expense"),
                    icon=request.POST.get("icon", "bi-tag"),
                    color=request.POST.get("color", "#4f46e5"),
                    request=request,
                )
                messages.success(request, "Custom category created.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:categories")
        elif action == "edit":
            try:
                update_user_category(
                    user.object_id,
                    request.POST.get("category_id", ""),
                    name=request.POST.get("name", ""),
                    icon=request.POST.get("icon", "bi-tag"),
                    color=request.POST.get("color", "#4f46e5"),
                )
                messages.success(request, "Custom category updated.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:categories")
        elif action == "delete":
            try:
                delete_user_category(user.object_id, request.POST.get("category_id", ""))
                messages.success(request, "Custom category deleted.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:categories")

    all_cats = list_user_categories(user.object_id)
    return render(
        request,
        "finance/categories.html",
        {
            "expense_categories": [c for c in all_cats if c["type"] == "expense"],
            "income_categories": [c for c in all_cats if c["type"] == "income"],
            "icon_choices": ICON_CHOICES,
        },
    )


@login_required_mongo
def budgets_view(request):
    user = request.mongo_user
    now_local = local_now()
    default_month = f"{now_local.year:04d}-{now_local.month:02d}"
    selected_month = request.GET.get("month") or request.POST.get("month") or default_month

    if request.method == "POST":
        action = request.POST.get("action", "upsert")
        if action == "upsert":
            try:
                upsert_budget(
                    user.object_id,
                    month=selected_month,
                    category_id=request.POST.get("category_id") or None,
                    amount=request.POST.get("amount", 0),
                    alert_threshold=request.POST.get("alert_threshold", 80),
                    notes=request.POST.get("notes", ""),
                    request=request,
                )
                messages.success(request, "Monthly budget saved.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect(f"{request.path}?month={selected_month}")
        elif action == "copy_previous":
            copied = copy_previous_month_budgets(user.object_id, selected_month)
            if copied:
                messages.success(request, f"Copied {copied} budget(s) from the previous month.")
            else:
                messages.info(request, "No new budgets available to copy from previous month.")
            return redirect(f"{request.path}?month={selected_month}")
        elif action == "delete":
            if delete_budget(user.object_id, request.POST.get("budget_id", "")):
                messages.success(request, "Budget removed.")
            else:
                messages.error(request, "Budget could not be removed.")
            return redirect(f"{request.path}?month={selected_month}")

    budget_data = get_month_budgets_with_progress(user.object_id, selected_month)
    expense_categories = list_user_categories(user.object_id, cat_type="expense")

    return render(
        request,
        "finance/budgets.html",
        {
            "selected_month": budget_data["month"],
            "budget_data": budget_data,
            "expense_categories": expense_categories,
        },
    )


@login_required_mongo
def savings_view(request):
    user = request.mongo_user
    if request.method == "POST":
        action = request.POST.get("action", "create")
        if action == "create":
            try:
                create_savings_goal(user.object_id, request.POST)
                messages.success(request, "Savings goal created.")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:savings")
        elif action == "contribute":
            try:
                contribute_savings_goal(
                    user.object_id,
                    request.POST.get("goal_id", ""),
                    request.POST.get("amount", 0),
                )
                messages.success(request, "Contribution added to savings goal!")
            except FinanceError as exc:
                messages.error(request, str(exc))
            return redirect("finance:savings")
        elif action == "delete":
            if delete_savings_goal(user.object_id, request.POST.get("goal_id", "")):
                messages.success(request, "Savings goal removed.")
            else:
                messages.error(request, "Savings goal not found.")
            return redirect("finance:savings")

    goals = list_savings_goals(user.object_id)
    summary = get_dashboard_summary(user.object_id)
    analytics = get_analytics_payload(user.object_id, period="monthly", months_back=6)
    total_saved_in_goals = round(sum(float(g["current_amount"]) for g in goals), 2)
    total_goal_targets = round(sum(float(g["target_amount"]) for g in goals), 2)

    return render(
        request,
        "finance/savings.html",
        {
            "goals": goals,
            "total_saved_in_goals": total_saved_in_goals,
            "total_goal_targets": total_goal_targets,
            "summary": summary,
            "savings_trend_json": json.dumps(analytics["trend"]),
        },
    )


@login_required_mongo
def analytics_view(request):
    user = request.mongo_user
    period = request.GET.get("period", "monthly")
    if period not in ("daily", "weekly", "monthly", "yearly"):
        period = "monthly"
    now_local = local_now()
    default_month = f"{now_local.year:04d}-{now_local.month:02d}"
    target_month = request.GET.get("month") or default_month
    try:
        months_back = int(request.GET.get("months", 6))
    except ValueError:
        months_back = 6

    payload = get_analytics_payload(
        user.object_id,
        period=period,
        months_back=months_back,
        target_month=target_month,
    )
    return render(
        request,
        "finance/analytics.html",
        {
            "analytics": payload,
            "analytics_json": json.dumps(payload),
            "selected_period": period,
            "selected_month": target_month,
            "months_back": months_back,
        },
    )
