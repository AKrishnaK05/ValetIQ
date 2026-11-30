"""Frozen changes to the operational schema for the Phase 3 revision."""

import sqlalchemy as sa

from app.database.schema_0003 import schema as baseline

schema = sa.MetaData()
for table in baseline.sorted_tables:
    table.to_metadata(schema)

facilities = schema.tables["parking_facilities"]
facilities.append_column(sa.Column("owner_business_id", sa.String(36), sa.ForeignKey("businesses.business_id", ondelete="SET NULL")))
sa.Index("ix_parking_facilities_owner_business_id", facilities.c.owner_business_id)

customers = schema.tables["customers"]
customers.append_column(sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.business_id")))
sa.Index("ix_customers_business_id", customers.c.business_id)
next(index for index in customers.indexes if index.name == "ix_customers_phone_number").unique = False
sa.Index("uq_customer_business_phone", customers.c.business_id, customers.c.phone_number, unique=True)

sessions = schema.tables["valet_sessions"]
sessions.append_column(sa.Column("request_key", sa.String(64)))
sessions.append_column(sa.Column("request_fingerprint", sa.String(64)))
sa.Index("uq_session_request_key", sessions.c.business_id, sessions.c.request_key, unique=True)

assignments = schema.tables["valet_assignments"]
active = sa.text("status IN ('ASSIGNED', 'ACCEPTED', 'IN_PROGRESS')")
sa.Index(
    "uq_active_valet_assignment", assignments.c.session_id, assignments.c.assignment_type,
    unique=True, postgresql_where=active, sqlite_where=active,
)

schema.tables["retrieval_reminders"].append_column(
    sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0")
)
schema.tables["users"].append_column(sa.Column("auth_revoked_at", sa.DateTime(timezone=True)))
