from django.apps import AppConfig


class MyappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myapp"
    verbose_name = "MaziwaLog"

    def ready(self):
        self._ensure_sites()

    @staticmethod
    def _ensure_sites():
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

                provider = getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get(
                    "google", {}
                ).get("APP", {})
                apps = list(SocialApp.objects.filter(provider="google").order_by("id"))
                if not apps:
                    app = SocialApp.objects.create(
                        provider="google",
                        name="Google",
                        client_id=provider.get("client_id") or "unset",
                        secret=provider.get("secret") or "unset",
                        key="",
                    )
                else:
                    app = apps[0]
                    app.client_id = provider.get("client_id") or app.client_id
                    app.secret = provider.get("secret") or app.secret
                    app.save(update_fields=["client_id", "secret"])
                    # Drop duplicates — allauth cannot resolve more than one.
                    for extra in apps[1:]:
                        extra.sites.clear()
                        extra.delete()
                app.sites.add(Site.objects.get(pk=site_id))
        except Exception:
            # DB may be unreachable during early boot; migrations still handle it.
            pass
