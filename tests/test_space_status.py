"""AC1 (reservation visibility) and AC2 (180-day window) end-to-end tests."""
from __future__ import annotations

from datetime import date, timedelta

from app.services.visibility import assert_no_hidden_fields
from tests.conftest import CONSULTANT_ID, SUPERVISOR_ID


def _headers(role="consultant", actor_id=None, name="Consultant A"):
    return {
        "X-Actor-Role": role,
        "X-Actor-Id": str(actor_id or CONSULTANT_ID),
        "X-Actor-Name": name,
    }


def test_ac1_consultant_cannot_see_others_reservation_detail(client, seed_basic):
    # Consultant queries the whole site.
    resp = client.get("/api/sales/space-status", headers=_headers("consultant"))
    assert resp.status_code == 200
    body = resp.json()

    # The unit reserved by the other consultant must be labelled only.
    reserved_units = [
        u for g in body["groups"] for u in g["units"] if u["unit_id"] == str(seed_basic["reserved_other"])
    ]
    assert len(reserved_units) == 1
    reserved = reserved_units[0]
    assert reserved["status"] == "reserved"
    assert reserved["reservation_label"] == "他人预留"
    assert reserved["lead_enterprise_name"] is None
    assert reserved["reserver_name"] is None

    # Recursive assertion: neither the lead enterprise name nor the reserver
    # name appears anywhere in the raw JSON payload (AC1 hard requirement).
    hits = assert_no_hidden_fields(body, ["乙线索公司", "顾问B"])
    assert hits == 0, f"hidden reservation fields leaked: {hits}"

    # The rented unit still shows its enterprise name to a consultant.
    rented = [u for g in body["groups"] for u in g["units"] if u["unit_id"] == str(seed_basic["rented"])][0]
    assert rented["status"] == "rented"
    assert rented["enterprise_name"] == "甲公司"


def test_ac1_supervisor_sees_full_reservation_on_same_unit(client, seed_basic):
    resp = client.get(
        "/api/sales/space-status",
        headers=_headers("supervisor", actor_id=SUPERVISOR_ID, name="Supervisor C"),
    )
    assert resp.status_code == 200
    body = resp.json()
    reserved = [
        u for g in body["groups"] for u in g["units"] if u["unit_id"] == str(seed_basic["reserved_other"])
    ][0]
    assert reserved["lead_enterprise_name"] == "乙线索公司"
    assert reserved["reserver_name"] == "顾问B"
    assert reserved["reservation_label"] is None


def test_ac2_date_beyond_180_days_is_422(client, seed_basic):
    target = date.today() + timedelta(days=181)
    resp = client.get(
        "/api/sales/space-status", params={"date": target.isoformat()}, headers=_headers()
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "DATE_OUT_OF_WINDOW"


def test_ac2_date_exactly_180_days_is_200(client, seed_basic):
    target = date.today() + timedelta(days=180)
    resp = client.get(
        "/api/sales/space-status", params={"date": target.isoformat()}, headers=_headers()
    )
    assert resp.status_code == 200
    assert resp.json()["date"] == target.isoformat()


def test_summary_exposes_numerator_and_denominator(client, seed_basic):
    resp = client.get("/api/sales/space-status/summary", headers=_headers())
    assert resp.status_code == 200
    body = resp.json()
    occ = body["totals"]["occupancy_rate"]
    assert {"numerator", "denominator", "rate"} <= set(occ)
    assert occ["denominator"] == body["totals"]["total_rentable_seats"]
    assert body["totals"]["total_rentable_seats"] == 12  # 4 + 6 + 2 seats
    assert body["totals"]["rented_seats"] == 4
    assert body["totals"]["reserved_seats"] == 6
    assert body["totals"]["vacant_seats"] == 2
