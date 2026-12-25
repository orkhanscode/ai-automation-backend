from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, MetaData, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import get_settings


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    # Keep backend tables out of Supabase's default public Data API schema.
    metadata = MetaData(
        schema="automation" if get_settings().database_url.startswith("postgresql") else None
    )


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("workflow", "source", "external_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workflow: Mapped[str] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(100))
    external_id: Mapped[str] = mapped_column(String(200))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(200))
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Contact(Base):
    """Local CRM adapter's business data, shared by workflows."""

    __tablename__ = "contacts"
    email: Mapped[str] = mapped_column(String(320), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(30))


class Payment(Base):
    """Business record: multiple Stripe events can refer to one Checkout Session."""

    __tablename__ = "payments"
    checkout_session_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    stripe_event_id: Mapped[str] = mapped_column(String(255))
    amount_minor: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    customer_email: Mapped[str | None] = mapped_column(String(320))
