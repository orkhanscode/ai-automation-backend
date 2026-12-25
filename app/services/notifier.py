import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def notify(message: str, idempotency_key: str) -> dict:
    """Shared notification adapter. Slack webhooks do not promise idempotency."""
    settings = get_settings()
    if settings.notification_provider == "slack":
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            response = client.post(
                settings.slack_webhook_url.get_secret_value(), json={"text": message}
            )
            response.raise_for_status()
        if response.text.strip() != "ok":
            raise ValueError("Slack did not acknowledge the notification")
        return {"channel": "slack", "idempotency_key": idempotency_key}
    logger.info("notification key=%s message=%s", idempotency_key, message)
    return {"channel": "log", "message": message, "idempotency_key": idempotency_key}
