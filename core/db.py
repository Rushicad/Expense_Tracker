"""
MongoDB PyMongo connection manager, schema validation definitions, and index setup.

Provides MongoDB Compass-compatible collections with strict $jsonSchema validation
and query-optimized compound and TTL indexes.
"""
from __future__ import annotations

import threading
from datetime import timezone
from typing import Any

from django.conf import settings
from pymongo import ASCENDING, DESCENDING, IndexModel, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import CollectionInvalid, OperationFailure

_client_lock = threading.Lock()
_client: MongoClient | None = None
_initialized_dbs: set[str] = set()


COLLECTION_SCHEMAS: dict[str, dict[str, Any]] = {
    "users": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "username",
                "email",
                "full_name",
                "password_hash",
                "role",
                "is_active",
                "currency",
                "created_at",
                "updated_at",
            ],
            "properties": {
                "username": {"bsonType": "string", "minLength": 3, "maxLength": 32},
                "email": {"bsonType": "string", "minLength": 5, "maxLength": 120},
                "full_name": {"bsonType": "string", "minLength": 1, "maxLength": 100},
                "password_hash": {"bsonType": "string", "minLength": 10},
                "role": {"enum": ["user", "admin"]},
                "is_active": {"bsonType": "bool"},
                "currency": {"enum": ["USD", "INR", "EUR", "GBP"]},
                "monthly_savings_target": {
                    "bsonType": ["double", "int", "long"],
                    "minimum": 0,
                },
                "phone": {"bsonType": "string", "maxLength": 30},
                "bio": {"bsonType": "string", "maxLength": 300},
                "avatar_color": {"bsonType": "string", "maxLength": 20},
                "last_login": {"bsonType": ["date", "null"]},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "categories": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "user_id",
                "name",
                "name_lower",
                "type",
                "icon",
                "color",
                "is_system",
                "is_active",
                "created_at",
            ],
            "properties": {
                "user_id": {"bsonType": ["objectId", "null"]},
                "name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
                "name_lower": {"bsonType": "string", "minLength": 1, "maxLength": 50},
                "type": {"enum": ["expense", "income"]},
                "icon": {"bsonType": "string", "minLength": 1, "maxLength": 60},
                "color": {"bsonType": "string", "minLength": 4, "maxLength": 20},
                "is_system": {"bsonType": "bool"},
                "is_active": {"bsonType": "bool"},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    "transactions": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "user_id",
                "type",
                "amount",
                "category_id",
                "category_name",
                "title",
                "payment_method",
                "date",
                "created_at",
                "updated_at",
            ],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "type": {"enum": ["income", "expense"]},
                "amount": {"bsonType": ["double", "int", "long"], "minimum": 0.01},
                "category_id": {"bsonType": "objectId"},
                "category_name": {"bsonType": "string", "minLength": 1, "maxLength": 50},
                "title": {"bsonType": "string", "minLength": 1, "maxLength": 120},
                "description": {"bsonType": "string", "maxLength": 500},
                "payment_method": {
                    "enum": [
                        "Cash",
                        "UPI",
                        "Credit Card",
                        "Debit Card",
                        "Bank Transfer",
                        "Wallet",
                        "Other",
                    ]
                },
                "date": {"bsonType": "date"},
                "tags": {"bsonType": "array", "items": {"bsonType": "string"}},
                "is_recurring": {"bsonType": "bool"},
                "recurring_frequency": {
                    "enum": ["none", "daily", "weekly", "monthly", "yearly"]
                },
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "budgets": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "user_id",
                "month",
                "category_id",
                "category_name",
                "amount",
                "alert_threshold",
                "created_at",
                "updated_at",
            ],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "month": {
                    "bsonType": "string",
                    "pattern": "^[0-9]{4}-(0[1-9]|1[0-2])$",
                },
                "category_id": {"bsonType": ["objectId", "null"]},
                "category_name": {"bsonType": "string", "minLength": 1, "maxLength": 60},
                "amount": {"bsonType": ["double", "int", "long"], "minimum": 1},
                "alert_threshold": {
                    "bsonType": ["int", "long"],
                    "minimum": 10,
                    "maximum": 100,
                },
                "notes": {"bsonType": "string", "maxLength": 300},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "savings_goals": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "user_id",
                "title",
                "target_amount",
                "current_amount",
                "status",
                "created_at",
                "updated_at",
            ],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "title": {"bsonType": "string", "minLength": 1, "maxLength": 100},
                "target_amount": {"bsonType": ["double", "int", "long"], "minimum": 1},
                "current_amount": {
                    "bsonType": ["double", "int", "long"],
                    "minimum": 0,
                },
                "target_date": {"bsonType": ["date", "null"]},
                "category_tag": {"bsonType": "string", "maxLength": 50},
                "status": {"enum": ["active", "completed"]},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "password_resets": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "email", "token_hash", "expires_at", "used", "created_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "email": {"bsonType": "string", "minLength": 5, "maxLength": 120},
                "token_hash": {"bsonType": "string", "minLength": 32, "maxLength": 128},
                "expires_at": {"bsonType": "date"},
                "used": {"bsonType": "bool"},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    "sessions": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["session_key", "session_data", "expire_date"],
            "properties": {
                "session_key": {"bsonType": "string", "minLength": 8, "maxLength": 128},
                "session_data": {"bsonType": "string"},
                "user_id": {"bsonType": ["objectId", "null"]},
                "ip_address": {"bsonType": "string", "maxLength": 64},
                "user_agent": {"bsonType": "string", "maxLength": 300},
                "created_at": {"bsonType": "date"},
                "expire_date": {"bsonType": "date"},
            },
        }
    },
    "audit_logs": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["action", "created_at"],
            "properties": {
                "actor_user_id": {"bsonType": ["objectId", "null"]},
                "actor_username": {"bsonType": "string", "maxLength": 60},
                "action": {"bsonType": "string", "minLength": 2, "maxLength": 80},
                "target_type": {"bsonType": "string", "maxLength": 60},
                "target_id": {"bsonType": "string", "maxLength": 80},
                "details": {"bsonType": "object"},
                "ip_address": {"bsonType": "string", "maxLength": 64},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    "activity_logs": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["action", "timestamp"],
            "properties": {
                "actor_id": {"bsonType": ["objectId", "null"]},
                "actor_user_id": {"bsonType": ["objectId", "null"]},
                "actor_username": {"bsonType": "string", "maxLength": 60},
                "action": {"bsonType": "string", "minLength": 2, "maxLength": 80},
                "target_user_id": {"bsonType": ["objectId", "null"]},
                "target_type": {"bsonType": "string", "maxLength": 60},
                "target_id": {"bsonType": "string", "maxLength": 80},
                "description": {"bsonType": "string", "maxLength": 400},
                "details": {"bsonType": "object"},
                "ip_address": {"bsonType": "string", "maxLength": 64},
                "timestamp": {"bsonType": "date"},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    "user_settings": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["scope", "user_id", "theme", "updated_at"],
            "properties": {
                "scope": {"enum": ["user", "system"]},
                "user_id": {"bsonType": ["objectId", "null"]},
                "theme": {"enum": ["light", "dark"]},
                "compact_sidebar": {"bsonType": "bool"},
                "notifications_enabled": {"bsonType": "bool"},
                "default_currency": {"enum": ["USD", "INR", "EUR", "GBP"]},
                "maintenance_banner": {"bsonType": "string", "maxLength": 250},
                "allow_registrations": {"bsonType": "bool"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "notifications": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "title", "message", "level", "is_read", "created_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "title": {"bsonType": "string", "minLength": 1, "maxLength": 120},
                "message": {"bsonType": "string", "minLength": 1, "maxLength": 400},
                "level": {"enum": ["info", "success", "warning", "danger"]},
                "is_read": {"bsonType": "bool"},
                "link": {"bsonType": "string", "maxLength": 200},
                "created_at": {"bsonType": "date"},
            },
        }
    },
}


