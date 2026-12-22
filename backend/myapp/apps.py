from django.apps import AppConfig


class MyappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myapp"
    verbose_name = "MaziwaLog"

    def ready(self):
        ## Signal receivers only - never query the database here.
        from . import signals  # noqa: F401
