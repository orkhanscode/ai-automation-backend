from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: SecretStr = SecretStr("local-demo-key")
    database_url: str = "sqlite:///./automation.db"
    redis_url: str = "redis://localhost:6379/0"
    ai_provider: Literal["demo", "openai"] = "demo"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4.1-mini"
    stripe_webhook_secret: SecretStr = SecretStr("")
    notification_provider: Literal["log", "slack"] = "log"
    slack_webhook_url: SecretStr = SecretStr("")
    sentry_dsn: SecretStr = SecretStr("")
    environment: str = "development"

    @model_validator(mode="after")
    def validate_keys(self):
        if not self.api_key.get_secret_value():
            raise ValueError("API_KEY must not be empty")
        if self.ai_provider == "openai" and not self.openai_api_key.get_secret_value():
            raise ValueError("OPENAI_API_KEY is required when AI_PROVIDER=openai")
        if self.notification_provider == "slack":
            from urllib.parse import urlparse

            url = urlparse(self.slack_webhook_url.get_secret_value())
            if (
                url.scheme != "https"
                or url.hostname not in ("hooks.slack.com", "hooks.slack-gov.com")
                or not url.path.startswith("/services/")
            ):
                raise ValueError("SLACK_WEBHOOK_URL must be a Slack incoming webhook HTTPS URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
