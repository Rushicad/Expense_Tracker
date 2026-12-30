"""Custom Django session backend persisted in MongoDB `sessions` collection."""
from __future__ import annotations

from datetime import datetime, timezone

from django.contrib.sessions.backends.base import CreateError, SessionBase, UpdateError
from pymongo.errors import DuplicateKeyError

from core.db import sessions_col
from core.utils import to_object_id, utc_now


class SessionStore(SessionBase):
    """Stores Django sessions directly in MongoDB with user metadata and TTL expiry."""

    def load(self) -> dict:
        if not self.session_key:
            self._session_key = None
            return {}
        try:
            doc = sessions_col().find_one(
                {
                    "session_key": self.session_key,
                    "expire_date": {"$gt": utc_now()},
                }
            )
            if doc:
                return self.decode(doc["session_data"])
        except Exception:
            pass
        self._session_key = None
        return {}

    def exists(self, session_key: str) -> bool:
        if not session_key:
            return False
        return (
            sessions_col().count_documents(
                {"session_key": session_key, "expire_date": {"$gt": utc_now()}},
                limit=1,
            )
            > 0
        )

    def create(self) -> None:
        while True:
            self._session_key = self._get_new_session_key()
            try:
                self.save(must_create=True)
            except CreateError:
                continue
            self.modified = True
            return

    def save(self, must_create: bool = False) -> None:
        if self.session_key is None:
            return self.create()

        data_dict = self._get_session(no_load=must_create)
        encoded = self.encode(data_dict)
        expire_date = self.get_expiry_date()
        if expire_date.tzinfo is None:
            expire_date = expire_date.replace(tzinfo=timezone.utc)

        user_id = to_object_id(data_dict.get("_auth_user_id"))
        ip_address = str(data_dict.get("_session_ip", ""))[:64]
        user_agent = str(data_dict.get("_session_ua", ""))[:300]
        now = utc_now()

        if must_create:
            doc = {
                "session_key": self.session_key,
                "session_data": encoded,
                "user_id": user_id,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "created_at": now,
                "expire_date": expire_date,
            }
            try:
                sessions_col().insert_one(doc)
            except DuplicateKeyError as exc:
                raise CreateError from exc
            return

        result = sessions_col().update_one(
            {"session_key": self.session_key},
            {
                "$set": {
                    "session_data": encoded,
                    "user_id": user_id,
                    "ip_address": ip_address,
                    "user_agent": user_agent,
                    "expire_date": expire_date,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        if result.matched_count == 0 and result.upserted_id is None:
            raise UpdateError

    def delete(self, session_key: str | None = None) -> None:
        key = session_key or self.session_key
        if not key:
            return
        sessions_col().delete_one({"session_key": key})

    @classmethod
    def clear_expired(cls) -> None:
        sessions_col().delete_many({"expire_date": {"$lte": utc_now()}})
