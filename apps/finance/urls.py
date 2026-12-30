"""URL routes for personal finance UI views."""
from django.urls import path

from apps.finance import views

app_name = "finance"

urlpatterns = [
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("transactions/", views.transactions_view, name="transactions"),
    path("transactions/<str:tx_id>/json/", views.transaction_detail_json, name="transaction_json"),
    path("categories/", views.categories_view, name="categories"),
    path("budgets/", views.budgets_view, name="budgets"),
    path("savings/", views.savings_view, name="savings"),
    path("analytics/", views.analytics_view, name="analytics"),
]
