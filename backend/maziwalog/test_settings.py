"""
Settings for ``manage.py test``.

Importing the real settings would point the suite at TiDB (and, with DEBUG
off, refuse to start without a SECRET_KEY). Everything the suite needs is
pinned here *before* the base settings module reads the environment, so a
developer's `.env` can never steer tests at a live database.

    python manage.py test --settings=maziwalog.test_settings
"""

import os

os.environ.setdefault("DB_ENGINE", "sqlite")
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-not-for-production-use")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")

from .settings import *  # noqa: F401,F403,E402

# Test requests are plain http:// and must not be bounced to https.
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0

# In-memory mailbox so password-reset assertions can read the sent mail.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Fast password hashing — these tests never measure hash strength.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
