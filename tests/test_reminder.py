"""AC4: the second reminder within 3 days returns 429; outside 3 days is allowed."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from app.models import Reminder
from tests.conftest import ORG_ID, SITE_ID


def _headers():
    return {"X-Actor-Role": "consultant", "X-Actor-Name": "Consultant A"}


def test_ac4_second_reminder_within_3_days_is_429(client, session_factory, seed_basic):
    lease_id = client.get("/api/sales/leases/expiring", params={"within_days": 30}, headers=_headers()).json()["leases"][0]["lease_id"]

    first = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=_headers())
    assert first.status_code == 200
    second = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=_headers())
    assert second.status_code == 429
    assert second.json()["code"] == "REMINDER_TOO_FREQUENT"


def test_ac4_reminder_allowed_again_after_3_days(client, session_factory, seed_basic):
    lease_id = client.get("/api/sales/leases/expiring", params={"within_days": 30}, headers=_headers()).json()["leases"][0]["lease_id"]

    first = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=_headers())
    assert first.status_code == 200

    # Backdate the stored reminder to 4 days ago: outside the 3-day window.
    with session_factory() as session, session.begin():
        reminder = session.query(Reminder).filter(Reminder.lease_id == uuid.UUID(lease_id)).one()
        reminder.created_at = datetime.now(timezone.utc) - timedelta(days=4)

    again = client.post(f"/api/sales/leases/{lease_id}/remind-member-manager", headers=_headers())
    assert again.status_code == 200


def test_expiring_returns_required_fields(client, seed_basic):
    resp = client.get("/api/sales/leases/expiring", params={"within_days": 30}, headers=_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert body["leases"], "expected at least one expiring lease"
    lease = body["leases"][0]
    for field in (
        "enterprise_name",
        "unit_code",
        "seat_count",
        "end_date",
        "days_remaining",
        "contract_no",
        "original_consultant",
        "handover_manager",
    ):
        assert field in lease
