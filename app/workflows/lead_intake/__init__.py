from app.core.workflow import Node, Workflow
from app.workflows.lead_intake import nodes
from app.workflows.lead_intake.schema import LeadEvent

workflow = Workflow(
    name="lead_intake",
    description="Normalize a lead, classify it, save it to the CRM, and notify the team.",
    event_schema=LeadEvent,
    nodes=(
        Node("normalize", nodes.normalize),
        Node("classify", nodes.classify),
        Node("save_contact", nodes.save_contact),
        Node("notify", nodes.notify),
    ),
)
