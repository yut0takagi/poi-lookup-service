"""OpenStreetMap Overpass API provider (free, ODbL).

Used as a fallback/complement to Google Places. Searches named nodes/ways/
relations matching the keyword, restricted to Japan or the requested bbox/circle.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import httpx

from app.categories import NormalizedKeyword
from app.models import Area, BBoxArea, CircleArea, POI
from app.normalizer import normalize_osm_element
from app.providers.base import ProviderError

DEFAULT_ENDPOINT = "https://overpass-api.de/api/interpreter"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


class OverpassProvider:
    name = "osm"

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout_s: float = 25.0,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.endpoint = endpoint
        self.timeout_s = timeout_s
        self._client = client

    def _area_filter(self, area: Area | None) -> str:
        """Overpass spatial filter clause appended to each element query."""
        if isinstance(area, BBoxArea):
            return f"({area.min_lat},{area.min_lng},{area.max_lat},{area.max_lng})"
        if isinstance(area, CircleArea):
            return f"(around:{area.radius_m},{area.lat},{area.lng})"
        # Whole of Japan.
        return '(area.jp)'

    def _build_query(self, query: NormalizedKeyword, area: Area | None, limit: int) -> str:
        needle = _escape(query.google_query)
        spatial = self._area_filter(area)
        preamble = ""
        if spatial == "(area.jp)":
            preamble = 'area["ISO3166-1"="JP"][admin_level=2]->.jp;\n'
        name_re = f'["name"~"{needle}",i]'
        return (
            f"[out:json][timeout:{int(self.timeout_s)}];\n"
            f"{preamble}"
            f"(\n"
            f"  node{name_re}{spatial};\n"
            f"  way{name_re}{spatial};\n"
            f"  relation{name_re}{spatial};\n"
            f");\n"
            f"out center {limit};\n"
        )

    async def search(
        self,
        query: NormalizedKeyword,
        area: Area | None,
        max_results: int,
    ) -> list[POI]:
        ql = self._build_query(query, area, max_results)
        owns = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout_s)
        now = datetime.now(timezone.utc)
        try:
            try:
                resp = await client.post(self.endpoint, data={"data": ql})
            except httpx.HTTPError as exc:
                raise ProviderError(f"Overpass request failed: {exc}") from exc
            if resp.status_code != 200:
                raise ProviderError(
                    f"Overpass returned {resp.status_code}: {resp.text[:200]}"
                )
            data = resp.json()
        finally:
            if owns:
                await client.aclose()

        results: list[POI] = []
        for element in data.get("elements", []):
            poi = normalize_osm_element(element, retrieved_at=now)
            if poi is not None:
                results.append(poi)
        return results
