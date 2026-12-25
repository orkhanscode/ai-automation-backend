from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class CustomerDetails(BaseModel):
    email: EmailStr | None = None


class CheckoutSession(BaseModel):
    id: str = Field(pattern=r"^cs_", max_length=255)
    object: Literal["checkout.session"]
    payment_status: Literal["paid"]
    amount_total: int = Field(ge=0, le=99999999, strict=True)
    currency: str = Field(pattern=r"^[a-z]{3}$")
    customer_details: CustomerDetails | None = None


class EventData(BaseModel):
    object: CheckoutSession


class StripePaymentEvent(BaseModel):
    id: str = Field(pattern=r"^evt_", max_length=255)
    type: Literal["checkout.session.completed", "checkout.session.async_payment_succeeded"]
    data: EventData
