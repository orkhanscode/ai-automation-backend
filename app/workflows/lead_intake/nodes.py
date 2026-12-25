from app.core.workflow import Context
from app.services import ai, crm, notifier


def normalize(ctx: Context) -> dict:
    return {**ctx.payload, "email": ctx.payload["email"].lower()}


def classify(ctx: Context) -> dict:
    return ai.classify(ctx.results["normalize"]["message"])


def save_contact(ctx: Context) -> dict:
    lead = ctx.results["normalize"]
    return crm.upsert_contact(lead["email"], lead["name"], ctx.results["classify"]["category"])


def notify(ctx: Context) -> dict:
    category = ctx.results["classify"]["category"]
    return notifier.notify(f"New {category} lead received", ctx.idempotency_key("notify"))
