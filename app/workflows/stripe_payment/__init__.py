from app.core.workflow import Node, Workflow
from app.workflows.stripe_payment import nodes
from app.workflows.stripe_payment.schema import StripePaymentEvent

workflow = Workflow(
    name="stripe_payment",
    description="Record a paid Stripe Checkout Session in Postgres and notify Slack (or logs).",
    event_schema=StripePaymentEvent,
    nodes=(
        Node("normalize", nodes.normalize),
        Node("save_payment", nodes.save_payment),
        Node("notify", nodes.notify),
    ),
)
