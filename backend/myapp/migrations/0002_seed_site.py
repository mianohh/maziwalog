from django.conf import settings
from django.db import migrations


def ensure_sites(apps, schema_editor):
    """allauth/Sites requires the row matching settings.SITE_ID to exist."""
    Site = apps.get_model("sites", "Site")
    desired_id = getattr(settings, "SITE_ID", 1)
    domain = "maziwalog.onrender.com"
    name = "MaziwaLog"

    Site.objects.update_or_create(
        pk=1,
        defaults={
            "domain": domain if desired_id == 1 else "localhost:8000",
            "name": name,
        },
    )
    if desired_id != 1:
        Site.objects.update_or_create(
            pk=desired_id, defaults={"domain": domain, "name": name}
        )

    # Google OAuth via allauth: SocialApp must exist for the current site.
    SocialApp = apps.get_model("socialaccount", "SocialApp")
    client_id = getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get("google", {}).get(
        "APP", {}
    ).get("client_id", "") or "unset-google-client-id"
    secret = getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get("google", {}).get(
        "APP", {}
    ).get("secret", "") or "unset-google-client-secret"

    app, _ = SocialApp.objects.get_or_create(
        provider="google",
        defaults={
            "name": "Google",
            "client_id": client_id,
            "secret": secret,
            "key": "",
        },
    )
    if not app.client_id or app.client_id == "unset-google-client-id":
        app.client_id = client_id
        app.secret = secret
        app.save(update_fields=["client_id", "secret"])
    current_site = Site.objects.get(pk=desired_id)
    app.sites.add(current_site)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0001_initial"),
        ("sites", "0002_alter_domain_unique"),
        ("socialaccount", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(ensure_sites, noop),
    ]
