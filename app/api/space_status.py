"""GET /api/sales/space-status and /summary."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import cache
from ..config import settings
from ..db import get_db
from ..schemas import SpaceStatusOut, SummaryOut
from ..services import summary as summary_service
from ..services.actors import Actor, get_actor
from ..services.errors import DateOutOfWindow
from ..services.space_status import build_snapshot, group_by_floor, render

router = APIRouter(prefix="/api/sales", tags=["space-status"])


def resolve_date(value: date | None) -> date:
    """Validate the query date against the 180-day forward window (AC2)."""
    today = date.today()
    day = value or today
    if day < today:
        raise DateOutOfWindow("date 不能早于今天")
    if day > today + timedelta(days=settings().date_window_days):
        raise DateOutOfWindow(
            f"date 超出可查询范围：最多到今天 + {settings().date_window_days} 天"
        )
    return day


def _snapshot(org_id: uuid.UUID, site_id: uuid.UUID, building: str | None, floor: int | None, day: date, db: Session):
    parts = (org_id, site_id, building, floor, day.isoformat())
    snap, as_of = cache.get_snapshot(parts)
    if snap is None:
        snap = build_snapshot(db, org_id, site_id, day)
        cache.put_snapshot(parts, snap)
    return snap, as_of


@router.get("/space-status", response_model=SpaceStatusOut)
def get_space_status(
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    site_id: uuid.UUID | None = Query(default=None),
    building: str | None = Query(default=None),
    floor: int | None = Query(default=None),
    date_: date | None = Query(default=None, alias="date"),
) -> SpaceStatusOut:
    day = resolve_date(date_)
    site = site_id or actor.site_id
    snap, as_of = _snapshot(actor.org_id, site, building, floor, day, db)
    units = render(snap, str(actor.actor_id), actor.is_supervisor_or_above)
    # Building / floor are filters on the rendered units when supplied.
    if building is not None:
        units = [u for u in units if u["building"] == building]
    if floor is not None:
        units = [u for u in units if u["floor"] == floor]
    return SpaceStatusOut(
        site_id=site,
        date=day,
        as_of_cache=as_of,
        viewer_role=actor.role,
        groups=group_by_floor(units),
    )


@router.get("/space-status/summary", response_model=SummaryOut)
def get_space_status_summary(
    actor: Actor = Depends(get_actor),
    db: Session = Depends(get_db),
    site_id: uuid.UUID | None = Query(default=None),
    date_: date | None = Query(default=None, alias="date"),
) -> SummaryOut:
    day = resolve_date(date_)
    site = site_id or actor.site_id
    totals, groups = summary_service.compute_summary(db, actor.org_id, site, day)
    return SummaryOut(
        site_id=site,
        date=day,
        as_of_cache="miss",
        viewer_role=actor.role,
        totals=totals,
        by_floor_and_product=groups,
    )
