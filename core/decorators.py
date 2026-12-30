"""Role-based access control and authentication decorators for views."""
from __future__ import annotations

from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse


def _wants_json(request) -> bool:
    accept = request.headers.get("Accept", "")
    return (
        request.path.startswith("/api/")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in accept
    )


def login_required_mongo(view_func):
    """Require an authenticated active MongoDB user."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = getattr(request, "mongo_user", None)
        if not user or not user.is_authenticated:
            if _wants_json(request):
                return JsonResponse({"detail": "Authentication required."}, status=401)
            login_url = reverse("accounts:login")
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{login_url}?{query}")
        return view_func(request, *args, **kwargs)

    return _wrapped


def admin_required(view_func):
    """Require an authenticated MongoDB user with `admin` role."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = getattr(request, "mongo_user", None)
        if not user or not user.is_authenticated:
            if _wants_json(request):
                return JsonResponse({"detail": "Authentication required."}, status=401)
            login_url = reverse("accounts:login")
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{login_url}?{query}")
        if not user.is_admin:
            if _wants_json(request):
                return JsonResponse({"detail": "Admin permissions required."}, status=403)
            return render(request, "errors/403.html", status=403)
        return view_func(request, *args, **kwargs)

    return _wrapped


def anonymous_required_mongo(view_func):
    """Redirect authenticated users away from login/register pages."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = getattr(request, "mongo_user", None)
        if user and user.is_authenticated:
            messages.info(request, "You are already signed in.")
            return redirect("finance:dashboard")
        return view_func(request, *args, **kwargs)

    return _wrapped
