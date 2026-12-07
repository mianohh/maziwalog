from django.db import migrations


def drop_db_social_apps(apps, schema_editor):
    """
    allauth merges SocialApp rows with settings.SOCIALACCOUNT_PROVIDERS[…]['APP'].
    Two sources => MultipleObjectsReturned. Keep settings as the only source.
    """
    SocialApp = apps.get_model("socialaccount", "SocialApp")
    for app in SocialApp.objects.all():
        app.sites.clear()
        app.delete()


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0004_dedupe_google_socialapp"),
    ]

    operations = [
        migrations.RunPython(drop_db_social_apps, noop),
    ]
