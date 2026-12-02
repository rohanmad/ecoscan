"""A small key-value cache in SQLite, with per-read TTL checks.

Open Food Facts is a free public service, so every product and category lookup goes through here.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy import (
    Column,
    Float,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    insert,
    select,
)

MISS: Any = object()

metadata = MetaData()
entries = Table(
    "cache_entries",
    metadata,
    Column("key", String, primary_key=True),
    Column("value", Text, nullable=False),
    Column("stored_at", Float, nullable=False),
)


class Cache:
    def __init__(self, url: str, clock: Callable[[], float] = time.time):
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=connect_args)
        metadata.create_all(self.engine)
        self._clock = clock

    def get(self, key: str, ttl_seconds: float) -> Any:
        """Return the cached value, or MISS if absent or older than ttl_seconds."""
        with self.engine.connect() as conn:
            row = conn.execute(
                select(entries.c.value, entries.c.stored_at).where(entries.c.key == key)
            ).first()
        if row is None or self._clock() - row.stored_at > ttl_seconds:
            return MISS
        return json.loads(row.value)

    def get_stale(self, key: str) -> Any:
        """Return the cached value even if it has expired, or MISS if nothing was ever stored.

        Used as a fallback when Open Food Facts is unavailable, so users keep seeing the last known
        data instead of an error.
        """
        with self.engine.connect() as conn:
            row = conn.execute(select(entries.c.value).where(entries.c.key == key)).first()
        return MISS if row is None else json.loads(row.value)

    def set(self, key: str, value: Any) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(entries).where(entries.c.key == key))
            conn.execute(
                insert(entries).values(key=key, value=json.dumps(value), stored_at=self._clock())
            )

    def dispose(self) -> None:
        self.engine.dispose()
