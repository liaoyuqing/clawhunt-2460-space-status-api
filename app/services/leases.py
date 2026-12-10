"""Expiring-lease listing and the member-manager reminder rate limit."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Lease, Reminder, SpaceUnit
from .errors import ReminderTooFrequent

REMINDER_COOLDOWN = timedelta(days=3)


def list_expiring(session: Session, org_id: uuid.UUID, site_id: uuid.UUID, within_days: int) -> list[dict]:
    today = date.today()
    end = today + timedelta(days=within_days)
    leases = session.scalars(
        select(Lease).where(
            Lease.org_id == org_id,
            Lease.site_id == site_id,
            Lease.deleted_at.is_(None),
            Lease.status == "active",
            Lease.end_date >= today,
            Lease.end_date <= end,
        ).order_by(Lease.end_date)
    ).all()
    unit_ids = {l.unit_id for l in leases}
    units = {
        u.id: u
        for u in session.scalars(select(SpaceUnit).where(SpaceUnit.id.in_(unit_ids))).all()
    } if unit_ids else {}
    out: list[dict] = []
    for lease in leases:
        unit = units.get(lease.unit_id)
        out.append(
            {
                "lease_id": lease.id,
                "enterprise_name": lease.enterprise_name,
                "unit_code": unit.code if unit else "",
                "building": unit.building if unit else "",
                "floor": unit.floor if unit else 0,
                "seat_count": lease.seat_count,
                "end_date": lease.end_date,
                "days_remaining": (lease.end_date - today).days,
                "contract_no": lease.contract_no,
                "original_consultant": lease.original_consultant,
                "handover_manager": lease.handover_manager,
            }
        )
    return out


def _latest_reminder(session: Session, lease_id: uuid.UUID) -> Reminder | None:
    return session.scalars(
        select(Reminder)
        .where(Reminder.lease_id == lease_id, Reminder.deleted_at.is_(None))
        .order_by(Reminder.created_at.desc())
        .limit(1)
    ).first()


def remind_member_manager(
    session: Session, org_id: uuid.UUID, site_id: uuid.UUID, lease_id: uuid.UUID, actor
) -> dict:
    lease = session.get(Lease, lease_id)
    if lease is None or lease.deleted_at is not None or lease.org_id != org_id:
        from .errors import DomainError

        raise DomainError(404, "LEASE_NOT_FOUND", "lease not found")

    now = datetime.now(timezone.utc)
    last = _latest_reminder(session, lease_id)
    if last is not None:
        last_at = last.created_at
        if last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=timezone.utc)
        if now - last_at < REMINDER_COOLDOWN:
            next_allowed = last_at + REMINDER_COOLDOWN
            raise ReminderTooFrequent(
                f"同一租约 3 天内只能提醒一次；下次可提醒时间 {next_allowed.isoformat()}"
            )

    reminder = Reminder(
        org_id=org_id,
        site_id=site_id,
        lease_id=lease_id,
        actor_id=actor.actor_id,
        actor_name=actor.name,
        created_by=actor.actor_id,
    )
    session.add(reminder)
    session.commit()
    next_allowed = now + REMINDER_COOLDOWN
    return {
        "lease_id": lease_id,
        "reminded_at": now.isoformat(),
        "next_allowed_at": next_allowed.isoformat(),
        "member_manager": lease.handover_manager,
    }
