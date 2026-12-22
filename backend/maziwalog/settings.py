"""Django settings for MaziwaLog."""

import hashlib
import os
import tempfile
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

## load_dotenv never overwrites exported variables, so Render always wins
## over a committed .env.
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


DEBUG = env_bool("DEBUG", False)

_SECRET_KEY = os.getenv("SECRET_KEY", "")
if not _SECRET_KEY:
    if DEBUG:
        ## Development-only fallback; production refuses to boot without a key.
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

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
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
    "myapp.middleware.ActiveCoolerMiddleware",
]

ROOT_URLCONF = "maziwalog.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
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


## MySQL only. The ORM runs against TiDB Cloud (MySQL-compatible) over the
## TIDB_* connection string - there is no SQLite fallback, so a missing or
## misconfigured connection fails fast at boot instead of quietly writing to
## a throwaway local file.
_tidb_host = os.getenv("TIDB_HOST", "").strip()
if not _tidb_host:
    raise ImproperlyConfigured(
        "TIDB_HOST is not set. MaziwaLog is MySQL-only: configure the TiDB "
        "connection (TIDB_HOST / TIDB_PORT / TIDB_NAME / TIDB_USER / "
        "TIDB_PASSWORD) in the environment."
    )


def _tidb_ca_file() -> str:
    """
    CA bundle path for the TiDB TLS connection.

    ``TIDB_SSL_CA_CERT`` is a filesystem path in local ``.env`` files, but on
    Render it is dashboard-managed and may hold a path from another machine,
    a blank value, or raw PEM text. Accept all three shapes; anything
    unusable falls back to the bundled ISRG Root X1 - the root the TiDB
    Cloud gateway certificate chains to - so a stale env value can never
    fail a deploy at the database connection.
    """
    raw = os.getenv("TIDB_SSL_CA_CERT", "").strip()
    if raw and os.path.isfile(raw):
        return raw
    if "BEGIN CERTIFICATE" in raw:
        ## mysqlclient needs a path, so persist PEM pasted into the env
        ## under /tmp, named by content (atomic replace: gunicorn workers
        ## resolve this concurrently at boot).
        pem = Path(tempfile.gettempdir()) / (
            "maziwalog-tidb-ca-" + hashlib.sha256(raw.encode()).hexdigest()[:16] + ".pem"
        )
        if not pem.is_file():
            tmp = pem.with_name(f"{pem.name}.{os.getpid()}")
            tmp.write_text(raw + ("" if raw.endswith("\n") else "\n"))
            os.replace(tmp, pem)
        return str(pem)
    return str(BASE_DIR / "certs" / "isrgrootx1.pem")
def _tidb_ssl_options() -> dict:
    """
    TLS options for the MySQL connection.

    Production TiDB always connects over TLS (``DB_SSL`` defaults to on). CI
    and a plain local MySQL have no certificate to present, so they export
    ``DB_SSL=false``; without that switch the bundled CA would make an
    unencrypted test server refuse the connection outright.
    """
    if not env_bool("DB_SSL", True):
        return {}
    return {"ssl": {"ca": _tidb_ca_file()}}


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("TIDB_NAME", os.getenv("TIDB_DB", "")),
        "USER": os.getenv("TIDB_USER", ""),
        "PASSWORD": os.getenv("TIDB_PASSWORD", ""),
        "HOST": _tidb_host,
        "PORT": os.getenv("TIDB_PORT", "4000"),
        "CONN_MAX_AGE": 60,
        ## Discards connections a restarted cluster has already dropped.
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            **_tidb_ssl_options(),
            "charset": "utf8mb4",
        },
    }
}

## TiDB speaks the MySQL protocol, and MySQL has no CHECK constraint: Django
## reports every CheckConstraint we declare as W027 and then skips the DDL.
## The constraints stay in the schema because they are correct for SQLite and
## Postgres and they document what a row may hold; on TiDB the same rules are
## enforced where requests land (serializers + services.py), so the warning is
## expected rather than a bug we forgot about.
SILENCED_SYSTEM_CHECKS = ["models.W027"]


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


LANGUAGE_CODE = "en-us"

