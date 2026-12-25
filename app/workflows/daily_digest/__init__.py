from pydantic import BaseModel, ConfigDict

from app.core.workflow import Context, Node, Workflow
from app.services import crm, notifier


class DigestEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")


def summarize(ctx: Context) -> dict:
    return crm.contact_summary()


def notify(ctx: Context) -> dict:
    count = ctx.results["summarize"]["contacts"]
    return notifier.notify(f"CRM digest: {count} contacts", ctx.idempotency_key("notify"))


workflow = Workflow(
    name="daily_digest",
    description="Summarize shared CRM data every day at 09:00 UTC.",
    event_schema=DigestEvent,
    nodes=(Node("summarize", summarize), Node("notify", notify)),
    schedule="0 9 * * *",
    scheduled_payload=dict,
)
