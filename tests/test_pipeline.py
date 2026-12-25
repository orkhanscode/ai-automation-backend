from concurrent.futures import ThreadPoolExecutor
from threading import Event as ThreadEvent
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.events import record_event, reset_failed
from app.core.runner import WorkflowFailed, execute
from app.core.workflow import Node, Workflow
from app.database.models import Contact, Event
from app.main import app
from app.worker import tasks
from app.workflows import WORKFLOWS

HEADERS = {"X-API-Key": "test-key"}
LEAD = {
    "source": "website",
    "external_id": "lead-1",
    "payload": {"name": " Ada ", "email": "ada@example.com", "message": "Book a demo"},
}


def test_webhook_to_crm_and_digest(isolated_database, monkeypatch):
    monkeypatch.setattr(tasks.process_event, "delay", lambda event_id: execute(event_id))
    with TestClient(app) as client:
        response = client.post("/webhooks/lead_intake", json=LEAD, headers=HEADERS)
        assert response.status_code == 202
        detail = client.get(response.json()["status_url"], headers=HEADERS).json()
        assert detail["status"] == "done"
        assert detail["attempts"] == 1
        assert detail["payload"]["name"] == " Ada "  # Raw payload remains unchanged.
        assert detail["result"]["normalize"]["name"] == "Ada"
        assert detail["result"]["classify"] == {"category": "sales", "provider": "demo"}
        duplicate = client.post("/webhooks/lead_intake", json=LEAD, headers=HEADERS)
        assert duplicate.json()["event_id"] == detail["id"]
        assert (
            client.get(detail_url := response.json()["status_url"], headers=HEADERS).json()[
                "attempts"
            ]
            == 1
        )
        assert client.get(detail_url).status_code == 401
        assert client.get("/health").status_code == 200
    with isolated_database() as session:
        assert session.scalar(select(func.count()).select_from(Contact)) == 1
    digest = record_event("daily_digest", "test", "day-1", {})
    execute(digest.id)
    with isolated_database() as session:
        assert session.get(Event, digest.id).result["summarize"] == {
            "contacts": 1,
            "by_category": {"sales": 1},
        }


def test_validation_conflict_and_broker_outage(isolated_database, monkeypatch):
    publish = Mock(side_effect=ConnectionError("broker down"))
    monkeypatch.setattr(tasks.process_event, "delay", publish)
    with TestClient(app) as client:
        assert client.post("/webhooks/nope", json=LEAD, headers=HEADERS).status_code == 404
        invalid = {**LEAD, "payload": {**LEAD["payload"], "email": "bad"}}
        assert (
            client.post("/webhooks/lead_intake", json=invalid, headers=HEADERS).status_code == 422
        )
        response = client.post("/webhooks/lead_intake", json=LEAD, headers=HEADERS)
        assert response.status_code == 202 and response.json()["queued"] is False
        conflict = {**LEAD, "payload": {**LEAD["payload"], "name": "Grace"}}
        assert (
            client.post("/webhooks/lead_intake", json=conflict, headers=HEADERS).status_code == 409
        )
        event_id = response.json()["event_id"]
        assert client.post(f"/events/{event_id}/retry", headers=HEADERS).status_code == 409
    publish.side_effect = None
    tasks.dispatch_pending.run()
    assert publish.call_args.args == (event_id,)
    execute(event_id)
    with isolated_database() as session:
        assert session.get(Event, event_id).status == "done"


def test_failed_node_resumes_from_checkpoint(isolated_database, monkeypatch):
    from app.services import notifier

    notify = Mock(side_effect=TimeoutError("sensitive provider error"))
    monkeypatch.setattr(notifier, "notify", notify)
    event = record_event("lead_intake", "test", "retry-1", LEAD["payload"])
    with pytest.raises(WorkflowFailed):
        execute(event.id)
    with isolated_database() as session:
        failed = session.get(Event, event.id)
        assert failed.status == "failed"
        assert failed.error == "notify: TimeoutError"
        assert "save_contact" in failed.result
    notify.side_effect = None
    notify.return_value = {"sent": True}
    # Completed classification must not run again.
    monkeypatch.setattr("app.services.ai.classify", Mock(side_effect=AssertionError("reran")))
    with TestClient(app) as client:
        monkeypatch.setattr(tasks.process_event, "delay", lambda event_id: execute(event_id))
        assert client.post(f"/events/{event.id}/retry", headers=HEADERS).status_code == 202
    with isolated_database() as session:
        finished = session.get(Event, event.id)
        assert finished.status == "done" and finished.attempts == 2
        assert finished.result["notify"] == {"sent": True}
    assert not reset_failed(event.id)


def test_atomic_claim_prevents_parallel_execution(isolated_database, monkeypatch):
    entered, release = ThreadEvent(), ThreadEvent()
    calls = []

    class EmptyEvent(BaseModel):
        pass

    def blocking_node(ctx):
        calls.append(ctx.event_id)
        entered.set()
        assert release.wait(5)
        return {"ok": True}

    monkeypatch.setitem(
        WORKFLOWS,
        "concurrency",
        Workflow("concurrency", "test", EmptyEvent, (Node("blocking", blocking_node),)),
    )
    event = record_event("concurrency", "test", "one", {})
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(execute, event.id)
        try:
            assert entered.wait(5)
            pool.submit(execute, event.id).result(timeout=5)
        finally:
            release.set()
        first.result(timeout=5)
    assert calls == [event.id]


def test_worker_retries_then_stops(isolated_database, monkeypatch):
    from celery.exceptions import Retry

    monkeypatch.setattr("app.services.ai.classify", Mock(side_effect=TimeoutError))
    event = record_event("lead_intake", "test", "automatic-retry", LEAD["payload"])
    # Real bound Celery task, without a live broker; .retry raises Celery's Retry signal.
    monkeypatch.setattr(tasks.process_event, "retry", Mock(side_effect=Retry()))
    tasks.process_event.push_request(retries=0)
    try:
        with pytest.raises(Retry):
            tasks.process_event.run(event.id)
    finally:
        tasks.process_event.pop_request()
    with isolated_database() as session:
        assert session.get(Event, event.id).status == "retrying"
    tasks.process_event.push_request(retries=3)
    try:
        with pytest.raises(WorkflowFailed):
            tasks.process_event.run(event.id)
    finally:
        tasks.process_event.pop_request()
    with isolated_database() as session:
        assert session.get(Event, event.id).status == "failed"


def test_schedule_uses_same_event_pipeline(isolated_database, monkeypatch):
    publish = Mock()
    monkeypatch.setattr(tasks.process_event, "delay", publish)
    tasks.scheduled_event.run("daily_digest")
    tasks.scheduled_event.run("daily_digest")
    with isolated_database() as session:
        events = list(session.scalars(select(Event)))
        assert len(events) == 1 and events[0].source == "beat"
    assert publish.call_count == 2
