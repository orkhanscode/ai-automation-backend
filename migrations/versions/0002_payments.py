"""Store paid Checkout Sessions independently of their delivery events."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    schema = "automation" if op.get_bind().dialect.name == "postgresql" else None
    op.create_table(
        "payments",
        sa.Column("checkout_session_id", sa.String(255), primary_key=True),
        sa.Column("stripe_event_id", sa.String(255), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("customer_email", sa.String(320)),
        schema=schema,
    )


def downgrade():
    schema = "automation" if op.get_bind().dialect.name == "postgresql" else None
    op.drop_table("payments", schema=schema)
