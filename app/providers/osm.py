"""OpenStreetMap Overpass API provider (free, ODbL).

Used on its own or as a fallback/complement to Google Places. Known business
categories are searched by OSM tag (fast, and finds shops whose name does not
contain the category word); anything else is matched against the name.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx

from app.categories import NormalizedKeyword
from app.models import POI, Area, BBoxArea, CircleArea, CityArea, PrefectureArea
from app.normalizer import normalize_osm_element
from app.providers.base import ProviderError

DEFAULT_ENDPOINT = "https://overpass-api.de/api/interpreter"
# overpass-api.de rejects the default "python-httpx/x.y" with 406.
DEFAULT_USER_AGENT = "poi-search-client/0.1"

_REGEX_SPECIAL = re.compile(r"([\\.\[\]{}()*+?^$|])")


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _escape_regex(text: str) -> str:
    """Escape regex metacharacters, then the result for an Overpass QL string."""
    return _escape(_REGEX_SPECIAL.sub(r"\\\1", text))


class OverpassProvider:
    name = "osm"

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout_s: float = 25.0,
        client: httpx.AsyncClient | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
    ):
        self.endpoint = endpoint
        self.timeout_s = timeout_s
        self.user_agent = user_agent
        self._client = client

    def _area_statement(self, area: Area | None) -> str:
        """Statement that loads the search area into `.a` (empty if not needed)."""
        if isinstance(area, BBoxArea | CircleArea):
            return ""
        if isinstance(area, PrefectureArea):
            # "神奈川" と "神奈川県" のどちらでも当たるようにする
            name = _escape_regex(area.value.strip())
            return f'area["admin_level"="4"]["name"~"^{name}(都|道|府|県)?$"]->.a;\n'
        if isinstance(area, CityArea):
            # 7 = 市町村と特別区、8 = 政令指定都市の区
            name = _escape(area.value.strip())
            return f'area["admin_level"~"^(7|8)$"]["name"="{name}"]->.a;\n'
        return 'area["ISO3166-1"="JP"]["admin_level"="2"]->.a;\n'

    def _area_filter(self, area: Area | None) -> str:
        """Overpass spatial filter clause appended to each element query."""
        if isinstance(area, BBoxArea):
            return f"({area.min_lat},{area.min_lng},{area.max_lat},{area.max_lng})"
        if isinstance(area, CircleArea):
            return f"(around:{area.radius_m},{area.lat},{area.lng})"
        return "(area.a)"

    def _selectors(self, query: NormalizedKeyword) -> list[str]:
        if query.osm_tags:
            pairs = (tag.split("=", 1) for tag in query.osm_tags)
            return [f'["{_escape(k)}"="{_escape(v)}"]["name"]' for k, v in pairs]
        return [f'["name"~"{_escape_regex(query.google_query)}",i]']

    def _build_query(self, query: NormalizedKeyword, area: Area | None, limit: int) -> str:
        spatial = self._area_filter(area)
        clauses = "".join(f"  nwr{s}{spatial};\n" for s in self._selectors(query))
        return (
            f"[out:json][timeout:{int(self.timeout_s)}];\n"
            f"{self._area_statement(area)}"
            f"(\n{clauses});\n"
            f"out center {limit};\n"
        )

    async def _fetch(self, ql: str) -> dict:
        owns = self._client is None
        # サーバー側の時間切れ（timeout_s）の応答を受け取れるよう、少し長く待つ
        client = self._client or httpx.AsyncClient(timeout=self.timeout_s + 5)
        try:
            resp = await client.post(
                self.endpoint, data={"data": ql}, headers={"User-Agent": self.user_agent}
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Overpass request failed: {type(exc).__name__} {exc}") from exc
        finally:
            if owns:
                await client.aclose()

        if resp.status_code != 200:
            raise ProviderError(f"Overpass returned {resp.status_code}: {resp.text[:200]}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError("Overpass returned a non-JSON response") from exc
        # A server-side timeout comes back as 200 with no elements and a remark.
        remark = str(data.get("remark", ""))
        if "error" in remark and not data.get("elements"):
            raise ProviderError(f"Overpass failed: {remark[:200]}")
        return data

    async def search(
        self,
        query: NormalizedKeyword,
        area: Area | None,
        max_results: int,
    ) -> list[POI]:
        data = await self._fetch(self._build_query(query, area, max_results))
        now = datetime.now(UTC)
        results: list[POI] = []
        for element in data.get("elements", []):
            poi = normalize_osm_element(element, retrieved_at=now)
            if poi is None:
                continue
            # Overpass already limited the results to this area. Most OSM shops have
            # no address tags, so record it here or the service's re-filter drops them.
            if isinstance(area, PrefectureArea) and not poi.prefecture:
                poi.prefecture = area.value.strip()
            elif isinstance(area, CityArea) and not poi.city:
                poi.city = area.value.strip()
            results.append(poi)
        return results
