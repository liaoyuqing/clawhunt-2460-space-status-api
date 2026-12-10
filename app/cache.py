"""Space-status cache on Redis with 60s TTL and active invalidation.

The cache stores the *role-independent* raw snapshot (unit rows + lease +
reservation facts). Visibility filtering happens after the cache read, so a
payload cached for one viewer can never leak another viewer's hidden fields.

Redis is optional: with no REDIS_URL the cache is an in-process dict with the
same TTL semantics, which keeps a bare pytest run working with no middleware.
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from .config import settings

_PREFIX = "space-status"
_local: dict[str, tuple[float, str]] = {}


def _key(org_id: uuid.UUID, site_id: uuid.UUID, building: str | None, floor: int | None, day: str) -> str:
    return f"{_PREFIX}:{org_id}:{site_id}:{building or '*'}:{floor if floor is not None else '*'}:{day}"


def _redis():
    url = settings().redis_url
    if not url:
        return None
    try:
        import redis  # imported lazily so a missing package never breaks a bare run

        return redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
    except Exception:
        return None


def get_snapshot(key_parts: tuple[uuid.UUID, uuid.UUID, str | None, int | None, str]) -> tuple[dict[str, Any] | None, str]:
    """Return (snapshot, 'hit'|'miss'). Never raises on a cache failure."""
    key = _key(*key_parts)
    client = _redis()
    if client is not None:
        try:
            raw = client.get(key)
            if raw is not None:
                return json.loads(raw), "hit"
            return None, "miss"
        except Exception:
            return None, "miss"
    now = time.time()
    entry = _local.get(key)
    if entry and entry[0] > now:
        return json.loads(entry[1]), "hit"
    if entry:
        _local.pop(key, None)
    return None, "miss"


def put_snapshot(key_parts: tuple[uuid.UUID, uuid.UUID, str | None, int | None, str], snapshot: dict[str, Any]) -> None:
    key = _key(*key_parts)
    ttl = settings().cache_ttl_seconds
    client = _redis()
    if client is not None:
        try:
            client.set(key, json.dumps(snapshot, default=str), ex=ttl)
            return
        except Exception:
            pass
    _local[key] = (time.time() + ttl, json.dumps(snapshot, default=str))


def invalidate_site(org_id: uuid.UUID, site_id: uuid.UUID) -> int:
    """Drop every cached status page of a site. Called on lease/reservation change."""
    prefix = f"{_PREFIX}:{org_id}:{site_id}:"
    removed = 0
    client = _redis()
    if client is not None:
        try:
            for key in client.scan_iter(match=prefix + "*"):
                removed += int(client.delete(key))
        except Exception:
            pass
    for key in [k for k in _local if k.startswith(prefix)]:
        _local.pop(key, None)
        removed += 1
    return removed


def cache_backend() -> str:
    return "redis" if _redis() is not None else "memory"
