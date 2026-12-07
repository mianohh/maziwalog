from django.db import migrations


def dedupe_google_apps(apps, schema_editor):
    """allauth raises MultipleObjectsReturned if more than one Google app exists."""
    SocialApp = apps.get_model("socialaccount", "SocialApp")
    google_apps = list(SocialApp.objects.filter(provider="google").order_by("id"))
    if len(google_apps) <= 1:
        return
    keep = google_apps[0]
    for extra in google_apps[1:]:
        extra.sites.clear()
        extra.delete()


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0003_seed_google_socialapp"),
    ]

    operations = [
        migrations.RunPython(dedupe_google_apps, noop),
    ]
