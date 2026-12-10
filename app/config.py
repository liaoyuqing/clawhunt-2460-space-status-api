"""Runtime settings. Every deployment value comes from the environment."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return default if raw in (None, "") else int(raw)


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str | None
    cache_ttl_seconds: int
    date_window_days: int
    reminder_window_days: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite+pysqlite:///./local.db"),
            redis_url=os.getenv("REDIS_URL") or None,
            cache_ttl_seconds=_int("SPACE_STATUS_CACHE_TTL", 60),
            date_window_days=_int("SPACE_STATUS_DATE_WINDOW_DAYS", 180),
            reminder_window_days=_int("REMINDER_WINDOW_DAYS", 3),
        )


def settings() -> Settings:
    return Settings.from_env()


DEFAULT_REMINDER_WINDOW = timedelta(days=3)
