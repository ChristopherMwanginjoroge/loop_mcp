"""
Django settings for the LOOP Demo Shop.

This is a demonstration ecommerce application showing LOOP payment integration.
Product: Laptop — KES 75,000

LOOP credentials loaded from environment only — never hardcoded.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "demo-secret-key-not-for-production")

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"

ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "shop",
    "loop_integration",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "django_shop.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

STATIC_URL = "/static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------ #
# LOOP Configuration — loaded from environment
# See docs/HUMAN_INPUT_REQUIRED.md
# ------------------------------------------------------------------ #
LOOP_CONSUMER_KEY = os.environ.get("LOOP_CONSUMER_KEY", "")
LOOP_CONSUMER_SECRET = os.environ.get("LOOP_CONSUMER_SECRET", "")
LOOP_MERCHANT_TILL = os.environ.get("LOOP_MERCHANT_TILL", "")
LOOP_TILL_SECRET_KEY = os.environ.get("LOOP_TILL_SECRET_KEY", "")
LOOP_ENVIRONMENT = os.environ.get("LOOP_ENVIRONMENT", "sandbox")
LOOP_API_BASE_URL = os.environ.get(
    "LOOP_API_BASE_URL", "https://sandbox.loop.co.ke/gateway"
)
LOOP_AUTH_URL = os.environ.get(
    "LOOP_AUTH_URL", "https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token"
)
LOOP_WEBHOOK_CALLBACK_URL = os.environ.get("LOOP_WEBHOOK_CALLBACK_URL", "")
