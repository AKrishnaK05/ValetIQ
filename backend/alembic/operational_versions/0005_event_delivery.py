"""Add fenced claims, retries and Kafka acknowledgement metadata."""
from alembic import op

from app.database.schema_0005 import PENDING, delivery_columns

revision = "0005_event_delivery"
down_revision = "0004_security_boundaries"
branch_labels = None
depends_on = None


def upgrade():
    for column in delivery_columns():
        op.add_column("outbox_events", column)
    op.create_index("ix_outbox_aggregate_pending", "outbox_events", ["aggregate_id", "created_at", "event_id"],
                    sqlite_where=PENDING, postgresql_where=PENDING)


def downgrade():
    raise RuntimeError("Restore a pre-upgrade backup in a separate database.")
