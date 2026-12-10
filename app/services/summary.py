"""Occupancy / contracted rate aggregation with explicit numerator+denominator."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Lease
from .space_status import build_snapshot

_STATUS_TO_SEAT = {
    "rented": "rented_seats",
    "pending_start": "pending_start_seats",
    "reserved": "reserved_seats",
    "vacant": "vacant_seats",
}


def _empty_bucket(building: str, floor: int, product_type: str) -> dict[str, Any]:
    return {
        "building": building,
        "floor": floor,
        "product_type": product_type,
        "total_rentable_seats": 0,
        "rented_seats": 0,
        "pending_start_seats": 0,
        "reserved_seats": 0,
        "vacant_seats": 0,
        "expiring_within_30d_seats": 0,
    }


def _ratio(num: int, den: int) -> dict[str, Any]:
    return {"numerator": num, "denominator": den, "rate": round(num / den, 4) if den else 0.0}


def _finalize(bucket: dict[str, Any]) -> dict[str, Any]:
    total = bucket["total_rentable_seats"]
    occupied = bucket["rented_seats"]
    contracted = bucket["rented_seats"] + bucket["pending_start_seats"]
    return {
        **bucket,
        "occupancy_rate": _ratio(occupied, total),
        "contracted_rate": _ratio(contracted, total),
    }


def compute_summary(
    session: Session, org_id, site_id, day: date
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    snapshot = build_snapshot(session, org_id, site_id, day)
    window_end = day + timedelta(days=30)

    expiring = session.scalars(
        select(Lease).where(
            Lease.org_id == org_id,
            Lease.site_id == site_id,
            Lease.deleted_at.is_(None),
            Lease.status == "active",
            Lease.end_date >= day,
            Lease.end_date <= window_end,
        )
    ).all()
    expiring_by_unit: dict[str, int] = {}
    for lease in expiring:
        expiring_by_unit[str(lease.unit_id)] = expiring_by_unit.get(str(lease.unit_id), 0) + lease.seat_count

    buckets: dict[tuple[str, int, str], dict[str, Any]] = {}
    total = _empty_bucket("*", 0, "*")
    for row in snapshot["rows"]:
        key = (row["building"], row["floor"], row["product_type"])
        bucket = buckets.setdefault(key, _empty_bucket(*key))
        for target in (bucket, total):
            target["total_rentable_seats"] += row["seat_count"]
            target[_STATUS_TO_SEAT[row["status"]]] += row["seat_count"]
        bucket["expiring_within_30d_seats"] += expiring_by_unit.get(row["unit_id"], 0)

    ordered = [buckets[k] for k in sorted(buckets, key=lambda k: (k[0], k[1], k[2]))]
    return _finalize(total), [_finalize(b) for b in ordered]
