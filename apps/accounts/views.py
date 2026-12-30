"""Authentication, password reset, profile, and session management views."""
from __future__ import annotations

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
import json

from apps.accounts.forms import (
    ChangePasswordForm,
    ForgotPasswordForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    ResetPasswordForm,
)
from apps.accounts.services import (
    AuthError,
    authenticate_user,
    change_user_password,
    complete_password_reset,
    initiate_password_reset,
    list_user_sessions,
    login_user,
    logout_user,
    register_user,
    revoke_user_session,
    update_user_profile,
    verify_reset_token,
)
from core.decorators import anonymous_required_mongo, login_required_mongo
from core.preferences import get_user_theme, mark_all_notifications_read, set_user_theme


@anonymous_required_mongo
def register_view(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            user_doc = register_user(
                username=cd["username"],
                email=cd["email"],
                full_name=cd["full_name"],
                password=cd["password"],
                currency=cd["currency"],
                request=request,
            )
            login_user(request, user_doc)
            messages.success(
                request,
                f"Welcome to ExpenseIQ, {user_doc['full_name']}! Your account is ready.",
            )
            return redirect("finance:dashboard")
        except AuthError as exc:
            messages.error(request, str(exc))
    return render(request, "accounts/register.html", {"form": form})


@anonymous_required_mongo
def login_view(request):
    form = LoginForm(request.POST or None)
    next_url = request.GET.get("next") or request.POST.get("next") or ""
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            user_doc = authenticate_user(cd["identifier"], cd["password"], request=request)
            login_user(request, user_doc)
            messages.success(request, f"Welcome back, {user_doc['full_name']}!")
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            if user_doc.get("role") == "admin":
                return redirect("admin_panel:dashboard")
            return redirect("finance:dashboard")
        except AuthError as exc:
            messages.error(request, str(exc))
    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request):
    logout_user(request)
    messages.info(request, "You have been signed out securely.")
    return redirect("accounts:login")


def forgot_password_view(request):
    form = ForgotPasswordForm(request.POST or None)
    dev_reset_url = None
    submitted = False
    if request.method == "POST" and form.is_valid():
        submitted = True
        email = form.cleaned_data["email"]
        dev_reset_url = initiate_password_reset(
            email,
            reset_url_builder=lambda token: request.build_absolute_uri(
                reverse("accounts:reset_password", kwargs={"token": token})
            ),
            request=request,
        )
        messages.success(
            request,
            "If an active account matches that email, password reset instructions have been issued.",
        )
    return render(
        request,
        "accounts/forgot_password.html",
        {"form": form, "submitted": submitted, "dev_reset_url": dev_reset_url},
    )


def reset_password_view(request, token: str):
    reset_doc = verify_reset_token(token)
    if not reset_doc:
        return render(
            request,
            "accounts/reset_password.html",
            {"token_valid": False, "form": None},
        )

    form = ResetPasswordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            complete_password_reset(token, form.cleaned_data["new_password"], request=request)
            messages.success(
                request,
                "Your password has been reset successfully. Please sign in with your new password.",
            )
            return redirect("accounts:login")
        except AuthError as exc:
            messages.error(request, str(exc))

    return render(
        request,
        "accounts/reset_password.html",
        {"token_valid": True, "form": form, "token": token},
    )


@login_required_mongo
def profile_view(request):
    user = request.mongo_user
    profile_form = ProfileForm(
        initial={
            "full_name": user.full_name,
            "email": user.email,
            "currency": user.currency,
            "monthly_savings_target": user.monthly_savings_target,
            "phone": user.phone,
            "bio": user.bio,
            "avatar_color": user.avatar_color,
        }
    )
    password_form = ChangePasswordForm()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_profile":
            profile_form = ProfileForm(request.POST)
            if profile_form.is_valid():
                try:
                    update_user_profile(user.object_id, profile_form.cleaned_data, request=request)
                    messages.success(request, "Profile updated successfully.")
                    return redirect("accounts:profile")
                except AuthError as exc:
                    messages.error(request, str(exc))
        elif action == "change_password":
            password_form = ChangePasswordForm(request.POST)
            if password_form.is_valid():
                cd = password_form.cleaned_data
                try:
                    change_user_password(
                        request,
                        user.object_id,
                        cd["current_password"],
                        cd["new_password"],
                    )
                    messages.success(
                        request,
                        "Password updated and other active sessions revoked.",
                    )
                    return redirect("accounts:profile")
                except AuthError as exc:
                    messages.error(request, str(exc))

    active_sessions = list_user_sessions(user.object_id, request.session.session_key)
    return render(
        request,
        "accounts/profile.html",
        {
            "profile_form": profile_form,
            "password_form": password_form,
            "active_sessions": active_sessions,
        },
    )


@login_required_mongo
@require_POST
def revoke_session_view(request, session_id: str):
    revoked = revoke_user_session(
        request.mongo_user.object_id,
        session_id,
        request.session.session_key,
    )
    if revoked:
        messages.success(request, "Selected session has been terminated.")
    else:
        messages.warning(request, "Session could not be terminated or is your current session.")
    return redirect("accounts:profile")


def theme_preference_view(request):
    """Get or persist Light/Dark theme preference in session and MongoDB `user_settings`."""
    user = getattr(request, "mongo_user", None)
    if request.method == "POST":
        raw_theme = ""
        if request.content_type and "application/json" in request.content_type:
            try:
                body = json.loads(request.body.decode("utf-8") or "{}")
                raw_theme = body.get("theme", "")
            except (ValueError, UnicodeDecodeError):
                raw_theme = ""
        else:
            raw_theme = request.POST.get("theme", "")

        clean_theme = "dark" if str(raw_theme).strip().lower() == "dark" else "light"
        request.session["_user_theme"] = clean_theme
        request.session.modified = True

        if user and user.is_authenticated:
            clean_theme = set_user_theme(user.object_id, clean_theme)

        return JsonResponse({"theme": clean_theme, "saved": bool(user and user.is_authenticated)})

    active_theme = (
        get_user_theme(user.object_id)
        if (user and user.is_authenticated)
        else request.session.get("_user_theme", "light")
    )
    return JsonResponse({"theme": active_theme})


@login_required_mongo
@require_POST
def notifications_mark_read_view(request):
    updated = mark_all_notifications_read(request.mongo_user.object_id)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"marked_read": updated})
    return redirect(request.META.get("HTTP_REFERER") or "finance:dashboard")
