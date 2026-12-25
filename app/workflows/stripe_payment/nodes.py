from app.core.workflow import Context
from app.services import notifier, payments


def normalize(ctx: Context) -> dict:
    checkout = ctx.payload["data"]["object"]
    details = checkout.get("customer_details") or {}
    return {
        "checkout_session_id": checkout["id"],
        "stripe_event_id": ctx.payload["id"],
        "amount_minor": checkout["amount_total"],
        "currency": checkout["currency"],
        "customer_email": details.get("email"),
    }


def save_payment(ctx: Context) -> dict:
    return payments.record_payment(ctx.results["normalize"])


def notify(ctx: Context) -> dict:
    payment = ctx.results["normalize"]
    return notifier.notify(
        f"Payment received: {payment['amount_minor']} {payment['currency'].upper()} "
        f"(minor units), checkout {payment['checkout_session_id']}",
        ctx.idempotency_key("notify"),
    )
