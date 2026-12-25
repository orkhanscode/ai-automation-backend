"""Explicit registry: add a workflow here; the API and worker remain unchanged."""

from app.workflows.daily_digest import workflow as daily_digest
from app.workflows.lead_intake import workflow as lead_intake
from app.workflows.stripe_payment import workflow as stripe_payment

WORKFLOWS = {workflow.name: workflow for workflow in (lead_intake, daily_digest, stripe_payment)}
