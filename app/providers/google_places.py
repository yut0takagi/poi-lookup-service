"""Google Places API (New) provider — Text Search (`places:searchText`).

Field Mask keeps requests cheap (Essentials tier). Coordinates and address are
normalized to the unified POI schema. Requires a Places API key.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import httpx

from app.categories import NormalizedKeyword
from app.models import Area, BBoxArea, CircleArea, CityArea, POI, PrefectureArea
from app.normalizer import normalize_google_place
from app.providers.base import ProviderError

DEFAULT_ENDPOINT = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.types",
        "places.nationalPhoneNumber",
        "places.internationalPhoneNumber",
        "places.websiteUri",
        "nextPageToken",
    ]
)
PAGE_SIZE = 20  # searchText maximum


class GooglePlacesProvider:
    name = "google_places"

    def __init__(
        self,
        api_key: Optional[str],
        timeout_s: float = 15.0,
        client: Optional[httpx.AsyncClient] = None,
        endpoint: str = DEFAULT_ENDPOINT,
    ):
        if not api_key:
            raise ValueError("GooglePlacesProvider requires a Places API key (POI_PLACES_API_KEY)")
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.endpoint = endpoint
        self._client = client

    def _text_query(self, query: NormalizedKeyword, area: Area | None) -> str:
        text = query.google_query
        if isinstance(area, (PrefectureArea, CityArea)):
            text = f"{text} {area.value}"
        return text

    def _location_param(self, area: Area | None) -> dict:
        if isinstance(area, CircleArea):
            return {
                "locationBias": {
                    "circle": {
                        "center": {"latitude": area.lat, "longitude": area.lng},
                        "radius": area.radius_m,
                    }
                }
            }
        if isinstance(area, BBoxArea):
            return {
                "locationRestriction": {
                    "rectangle": {
                        "low": {"latitude": area.min_lat, "longitude": area.min_lng},
                        "high": {"latitude": area.max_lat, "longitude": area.max_lng},
                    }
                }
            }
        return {}

    async def search(
        self,
        query: NormalizedKeyword,
        area: Area | None,
        max_results: int,
    ) -> list[POI]:
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        }
        base_body: dict = {
            "textQuery": self._text_query(query, area),
            "languageCode": "ja",
            "regionCode": "JP",
            "pageSize": min(PAGE_SIZE, max_results),
        }
        base_body.update(self._location_param(area))

        owns = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self.timeout_s)
        now = datetime.now(timezone.utc)
        results: list[POI] = []
        page_token: Optional[str] = None
        try:
            while len(results) < max_results:
                body = dict(base_body)
                if page_token:
                    body["pageToken"] = page_token
                try:
                    resp = await client.post(self.endpoint, headers=headers, json=body)
                except httpx.HTTPError as exc:
                    raise ProviderError(f"Places request failed: {exc}") from exc
                if resp.status_code != 200:
                    raise ProviderError(
                        f"Places API returned {resp.status_code}: {resp.text[:200]}"
                    )
                data = resp.json()
                for place in data.get("places", []):
                    poi = normalize_google_place(place, retrieved_at=now)
                    if poi is not None:
                        results.append(poi)
                page_token = data.get("nextPageToken")
                if not page_token:
                    break
        finally:
            if owns:
                await client.aclose()
        return results
