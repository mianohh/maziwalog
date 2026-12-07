from django.conf import settings
from django.db import migrations


def seed_google_app(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    SocialApp = apps.get_model("socialaccount", "SocialApp")

    desired_id = getattr(settings, "SITE_ID", 1)
    site = Site.objects.filter(pk=desired_id).first()
    if site is None:
        site = Site.objects.create(pk=desired_id, domain="maziwalog.onrender.com", name="MaziwaLog")

    provider = getattr(settings, "SOCIALACCOUNT_PROVIDERS", {}).get("google", {}).get("APP", {})
    client_id = provider.get("client_id") or "unset-google-client-id"
    secret = provider.get("secret") or "unset-google-client-secret"

    app = SocialApp.objects.filter(provider="google").first()
    if app is None:
        app = SocialApp.objects.create(
            provider="google",
            name="Google",
            client_id=client_id,
            secret=secret,
            key="",
        )
    else:
        app.client_id = client_id
        app.secret = secret
        app.name = "Google"
        app.save(update_fields=["client_id", "secret", "name"])
    app.sites.add(site)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0002_seed_site"),
        ("socialaccount", "0001_initial"),
        ("sites", "0002_alter_domain_unique"),
    ]

    operations = [
        migrations.RunPython(seed_google_app, noop),
    ]