TIME_ZONE = "Africa/Nairobi"  ## East African Time

USE_I18N = True

USE_TZ = True


STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
## No STATICFILES_DIRS: the SPA ships its own bundle, so only Django admin's
## assets are collected.

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


## MaziwaLog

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
## Google OAuth hands back to the SPA root with a handoff flag: static hosting
## has no file at /setup, so the browser would 404 there. Landing.jsx reads the
## flag and finishes the route client-side.
_SPA_HANDOFF = f"{_SPA.rstrip('/')}/?handoff=google"
LOGIN_REDIRECT_URL = _SPA_HANDOFF
## New signups resolve through this rather than LOGIN_REDIRECT_URL.
ACCOUNT_SIGNUP_REDIRECT_URL = _SPA_HANDOFF
LOGOUT_REDIRECT_URL = _SPA
ACCOUNT_LOGOUT_REDIRECT_URL = _SPA

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    ## Lax withholds the cookie from the SPA's cross-origin call to
    ## /api/v1/auth/session-token/, which would leave Google sign-ins logged
    ## out. SameSite=None is only accepted over HTTPS.
    SESSION_COOKIE_SAMESITE = "None"
    CSRF_COOKIE_SAMESITE = "None"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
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
    ## Only the anonymous auth endpoints are throttled by default; STK status
    ## polling must never be cut off mid-payment. ``stk-push`` is scoped to
    ## the caller (see StkPush): each call fires a live PIN prompt at a phone
    ## number the caller supplies, so it needs a bound.
    "DEFAULT_THROTTLE_RATES": {
        "auth": "30/min",
        "auth-strict": "10/min",
        "stk-push": "30/min",
    },
}

## One cache for every gunicorn worker: LocMem is per-process, which would
## split the Daraja OAuth token, the STK poll cooldown and DRF's auth
## throttles across workers (each worker keeping its own copy). The database
## backend shares TiDB (no extra service) and needs the cache table, which
## render.yaml's buildCommand creates via `manage.py createcachetable`.
## Set CACHE_BACKEND=locmem for a single-process dev server.
CACHES = {
    "default": {
        "BACKEND": os.getenv(
            "CACHE_BACKEND", "django.core.cache.backends.locmem.LocMemCache"
        ),
        "LOCATION": os.getenv("CACHE_LOCATION", "django_cache"),
    }
}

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
        "django.db.backends": {
            "handlers": ["console"],
            "level": os.getenv("DB_LOG_LEVEL", "WARNING"),
            "propagate": False,
        },
    },
}


## Safaricom Daraja 2.0
##
## "production" is the go-live gateway (api.safaricom.co.ke); "sandbox" is the
## test gateway. DarajaClient refuses to run production against Safaricom's
## test shortcode, so a half-configured deployment fails loudly instead of
## silently dropping every payment.
DARAJA_ENV = os.getenv("DARAJA_ENV", "production").strip().lower()
DARAJA_CONSUMER_KEY = os.getenv("DARAJA_CONSUMER_KEY", "")
DARAJA_CONSUMER_SECRET = os.getenv("DARAJA_CONSUMER_SECRET", "")
DARAJA_SHORTCODE = os.getenv("DARAJA_SHORTCODE", "")
DARAJA_PASSKEY = os.getenv("DARAJA_PASSKEY", "")
## Callback the *backend* receives, not the SPA: Daraja POSTs here directly.
DARAJA_CALLBACK_URL = os.getenv(
    "DARAJA_CALLBACK_URL",
    "http://127.0.0.1:8000/payments/daraja/callback/",
)
## The webhook is csrf_exempt by necessity; this secret stops an unauthenticated
## POST from faking a successful payment. DarajaClient appends it to the
## callback URL on every STK push, and the endpoint *requires* it - with no
## secret configured the webhook rejects everything (fail closed).
DARAJA_CALLBACK_SECRET = os.getenv("DARAJA_CALLBACK_SECRET", "")

## No EMAIL_HOST prints mail to the logs instead of losing it to a broken
## SMTP handshake (the reset endpoint sends with fail_silently=True).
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
