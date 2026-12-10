"""The OpenAPI document must expose the four required paths."""
from __future__ import annotations

from app.main import app

REQUIRED = [
    "/api/sales/space-status",
    "/api/sales/space-status/summary",
    "/api/sales/leases/expiring",
    "/api/sales/leases/{lease_id}/remind-member-manager",
]


def test_openapi_contains_four_paths():
    schema = app.openapi()
    for path in REQUIRED:
        assert path in schema["paths"], f"missing {path}"
