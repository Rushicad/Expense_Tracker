"""DRF API URL routes."""
from django.urls import path

from apps.finance import api_views

urlpatterns = [
    path("dashboard/", api_views.DashboardSummaryAPIView.as_view(), name="api_dashboard"),
    path("analytics/", api_views.AnalyticsAPIView.as_view(), name="api_analytics"),
    path("transactions/", api_views.TransactionListCreateAPIView.as_view(), name="api_transactions"),
    path("transactions/<str:tx_id>/", api_views.TransactionDetailAPIView.as_view(), name="api_transaction_detail"),
    path("categories/", api_views.CategoryListCreateAPIView.as_view(), name="api_categories"),
    path("budgets/", api_views.BudgetListUpsertAPIView.as_view(), name="api_budgets"),
]
