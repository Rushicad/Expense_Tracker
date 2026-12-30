"""Authentication middleware binding the active MongoDB user onto each request."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bson import ObjectId

from core.db import users_col
from core.utils import get_currency_symbol, to_object_id


@dataclass
class MongoUser:
    """Authenticated user representation backed by MongoDB `users` collection."""

    object_id: ObjectId
    id: str
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    currency: str
    monthly_savings_target: float = 0.0
    phone: str = ""
    bio: str = ""
    avatar_color: str = "#4f46e5"
    last_login: Any = None
    created_at: Any = None

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def currency_symbol(self) -> str:
        return get_currency_symbol(self.currency)

    @property
    def initials(self) -> str:
        parts = [p for p in (self.full_name or self.username).split() if p]
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return (parts[0][:2] if parts else "EQ").upper()

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "MongoUser":
        oid = doc["_id"]
        return cls(
            object_id=oid,
            id=str(oid),
            username=doc.get("username", ""),
            email=doc.get("email", ""),
            full_name=doc.get("full_name", doc.get("username", "")),
            role=doc.get("role", "user"),
            is_active=bool(doc.get("is_active", True)),
            currency=doc.get("currency", "USD"),
            monthly_savings_target=float(doc.get("monthly_savings_target", 0.0) or 0.0),
            phone=doc.get("phone", ""),
            bio=doc.get("bio", ""),
            avatar_color=doc.get("avatar_color", "#4f46e5"),
            last_login=doc.get("last_login"),
            created_at=doc.get("created_at"),
        )


class AnonymousMongoUser:
    """Unauthenticated user object."""

    id = ""
    object_id = None
    username = ""
    email = ""
    full_name = "Guest"
    role = "guest"
    is_active = False
    currency = "USD"
    currency_symbol = "$"
    is_authenticated = False
    is_admin = False
    initials = "EQ"


class MongoAuthMiddleware:
    """Resolve `_auth_user_id` from MongoDB-backed session on every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user_id_str = request.session.get("_auth_user_id")
        oid = to_object_id(user_id_str)
        user_obj: MongoUser | AnonymousMongoUser = AnonymousMongoUser()

        if oid is not None:
            doc = users_col().find_one({"_id": oid})
            if doc and doc.get("is_active", False):
                user_obj = MongoUser.from_doc(doc)
            else:
                # Account deactivated or deleted; invalidate current session.
                request.session.flush()

        request.mongo_user = user_obj
        return self.get_response(request)
