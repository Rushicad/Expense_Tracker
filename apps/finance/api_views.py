"""Django REST Framework JSON APIs strictly isolated per authenticated MongoDB user."""
from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.finance.analytics import get_analytics_payload, get_dashboard_summary
from apps.finance.services import (
    FinanceError,
    create_transaction,
    create_user_category,
    delete_transaction,
    get_month_budgets_with_progress,
    get_user_transaction,
    list_user_categories,
    query_transactions,
    update_transaction,
    upsert_budget,
)
from core.permissions import IsAuthenticatedMongo, MongoSessionAuthentication
from core.utils import get_app_tz, local_now


def _serialize_tx(doc: dict) -> dict:
    tz = get_app_tz()
    dt = doc.get("date")
    local_date = dt.astimezone(tz).date().isoformat() if dt else ""
    return {
        "id": str(doc["_id"]),
        "type": doc["type"],
        "amount": float(doc["amount"]),
        "category_id": str(doc["category_id"]),
        "category_name": doc.get("category_name", ""),
        "category_icon": doc.get("category_icon", "bi-tag"),
        "category_color": doc.get("category_color", "#64748b"),
        "title": doc["title"],
        "description": doc.get("description", ""),
        "payment_method": doc["payment_method"],
        "date": local_date,
        "tags": doc.get("tags", []),
        "is_recurring": bool(doc.get("is_recurring", False)),
        "recurring_frequency": doc.get("recurring_frequency", "none"),
    }


class DashboardSummaryAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request):
        summary = get_dashboard_summary(request.user.object_id)
        summary["recent_transactions"] = [
            _serialize_tx(tx) for tx in summary["recent_transactions"]
        ]
        summary["currency"] = request.user.currency
        summary["currency_symbol"] = request.user.currency_symbol
        return Response(summary)


class AnalyticsAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request):
        period = request.query_params.get("period", "monthly")
        if period not in ("daily", "weekly", "monthly", "yearly"):
            period = "monthly"
        now_local = local_now()
        target_month = request.query_params.get(
            "month", f"{now_local.year:04d}-{now_local.month:02d}"
        )
        try:
            months_back = int(request.query_params.get("months", 6))
        except ValueError:
            months_back = 6

        payload = get_analytics_payload(
            request.user.object_id,
            period=period,
            months_back=months_back,
            target_month=target_month,
        )
        payload["currency"] = request.user.currency
        payload["currency_symbol"] = request.user.currency_symbol
        return Response(payload)


class TransactionListCreateAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request):
        filters = {
            "type": request.query_params.get("type", ""),
            "category_id": request.query_params.get("category_id", ""),
            "payment_method": request.query_params.get("payment_method", ""),
            "quick_range": request.query_params.get("quick_range", ""),
            "start_date": request.query_params.get("start_date", ""),
            "end_date": request.query_params.get("end_date", ""),
            "min_amount": request.query_params.get("min_amount", ""),
            "max_amount": request.query_params.get("max_amount", ""),
            "search": request.query_params.get("search", ""),
            "sort": request.query_params.get("sort", "date_desc"),
        }
        try:
            page = int(request.query_params.get("page", 1))
            per_page = int(request.query_params.get("per_page", 20))
        except ValueError:
            page, per_page = 1, 20

        res = query_transactions(request.user.object_id, filters, page=page, per_page=per_page)
        return Response(
            {
                "items": [_serialize_tx(tx) for tx in res["items"]],
                "pagination": res["pagination"],
                "summary": res["summary"],
            }
        )

    def post(self, request):
        try:
            doc = create_transaction(request.user.object_id, request.data, request=request._request)
            return Response(_serialize_tx(doc), status=status.HTTP_201_CREATED)
        except FinanceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class TransactionDetailAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request, tx_id: str):
        doc = get_user_transaction(request.user.object_id, tx_id)
        if not doc:
            return Response({"detail": "Transaction not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(_serialize_tx(doc))

    def put(self, request, tx_id: str):
        try:
            doc = update_transaction(
                request.user.object_id, tx_id, request.data, request=request._request
            )
            return Response(_serialize_tx(doc))
        except FinanceError as exc:
            code = (
                status.HTTP_404_NOT_FOUND
                if "not found" in str(exc).lower()
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=code)

    def delete(self, request, tx_id: str):
        if delete_transaction(request.user.object_id, tx_id, request=request._request):
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response({"detail": "Transaction not found."}, status=status.HTTP_404_NOT_FOUND)


class CategoryListCreateAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request):
        cat_type = request.query_params.get("type")
        docs = list_user_categories(request.user.object_id, cat_type=cat_type)
        return Response(
            [
                {
                    "id": d["id"],
                    "name": d["name"],
                    "type": d["type"],
                    "icon": d["icon"],
                    "color": d["color"],
                    "is_system": d["is_system"],
                    "is_custom": d["is_custom"],
                }
                for d in docs
            ]
        )

    def post(self, request):
        try:
            doc = create_user_category(
                request.user.object_id,
                name=request.data.get("name", ""),
                cat_type=request.data.get("type", "expense"),
                icon=request.data.get("icon", "bi-tag"),
                color=request.data.get("color", "#4f46e5"),
                request=request._request,
            )
            return Response(
                {
                    "id": doc["id"],
                    "name": doc["name"],
                    "type": doc["type"],
                    "icon": doc["icon"],
                    "color": doc["color"],
                    "is_system": False,
                    "is_custom": True,
                },
                status=status.HTTP_201_CREATED,
            )
        except FinanceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class BudgetListUpsertAPIView(APIView):
    authentication_classes = [MongoSessionAuthentication]
    permission_classes = [IsAuthenticatedMongo]

    def get(self, request):
        month = request.query_params.get("month")
        data = get_month_budgets_with_progress(request.user.object_id, month)
        return Response(data)

    def post(self, request):
        now_local = local_now()
        default_m = f"{now_local.year:04d}-{now_local.month:02d}"
        try:
            doc = upsert_budget(
                request.user.object_id,
                month=request.data.get("month", default_m),
                category_id=request.data.get("category_id") or None,
                amount=request.data.get("amount", 0),
                alert_threshold=request.data.get("alert_threshold", 80),
                notes=request.data.get("notes", ""),
                request=request._request,
            )
            return Response(
                {
                    "id": doc["id"],
                    "month": doc["month"],
                    "category_id": str(doc["category_id"]) if doc.get("category_id") else "",
                    "category_name": doc["category_name"],
                    "amount": doc["amount"],
                    "alert_threshold": doc["alert_threshold"],
                },
                status=status.HTTP_201_CREATED,
            )
        except FinanceError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
