from django.apps import AppConfig


class ApiAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'api_app'

    def ready(self):
        from api_app.scheduler.sched_engine import start_scheduler_if_needed
        start_scheduler_if_needed()
