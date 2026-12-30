"""Tests for MongoDB collections, indexes, and strict $jsonSchema validation."""
from __future__ import annotations

import pytest
from bson import ObjectId
from pymongo.errors import WriteError

from core.db import budgets_col, categories_col, transactions_col, users_col
from core.utils import utc_now


def test_collections_and_indexes_initialized(clean_mongo_test_db):
    db = clean_mongo_test_db
    collections = set(db.list_collection_names())
    expected = {
        "users",
        "categories",
        "transactions",
        "budgets",
        "savings_goals",
        "password_resets",
        "sessions",
        "audit_logs",
    }
    assert expected.issubset(collections)

    user_indexes = db["users"].index_information()
    assert "uniq_user_email" in user_indexes
    assert "uniq_user_username" in user_indexes

    tx_indexes = db["transactions"].index_information()
    assert "idx_tx_user_date" in tx_indexes
    assert "idx_tx_user_type_date" in tx_indexes

    session_indexes = db["sessions"].index_information()
    assert "ttl_session_expire" in session_indexes
    assert session_indexes["ttl_session_expire"]["expireAfterSeconds"] == 0

    reset_indexes = db["password_resets"].index_information()
    assert "ttl_reset_expires" in reset_indexes


def test_mongodb_json_schema_rejects_invalid_documents(clean_mongo_test_db):
    # Invalid role in users collection
    with pytest.raises(WriteError):
        users_col().insert_one(
            {
                "username": "badrole",
                "email": "badrole@example.com",
                "full_name": "Bad Role",
                "password_hash": "pbkdf2_sha256$123456$salt$hash",
                "role": "superuser",  # invalid enum
                "is_active": True,
                "currency": "USD",
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
        )

    # Negative amount in transactions collection
    cat = categories_col().find_one({"type": "expense"})
    with pytest.raises(WriteError):
        transactions_col().insert_one(
            {
                "user_id": ObjectId(),
                "type": "expense",
                "amount": -25.0,  # violates minimum 0.01
                "category_id": cat["_id"],
                "category_name": cat["name"],
                "title": "Invalid Expense",
                "payment_method": "Cash",
                "date": utc_now(),
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
        )

    # Invalid month pattern in budgets collection
    with pytest.raises(WriteError):
        budgets_col().insert_one(
            {
                "user_id": ObjectId(),
                "month": "2026-13",  # month 13 invalid
                "category_id": None,
                "category_name": "Overall Monthly Budget",
                "amount": 500.0,
                "alert_threshold": 80,
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
        )
