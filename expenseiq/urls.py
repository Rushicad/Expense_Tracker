"""Root URL configuration for ExpenseIQ."""
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="finance:dashboard", permanent=False), name="home"),
    path("accounts/", include("apps.accounts.urls")),
    path("app/", include("apps.finance.urls")),
    path("reports/", include("apps.reports.urls")),
    path("admin-portal/", include("apps.admin_panel.urls")),
    path("api/", include("apps.finance.api_urls")),
]

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
