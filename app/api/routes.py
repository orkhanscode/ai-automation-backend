import logging
from datetime import datetime
from secrets import compare_digest
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from app.config import get_settings
from app.core.events import EventConflict, record_event, reset_failed
from app.database.models import Event
from app.database.session import SessionLocal
from app.worker.tasks import process_event
from app.workflows import WORKFLOWS

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
logger = logging.getLogger(__name__)


def authenticate(key: Annotated[str | None, Depends(api_key_header)]):
    expected = get_settings().api_key.get_secret_value()
    if key is None or not compare_digest(key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid API key")


router = APIRouter(dependencies=[Depends(authenticate)])


class EventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    external_id: str = Field(min_length=1, max_length=200)
    payload: dict


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workflow: str
    source: str
    external_id: str
    payload: dict
    status: str
    attempts: int
    error: str | None
    result: dict
    created_at: datetime
    updated_at: datetime


class Accepted(BaseModel):
    event_id: str
    queued: bool
    status_url: str


def enqueue(event: Event) -> Accepted:
    queued = False
    if event.status == "pending":
        try:
            process_event.delay(event.id)
            queued = True
        except Exception:
            # The event is durable. Beat will pick it up when the broker recovers.
            logger.warning("event=%s publish failed; awaiting pending-event dispatch", event.id)
    return Accepted(event_id=event.id, queued=queued, status_url=f"/events/{event.id}")


@router.get("/workflows")
def workflows():
    return [
        {
            "name": workflow.name,
            "description": workflow.description,
            "nodes": [node.name for node in workflow.nodes],
            "schedule_utc": workflow.schedule,
            "input_schema": workflow.event_schema.model_json_schema(),
        }
        for workflow in WORKFLOWS.values()
    ]


@router.post("/webhooks/{workflow_name}", status_code=202, response_model=Accepted)
def webhook(workflow_name: str, body: EventInput):
    if workflow_name not in WORKFLOWS:
        raise HTTPException(status_code=404, detail="Unknown workflow")
    try:
        event = record_event(workflow_name, body.source, body.external_id, body.payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_context=False)) from None
    except EventConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return enqueue(event)


@router.get("/events", response_model=list[EventView])
def events(
    status: Literal["pending", "running", "retrying", "done", "failed"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    with SessionLocal() as session:
        query = select(Event).order_by(Event.created_at.desc()).limit(limit)
        if status is not None:
            query = query.where(Event.status == status)
        return list(session.scalars(query))


@router.get("/events/{event_id}", response_model=EventView)
def event_detail(event_id: str):
    with SessionLocal() as session:
        event = session.get(Event, event_id)
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return event


@router.post("/events/{event_id}/retry", status_code=202, response_model=Accepted)
def retry_event(event_id: str):
    if not reset_failed(event_id):
        raise HTTPException(status_code=409, detail="Only failed events can be retried")
    with SessionLocal() as session:
        return enqueue(session.get(Event, event_id))
