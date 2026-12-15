"""Track separate delivery runs for manual replays."""
from alembic import op
import sqlalchemy as sa

revision = "0002_replay_runs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("events", sa.Column("replay_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("delivery_attempts", sa.Column("run_number", sa.Integer(), nullable=False, server_default="1"))

def downgrade():
    op.drop_column("delivery_attempts", "run_number")
    op.drop_column("events", "replay_count")
