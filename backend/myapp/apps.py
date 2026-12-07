from django.apps import AppConfig


class MyappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myapp"
    verbose_name = "MaziwaLog"

    def ready(self):
        self._ensure_site()

    @staticmethod
    def _ensure_site():
        """Admin and allauth 500 if Site(SITE_ID) is missing — create it on boot."""
        from django.conf import settings
        from django.db import transaction

        try:
            from allauth.socialaccount.models import SocialApp
            from django.contrib.sites.models import Site
        except Exception:
            return

        try:
            with transaction.atomic():
                site_id = getattr(settings, "SITE_ID", 1)
                domain = "maziwalog.onrender.com"
                Site.objects.get_or_create(
                    pk=1,
                    defaults={
                        "domain": domain if site_id == 1 else "localhost:8000",
                        "name": "MaziwaLog",
                    },
                )
                if site_id != 1:
                    Site.objects.get_or_create(
                        pk=site_id, defaults={"domain": domain, "name": "MaziwaLog"}
                    )
                # Google credentials live in settings.SOCIALACCOUNT_PROVIDERS only.
                # A DB SocialApp would be a second app and break allauth.
                SocialApp.objects.all().delete()
        except Exception:
            pass
