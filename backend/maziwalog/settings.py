# Django settings for the MaziwaLog project.

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load local secrets (.env is git-ignored, see .env.example for the template).
# load_dotenv never overwrites variables that already exist in the environment,
# so Render's env vars always win over a committed .env file.
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# Production is opt-in per environment, not per deployment: DEBUG defaults to
# False so a missing variable can never expose stack traces or the debug page
# on Render. Local development turns it on through .env (see .env.example).
DEBUG = env_bool("DEBUG", False)

_SECRET_KEY = os.getenv("SECRET_KEY", "")
if not _SECRET_KEY:
    if DEBUG:
        # Development-only fallback; production refuses to boot without a key.
        _SECRET_KEY = "django-insecure-dev-only-key-change-me-before-production-000000000000"
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY is not set. Generate one with "
            "`python -c \"from django.core.management.utils import get_random_secret_key;"
            "print(get_random_secret_key())\"` and export it (Render sets it for you)."
        )
elif not DEBUG and _SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured(
        "SECRET_KEY still holds the development placeholder. Replace it before "
        "running with DEBUG=false."
    )
SECRET_KEY = _SECRET_KEY

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]
if not DEBUG and not ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS must list the live domain when DEBUG=false.")


def split_env(name: str, default: str = "") -> list[str]:
    return [part.strip() for part in os.getenv(name, default).split(",") if part.strip()]


# CORS / CSRF for the React SPA (origin is the static Render site).
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "").rstrip("/")
CORS_ALLOWED_ORIGINS = split_env("CORS_ALLOWED_ORIGINS") or (
    [FRONTEND_ORIGIN] if FRONTEND_ORIGIN else ["http://localhost:5173", "http://127.0.0.1:5173"]
)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "origin",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "x-cooler-id",
]
CSRF_TRUSTED_ORIGINS = split_env("CSRF_TRUSTED_ORIGINS") or (
    [FRONTEND_ORIGIN] if FRONTEND_ORIGIN else []
)

# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # Third-party packages
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    # MaziwaLog domain application
    "myapp",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    # ActiveCoolerMiddleware resolves the tenant workspace per request
    "myapp.middleware.ActiveCoolerMiddleware",
]

ROOT_URLCONF = "maziwalog.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # The product UI is the React SPA; templates are limited to Django
        # admin, allauth and the DRF browsable API.
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "maziwalog.wsgi.application"


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases
# TiDB Cloud (MySQL-compatible) driven by TIDB_* environment variables.
# Set DB_ENGINE=sqlite in .env to run against a local db.sqlite3 instead.

if os.getenv("DB_ENGINE", "tidb") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    _tidb_host = os.getenv("TIDB_HOST", "").strip()
    if not _tidb_host:
        # Fail fast instead of booting a service whose connection string is
        # half-configured (an empty NAME produces a cryptic error mid-request).
        raise ImproperlyConfigured(
            "TIDB_HOST is not set. Configure the TiDB connection in the "
            "environment, or set DB_ENGINE=sqlite for local development."
        )
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("TIDB_NAME", os.getenv("TIDB_DB", "")),
            "USER": os.getenv("TIDB_USER", ""),
            "PASSWORD": os.getenv("TIDB_PASSWORD", ""),
            "HOST": _tidb_host,
            "PORT": os.getenv("TIDB_PORT", "4000"),
            "CONN_MAX_AGE": 60,
            # Reuse the pool across requests instead of letting gunicorn hold
            # connections that a restarted TiDB cluster has already dropped.
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                "ssl": {
                    "ca": os.getenv("TIDB_SSL_CA_CERT", "/etc/ssl/certs/ca-certificates.crt"),
                },
                "charset": "utf8mb4",
            },
        }
    }


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Africa/Nairobi"  # Kenyan dairy co-ops operate on EAT

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# No STATICFILES_DIRS: the product UI is the React SPA, so the only assets
# collectstatic serves are Django admin's own.

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# MaziwaLog domain settings
# ---------------------------------------------------------------------------

# Unified Email + Google OAuth 2.0 authentication.
AUTH_USER_MODEL = "myapp.User"

