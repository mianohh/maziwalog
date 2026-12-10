from django.conf import settings
from django.db import migrations

## The domain the app moved to. 0002 seeded the old Render hostname, and
## every allauth link (password reset, Google OAuth redirect) is built from
## Site.domain — so the row must follow the move.
OLD_DOMAIN = "maziwalog.onrender.com"
NEW_DOMAIN = "maziwalog.tech"
NAME = "MaziwaLog"


def update_site_domain(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    desired_id = getattr(settings, "SITE_ID", 1)

    Site.objects.update_or_create(
        pk=desired_id,
        defaults={"domain": NEW_DOMAIN, "name": NAME},
    )
    ## Any extra rows still parked on the old hostname follow along; the
    ## unique constraint on domain makes a collision impossible here because
    ## the SITE_ID row was just moved off OLD_DOMAIN.
    Site.objects.filter(domain=OLD_DOMAIN).update(domain=NEW_DOMAIN, name=NAME)


def revert(apps, schema_editor):
    Site = apps.get_model("sites", "Site")
    Site.objects.filter(domain=NEW_DOMAIN).update(domain=OLD_DOMAIN)


class Migration(migrations.Migration):
    dependencies = [
        ("myapp", "0008_alter_membership_role"),
        ("sites", "0002_alter_domain_unique"),
    ]

    operations = [
        migrations.RunPython(update_site_domain, revert),
    ]
