"""Provider abstraction.

A provider turns a normalized keyword + area into a list of `POI` records.
The search *service* is responsible for authoritative area re-filtering, cache,
and truncation, so providers may return more candidates than `max_results`.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.categories import NormalizedKeyword
from app.models import Area, POI


@runtime_checkable
class Provider(Protocol):
    name: str

    async def search(
        self,
        query: NormalizedKeyword,
        area: Area | None,
        max_results: int,
    ) -> list[POI]:
        ...


class ProviderError(RuntimeError):
    """Raised when a provider fails to fulfil a request (network, auth, quota)."""
