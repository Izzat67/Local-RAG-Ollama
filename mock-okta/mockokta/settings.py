"""Settings for the DEV ONLY mock Okta server."""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
VAR_DIR = BASE_DIR / "var"
VAR_DIR.mkdir(exist_ok=True)
load_dotenv(BASE_DIR / ".env")


def env_list(name, default):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def secret_key():
    path = VAR_DIR / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(50))
    return path.read_text()


OKTA_ISSUER = os.getenv("OKTA_ISSUER", "http://localhost:9000/oauth2/default").rstrip("/")
OKTA_CLIENT_ID = os.getenv("OKTA_CLIENT_ID", "local-rag-spa")
OKTA_AUDIENCE = os.getenv("OKTA_AUDIENCE", "api://default")
OKTA_REDIRECT_URIS = env_list("OKTA_REDIRECT_URIS", "http://localhost:5173/callback")
OKTA_POST_LOGOUT_REDIRECT_URIS = env_list("OKTA_POST_LOGOUT_REDIRECT_URIS", "http://localhost:5173/")
DEV_PASSWORD = os.getenv("MOCK_OKTA_DEV_PASSWORD", "")

SECRET_KEY = secret_key()
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.sessions",
    "corsheaders",
    "oidc",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "mockokta.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {
    "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": VAR_DIR / "db.sqlite3"}
}
USE_TZ = True

# Cookies are shared across localhost ports, so these names must not collide
# with the backend's.
SESSION_COOKIE_NAME = "mock_okta_sid"
CSRF_COOKIE_NAME = "mock_okta_csrf"
SESSION_COOKIE_AGE = 8 * 60 * 60

# Real Okta calls these "Trusted Origins".
CORS_ALLOWED_ORIGINS = env_list("OKTA_TRUSTED_ORIGINS", "http://localhost:5173")
