import json

import stripe


def verify_event(payload: bytes, signature: str, secret: str) -> dict:
    # Stripe's SDK verifies the signature and timestamp against the unchanged body.
    stripe.Webhook.construct_event(payload, signature, secret, tolerance=300)
    event = json.loads(payload)
    if not isinstance(event, dict):
        raise ValueError("Stripe event must be an object")
    return event
