from typing import Annotated

import stripe
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.routes import enqueue
from app.config import get_settings
from app.core.events import EventConflict, record_event
from app.services.stripe import verify_event

router = APIRouter(tags=["stripe"])
PAYMENT_EVENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded"}


@router.post("/webhooks/stripe", status_code=202)
async def stripe_webhook(
    request: Request, stripe_signature: Annotated[str | None, Header()] = None
):
    secret = get_settings().stripe_webhook_secret.get_secret_value()
    if not secret:
        raise HTTPException(status_code=503, detail="Stripe webhook is not configured")
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")
    raw_body = await request.body()
    return await run_in_threadpool(accept_stripe_event, raw_body, stripe_signature, secret)


def accept_stripe_event(raw_body: bytes, signature: str, secret: str):
    """Signature verification, SQL writes, and broker I/O stay off the API event loop."""
    try:
        payload = verify_event(raw_body, signature, secret)
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook") from None

    if payload.get("type") not in PAYMENT_EVENTS:
        return {"ignored": True, "reason": "Unsupported event type"}
    data = payload.get("data")
    checkout = data.get("object") if isinstance(data, dict) else None
    if not isinstance(checkout, dict):
        raise HTTPException(status_code=400, detail="Invalid Stripe payment payload")
    if checkout.get("payment_status") != "paid":
        # Delayed methods complete Checkout before payment. Wait for async success.
        return {"ignored": True, "reason": "Checkout is not paid"}
    try:
        event = record_event("stripe_payment", "stripe", payload["id"], payload)
    except (ValidationError, KeyError):
        raise HTTPException(status_code=400, detail="Invalid Stripe payment payload") from None
    except EventConflict:
        raise HTTPException(status_code=409, detail="Conflicting Stripe event") from None
    return enqueue(event)
