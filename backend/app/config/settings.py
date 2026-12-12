from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }
    JWT_TOKEN_LOCATION = ["cookies"]
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_CSRF_CHECK_FORM = False
    JWT_COOKIE_SECURE = os.getenv("JWT_COOKIE_SECURE", "false").lower() == "true"
    JWT_COOKIE_SAMESITE = "Lax"
    JWT_SESSION_COOKIE = True
    JWT_ACCESS_CSRF_COOKIE_NAME = "csrf_access_token"
    JWT_ACCESS_CSRF_HEADER_NAME = "X-CSRF-TOKEN"
    JWT_COOKIE_HTTPONLY = True
    JWT_COOKIE_DOMAIN = None
    PROPAGATE_EXCEPTIONS = False
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_MEDIA_SIZE_MB", "512")) * 1024 * 1024
    STORAGE_ROOT = str((PROJECT_ROOT / os.getenv("STORAGE_ROOT", "./storage")).resolve())
    CORS_ORIGINS = _list("CORS_ORIGINS", "http://127.0.0.1:3000,http://localhost:3000")
    FRONTEND_URL = os.getenv("FRONTEND_URL", "http://127.0.0.1:3000").rstrip("/")
    BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:5000").rstrip("/")
    MEDIA_PUBLIC_BASE_URL = os.getenv("MEDIA_PUBLIC_BASE_URL", "").rstrip("/")
    MEDIA_URL_SIGNING_KEY = os.getenv("MEDIA_URL_SIGNING_KEY", "")
    TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
    SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"
    PUBLICATION_WORKER_INTERVAL_SECONDS = int(os.getenv("PUBLICATION_WORKER_INTERVAL_SECONDS", "15"))
    OAUTH_STATE_TTL_MINUTES = int(os.getenv("OAUTH_STATE_TTL_MINUTES", "10"))
    META_APP_ID = os.getenv("META_APP_ID", "")
    META_APP_SECRET = os.getenv("META_APP_SECRET", "")
    META_GRAPH_API_VERSION = os.getenv("META_GRAPH_API_VERSION", "")
    META_OAUTH_REDIRECT_URI = os.getenv("META_OAUTH_REDIRECT_URI", "")
    FACEBOOK_OAUTH_REDIRECT_URI = os.getenv("FACEBOOK_OAUTH_REDIRECT_URI", "")
    INSTAGRAM_OAUTH_REDIRECT_URI = os.getenv("INSTAGRAM_OAUTH_REDIRECT_URI", "")
    META_INSTAGRAM_CONFIG_ID = os.getenv("META_INSTAGRAM_CONFIG_ID", "")
    META_WEBHOOK_VERIFY_TOKEN = os.getenv("META_WEBHOOK_VERIFY_TOKEN", "")
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_OAUTH_REDIRECT_URI = os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "")
    TIKTOK_CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
    TIKTOK_CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
    TIKTOK_OAUTH_REDIRECT_URI = os.getenv("TIKTOK_OAUTH_REDIRECT_URI", "")
    TIKTOK_AUDIT_APPROVED = os.getenv("TIKTOK_AUDIT_APPROVED", "false").lower() == "true"
    LINKEDIN_CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID", "")
    LINKEDIN_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET", "")
    LINKEDIN_OAUTH_REDIRECT_URI = os.getenv("LINKEDIN_OAUTH_REDIRECT_URI", "")
    # LinkedIn versions its API by month and retires old ones after about a year.
    LINKEDIN_API_VERSION = os.getenv("LINKEDIN_API_VERSION", "") or "202611"
    LINKEDIN_ORGANIZATION_ACCESS = os.getenv("LINKEDIN_ORGANIZATION_ACCESS", "false").lower() == "true"
    HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "30"))
    JSON_SORT_KEYS = False


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    ENV = "development"


class TestingConfig(BaseConfig):
    TESTING = True
    DEBUG = False
    SECRET_KEY = "test-only-secret"
    JWT_SECRET_KEY = "test-only-jwt-secret"
    TOKEN_ENCRYPTION_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
    # Point this at a throwaway MySQL database only: the tests drop every table.
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SCHEDULER_ENABLED = False
    JWT_COOKIE_CSRF_PROTECT = False
    WTF_CSRF_ENABLED = False
    STORAGE_ROOT = os.getenv("TEST_STORAGE_ROOT", str(PROJECT_ROOT / "storage" / "test"))


class ProductionConfig(BaseConfig):
    DEBUG = False
    ENV = "production"


def get_config(name: str | None = None):
    environment = (name or os.getenv("APP_ENV", "development")).lower()
    return {
        "development": DevelopmentConfig,
        "testing": TestingConfig,
        "production": ProductionConfig,
    }.get(environment, DevelopmentConfig)
