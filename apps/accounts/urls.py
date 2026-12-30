"""URL routes for accounts app."""
from django.urls import path

from apps.accounts import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("reset-password/<str:token>/", views.reset_password_view, name="reset_password"),
    path("profile/", views.profile_view, name="profile"),
    path("sessions/<str:session_id>/revoke/", views.revoke_session_view, name="revoke_session"),
    path("theme/", views.theme_preference_view, name="theme"),
    path("notifications/read/", views.notifications_mark_read_view, name="notifications_read"),
]
