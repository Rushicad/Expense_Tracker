"""URL routes for Admin Portal."""
from django.urls import path

from apps.admin_panel import views

app_name = "admin_panel"

urlpatterns = [
    path("", views.admin_dashboard_view, name="dashboard"),
    path("users/", views.admin_users_view, name="users"),
    path("categories/", views.admin_categories_view, name="categories"),
    path("audit-logs/", views.admin_audit_logs_view, name="audit_logs"),
    path("sessions/<str:session_id>/revoke/", views.admin_revoke_session_view, name="revoke_session"),
]
