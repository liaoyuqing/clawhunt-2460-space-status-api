"""GET /api/sales/leases/expiring and the reminder POST."""
from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ExpiringLeasesOut, ReminderOut
from ..services.actors import Actor, get_actor
from ..services.errors import DomainError
from ..services.leases import list_expiring, remind_member_manager

ALLOWED_WINDOWS = (7, 15, 30)

router = APIRouter(prefix="/api/sales/leases", tags=["leases"])


@router.get("/expiring", response_model=ExpiringLeasesOut)
def get_expiring(
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    site_id: uuid.UUID | None = Query(default=None),
    within_days: int = Query(default=7),
) -> ExpiringLeasesOut:
    if within_days not in ALLOWED_WINDOWS:
        raise DomainError(422, "INVALID_WINDOW", "within_days 只能是 7、15 或 30")
    site = site_id or actor.site_id
    leases = list_expiring(db, actor.org_id, site, within_days)
    return ExpiringLeasesOut(site_id=site, within_days=within_days, leases=leases)


@router.post("/{lease_id}/remind-member-manager", response_model=ReminderOut)
def remind(
    lease_id: uuid.UUID,
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
) -> ReminderOut:
    result = remind_member_manager(db, actor.org_id, actor.site_id, lease_id, actor)
    return ReminderOut(**result)
