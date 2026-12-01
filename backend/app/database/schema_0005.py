"""Frozen relay metadata added to the Phase 3 schema."""
import sqlalchemy as sa

from app.database.schema_0004 import schema as baseline


def delivery_columns():
    return (
        sa.Column("claim_token", sa.String(36)),
        sa.Column("claim_until", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("delivery_error", sa.String(64)),
        sa.Column("failed_at", sa.DateTime(timezone=True)),
        sa.Column("kafka_topic", sa.String(249)),
        sa.Column("kafka_partition", sa.Integer()),
        sa.Column("kafka_offset", sa.BigInteger()),
    )


schema = sa.MetaData()
for table in baseline.sorted_tables:
    table.to_metadata(schema)
for column in delivery_columns():
    schema.tables["outbox_events"].append_column(column)

PENDING = sa.text("published_at IS NULL AND failed_at IS NULL")
outbox = schema.tables["outbox_events"]
sa.Index("ix_outbox_aggregate_pending", outbox.c.aggregate_id, outbox.c.created_at, outbox.c.event_id,
         sqlite_where=PENDING, postgresql_where=PENDING)
