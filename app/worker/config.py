from celery import Celery
from celery.schedules import crontab

from app.config import get_settings
from app.observability import setup_observability
from app.workflows import WORKFLOWS

setup_observability()
celery_app = Celery("automation", broker=get_settings().redis_url, include=["app.worker.tasks"])
celery_app.conf.update(
    timezone="UTC",
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_default_queue="automation",
    worker_prefetch_multiplier=1,
    worker_hijack_root_logger=False,
    broker_connection_retry_on_startup=True,
    # Fail API submission quickly; pending ledger rows remain recoverable by Beat.
    task_publish_retry=False,
    broker_connection_timeout=2,
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 2},
    beat_schedule={
        "dispatch-pending": {"task": "automation.dispatch_pending", "schedule": 30.0},
        **{
            name: {
                "task": "automation.scheduled_event",
                "schedule": crontab.from_string(workflow.schedule),
                "args": [name],
            }
            for name, workflow in WORKFLOWS.items()
            if workflow.schedule
        },
    },
)