SITE_ID = int(os.getenv("SITE_ID", "1"))

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_EMAIL_VERIFICATION = "optional"
ACCOUNT_SIGNUP_FORM_CLASS = "myapp.forms.MaziwaSignupForm"
ACCOUNT_LOGOUT_ON_GET = False

# Session management: a login stays valid while the user is active and expires
# after SESSION_COOKIE_AGE_DAYS of inactivity (the window slides on every
# request). The login form's "Remember me" checkbox is honoured: checked = the
# full period below, unchecked = a SHORT_SESSION_MINUTES sliding session that
# survives closing the browser for that long (see MaziwaLoginForm).
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE_DAYS", 7) * 24 * 60 * 60
SHORT_SESSION_SECONDS = env_int("SESSION_SHORT_MINUTES", 30) * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
ACCOUNT_SESSION_REMEMBER = None
ACCOUNT_FORMS = {"login": "myapp.forms.MaziwaLoginForm"}

SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"

_SPA = FRONTEND_ORIGIN or "http://localhost:5173"
LOGIN_REDIRECT_URL = _SPA
LOGOUT_REDIRECT_URL = _SPA
ACCOUNT_LOGOUT_REDIRECT_URL = _SPA

# Production TLS / cookie hardening (Render terminates TLS).
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # Render serves HTTPS only, so tell browsers to upgrade for an hour by
    # default (raise via SECURE_HSTS_SECONDS once the domain is confirmed).
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": os.getenv("GOOGLE_CLIENT_ID", ""),
            "secret": os.getenv("GOOGLE_CLIENT_SECRET", ""),
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
    }
}

# DRF endpoints authenticated by session or API token.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    # Auth endpoints are anonymous, so they are the only ones an attacker can
    # hammer without a token; they opt into ScopedRateThrottle with these
    # scopes. Business endpoints stay unthrottled so STK status polling is
    # never cut off mid-payment.
    "DEFAULT_THROTTLE_RATES": {
        "auth": "30/min",
        "auth-strict": "10/min",
    },
}

# OAuth token cache for Daraja (3,400-second TTL).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "maziwalog",
    }
}

# Logging: everything to stdout so Render's log stream is the single place to
# look. Without an explicit config Django's default handlers can swallow
# request-time exceptions, which is exactly what you do not want in production.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("LOG_LEVEL", "INFO"),
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
        # Per-statement SQL is noise in production; flip DB_LOG_LEVEL=DEBUG
        # when investigating a slow query.
        "django.db.backends": {
            "handlers": ["console"],
            "level": os.getenv("DB_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
    },
}


# Safaricom Daraja 2.0 configuration.
DARAJA_ENV = os.getenv("DARAJA_ENV", "sandbox")
DARAJA_CONSUMER_KEY = os.getenv("DARAJA_CONSUMER_KEY", "")
DARAJA_CONSUMER_SECRET = os.getenv("DARAJA_CONSUMER_SECRET", "")
DARAJA_SHORTCODE = os.getenv("DARAJA_SHORTCODE", "174379")
DARAJA_PASSKEY = os.getenv(
    "DARAJA_PASSKEY",
    "bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919",
)
DARAJA_CALLBACK_URL = os.getenv(
    "DARAJA_CALLBACK_URL",
    "http://127.0.0.1:8000/payments/daraja/callback/",
)
# Optional shared secret appended to the callback URL as ?secret=… . The
# webhook is csrf_exempt by necessity, so when this is set an unauthenticated
# POST cannot fake a successful payment and write down a farmer's store debt.
DARAJA_CALLBACK_SECRET = os.getenv("DARAJA_CALLBACK_SECRET", "")

# Email: console in development; SMTP when EMAIL_HOST is configured (Render).
# Without a host, falling back to console keeps password-reset links visible
# in the service logs instead of silently disappearing into a broken SMTP
# handshake (the reset endpoint sends with fail_silently=True).
if os.getenv("EMAIL_BACKEND"):
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND")
elif os.getenv("EMAIL_HOST", "").strip():
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "MaziwaLog <noreply@maziwalog.co.ke>")
