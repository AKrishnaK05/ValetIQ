"""Add QR token/status on businesses, vehicle_color on vehicles, and customer_token/request_channel on valet_sessions.

Revision ID: 0002_qr_customer_web_app
Revises: 0001_initial_schema
Create Date: 2026-11-30
"""

from __future__ import annotations

import secrets
from alembic import op
import sqlalchemy as sa

revision = "0002_qr_customer_web_app"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("businesses") as batch_op:
        batch_op.add_column(sa.Column("qr_token", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("qr_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.create_index("ix_businesses_qr_token", ["qr_token"], unique=True)

    with op.batch_alter_table("vehicles") as batch_op:
        batch_op.add_column(sa.Column("vehicle_color", sa.String(length=32), nullable=True))

    with op.batch_alter_table("valet_sessions") as batch_op:
        batch_op.add_column(sa.Column("customer_token", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("request_channel", sa.String(length=24), nullable=False, server_default="QR_WEB")
        )
        batch_op.create_index("ix_valet_sessions_customer_token", ["customer_token"], unique=True)

    # Backfill qr_token for existing businesses
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT business_id FROM businesses WHERE qr_token IS NULL")).fetchall()
    for (biz_id,) in rows:
        conn.execute(
            sa.text("UPDATE businesses SET qr_token = :tok WHERE business_id = :bid"),
            {"tok": secrets.token_urlsafe(16), "bid": biz_id},
        )


def downgrade() -> None:
    with op.batch_alter_table("valet_sessions") as batch_op:
        batch_op.drop_index("ix_valet_sessions_customer_token")
        batch_op.drop_column("request_channel")
        batch_op.drop_column("customer_token")

    with op.batch_alter_table("vehicles") as batch_op:
        batch_op.drop_column("vehicle_color")

    with op.batch_alter_table("businesses") as batch_op:
        batch_op.drop_index("ix_businesses_qr_token")
        batch_op.drop_column("qr_active")
        batch_op.drop_column("qr_token")
