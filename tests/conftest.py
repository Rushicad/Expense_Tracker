"""Pytest fixtures providing isolated MongoDB test database and authenticated clients."""
from __future__ import annotations

import os

os.environ["EXPENSEIQ_TESTING"] = "1"

import pytest
from django.contrib.auth.hashers import make_password
from django.test import Client

from core.db import ensure_db_schema_and_indexes, get_client, reset_db_state, users_col
from core.seed import ensure_default_categories
from core.utils import utc_now


@pytest.fixture(autouse=True)
def clean_mongo_test_db(settings):
    """Use isolated `expenseiq_test` database and reset collections cleanly for each test."""
    settings.MONGO_DB_NAME = "expenseiq_test"
    client = get_client()
    client.drop_database("expenseiq_test")
    reset_db_state()
    db = client["expenseiq_test"]
    ensure_db_schema_and_indexes(db)
    ensure_default_categories(db)
    yield db
    client.drop_database("expenseiq_test")
    reset_db_state()


def create_test_user(
    *,
    username: str,
    email: str,
    password: str = "TestPass123",
    full_name: str = "Test User",
    role: str = "user",
    currency: str = "USD",
    is_active: bool = True,
):
    now = utc_now()
    doc = {
        "username": username.lower(),
        "email": email.lower(),
        "full_name": full_name,
        "password_hash": make_password(password),
        "role": role,
        "is_active": is_active,
        "currency": currency,
        "monthly_savings_target": 0.0,
        "phone": "",
        "bio": "",
        "avatar_color": "#4f46e5",
        "last_login": None,
        "created_at": now,
        "updated_at": now,
    }
    res = users_col().insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


def login_test_client(email: str, password: str = "TestPass123") -> Client:
    c = Client()
    resp = c.post(
        "/accounts/login/",
        {"identifier": email, "password": password},
        follow=True,
    )
    assert resp.status_code == 200
    return c


@pytest.fixture
def user_a():
    doc = create_test_user(
        username="user_alpha",
        email="alpha@example.com",
        full_name="Alpha User",
        currency="USD",
    )
    client = login_test_client("alpha@example.com")
    return {"doc": doc, "client": client}


@pytest.fixture
def user_b():
    doc = create_test_user(
        username="user_beta",
        email="beta@example.com",
        full_name="Beta User",
        currency="INR",
    )
    client = login_test_client("beta@example.com")
    return {"doc": doc, "client": client}


@pytest.fixture
def admin_user():
    doc = create_test_user(
        username="super_admin",
        email="superadmin@example.com",
        full_name="Super Admin",
        role="admin",
        currency="USD",
    )
    client = login_test_client("superadmin@example.com")
    return {"doc": doc, "client": client}
