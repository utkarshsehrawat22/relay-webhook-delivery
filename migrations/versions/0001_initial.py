"""Initial Relay schema."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("destinations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("name", sa.String(120), nullable=False),
        sa.Column("url", sa.Text(), nullable=False), sa.Column("secret", sa.String(64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("destination_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("destinations.id"), nullable=False),
        sa.Column("event_type", sa.String(160), nullable=False), sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False), sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("last_error", sa.Text()))
    op.create_index("ix_events_destination_id", "events", ["destination_id"])
    op.create_index("ix_events_status", "events", ["status"])
    op.create_index("ix_events_next_attempt_at", "events", ["next_attempt_at"])
    op.create_unique_constraint("uq_event_idempotency", "events", ["destination_id", "idempotency_key"])
    op.create_table("delivery_attempts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False), sa.Column("status_code", sa.Integer()), sa.Column("response_body", sa.Text()),
        sa.Column("error", sa.Text()), sa.Column("duration_ms", sa.Integer(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_delivery_attempts_event_id", "delivery_attempts", ["event_id"])

def downgrade():
    op.drop_table("delivery_attempts")
    op.drop_table("events")
    op.drop_table("destinations")
