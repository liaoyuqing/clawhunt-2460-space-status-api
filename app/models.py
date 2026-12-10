"""ORM models.

Every business table carries id(UUID), org_id, site_id, created_at, created_by,
updated_at and deleted_at (soft delete). No monetary columns exist in this
ticket; if a later ticket adds pricing, amounts are stored as integer cents.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SpaceUnit(Base, TimestampMixin):
    """A rentable space unit: a workstation seat block or an office."""

    __tablename__ = "space_unit"

    building: Mapped[str] = mapped_column(String(64), nullable=False)
    floor: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)  # workstation|office
    seat_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    coordinate_x: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    coordinate_y: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Lease(Base, TimestampMixin):
    """A signed lease for one unit, with the enterprise that occupies it."""

    __tablename__ = "lease"

    unit_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("space_unit.id"), nullable=False, index=True)
    enterprise_name: Mapped[str] = mapped_column(String(128), nullable=False)
    seat_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    contract_no: Mapped[str] = mapped_column(String(64), nullable=False)
    original_consultant: Mapped[str] = mapped_column(String(64), nullable=False)
    handover_manager: Mapped[str] = mapped_column(String(64), nullable=False)
    # pending_start | active | ended | terminated
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class Reservation(Base, TimestampMixin):
    """A lead holding a unit; visibility rules hide it from other consultants."""

    __tablename__ = "reservation"

    unit_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("space_unit.id"), nullable=False, index=True)
    lead_enterprise_name: Mapped[str] = mapped_column(String(128), nullable=False)
    reserver_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reserver_name: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    # active | converted | cancelled
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class Reminder(Base, TimestampMixin):
    """A member-manager renewal reminder; rate limited per lease every 3 days."""

    __tablename__ = "reminder"

    lease_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("lease.id"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(64), nullable=False)
