"""Unit tests for the visibility helper (no HTTP)."""
from __future__ import annotations

from app.services.visibility import OTHER_RESERVED_LABEL, reservation_visible_fields


def test_consultant_sees_only_label_for_others_reservation():
    reservation = {
        "reserver_id": "bbbb",
        "lead_enterprise_name": "乙线索公司",
        "reserver_name": "顾问B",
        "expires_at": None,
    }
    fields = reservation_visible_fields(reservation, "aaaa", supervisor_or_above=False)
    assert fields["reservation_label"] == OTHER_RESERVED_LABEL
    assert fields["lead_enterprise_name"] is None
    assert fields["reserver_name"] is None


def test_owner_sees_own_reservation_detail():
    reservation = {
        "reserver_id": "aaaa",
        "lead_enterprise_name": "乙线索公司",
        "reserver_name": "顾问A",
        "expires_at": None,
    }
    fields = reservation_visible_fields(reservation, "aaaa", supervisor_or_above=False)
    assert fields["lead_enterprise_name"] == "乙线索公司"
    assert fields["reservation_label"] is None


def test_supervisor_sees_full_detail_of_others_reservation():
    reservation = {
        "reserver_id": "bbbb",
        "lead_enterprise_name": "乙线索公司",
        "reserver_name": "顾问B",
        "expires_at": None,
    }
    fields = reservation_visible_fields(reservation, "aaaa", supervisor_or_above=True)
    assert fields["lead_enterprise_name"] == "乙线索公司"
    assert fields["reserver_name"] == "顾问B"
    assert fields["reservation_label"] is None
