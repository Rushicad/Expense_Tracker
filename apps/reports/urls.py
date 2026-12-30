"""URL routes for financial reporting & exports."""
from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_view, name="index"),
    path("export/excel/", views.export_excel_view, name="export_excel"),
    path("export/pdf/", views.export_pdf_view, name="export_pdf"),
    path("export/csv/", views.export_csv_view, name="export_csv"),
]
