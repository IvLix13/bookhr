"""Application configuration."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default).lower()).lower() == "true"


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://bookuchet_dev_user:change-me-dev@localhost:5432/bookuchet_dev",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow")
    UPLOAD_DIR = os.getenv(
        "UPLOAD_DIR",
        str(Path(__file__).resolve().parents[1] / "uploads"),
    )
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    WTF_CSRF_ENABLED = False
    ONBOARDING_DOCX_TEMPLATE = os.getenv("ONBOARDING_DOCX_TEMPLATE", "")
    NEXTCLOUD_BASE_URL = os.getenv("NEXTCLOUD_BASE_URL", "")
    NEXTCLOUD_USERNAME = os.getenv("NEXTCLOUD_USERNAME", "")
    NEXTCLOUD_APP_PASSWORD = os.getenv("NEXTCLOUD_APP_PASSWORD", "")
    NEXTCLOUD_VERIFY_SSL = _env_bool("NEXTCLOUD_VERIFY_SSL", False)

    STAFF_DIRECTORY_ENABLED = _env_bool("STAFF_DIRECTORY_ENABLED", False)
    STAFF_DIRECTORY_BASE_URL = os.getenv("STAFF_DIRECTORY_BASE_URL", "")
    STAFF_DIRECTORY_API_KEY = os.getenv("STAFF_DIRECTORY_API_KEY", "")
    STAFF_DIRECTORY_TIMEOUT = float(os.getenv("STAFF_DIRECTORY_TIMEOUT", "30"))
    STAFF_DIRECTORY_BATCH_SIZE = int(os.getenv("STAFF_DIRECTORY_BATCH_SIZE", "100"))
    STAFF_DIRECTORY_REQUEST_INTERVAL = float(os.getenv("STAFF_DIRECTORY_REQUEST_INTERVAL", "2"))
    STAFF_DIRECTORY_MIN_SYNC_HOURS = float(os.getenv("STAFF_DIRECTORY_MIN_SYNC_HOURS", "6"))
    STAFF_DIRECTORY_MAX_RETRIES = int(os.getenv("STAFF_DIRECTORY_MAX_RETRIES", "2"))
    STAFF_DIRECTORY_MAX_REQUESTS = int(os.getenv("STAFF_DIRECTORY_MAX_REQUESTS", "500"))
    STAFF_DIRECTORY_MAX_RUN_SECONDS = float(os.getenv("STAFF_DIRECTORY_MAX_RUN_SECONDS", "1800"))

    PERSONAL_DOCUMENT_ERRORS_ENABLED = _env_bool("PERSONAL_DOCUMENT_ERRORS_ENABLED")
    PERSONAL_DOCUMENT_ERRORS_DSN = os.getenv("PERSONAL_DOCUMENT_ERRORS_DSN", "")
    PERSONAL_DOCUMENT_ERRORS_BASE_URL = os.getenv("PERSONAL_DOCUMENT_ERRORS_BASE_URL", "")
    PERSONAL_DOCUMENT_ERRORS_COMPANY_ID = int(os.getenv("PERSONAL_DOCUMENT_ERRORS_COMPANY_ID") or "0")
    PERSONAL_DOCUMENT_ERRORS_CONNECT_TIMEOUT = int(os.getenv("PERSONAL_DOCUMENT_ERRORS_CONNECT_TIMEOUT", "3"))
    PERSONAL_DOCUMENT_ERRORS_STATEMENT_TIMEOUT_MS = int(
        os.getenv("PERSONAL_DOCUMENT_ERRORS_STATEMENT_TIMEOUT_MS", "5000")
    )
    PERSONAL_DOCUMENT_ERRORS_LOCK_TIMEOUT_MS = int(os.getenv("PERSONAL_DOCUMENT_ERRORS_LOCK_TIMEOUT_MS", "1000"))

    PASSWORD_MIN_LENGTH = int(os.getenv("PASSWORD_MIN_LENGTH", "10"))
    PASSWORD_REQUIRE_UPPER = _env_bool("PASSWORD_REQUIRE_UPPER", True)
    PASSWORD_REQUIRE_LOWER = _env_bool("PASSWORD_REQUIRE_LOWER", True)
    PASSWORD_REQUIRE_DIGIT = _env_bool("PASSWORD_REQUIRE_DIGIT", True)
    PASSWORD_REQUIRE_SPECIAL = _env_bool("PASSWORD_REQUIRE_SPECIAL", False)

    LDAP_ENABLED = _env_bool("LDAP_ENABLED", False)
    LDAP_URI = os.getenv("LDAP_URI", "")
    LDAP_BIND_DN = os.getenv("LDAP_BIND_DN", "")
    LDAP_BIND_PASSWORD = os.getenv("LDAP_BIND_PASSWORD", "")
    LDAP_USER_BASE_DN = os.getenv("LDAP_USER_BASE_DN", "")
    LDAP_USER_FILTER = os.getenv("LDAP_USER_FILTER", "(sAMAccountName={username})")
    LDAP_USE_TLS = _env_bool("LDAP_USE_TLS", False)
    LDAP_TLS_CA_FILE = os.getenv("LDAP_TLS_CA_FILE", "")
    LDAP_ATTR_USERNAME = os.getenv("LDAP_ATTR_USERNAME", "sAMAccountName")
    LDAP_ATTR_FULL_NAME = os.getenv("LDAP_ATTR_FULL_NAME", "displayName")
    LDAP_DEFAULT_ROLE = os.getenv("LDAP_DEFAULT_ROLE", "viewer")
    LDAP_LOCAL_ADMIN_USERNAME = os.getenv("LDAP_LOCAL_ADMIN_USERNAME", "admin")

    SSO_ENABLED = _env_bool("SSO_ENABLED")
    ESASSO_ISSUER = os.getenv("ESASSO_ISSUER", "").strip()
    ESASSO_CLIENT_ID = os.getenv("ESASSO_CLIENT_ID", "")
    ESASSO_CLIENT_SECRET = os.getenv("ESASSO_CLIENT_SECRET", "")
    APP_BASE_URL = os.getenv("APP_BASE_URL", "").rstrip("/")
    ESASSO_SCOPE = os.getenv("ESASSO_SCOPE", "openid profile roles")
    ESASSO_USERNAME_CLAIM = os.getenv("ESASSO_USERNAME_CLAIM", "preferred_username")
    ESASSO_ROLES_CLAIM = os.getenv("ESASSO_ROLES_CLAIM", "role")
    ESASSO_REQUIRED_ROLE = os.getenv("ESASSO_REQUIRED_ROLE", "")
    ESASSO_INSECURE_TLS = os.getenv("ESASSO_INSECURE_TLS", "0").lower() in {"1", "true"}
    ESASSO_CA_FILE = os.getenv("ESASSO_CA_FILE", "")
    ESASSO_TIMEOUT = float(os.getenv("ESASSO_TIMEOUT", "10"))
    SSO_COMPANY_ID = int(os.getenv("SSO_COMPANY_ID", "1"))
    SSO_LOCAL_ADMIN_USERNAME = os.getenv("SSO_LOCAL_ADMIN_USERNAME", LDAP_LOCAL_ADMIN_USERNAME)

    LOGIN_RATE_LIMIT = os.getenv("LOGIN_RATE_LIMIT", "10 per minute")
    NOTIFICATION_MAX_ATTEMPTS = int(os.getenv("NOTIFICATION_MAX_ATTEMPTS", "10"))
    NOTIFICATION_BATCH_SIZE = int(os.getenv("NOTIFICATION_BATCH_SIZE", "100"))
    ADMIN_DEFAULT_PASSWORD = os.getenv("ADMIN_DEFAULT_PASSWORD", "")


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"


class TestingConfig(BaseConfig):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    LDAP_ENABLED = False
    SSO_ENABLED = False
    RATELIMIT_ENABLED = False
    ADMIN_DEFAULT_PASSWORD = "test-seed-password"


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
