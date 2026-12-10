"""space status / lease / reservation / reminder schema

Revision ID: 0001_space_status
Revises:
Create Date: 2026-12-10

Every business table carries id(UUID), org_id, site_id, created_at, created_by,
updated_at and deleted_at (soft delete). This ticket stores no money; if a later
ticket adds pricing, amounts are integer cents.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_space_status"
down_revision = None
branch_labels = None
depends_on = None


def _base_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "space_unit",
        *_base_columns(),
        sa.Column("building", sa.String(64), nullable=False),
        sa.Column("floor", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("product_type", sa.String(32), nullable=False),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("coordinate_x", sa.Integer(), nullable=False),
        sa.Column("coordinate_y", sa.Integer(), nullable=False),
    )
    op.create_index("ix_space_unit_org", "space_unit", ["org_id"])
    op.create_index("ix_space_unit_site", "space_unit", ["site_id"])

    op.create_table(
        "lease",
        *_base_columns(),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), sa.ForeignKey("space_unit.id"), nullable=False),
        sa.Column("enterprise_name", sa.String(128), nullable=False),
        sa.Column("seat_count", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("contract_no", sa.String(64), nullable=False),
        sa.Column("original_consultant", sa.String(64), nullable=False),
        sa.Column("handover_manager", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
    )
    op.create_index("ix_lease_org", "lease", ["org_id"])
    op.create_index("ix_lease_site", "lease", ["site_id"])
    op.create_index("ix_lease_unit", "lease", ["unit_id"])
    op.create_index("ix_lease_end_date", "lease", ["end_date"])

    op.create_table(
        "reservation",
        *_base_columns(),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), sa.ForeignKey("space_unit.id"), nullable=False),
        sa.Column("lead_enterprise_name", sa.String(128), nullable=False),
        sa.Column("reserver_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reserver_name", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
    )
    op.create_index("ix_reservation_org", "reservation", ["org_id"])
    op.create_index("ix_reservation_site", "reservation", ["site_id"])
    op.create_index("ix_reservation_unit", "reservation", ["unit_id"])

    op.create_table(
        "reminder",
        *_base_columns(),
        sa.Column("lease_id", sa.Uuid(as_uuid=True), sa.ForeignKey("lease.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_name", sa.String(64), nullable=False),
    )
    op.create_index("ix_reminder_org", "reminder", ["org_id"])
    op.create_index("ix_reminder_site", "reminder", ["site_id"])
    op.create_index("ix_reminder_lease", "reminder", ["lease_id"])


def downgrade() -> None:
    op.drop_table("reminder")
    op.drop_table("reservation")
    op.drop_table("lease")
    op.drop_table("space_unit")
