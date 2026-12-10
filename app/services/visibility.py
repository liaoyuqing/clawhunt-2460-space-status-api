"""The visibility rule, isolated so it is unit-testable without HTTP.

Rule (from the requirement):
* every sales role may query space status;
* a rented unit shows its enterprise name to a consultant;
* a reservation held by *someone else* is shown to a consultant only as
  "他人预留" -- with neither the lead enterprise name nor the reserver;
* a supervisor or above sees the complete reservation detail.
"""
from __future__ import annotations

from typing import Any

OTHER_RESERVED_LABEL = "他人预留"


def reservation_visible_fields(
    reservation: dict[str, Any] | None, viewer_id: str, supervisor_or_above: bool
) -> dict[str, Any]:
    """Return the reservation-related fields a viewer is allowed to receive."""
    if reservation is None:
        return {
            "reservation_label": None,
            "lead_enterprise_name": None,
            "reserver_name": None,
            "reservation_expires_at": None,
        }
    own = str(reservation["reserver_id"]) == str(viewer_id)
    if supervisor_or_above or own:
        return {
            "reservation_label": None,
            "lead_enterprise_name": reservation["lead_enterprise_name"],
            "reserver_name": reservation["reserver_name"],
            "reservation_expires_at": reservation.get("expires_at"),
        }
    # A reservation held by someone else, seen by a plain consultant.
    return {
        "reservation_label": OTHER_RESERVED_LABEL,
        "lead_enterprise_name": None,
        "reserver_name": None,
        "reservation_expires_at": None,
    }


def assert_no_hidden_fields(payload: Any, forbidden_values: list[str]) -> int:
    """Recursively assert no forbidden value appears in the JSON payload.

    Returns the number of hits; the AC1 test asserts it is 0.
    """
    hits = 0
    needles = [v for v in forbidden_values if v]

    def walk(node: Any) -> None:
        nonlocal hits
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, str):
            if any(n in node for n in needles):
                hits += 1

    walk(payload)
    return hits
