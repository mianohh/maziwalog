from django.conf import settings
from django.db import migrations


def ensure_sites(apps, schema_editor):
    """allauth/Sites requires the row matching settings.SITE_ID to exist."""
    Site = apps.get_model("sites", "Site")
    desired_id = getattr(settings, "SITE_ID", 1)
    domain = "maziwalog.onrender.com"
    name = "MaziwaLog"

    # Always keep the default pk=1 healthy for local/dev.
    Site.objects.update_or_create(
        pk=1, defaults={"domain": domain if desired_id == 1 else "localhost:8000", "name": name}
    )
    if desired_id != 1:
        Site.objects.update_or_create(
            pk=desired_id, defaults={"domain": domain, "name": name}
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0001_initial"),
        ("sites", "0002_alter_domain_unique"),
    ]

    operations = [
        migrations.RunPython(ensure_sites, noop),
    ]
