from django.apps import AppConfig


class LaccisConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.laccis'
    label = 'laccis'

    def ready(self):
        from apps.laccis.services.extraction_queue import start_recovery_worker

        start_recovery_worker()
