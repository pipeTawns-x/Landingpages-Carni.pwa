from django.apps import AppConfig
from django.db.backends.signals import connection_created


class InventoryConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inventory"

    def ready(self):
        from inventory.search import teach_sqlite

        connection_created.connect(teach_sqlite, dispatch_uid="inventory.clean_text")
