"""Report preview and Excel/PDF/CSV download views."""
from __future__ import annotations

from django.http import HttpResponse
from django.shortcuts import render

from apps.finance.services import list_user_categories
from apps.reports.exporters import generate_csv_bytes, generate_excel_bytes, generate_pdf_bytes
from apps.reports.services import build_pandas_report
from core.audit import log_audit_event
from core.decorators import login_required_mongo
from core.utils import local_now


def _extract_report_filters(request) -> dict:
    return {
        "type": request.GET.get("type", ""),
        "category_id": request.GET.get("category_id", ""),
        "quick_range": request.GET.get("quick_range", ""),
        "start_date": request.GET.get("start_date", ""),
        "end_date": request.GET.get("end_date", ""),
        "budget_month": request.GET.get("budget_month", ""),
    }


@login_required_mongo
def reports_view(request):
    user = request.mongo_user
    filters = _extract_report_filters(request)
    report = build_pandas_report(user.object_id, filters)
    categories = list_user_categories(user.object_id)

    return render(
        request,
        "reports/reports.html",
        {
            "report": report,
            "filters": filters,
            "categories": categories,
        },
    )


@login_required_mongo
def export_excel_view(request):
    user = request.mongo_user
    filters = _extract_report_filters(request)
    report = build_pandas_report(user.object_id, filters)
    xlsx_bytes = generate_excel_bytes(report, user)
    stamp = local_now().strftime("%Y%m%d_%H%M")
    log_audit_event(
        "EXPORT_EXCEL_REPORT",
        actor_user_id=user.object_id,
        actor_username=user.username,
        target_type="report",
        details={"rows": report["summary"]["transaction_count"]},
        request=request,
    )
    response = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="ExpenseIQ_Report_{stamp}.xlsx"'
    return response


@login_required_mongo
def export_pdf_view(request):
    user = request.mongo_user
    filters = _extract_report_filters(request)
    report = build_pandas_report(user.object_id, filters)
    pdf_bytes = generate_pdf_bytes(report, user)
    stamp = local_now().strftime("%Y%m%d_%H%M")
    log_audit_event(
        "EXPORT_PDF_REPORT",
        actor_user_id=user.object_id,
        actor_username=user.username,
        target_type="report",
        details={"rows": report["summary"]["transaction_count"]},
        request=request,
    )
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="ExpenseIQ_Report_{stamp}.pdf"'
    return response


@login_required_mongo
def export_csv_view(request):
    user = request.mongo_user
    filters = _extract_report_filters(request)
    report = build_pandas_report(user.object_id, filters)
    csv_bytes = generate_csv_bytes(report)
    stamp = local_now().strftime("%Y%m%d_%H%M")
    log_audit_event(
        "EXPORT_CSV_REPORT",
        actor_user_id=user.object_id,
        actor_username=user.username,
        target_type="report",
        details={"rows": report["summary"]["transaction_count"]},
        request=request,
    )
    response = HttpResponse(csv_bytes, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="ExpenseIQ_Report_{stamp}.csv"'
    return response
