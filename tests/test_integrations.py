import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.config import get_settings
from app.core.events import record_event
from app.core.runner import execute
from app.database.models import Event, Payment
from app.main import app
from app.observability import scrub_sentry_event
from app.services import notifier
from app.worker.recover import recover_event
from app.worker.tasks import process_event

PAYMENT = json.loads(Path("examples/stripe_payment.json").read_text())["payload"]


def signed_event(payload, timestamp=None):
    body = json.dumps(payload).encode()
    timestamp = timestamp if timestamp is not None else int(time.time())
    signature = hmac.new(
        b"whsec_test_only", str(timestamp).encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return body, {"Stripe-Signature": f"t={timestamp},v1={signature}"}


def test_verified_stripe_payment_and_duplicate(isolated_database, monkeypatch):
    monkeypatch.setattr(process_event, "delay", lambda event_id: execute(event_id))
    body, headers = signed_event(PAYMENT)
    with TestClient(app) as client:
        response = client.post("/webhooks/stripe", content=body, headers=headers)
        assert response.status_code == 202
        event_id = response.json()["event_id"]
        duplicate = client.post("/webhooks/stripe", content=body, headers=headers)
        assert duplicate.json()["event_id"] == event_id
        # Different delivery events can refer to the same business payment.
        other_body, other_headers = signed_event({**PAYMENT, "id": "evt_another_delivery"})
        assert (
            client.post("/webhooks/stripe", content=other_body, headers=other_headers).status_code
            == 202
        )
        metrics = client.get("/metrics/")
        assert metrics.status_code == 200
        assert 'automation_events{status="done",workflow="stripe_payment"} 2.0' in metrics.text
        assert "ada@example.com" not in metrics.text
    with isolated_database() as session:
        assert session.scalar(select(func.count()).select_from(Payment)) == 1
        payment = session.get(Payment, "cs_test_demo_001")
        assert payment.amount_minor == 4900 and payment.currency == "usd"
        assert session.get(Event, event_id).result["notify"]["channel"] == "log"


def test_stripe_rejects_unsigned_tampered_and_stale_payloads(isolated_database):
    body, headers = signed_event(PAYMENT)
    with TestClient(app) as client:
        assert client.post("/webhooks/stripe", content=body).status_code == 400
        assert (
            client.post("/webhooks/stripe", content=body + b" ", headers=headers).status_code == 400
        )
        old_body, old_headers = signed_event(PAYMENT, int(time.time()) - 600)
        assert (
            client.post("/webhooks/stripe", content=old_body, headers=old_headers).status_code
            == 400
        )
    with isolated_database() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 0


def test_stripe_ignores_unpaid_and_unrelated_events(isolated_database):
    unpaid = {
        **PAYMENT,
        "data": {"object": {**PAYMENT["data"]["object"], "payment_status": "unpaid"}},
    }
    with TestClient(app) as client:
        for payload in (unpaid, {**PAYMENT, "type": "customer.created"}):
            body, headers = signed_event(payload)
            response = client.post("/webhooks/stripe", content=body, headers=headers)
            assert response.status_code == 202 and response.json()["ignored"]
    with isolated_database() as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 0


def test_stripe_async_success_and_schema_validation(isolated_database, monkeypatch):
    monkeypatch.setattr(process_event, "delay", lambda event_id: execute(event_id))
    with TestClient(app) as client:
        body, headers = signed_event(
            {**PAYMENT, "type": "checkout.session.async_payment_succeeded"}
        )
        assert client.post("/webhooks/stripe", content=body, headers=headers).status_code == 202
        malformed = {
            **PAYMENT,
            "data": {"object": {**PAYMENT["data"]["object"], "amount_total": -1}},
        }
        body, headers = signed_event(malformed)
        assert client.post("/webhooks/stripe", content=body, headers=headers).status_code == 400


def test_slack_adapter_success_and_failure(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "notification_provider", "slack")
    monkeypatch.setattr(
        settings, "slack_webhook_url", SecretStr("https://hooks.slack.com/services/test-only")
    )
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    client.post.return_value = httpx.Response(
        200, text="ok", request=httpx.Request("POST", "https://example.com")
    )
    monkeypatch.setattr(notifier.httpx, "Client", Mock(return_value=client))
    assert notifier.notify("Payment received", "event:notify")["channel"] == "slack"
    assert client.post.call_args.kwargs["json"] == {"text": "Payment received"}
    client.post.return_value = httpx.Response(
        429, request=httpx.Request("POST", "https://example.com")
    )
    with pytest.raises(httpx.HTTPStatusError):
        notifier.notify("Payment received", "event:notify")


def test_sentry_strips_payloads_and_provider_error_messages():
    event = {
        "request": {"headers": {"Authorization": "secret"}, "data": "private"},
        "breadcrumbs": {"values": [{"message": "private URL"}]},
        "exception": {"values": [{"type": "HTTPStatusError", "value": "secret webhook URL"}]},
    }
    cleaned = scrub_sentry_event(event, {})
    assert "request" not in cleaned and "breadcrumbs" not in cleaned
    assert cleaned["exception"]["values"][0]["value"] == "HTTPStatusError"


def test_migrations_build_schema_and_match_models(tmp_path):
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{tmp_path / 'migrations.db'}")
    for command in (["app.database.init"], ["alembic", "check"]):
        subprocess.run([sys.executable, "-m", *command], env=env, check=True, capture_output=True)


def test_interrupted_recovery_preserves_checkpoint_and_attempts(isolated_database):
    event = record_event("daily_digest", "test", "interrupted", {})
    with isolated_database.begin() as session:
        interrupted = session.get(Event, event.id)
        interrupted.status = "running"
        interrupted.attempts = 2
        interrupted.result = {"summarize": {"contacts": 0, "by_category": {}}}
    assert recover_event(event.id)
    assert not recover_event(event.id)  # An already pending event is not interrupted.
    execute(event.id)
    with isolated_database() as session:
        recovered = session.get(Event, event.id)
        assert recovered.status == "done" and recovered.attempts == 3
        assert recovered.result["summarize"]["contacts"] == 0
