"""Test-only settings.

Run with::

    python manage.py test myapp --settings=maziwalog.settings_test

Importing ``settings`` keeps every production rule in force - MySQL-only
persistence, the Daraja configuration guards, the session/cookie policy - so
the suite exercises the real configuration rather than a parallel one. This
module only relaxes the two things that make a suite slow or impossible:

* ``SECURE_SSL_REDIRECT`` - the Django test client speaks plain HTTP, so with
  ``DEBUG=false`` every assertion would observe a 301 instead of the response
  under test. Cookies drop their ``Secure``/``SameSite=None`` requirements
  for the same reason.
* Password hashing - PBKDF2 at production cost turns a suite that touches
  users into a long wait. MD5 is safe here: the database is a throwaway
  ``test_*`` schema that never leaves the machine.
"""

from .settings import *  # noqa: F403

## The test client is plain HTTP.
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_PROXY_SSL_HEADER = None

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

## The suite runs against whatever the environment points at (a local MySQL in
## CI, TiDB in dev); both are overridden here so a stray CACHE_BACKEND/EMAIL_*
## in the ambient .env cannot make tests talk to a real inbox or a shared
## cache table.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

## Throttles are per-process in LocMem; leaving them on would make a fast test
## client trip its own rate limits and fail for reasons unrelated to behaviour.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_CLASSES": [],
}
