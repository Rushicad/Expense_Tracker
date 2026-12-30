"""Django REST Framework authentication & role permissions backed by MongoAuthMiddleware."""
from __future__ import annotations

from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission


class MongoSessionAuthentication(BaseAuthentication):
    """Authenticate DRF requests using `request._request.mongo_user` from MongoAuthMiddleware."""

    def authenticate(self, request):
        raw_req = getattr(request, "_request", request)
        user = getattr(raw_req, "mongo_user", None)
        if user and getattr(user, "is_authenticated", False):
            return (user, None)
        return None

    def authenticate_header(self, request) -> str:
        return "Session"


class IsAuthenticatedMongo(BasePermission):
    """Allow access only to authenticated active MongoDB users."""

    message = "Authentication credentials were not provided or are invalid."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None) or getattr(
            getattr(request, "_request", request), "mongo_user", None
        )
        return bool(user and getattr(user, "is_authenticated", False))


class IsAdminMongo(BasePermission):
    """Allow access only to authenticated Admin users."""

    message = "Administrator privileges are required for this action."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None) or getattr(
            getattr(request, "_request", request), "mongo_user", None
        )
        return bool(
            user
            and getattr(user, "is_authenticated", False)
            and getattr(user, "is_admin", False)
        )
