"""Initial event ledger and shared CRM data."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    schema = "automation" if op.get_bind().dialect.name == "postgresql" else None
    op.create_table(
        "events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workflow", sa.String(100), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("external_id", sa.String(200), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(200)),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workflow", "source", "external_id"),
        schema=schema,
    )
    op.create_index("ix_events_status", "events", ["status"], schema=schema)
    op.create_table(
        "contacts",
        sa.Column("email", sa.String(320), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        schema=schema,
    )


def downgrade():
    schema = "automation" if op.get_bind().dialect.name == "postgresql" else None
    op.drop_table("contacts", schema=schema)
    op.drop_index("ix_events_status", table_name="events", schema=schema)
    op.drop_table("events", schema=schema)
