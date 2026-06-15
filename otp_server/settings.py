"""
OTP Server Settings
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-dev-key-change-in-production")

DEBUG = os.environ.get("DEBUG", "True") == "True"

ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "rest_framework_simplejwt",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "phonenumber_field",
    "drf_spectacular",
    # Internal
    "apps.accounts",
    "apps.otp",
    "apps.gateway",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "otp_server.urls"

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

WSGI_APPLICATION = "otp_server.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ─────────────────────────────────────────────────────────────
# REST Framework
# ─────────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "20/hour",
        "user": "100/hour",
        "otp_send": "5000/hour",       # custom scope for OTP sending
        "otp_verify": "10000/hour",    # custom scope for OTP verification
    },
}

# ─────────────────────────────────────────────────────────────
# JWT
# ─────────────────────────────────────────────────────────────
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# ─────────────────────────────────────────────────────────────
# Phone Number
# ─────────────────────────────────────────────────────────────
PHONENUMBER_DEFAULT_REGION = "IR"   # Iran default; override per-request via E.164

# ─────────────────────────────────────────────────────────────
# OTP Configuration
# ─────────────────────────────────────────────────────────────
OTP_CONFIG = {
    "LENGTH": int(os.environ.get("OTP_LENGTH", 6)),
    "EXPIRY_SECONDS": int(os.environ.get("OTP_EXPIRY_SECONDS", 120)),
    "MAX_ATTEMPTS": int(os.environ.get("OTP_MAX_ATTEMPTS", 3)),
    "COOLDOWN_SECONDS": int(os.environ.get("OTP_COOLDOWN_SECONDS", 60)),
}

# ─────────────────────────────────────────────────────────────
# SMS Gateway  (SELECTED_GATEWAY_NAME drives dispatch)
# ─────────────────────────────────────────────────────────────
SELECTED_GATEWAY_NAME = os.environ.get("SELECTED_GATEWAY_NAME", "fake")

GATEWAY = {
    # ── Real Kavenegar integration ──────────────────────────
    "kavenegar": {
        "backend": "apps.gateway.backends.kavenegar.KavenegarBackend",
        "params": {
            "api_token": os.environ.get("KAVENEGAR_API_TOKEN", ""),
            "template": "AssistelligentToken",
        },
    },
    # ── Fake / development SMS (logs to DB + console) ───────
    "fake": {
        "backend": "apps.gateway.backends.fake.FakeSMSBackend",
        "params": {
            "log_to_db": True,
            "log_to_console": True,
        },
    },
}

# ─────────────────────────────────────────────────────────────
# drf-spectacular (OpenAPI)
# ─────────────────────────────────────────────────────────────
SPECTACULAR_SETTINGS = {
    "TITLE": "OTP / 2FA Server",
    "DESCRIPTION": "Professional SMS-based OTP service with pluggable gateway backends.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# ─────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "apps.gateway": {"handlers": ["console"], "level": "DEBUG", "propagate": False},
        "apps.otp": {"handlers": ["console"], "level": "DEBUG", "propagate": False},
    },
}