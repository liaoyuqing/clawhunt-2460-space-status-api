"""Test fixtures.

Bare run (no environment variables at all) must work and exit 0: by default a
temporary SQLite database and the in-process cache are used, so neither a
database nor Redis has to be reachable. When DATABASE_URL / REDIS_URL are set
the exact same tests run against real PostgreSQL 16 and Redis 7.
"""
from __future__ import annotations

import os
import tempfile
import uuid
from datetime import date, timedelta

import pytest

os.environ.setdefault("SPACE_STATUS_CACHE_TTL", "60")

from app import cache  # noqa: E402
from app.db import Base, get_db, set_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Lease, Reservation, SpaceUnit  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
CONSULTANT_ID = uuid.UUID("00000000-0000-0000-0000-0000000000aa")
OTHER_CONSULTANT_ID = uuid.UUID("00000000-0000-0000-0000-0000000000bb")
SUPERVISOR_ID = uuid.UUID("00000000-0000-0000-0000-0000000000cc")


@pytest.fixture(scope="session")
def engine_fixture():
    url = os.getenv("DATABASE_URL")
    if url:
        engine = create_engine(url, pool_pre_ping=True, future=True)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        yield engine
        Base.metadata.drop_all(engine)
        engine.dispose()
        return
    path = os.path.join(tempfile.mkdtemp(prefix="space-status-"), "test.db")
    engine = create_engine(f"sqlite+pysqlite:///{path}", future=True, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(engine_fixture, monkeypatch):
    factory = sessionmaker(bind=engine_fixture, expire_on_commit=False, future=True)
    set_engine(engine_fixture)

    def _db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    # Wipe rows so each test starts from a clean, deterministic site (the
    # session-scoped engine keeps its schema, tests never share data).
    with engine_fixture.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    # Isolate cache between tests.
    cache._local.clear()
    client = cache._redis()
    if client is not None:
        try:
            for key in client.scan_iter(match="space-status:*"):
                client.delete(key)
        except Exception:
            pass
    yield factory
    app.dependency_overrides.clear()
    cache._local.clear()


@pytest.fixture()
def client(session_factory):
    with TestClient(app) as c:
        yield c


def _unit(session, code, floor=3, product="workstation", seats=1, building="A", x=0, y=0):
    unit = SpaceUnit(
        org_id=ORG_ID, site_id=SITE_ID, building=building, floor=floor, code=code,
        product_type=product, seat_count=seats, coordinate_x=x, coordinate_y=y,
    )
    session.add(unit)
    session.flush()
    return unit


def _lease(session, unit, enterprise="示例企业", start=None, end=None, status="active", seats=1, contract="HT-0001",
           consultant="招商甲", manager="会员经理乙"):
    from datetime import date, timedelta

    today = date.today()
    lease = Lease(
        org_id=ORG_ID, site_id=SITE_ID, unit_id=unit.id, enterprise_name=enterprise,
        seat_count=seats, start_date=start or (today - timedelta(days=30)),
        end_date=end or (today + timedelta(days=90)), contract_no=contract,
        original_consultant=consultant, handover_manager=manager, status=status,
    )
    session.add(lease)
    session.flush()
    return lease


@pytest.fixture()
def seed_basic(session_factory):
    """A small, deterministic site used by several tests."""
    with session_factory() as session, session.begin():
        rented = _unit(session, "A-301", floor=3, seats=4)
        reserved_other = _unit(session, "A-302", floor=3, seats=6)
        vacant = _unit(session, "A-303", floor=3, seats=2)
        _lease(session, rented, enterprise="甲公司", seats=4, contract="HT-1001",
               end=date.today() + timedelta(days=20))
        session.add(
            Reservation(
                org_id=ORG_ID, site_id=SITE_ID, unit_id=reserved_other.id,
                lead_enterprise_name="乙线索公司", reserver_id=OTHER_CONSULTANT_ID,
                reserver_name="顾问B", status="active",
            )
        )
        session.flush()
        return {"rented": rented.id, "reserved_other": reserved_other.id, "vacant": vacant.id}
