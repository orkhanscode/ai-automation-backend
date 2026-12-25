from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.database.models import Event
from app.database.session import SessionLocal
from app.workflows import WORKFLOWS


class EventConflict(Exception):
    pass


def record_event(workflow: str, source: str, external_id: str, payload: dict) -> Event:
    # Validate before persistence; preserve the original JSON payload for inspection/replay.
    WORKFLOWS[workflow].event_schema.model_validate(payload)
    with SessionLocal() as session:
        event = Event(workflow=workflow, source=source, external_id=external_id, payload=payload)
        session.add(event)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            event = session.scalar(
                select(Event).where(
                    Event.workflow == workflow,
                    Event.source == source,
                    Event.external_id == external_id,
                )
            )
            if event is None:
                raise
            if event.payload != payload:
                raise EventConflict("Event ID already exists with a different payload") from None
        return event


def reset_failed(event_id: str) -> bool:
    with SessionLocal.begin() as session:
        result = session.execute(
            update(Event)
            .where(Event.id == event_id, Event.status == "failed")
            .values(status="pending", error=None)
        )
        return result.rowcount == 1
