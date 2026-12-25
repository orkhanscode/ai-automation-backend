"""Shared structured logs, optional Sentry, and metrics from the durable ledger."""

import json
import logging
from functools import lru_cache

import sentry_sdk
from prometheus_client import CollectorRegistry
from prometheus_client.core import GaugeMetricFamily
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration
from sqlalchemy import func, select

from app.config import get_settings
from app.database.models import Event
from app.database.session import SessionLocal


class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            data["traceback"] = self.formatException(record.exc_info)
        return json.dumps(data)


def scrub_sentry_event(event, hint):
    # Provider exceptions may embed secret URLs. Keep types/frames, not their messages.
    event.pop("request", None)
    event.pop("breadcrumbs", None)
    for error in event.get("exception", {}).get("values", []):
        error["value"] = error.get("type", "Error")
    return event


@lru_cache
def setup_observability():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    settings = get_settings()
    if settings.sentry_dsn.get_secret_value():
        sentry_sdk.init(
            dsn=settings.sentry_dsn.get_secret_value(),
            environment=settings.environment,
            default_integrations=False,
            integrations=[FastApiIntegration(), StarletteIntegration(), CeleryIntegration()],
            send_default_pii=False,
            max_request_body_size="never",
            include_local_variables=False,
            traces_sample_rate=0.0,
            before_send=scrub_sentry_event,
        )


def report_failure(event_id: str, node: str, error_type: str):
    if get_settings().sentry_dsn.get_secret_value():
        with sentry_sdk.isolation_scope() as scope:
            scope.set_tag("event_id", event_id)
            scope.set_tag("node", node)
            sentry_sdk.capture_message(f"Workflow node failed: {error_type}", level="error")


class LedgerCollector:
    """Read shared state so metrics include every Celery process, without multiprocess files."""

    def collect(self):
        counts = GaugeMetricFamily(
            "automation_events", "Current ledger events", labels=["workflow", "status"]
        )
        attempts = GaugeMetricFamily(
            "automation_event_attempts",
            "Execution attempts retained in the ledger",
            labels=["workflow"],
        )
        with SessionLocal() as session:
            rows = session.execute(
                select(
                    Event.workflow, Event.status, func.count(), func.sum(Event.attempts)
                ).group_by(Event.workflow, Event.status)
            ).all()
        from app.workflows import WORKFLOWS

        values = {(workflow, status): count for workflow, status, count, _ in rows}
        workflows = set(WORKFLOWS) | {row[0] for row in rows}
        for workflow in sorted(workflows):
            for status in ("pending", "running", "retrying", "done", "failed"):
                counts.add_metric([workflow, status], values.get((workflow, status), 0))
            attempts.add_metric([workflow], sum(row[3] for row in rows if row[0] == workflow))
        yield counts
        yield attempts


def ledger_registry() -> CollectorRegistry:
    registry = CollectorRegistry()
    # Skip registration-time collection: imports must not require a live database.
    registry.register(LedgerCollector())
    return registry
