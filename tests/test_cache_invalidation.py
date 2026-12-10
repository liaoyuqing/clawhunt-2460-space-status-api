"""AC3: a new reservation is reflected immediately because the cache is invalidated.

The test proves the three stages explicitly: a cached page exists, the
reservation is added (which invalidates), and the next query returns the new
value. It is not enough to assert the final value only.
"""
from __future__ import annotations

from app import cache
from app.services.reservations import create_reservation
from tests.conftest import CONSULTANT_ID, ORG_ID, SITE_ID


def _headers():
    return {"X-Actor-Role": "consultant", "X-Actor-Id": str(CONSULTANT_ID), "X-Actor-Name": "Consultant A"}


def test_ac3_new_reservation_invalidates_cache_immediately(client, session_factory, seed_basic):
    # Stage 1: first query populates the cache (a miss that then stores).
    first = client.get("/api/sales/space-status", headers=_headers())
    assert first.status_code == 200
    assert first.json()["as_of_cache"] == "miss"
    # Second identical query is served from cache: proves a cache entry exists.
    second = client.get("/api/sales/space-status", headers=_headers())
    assert second.status_code == 200
    assert second.json()["as_of_cache"] == "hit"
    before_units = {u["unit_id"]: u for g in second.json()["groups"] for u in g["units"]}
    assert before_units[str(seed_basic["vacant"])]["status"] == "vacant"

    # Stage 2: add a reservation for the previously vacant unit. This must
    # actively invalidate the site's cached pages.
    with session_factory() as session, session.begin():
        create_reservation(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            unit_id=seed_basic["vacant"],
            lead_enterprise_name="丙线索公司",
            reserver_id=CONSULTANT_ID,
            reserver_name="顾问A",
        )

    # Stage 3: the very next query reflects the new reservation and is a cache
    # miss again (the stale entry is gone), not the old cached value.
    third = client.get("/api/sales/space-status", headers=_headers())
    assert third.status_code == 200
    assert third.json()["as_of_cache"] == "miss"
    after_units = {u["unit_id"]: u for g in third.json()["groups"] for u in g["units"]}
    assert after_units[str(seed_basic["vacant"])]["status"] == "reserved"


def test_cache_key_is_scoped_per_site(session_factory, seed_basic):
    # invalidate_site must drop every cached page of the site.
    import uuid

    from app.services.space_status import build_snapshot

    with session_factory() as session:
        snap = build_snapshot(session, ORG_ID, SITE_ID, __import__("datetime").date.today())
    parts = (ORG_ID, SITE_ID, None, None, __import__("datetime").date.today().isoformat())
    cache.put_snapshot(parts, snap)
    got, status = cache.get_snapshot(parts)
    assert status == "hit"
    removed = cache.invalidate_site(ORG_ID, SITE_ID)
    assert removed >= 1
    _, status2 = cache.get_snapshot(parts)
    assert status2 == "miss"
