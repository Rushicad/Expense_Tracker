"""Admin Portal views protected strictly by @admin_required."""
from __future__ import annotations

import json

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.admin_panel.services import (
    AdminError,
    change_user_role,
    create_system_category_admin,
    delete_user_admin,
    get_admin_overview,
    list_active_sessions_admin,
    list_audit_logs_admin,
    list_system_categories_admin,
    list_users_admin,
    revoke_session_admin,
    toggle_system_category_admin,
    toggle_user_status,
)
from apps.finance.forms import ICON_CHOICES
from core.decorators import admin_required


@admin_required
def admin_dashboard_view(request):
    overview = get_admin_overview()
    return render(
        request,
        "admin_panel/dashboard.html",
        {
            "overview": overview,
            "charts_json": json.dumps(overview["charts"]),
        },
    )


@admin_required
def admin_users_view(request):
    admin = request.mongo_user
    if request.method == "POST":
        action = request.POST.get("action", "")
        target_id = request.POST.get("user_id", "")
        try:
            if action == "toggle_status":
                new_active = toggle_user_status(admin.object_id, target_id, request=request)
                messages.success(
                    request,
                    f"User account {'activated' if new_active else 'suspended'}.",
                )
            elif action == "change_role":
                new_role = change_user_role(
                    admin.object_id,
                    target_id,
                    request.POST.get("role", "user"),
                    request=request,
                )
                messages.success(request, f"User role updated to '{new_role}'.")
            elif action == "delete_user":
                delete_user_admin(admin.object_id, target_id, request=request)
                messages.success(request, "User account and associated data permanently removed.")
        except AdminError as exc:
            messages.error(request, str(exc))
        return redirect("admin_panel:users")

    search = request.GET.get("search", "")
    role = request.GET.get("role", "")
    status_filter = request.GET.get("status", "")
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1

    users_data = list_users_admin(
        search=search,
        role=role,
        status=status_filter,
        page=page,
        per_page=15,
    )
    return render(
        request,
        "admin_panel/users.html",
        {
            "users_data": users_data,
            "filters": {"search": search, "role": role, "status": status_filter},
        },
    )


@admin_required
def admin_categories_view(request):
    admin = request.mongo_user
    if request.method == "POST":
        action = request.POST.get("action", "")
        try:
            if action == "create":
                create_system_category_admin(
                    admin.object_id,
                    name=request.POST.get("name", ""),
                    cat_type=request.POST.get("type", "expense"),
                    icon=request.POST.get("icon", "bi-tag"),
                    color=request.POST.get("color", "#4f46e5"),
                    request=request,
                )
                messages.success(request, "Global default category added.")
            elif action == "toggle":
                new_state = toggle_system_category_admin(
                    admin.object_id,
                    request.POST.get("category_id", ""),
                    request=request,
                )
                messages.success(
                    request,
                    f"Global category {'enabled' if new_state else 'disabled'}.",
                )
        except AdminError as exc:
            messages.error(request, str(exc))
        return redirect("admin_panel:categories")

    cats = list_system_categories_admin()
    return render(
        request,
        "admin_panel/categories.html",
        {
            "expense_categories": [c for c in cats if c["type"] == "expense"],
            "income_categories": [c for c in cats if c["type"] == "income"],
            "icon_choices": ICON_CHOICES,
        },
    )


@admin_required
def admin_audit_logs_view(request):
    action_filter = request.GET.get("action", "")
    search = request.GET.get("search", "")
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1

    logs_data = list_audit_logs_admin(
        action=action_filter,
        search=search,
        page=page,
        per_page=25,
    )
    active_sessions = list_active_sessions_admin(request.session.session_key)
    return render(
        request,
        "admin_panel/audit_logs.html",
        {
            "logs_data": logs_data,
            "active_sessions": active_sessions,
            "filters": {"action": action_filter, "search": search},
        },
    )


@admin_required
@require_POST
def admin_revoke_session_view(request, session_id: str):
    if revoke_session_admin(
        request.mongo_user.object_id,
        session_id,
        request.session.session_key,
        request=request,
    ):
        messages.success(request, "User session terminated.")
    else:
        messages.warning(request, "Could not terminate session.")
    return redirect("admin_panel:audit_logs")
