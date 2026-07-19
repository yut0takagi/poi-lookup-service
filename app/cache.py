"""Query result cache with a hard TTL.

Google Places TOS forbids caching place data beyond 30 days, so the default TTL
is 30 days and expired entries are treated as misses. The `Cache` protocol lets
Firestore/Redis be swapped in for production; `InMemoryCache` is the local default.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional, Protocol

from app.categories import NormalizedKeyword
from app.models import Area, POI

THIRTY_DAYS_SECONDS = 30 * 86400


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def make_cache_key(
    provider: str,
    query: NormalizedKeyword,
    area: Area | None,
    max_results: int,
) -> str:
    area_repr = (
        json.dumps(area.model_dump(), sort_keys=True, default=str) if area is not None else "none"
    )
    q = query.key or query.google_query
    return f"{provider}|{q}|{area_repr}|{max_results}"


class Cache(Protocol):
    async def get(self, key: str) -> Optional[list[POI]]:
        ...

    async def set(self, key: str, results: list[POI]) -> None:
        ...


@dataclass
class _Entry:
    results: list[POI]
    stored_at: datetime


@dataclass
class InMemoryCache:
    ttl_seconds: int = THIRTY_DAYS_SECONDS
    clock: Callable[[], datetime] = _utcnow
    _store: dict[str, _Entry] = field(default_factory=dict)

    async def get(self, key: str) -> Optional[list[POI]]:
        entry = self._store.get(key)
        if entry is None:
            return None
        age = (self.clock() - entry.stored_at).total_seconds()
        if age > self.ttl_seconds:
            del self._store[key]
            return None
        return list(entry.results)

    async def set(self, key: str, results: list[POI]) -> None:
        self._store[key] = _Entry(results=list(results), stored_at=self.clock())

    def clear(self) -> None:
        self._store.clear()
