"""Space-status computation.

build_snapshot() produces the *role-independent* raw facts for a site on a
given date, which is exactly what the Redis cache stores. render() then applies
the viewer's visibility rule. Keeping the two apart is what guarantees a cached
page can never leak a field that a different viewer must not see.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Lease, Reservation, SpaceUnit
from .visibility import reservation_visible_fields

STATUS_RANK = {"rented": 0, "pending_start": 1, "reserved": 2, "vacant": 3}


def _active_reservation(reservations: list[Reservation], day: date) -> Reservation | None:
    for r in reservations:
        if r.status != "active":
            continue
        if r.expires_at is not None and r.expires_at < day:
            continue
        return r
    return None


def build_snapshot(session: Session, org_id: uuid.UUID, site_id: uuid.UUID, day: date) -> dict[str, Any]:
    units = session.scalars(
        select(SpaceUnit).where(
            SpaceUnit.org_id == org_id,
            SpaceUnit.site_id == site_id,
            SpaceUnit.deleted_at.is_(None),
        )
    ).all()
    leases = session.scalars(
        select(Lease).where(
            Lease.org_id == org_id,
            Lease.site_id == site_id,
            Lease.deleted_at.is_(None),
            Lease.status.in_(("active", "pending_start")),
        )
    ).all()
    reservations = session.scalars(
        select(Reservation).where(
            Reservation.org_id == org_id,
            Reservation.site_id == site_id,
            Reservation.deleted_at.is_(None),
        )
    ).all()

    leases_by_unit: dict[uuid.UUID, list[Lease]] = {}
    for lease in leases:
        leases_by_unit.setdefault(lease.unit_id, []).append(lease)
    res_by_unit: dict[uuid.UUID, list[Reservation]] = {}
    for res in reservations:
        res_by_unit.setdefault(res.unit_id, []).append(res)

    rows: list[dict[str, Any]] = []
    for unit in units:
        unit_leases = leases_by_unit.get(unit.id, [])
        covering = [l for l in unit_leases if l.start_date <= day <= l.end_date and l.status == "active"]
        future = [l for l in unit_leases if l.start_date > day]
        reservation = _active_reservation(res_by_unit.get(unit.id, []), day)

        status = "vacant"
        lease_payload = None
        if covering:
            status = "rented"
            lease_payload = covering[0]
        elif reservation is not None:
            status = "reserved"
        elif future:
            status = "pending_start"
            lease_payload = sorted(future, key=lambda l: l.start_date)[0]

        rows.append(
            {
                "unit_id": str(unit.id),
                "building": unit.building,
                "floor": unit.floor,
                "code": unit.code,
                "product_type": unit.product_type,
                "seat_count": unit.seat_count,
                "coordinate_x": unit.coordinate_x,
                "coordinate_y": unit.coordinate_y,
                "status": status,
                "enterprise_name": lease_payload.enterprise_name if lease_payload else None,
                "reservation": None
                if reservation is None
                else {
                    "reserver_id": str(reservation.reserver_id),
                    "lead_enterprise_name": reservation.lead_enterprise_name,
                    "reserver_name": reservation.reserver_name,
                    "expires_at": reservation.expires_at.isoformat() if reservation.expires_at else None,
                },
            }
        )
    rows.sort(key=lambda r: (r["building"], r["floor"], r["code"]))
    return {"date": day.isoformat(), "rows": rows}


def render(snapshot: dict[str, Any], viewer_id: str, supervisor_or_above: bool) -> list[dict[str, Any]]:
    """Apply visibility to a cached snapshot and flatten each unit to the contract."""
    out: list[dict[str, Any]] = []
    for row in snapshot["rows"]:
        res_fields = reservation_visible_fields(row["reservation"], viewer_id, supervisor_or_above)
        out.append(
            {
                "unit_id": row["unit_id"],
                "building": row["building"],
                "floor": row["floor"],
                "code": row["code"],
                "product_type": row["product_type"],
                "seat_count": row["seat_count"],
                "coordinate_x": row["coordinate_x"],
                "coordinate_y": row["coordinate_y"],
                "status": row["status"],
                "enterprise_name": row["enterprise_name"],
                **res_fields,
            }
        )
    return out


def group_by_floor(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for unit in units:
        groups.setdefault((unit["building"], unit["floor"]), []).append(unit)
    ordered = sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    return [{"building": b, "floor": f, "units": items} for (b, f), items in ordered]
