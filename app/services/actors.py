"""Actor resolution.

This ticket has no IAM dependency (the requirement says a stub is fine), so the
actor is read from request headers behind a single dependency that is the
documented integration point for the S2-IAM ticket later. Swapping this one
function for an IAM client is the entire integration.

Roles: consultant < supervisor < manager < admin. "主管及以上"
(supervisor and above) may see the full reservation detail.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Header, HTTPException

ROLE_RANK = {"consultant": 1, "supervisor": 2, "manager": 3, "admin": 4}


@dataclass(frozen=True)
class Actor:
    actor_id: uuid.UUID
    name: str
    role: str
    org_id: uuid.UUID
    site_id: uuid.UUID

    @property
    def is_supervisor_or_above(self) -> bool:
        return ROLE_RANK.get(self.role, 0) >= ROLE_RANK["supervisor"]


def get_actor(
    x_actor_id: str = Header(default="00000000-0000-0000-0000-0000000000aa"),
    x_actor_role: str = Header(default="consultant"),
    x_actor_name: str = Header(default="Consultant A"),
    x_org_id: str = Header(default="11111111-1111-1111-1111-111111111111"),
    x_site_id: str = Header(default="22222222-2222-2222-2222-222222222222"),
) -> Actor:
    if x_actor_role not in ROLE_RANK:
        raise HTTPException(status_code=400, detail="unknown role")
    try:
        return Actor(
            actor_id=uuid.UUID(x_actor_id),
            name=x_actor_name,
            role=x_actor_role,
            org_id=uuid.UUID(x_org_id),
            site_id=uuid.UUID(x_site_id),
        )
    except ValueError as exc:  # malformed uuid
        raise HTTPException(status_code=400, detail="malformed actor header") from exc
