from django.apps import AppConfig


class MyappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myapp"
    verbose_name = "MaziwaLog"

    def ready(self):
        # Register signal receivers only. Seeding the Site/SocialApp rows used
        # to happen here, which queried (and wrote to) the database while
        # Django was still importing apps — every gunicorn worker and every
        # `manage.py collectstatic` paid for it, and a failed connection was
        # swallowed by a bare `except Exception`. Those rows are now owned by
        # migrations 0002-0005, which run exactly once and are visible.
        from . import signals  # noqa: F401
