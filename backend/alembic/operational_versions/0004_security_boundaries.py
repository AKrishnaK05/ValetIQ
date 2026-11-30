"""Add tenant ownership, replay protection and durable operational constraints."""

from hashlib import sha256

from alembic import op
import sqlalchemy as sa

from app.database.schema_validation import verify_schema

revision = "0004_security_boundaries"
down_revision = "0003_operational_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    # Nullable ownership preserves ambiguous historical rows. The API treats
    # unowned facilities as platform-managed and does not mutate legacy contacts.
    with op.batch_alter_table("parking_facilities") as batch:
        batch.add_column(sa.Column("owner_business_id", sa.String(36)))
        batch.create_foreign_key("fk_facility_owner", "businesses", ["owner_business_id"], ["business_id"], ondelete="SET NULL")
        batch.create_index("ix_parking_facilities_owner_business_id", ["owner_business_id"])
    with op.batch_alter_table("customers") as batch:
        batch.add_column(sa.Column("business_id", sa.String(36)))
        batch.create_foreign_key("fk_customer_business", "businesses", ["business_id"], ["business_id"])
        batch.drop_index("ix_customers_phone_number")
        batch.create_index("ix_customers_phone_number", ["phone_number"])
        batch.create_index("ix_customers_business_id", ["business_id"])
        batch.create_index("uq_customer_business_phone", ["business_id", "phone_number"], unique=True)
    op.add_column("valet_sessions", sa.Column("request_key", sa.String(64)))
    op.add_column("valet_sessions", sa.Column("request_fingerprint", sa.String(64)))
    op.create_index("uq_session_request_key", "valet_sessions", ["business_id", "request_key"], unique=True)
    op.add_column("retrieval_reminders", sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("auth_revoked_at", sa.DateTime(timezone=True)))
    active = sa.text("status IN ('ASSIGNED', 'ACCEPTED', 'IN_PROGRESS')")
    op.create_index(
        "uq_active_valet_assignment", "valet_assignments", ["session_id", "assignment_type"],
        unique=True, postgresql_where=active, sqlite_where=active,
    )

    sessions = sa.table(
        "valet_sessions", sa.column("session_id"), sa.column("customer_token"),
        sa.column("otp_hash"), sa.column("otp_expires_at"),
    )
    installed = connection.execute(sa.select(sessions.c.session_id, sessions.c.customer_token)
                                   .where(sessions.c.customer_token.is_not(None)))
    values = [{"key": row.session_id, "digest": sha256(row.customer_token.encode()).hexdigest()} for row in installed]
    if values:
        connection.execute(
            sessions.update().where(sessions.c.session_id == sa.bindparam("key"))
            .values(customer_token=sa.bindparam("digest")), values,
        )
    connection.execute(sessions.update().where(sessions.c.otp_hash.is_not(None))
                       .values(otp_hash=None, otp_expires_at=None))
    logs = sa.table("notification_logs", sa.column("notification_id"), sa.column("payload", sa.JSON()))
    for row in connection.execute(sa.select(logs.c.notification_id, logs.c.payload)).all():
        if isinstance(row.payload, dict) and "otp" in row.payload:
            payload = {key: value for key, value in row.payload.items() if key != "otp"}
            connection.execute(logs.update().where(logs.c.notification_id == row.notification_id).values(payload=payload))
    connection.execute(sa.text("""
        UPDATE valet_staff SET active_assignment_count = (
            SELECT count(*) FROM valet_assignments
            WHERE valet_assignments.valet_id = valet_staff.valet_id
                AND valet_assignments.status IN ('ASSIGNED', 'ACCEPTED', 'IN_PROGRESS')
        )
    """))
    verify_schema(connection, phase3=True)


def downgrade() -> None:
    raise RuntimeError("Restore a pre-upgrade backup into a separate database. Credential hashing is irreversible.")
