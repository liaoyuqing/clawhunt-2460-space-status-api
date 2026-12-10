"""Reservation mutations.

This ticket exposes read endpoints only; reservation and lease creation belong
to the lead/lease tickets. They call the helpers here, which own the cache
invalidation contract: any reservation or lease change drops the site's cached
space-status pages so the next query recomputes immediately.
"""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.orm import Session

from .. import cache
from ..models import Lease, Reservation, SpaceUnit


def create_reservation(
    session: Session,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    unit_id: uuid.UUID,
    lead_enterprise_name: str,
    reserver_id: uuid.UUID,
    reserver_name: str,
    expires_at: date | None = None,
    created_by: uuid.UUID | None = None,
) -> Reservation:
    reservation = Reservation(
        org_id=org_id,
        site_id=site_id,
        unit_id=unit_id,
        lead_enterprise_name=lead_enterprise_name,
        reserver_id=reserver_id,
        reserver_name=reserver_name,
        expires_at=expires_at,
        status="active",
        created_by=created_by,
    )
    session.add(reservation)
    session.commit()
    cache.invalidate_site(org_id, site_id)
    return reservation


def create_lease(session: Session, lease: Lease) -> Lease:
    """Persist a lease and invalidate the affected site's cached status."""
    session.add(lease)
    session.commit()
    cache.invalidate_site(lease.org_id, lease.site_id)
    return lease
