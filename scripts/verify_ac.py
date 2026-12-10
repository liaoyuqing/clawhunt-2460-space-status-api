#!/usr/bin/env python3
"""Offline end-to-end evidence for the four acceptance criteria.

Runs against an in-memory SQLite database and the in-process cache, so it needs
no PostgreSQL and no Redis. Each AC prints one PASS line with the concrete
values it observed; the last line is "RESULT: PASS ac=4" (or FAIL).

Usage:  python scripts/verify_ac.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("DATABASE_URL", None)
os.environ.pop("REDIS_URL", None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import cache  # noqa: E402
from app.db import Base, get_db, set_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Lease, Reminder, Reservation, SpaceUnit  # noqa: E402
from app.services.reservations import create_reservation  # noqa: E402
from app.services.visibility import assert_no_hidden_fields  # noqa: E402

ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")
CONSULTANT = uuid.UUID("00000000-0000-0000-0000-0000000000aa")
OTHER = uuid.UUID("00000000-0000-0000-0000-0000000000bb")
SUPERVISOR = uuid.UUID("00000000-0000-0000-0000-0000000000cc")


def headers(role="consultant", actor=CONSULTANT, name="Consultant A"):
    return {"X-Actor-Role": role, "X-Actor-Id": str(actor), "X-Actor-Name": name}


def build_world():
    db_path = os.path.join(tempfile.mkdtemp(prefix="space-status-ac-"), "ac.db")
    engine = create_engine(f"sqlite+pysqlite:///{db_path}", future=True, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    set_engine(engine)

    def _db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    cache._local.clear()

    today = date.today()
    with factory() as s, s.begin():
        rented = SpaceUnit(org_id=ORG, site_id=SITE, building="A", floor=3, code="A-301",
                           product_type="workstation", seat_count=4, coordinate_x=0, coordinate_y=0)
        reserved_other = SpaceUnit(org_id=ORG, site_id=SITE, building="A", floor=3, code="A-302",
                                   product_type="workstation", seat_count=6, coordinate_x=1, coordinate_y=0)
        vacant = SpaceUnit(org_id=ORG, site_id=SITE, building="A", floor=3, code="A-303",
                           product_type="workstation", seat_count=2, coordinate_x=2, coordinate_y=0)
        s.add_all([rented, reserved_other, vacant])
        s.flush()
        s.add(Lease(org_id=ORG, site_id=SITE, unit_id=rented.id, enterprise_name="甲公司",
                    seat_count=4, start_date=today - timedelta(days=30), end_date=today + timedelta(days=20),
                    contract_no="HT-1001", original_consultant="招商甲", handover_manager="会员经理乙",
                    status="active"))
        s.add(Reservation(org_id=ORG, site_id=SITE, unit_id=reserved_other.id,
                          lead_enterprise_name="乙线索公司", reserver_id=OTHER, reserver_name="顾问B",
                          status="active"))
    return engine, factory, {"rented": rented.id, "reserved_other": reserved_other.id, "vacant": vacant.id}


def main() -> int:
    engine, factory, ids = build_world()
    client = TestClient(app)
    failures = 0

    # ---- AC1 -------------------------------------------------------------
    body = client.get("/api/sales/space-status", headers=headers("consultant")).json()
    units = {u["unit_id"]: u for g in body["groups"] for u in g["units"]}
    other_unit = units[str(ids["reserved_other"])]
    hits = assert_no_hidden_fields(body, ["乙线索公司", "顾问B"])
    ac1_ok = (
        other_unit["status"] == "reserved"
        and other_unit["reservation_label"] == "他人预留"
        and other_unit["lead_enterprise_name"] is None
        and other_unit["reserver_name"] is None
        and hits == 0
    )
    sup = client.get("/api/sales/space-status", headers=headers("supervisor", SUPERVISOR, "Supervisor C")).json()
    sup_unit = {u["unit_id"]: u for g in sup["groups"] for u in g["units"]}[str(ids["reserved_other"])]
    ac1_sup_ok = sup_unit["lead_enterprise_name"] == "乙线索公司" and sup_unit["reserver_name"] == "顾问B"
    print(f"AC1 consultant label={other_unit['reservation_label']!r} "
          f"lead={other_unit['lead_enterprise_name']!r} reserver={other_unit['reserver_name']!r} "
          f"recursive_hits={hits} | supervisor_lead={sup_unit['lead_enterprise_name']!r}")
    if not (ac1_ok and ac1_sup_ok):
        failures += 1

    # ---- AC2 -------------------------------------------------------------
    d181 = date.today() + timedelta(days=181)
    r181 = client.get("/api/sales/space-status", params={"date": d181.isoformat()}, headers=headers())
    d180 = date.today() + timedelta(days=180)
    r180 = client.get("/api/sales/space-status", params={"date": d180.isoformat()}, headers=headers())
    ac2_ok = r181.status_code == 422 and r181.json().get("code") == "DATE_OUT_OF_WINDOW" and r180.status_code == 200
    print(f"AC2 date=+181d -> HTTP {r181.status_code} code={r181.json().get('code')!r} ; "
          f"date=+180d -> HTTP {r180.status_code}")
    if not ac2_ok:
        failures += 1

    # ---- AC3 -------------------------------------------------------------
    # Start from a known-empty cache so the three stages are unambiguous:
    # (1) first query misses and populates, (2) next query hits, (3) after the
    # new reservation the site is invalidated and the next query misses again.
    cache._local.clear()
    first = client.get("/api/sales/space-status", headers=headers()).json()["as_of_cache"]
    cached = client.get("/api/sales/space-status", headers=headers()).json()["as_of_cache"]
    with factory() as s, s.begin():
        create_reservation(s, ORG, SITE, ids["vacant"], "丙线索公司", CONSULTANT, "顾问A")
    after = client.get("/api/sales/space-status", headers=headers())
    after_unit = {u["unit_id"]: u for g in after.json()["groups"] for u in g["units"]}[str(ids["vacant"])]
    ac3_ok = first == "miss" and cached == "hit" and after.json()["as_of_cache"] == "miss" and after_unit["status"] == "reserved"
    print(f"AC3 stage1={first} stage2(cached)={cached} stage3(after new reservation)={after.json()['as_of_cache']} "
          f"vacant_unit_status={after_unit['status']!r}")
    if not ac3_ok:
        failures += 1

    # ---- AC4 -------------------------------------------------------------
    lease_id = client.get("/api/sales/leases/expiring", params={"within_days": 30}, headers=headers()).json()["leases"][0]["lease_id"]
    p1 = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=headers())
    p2 = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=headers())
    with factory() as s, s.begin():
        rem = s.query(Reminder).filter(Reminder.lease_id == uuid.UUID(lease_id)).one()
        rem.created_at = rem.created_at - timedelta(days=4)
    p3 = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=headers())
    ac4_ok = p1.status_code == 200 and p2.status_code == 429 and p2.json().get("code") == "REMINDER_TOO_FREQUENT" and p3.status_code == 200
    print(f"AC4 1st={p1.status_code} 2nd(within 3d)={p2.status_code} code={p2.json().get('code')!r} "
          f"again(after 4d)={p3.status_code}")
    if not ac4_ok:
        failures += 1

    app.dependency_overrides.clear()
    engine.dispose()

    if failures == 0:
        print("RESULT: PASS ac=4")
        return 0
    print(f"RESULT: FAIL failed_criteria={failures}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
