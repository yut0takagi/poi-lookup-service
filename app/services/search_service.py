"""Search orchestration.

Pipeline: normalize keyword -> cache lookup -> query providers (primary first,
merge + dedup by place_id) -> cache store -> authoritative area filter -> truncate.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.area import filter_pois
from app.cache import Cache, make_cache_key
from app.categories import CategoryDictionary
from app.models import POI, QueryInfo, SearchRequest, SearchResponse
from app.providers.base import Provider, ProviderError

logger = logging.getLogger(__name__)


class SearchUnavailable(RuntimeError):
    """Every provider failed, so "no results" cannot be told apart from "not found"."""


class SearchService:
    def __init__(
        self,
        providers: list[Provider],
        cache: Cache,
        category_dict: CategoryDictionary,
    ):
        if not providers:
            raise ValueError("SearchService requires at least one provider")
        self.providers = providers
        self.cache = cache
        self.category_dict = category_dict

    @property
    def _provider_key(self) -> str:
        return "+".join(p.name for p in self.providers)

    async def _resolve(self, normalized, area, max_results) -> list[POI]:
        merged: dict[str, POI] = {}
        failures = 0
        for provider in self.providers:
            try:
                pois = await provider.search(normalized, area, max_results)
            except ProviderError as exc:
                # e.g. quota/budget/auth failure — skip this provider and let
                # the next (often the free OSM fallback) supply results.
                logger.warning("provider %s failed: %s", provider.name, exc)
                failures += 1
                continue
            for poi in pois:
                merged.setdefault(poi.place_id, poi)
        if failures == len(self.providers):
            raise SearchUnavailable("all providers failed")
        return list(merged.values())

    async def search(self, req: SearchRequest) -> SearchResponse:
        normalized = self.category_dict.normalize(req.keyword)
        key = make_cache_key(self._provider_key, normalized, req.area, req.max_results)

        results = await self.cache.get(key)
        if results is None:
            results = await self._resolve(normalized, req.area, req.max_results)
            await self.cache.set(key, results)

        filtered = filter_pois(results, req.area)
        truncated = filtered[: req.max_results]

        query = QueryInfo(
            keyword=req.keyword,
            normalized_keyword=normalized.google_query,
            area=req.area,
            retrieved_at=datetime.now(UTC),
        )
        return SearchResponse(query=query, count=len(truncated), results=truncated)
