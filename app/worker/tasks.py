from datetime import UTC, datetime

from sqlalchemy import select

from app.core.events import record_event
from app.core.runner import WorkflowFailed, execute
from app.database.models import Event
from app.database.session import SessionLocal
from app.worker.config import celery_app
from app.workflows import WORKFLOWS


@celery_app.task(bind=True, name="automation.process_event", max_retries=3)
def process_event(self, event_id: str):
    try:
        execute(event_id, retry_allowed=self.request.retries < self.max_retries)
    except WorkflowFailed as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=min(10 * 2**self.request.retries, 60)) from None
        raise


@celery_app.task(name="automation.dispatch_pending")
def dispatch_pending():
    """Repair the DB-commit / broker-publish gap; duplicate delivery is safe to claim."""
    with SessionLocal() as session:
        ids = list(
            session.scalars(
                select(Event.id)
                .where(Event.status == "pending")
                .order_by(Event.created_at)
                .limit(100)
            )
        )
    for event_id in ids:
        process_event.delay(event_id)


@celery_app.task(name="automation.scheduled_event")
def scheduled_event(workflow_name: str):
    workflow = WORKFLOWS[workflow_name]
    if workflow.scheduled_payload is None:
        raise ValueError("Workflow has no scheduled payload")
    # One record per workflow per UTC minute, including duplicate scheduler deliveries.
    slot = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
    event = record_event(workflow_name, "beat", slot, workflow.scheduled_payload())
    process_event.delay(event.id)
