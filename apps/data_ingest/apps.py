from django.apps import AppConfig


class DataIngestConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.data_ingest"
    verbose_name = "Data ingestion"