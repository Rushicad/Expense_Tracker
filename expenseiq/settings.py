"""
Django settings for ExpenseIQ – Smart Expense Tracker & Analyzer.

Uses PyMongo as the primary application database engine (MongoDB) with custom
MongoDB session persistence, schema validation, and role-based access control.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "expenseiq-fallback-dev-key-change-before-production",
)

DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes", "on")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
    if h.strip()
]
if "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
    "apps.accounts",
    "apps.finance",
    "apps.reports",
    "apps.admin_panel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.MongoAuthMiddleware",
]

ROOT_URLCONF = "expenseiq.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.expenseiq_context",
            ],
        },
    },
]

WSGI_APPLICATION = "expenseiq.wsgi.application"
ASGI_APPLICATION = "expenseiq.asgi.application"

# Minimal inert database config for Django internals; all ExpenseIQ data lives in MongoDB.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Custom MongoDB-backed session engine
SESSION_ENGINE = "core.session_backend"
SESSION_COOKIE_NAME = "expenseiq_sessionid"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7  # 7 days
SESSION_SAVE_EVERY_REQUEST = False

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# MongoDB Settings
IS_TESTING = (
    "pytest" in sys.modules
    or any("pytest" in arg or arg == "test" for arg in sys.argv)
    or os.getenv("EXPENSEIQ_TESTING", "0") == "1"
)
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv(
    "MONGO_TEST_DB_NAME" if IS_TESTING else "MONGO_DB_NAME",
    "expenseiq_test" if IS_TESTING else "expenseiq",
)

# Timezone & Localization
APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
LANGUAGE_CODE = "en-us"
TIME_ZONE = APP_TIMEZONE
USE_I18N = True
USE_TZ = True

# Static Files
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Email Settings
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@expenseiq.local")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587") or 587)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() in ("1", "true", "yes")

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.permissions.MongoSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "core.permissions.IsAuthenticatedMongo",
    ],
    "UNAUTHENTICATED_USER": None,
}

# Security Defaults
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Currency options supported across UI, Excel, and PDF exports
SUPPORTED_CURRENCIES = {
    "USD": {"symbol": "$", "name": "US Dollar ($)"},
    "INR": {"symbol": "₹", "name": "Indian Rupee (₹)"},
    "EUR": {"symbol": "€", "name": "Euro (€)"},
    "GBP": {"symbol": "£", "name": "British Pound (£)"},
}
DEFAULT_CURRENCY = "USD"
