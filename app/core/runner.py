import logging

from sqlalchemy import update

from app.core.workflow import Context
from app.database.models import Event
from app.database.session import SessionLocal
from app.observability import report_failure
from app.workflows import WORKFLOWS

logger = logging.getLogger(__name__)


class WorkflowFailed(Exception):
    pass


def execute(event_id: str, *, retry_allowed: bool = False) -> None:
    # Conditional UPDATE gives one worker ownership, even with duplicate queue messages.
    with SessionLocal.begin() as session:
        claimed = session.execute(
            update(Event)
            .where(Event.id == event_id, Event.status.in_(("pending", "retrying")))
            .values(status="running", attempts=Event.attempts + 1, error=None)
        )
        if claimed.rowcount != 1:
            return

    node_name = "validation"
    try:
        with SessionLocal() as session:
            event = session.get(Event, event_id)
            workflow = WORKFLOWS[event.workflow]
            payload = workflow.event_schema.model_validate(event.payload).model_dump(mode="json")
            results = dict(event.result)
        for node in workflow.nodes:
            if node.name in results:
                continue
            node_name = node.name
            logger.info("event=%s node=%s started", event_id, node_name)
            output = node.run(Context(event_id, payload, dict(results)))
            if not isinstance(output, dict):
                raise TypeError("Nodes must return a JSON-serializable dict")
            results = {**results, node.name: output}
            # A committed checkpoint lets retries skip completed nodes.
            with SessionLocal.begin() as session:
                session.execute(update(Event).where(Event.id == event_id).values(result=results))
        with SessionLocal.begin() as session:
            session.execute(update(Event).where(Event.id == event_id).values(status="done"))
    except Exception as exc:
        # Persist an error type, not arbitrary provider text that might contain secrets/PII.
        error = f"{node_name}: {type(exc).__name__}"
        logger.error("event=%s failure=%s", event_id, error)
        report_failure(event_id, node_name, type(exc).__name__)
        with SessionLocal.begin() as session:
            session.execute(
                update(Event)
                .where(Event.id == event_id)
                .values(status="retrying" if retry_allowed else "failed", error=error)
            )
        raise WorkflowFailed(error) from None