COLLECTION_INDEXES: dict[str, list[IndexModel]] = {
    "users": [
        IndexModel([("email", ASCENDING)], unique=True, name="uniq_user_email"),
        IndexModel([("username", ASCENDING)], unique=True, name="uniq_user_username"),
        IndexModel([("role", ASCENDING), ("is_active", ASCENDING)], name="idx_user_role_active"),
        IndexModel([("created_at", DESCENDING)], name="idx_user_created"),
    ],
    "categories": [
        IndexModel(
            [("user_id", ASCENDING), ("type", ASCENDING), ("name_lower", ASCENDING)],
            unique=True,
            name="uniq_category_scope_type_name",
        ),
        IndexModel(
            [("is_system", ASCENDING), ("type", ASCENDING), ("is_active", ASCENDING)],
            name="idx_category_system",
        ),
    ],
    "transactions": [
        IndexModel([("user_id", ASCENDING), ("date", DESCENDING)], name="idx_tx_user_date"),
        IndexModel(
            [("user_id", ASCENDING), ("type", ASCENDING), ("date", DESCENDING)],
            name="idx_tx_user_type_date",
        ),
        IndexModel(
            [("user_id", ASCENDING), ("category_id", ASCENDING), ("date", DESCENDING)],
            name="idx_tx_user_cat_date",
        ),
        IndexModel([("user_id", ASCENDING), ("amount", DESCENDING)], name="idx_tx_user_amount"),
        IndexModel(
            [("user_id", ASCENDING), ("payment_method", ASCENDING), ("date", DESCENDING)],
            name="idx_tx_user_payment_date",
        ),
        IndexModel([("date", DESCENDING)], name="idx_tx_global_date"),
        IndexModel([("type", ASCENDING), ("date", DESCENDING)], name="idx_tx_global_type_date"),
        IndexModel([("category_name", ASCENDING), ("date", DESCENDING)], name="idx_tx_global_cat_date"),
    ],
    "budgets": [
        IndexModel(
            [("user_id", ASCENDING), ("month", ASCENDING), ("category_id", ASCENDING)],
            unique=True,
            name="uniq_budget_user_month_cat",
        ),
        IndexModel([("user_id", ASCENDING), ("month", ASCENDING)], name="idx_budget_user_month"),
    ],
    "savings_goals": [
        IndexModel(
            [("user_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
            name="idx_goal_user_status",
        ),
    ],
    "password_resets": [
        IndexModel([("token_hash", ASCENDING)], unique=True, name="uniq_reset_token_hash"),
        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_reset_expires"),
        IndexModel([("user_id", ASCENDING)], name="idx_reset_user"),
    ],
    "sessions": [
        IndexModel([("session_key", ASCENDING)], unique=True, name="uniq_session_key"),
        IndexModel([("expire_date", ASCENDING)], expireAfterSeconds=0, name="ttl_session_expire"),
        IndexModel([("user_id", ASCENDING)], name="idx_session_user"),
    ],
    "audit_logs": [
        IndexModel([("created_at", DESCENDING)], name="idx_audit_created"),
        IndexModel(
            [("actor_user_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_audit_actor_created",
        ),
        IndexModel([("action", ASCENDING), ("created_at", DESCENDING)], name="idx_audit_action"),
    ],
    "activity_logs": [
        IndexModel([("timestamp", DESCENDING)], name="idx_activity_ts"),
        IndexModel([("actor_id", ASCENDING), ("timestamp", DESCENDING)], name="idx_activity_actor_ts"),
        IndexModel([("target_user_id", ASCENDING), ("timestamp", DESCENDING)], name="idx_activity_target_ts"),
        IndexModel([("action", ASCENDING), ("timestamp", DESCENDING)], name="idx_activity_action_ts"),
    ],
    "user_settings": [
        IndexModel([("scope", ASCENDING), ("user_id", ASCENDING)], unique=True, name="uniq_settings_scope_user"),
    ],
    "notifications": [
        IndexModel([("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)], name="idx_notif_user_read_ts"),
    ],
}


def get_client() -> MongoClient:
    """Return a thread-safe shared MongoClient configured with UTC timezone awareness."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = MongoClient(
                    settings.MONGO_URI,
                    tz_aware=True,
                    tzinfo=timezone.utc,
                    serverSelectionTimeoutMS=5000,
                )
    return _client


def reset_db_state() -> None:
    """Clear initialization caches (primarily used by tests when switching/dropping DBs)."""
    with _client_lock:
        _initialized_dbs.clear()


def ensure_db_schema_and_indexes(db: Database | None = None) -> Database:
    """Create collections with strict $jsonSchema validators and ensure all indexes exist."""
    if db is None:
        db = get_client()[settings.MONGO_DB_NAME]

    existing = set(db.list_collection_names())
    for col_name, validator in COLLECTION_SCHEMAS.items():
        if col_name not in existing:
            try:
                db.create_collection(
                    col_name,
                    validator=validator,
                    validationLevel="strict",
                    validationAction="error",
                )
            except CollectionInvalid:
                pass
        else:
            try:
                db.command(
                    {
                        "collMod": col_name,
                        "validator": validator,
                        "validationLevel": "strict",
                        "validationAction": "error",
                    }
                )
            except OperationFailure:
                pass

        indexes = COLLECTION_INDEXES.get(col_name, [])
        if indexes:
            db[col_name].create_indexes(indexes)

    _ensure_upgrade_defaults(db)
    return db


def _ensure_upgrade_defaults(db: Database) -> None:
    """Idempotently ensure system settings doc exists and backfill legacy audit_logs into activity_logs."""
    from datetime import datetime

    sys_settings = db["user_settings"].find_one({"scope": "system", "user_id": None})
    if not sys_settings:
        try:
            db["user_settings"].insert_one(
                {
                    "scope": "system",
                    "user_id": None,
                    "theme": "light",
                    "compact_sidebar": False,
                    "notifications_enabled": True,
                    "default_currency": settings.DEFAULT_CURRENCY,
                    "maintenance_banner": "",
                    "allow_registrations": True,
                    "updated_at": datetime.now(timezone.utc),
                }
            )
        except Exception:
            pass

    # Backfill any older audit_logs documents into activity_logs without duplicating
    if db["audit_logs"].count_documents({}) > 0 and db["activity_logs"].count_documents({}) == 0:
        legacy_docs = list(db["audit_logs"].find())
        migrated = []
        for ld in legacy_docs:
            migrated.append(
                {
                    "_id": ld["_id"],
                    "actor_id": ld.get("actor_user_id"),
                    "actor_user_id": ld.get("actor_user_id"),
                    "actor_username": ld.get("actor_username", "system"),
                    "action": ld.get("action", "SYSTEM_EVENT"),
                    "target_user_id": None,
                    "target_type": ld.get("target_type", ""),
                    "target_id": ld.get("target_id", ""),
                    "description": ld.get("action", "").replace("_", " ").title(),
                    "details": ld.get("details", {}),
                    "ip_address": ld.get("ip_address", ""),
                    "timestamp": ld.get("created_at") or datetime.now(timezone.utc),
                    "created_at": ld.get("created_at") or datetime.now(timezone.utc),
                }
            )
        if migrated:
            try:
                db["activity_logs"].insert_many(migrated, ordered=False)
            except Exception:
                pass


def get_db(auto_init: bool = True) -> Database:
    """Return the active MongoDB database instance, initializing schema/indexes once."""
    db_name = settings.MONGO_DB_NAME
    db = get_client()[db_name]
    if auto_init and db_name not in _initialized_dbs:
        with _client_lock:
            if db_name not in _initialized_dbs:
                ensure_db_schema_and_indexes(db)
                _initialized_dbs.add(db_name)
                from core.seed import ensure_default_categories
                ensure_default_categories(db)
    return db


def users_col() -> Collection:
    return get_db()["users"]


def categories_col() -> Collection:
    return get_db()["categories"]


def transactions_col() -> Collection:
    return get_db()["transactions"]


def budgets_col() -> Collection:
    return get_db()["budgets"]


def savings_goals_col() -> Collection:
    return get_db()["savings_goals"]


def password_resets_col() -> Collection:
    return get_db()["password_resets"]


def sessions_col() -> Collection:
    return get_db()["sessions"]


def audit_logs_col() -> Collection:
    return get_db()["audit_logs"]


def activity_logs_col() -> Collection:
    return get_db()["activity_logs"]


def user_settings_col() -> Collection:
    return get_db()["user_settings"]


def notifications_col() -> Collection:
    return get_db()["notifications"]
