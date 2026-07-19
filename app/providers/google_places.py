"""Google Places API (New) provider — Text Search (`places:searchText`).

Cost control:
- The default field mask requests only **Pro-tier** fields (id/displayName/
  formattedAddress/location/types), which bill at the Text Search *Pro* SKU
  (5,000 free calls/month). Contact fields (phone/website) are Enterprise-tier
  (1,000 free/month) and are opt-in via `contact_fields=True`.
- An optional in-process monthly call budget stops issuing billable requests
  once the limit is reached, so the search service can fall back to a free
  provider (OSM). The authoritative hard cap is still the GCP API quota.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.categories import NormalizedKeyword
from app.models import POI, Area, BBoxArea, CircleArea, CityArea, PrefectureArea
from app.normalizer import normalize_google_place
from app.providers.base import ProviderError

DEFAULT_ENDPOINT = "https://places.googleapis.com/v1/places:searchText"

# Pro-tier response fields (Text Search Pro SKU, 5,000 free calls/month).
PRO_FIELDS = [
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.types",
]
# Enterprise-tier contact fields (Text Search Enterprise SKU, 1,000 free/month).
CONTACT_FIELDS = [
    "places.nationalPhoneNumber",
    "places.internationalPhoneNumber",
    "places.websiteUri",
]
PAGE_SIZE = 20  # searchText maximum


def build_field_mask(contact_fields: bool) -> str:
    fields = list(PRO_FIELDS)
    if contact_fields:
        fields += CONTACT_FIELDS
    fields.append("nextPageToken")
    return ",".join(fields)


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class MonthlyCallBudget:
    """Best-effort in-process cap on billable calls per calendar month.

    limit <= 0 disables the cap. Not shared across processes/instances — the
    GCP API quota is the authoritative global limit.
    """

    limit: int
    clock: Callable[[], datetime] = _utcnow
    _month: str = ""
    _count: int = 0

    def _roll(self) -> None:
        m = self.clock().strftime("%Y-%m")
        if m != self._month:
            self._month, self._count = m, 0

    def allow(self) -> bool:
        if self.limit <= 0:
            return True
        self._roll()
        return self._count < self.limit

    def record(self) -> None:
        self._roll()
        self._count += 1


class GooglePlacesProvider:
    name = "google_places"

    def __init__(
        self,
        api_key: str | None,
        timeout_s: float = 15.0,
        client: httpx.AsyncClient | None = None,
        endpoint: str = DEFAULT_ENDPOINT,
        contact_fields: bool = False,
        monthly_limit: int = 0,
        clock: Callable[[], datetime] = _utcnow,
    ):
        if not api_key:
            raise ValueError("GooglePlacesProvider requires a Places API key (POI_PLACES_API_KEY)")
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.endpoint = endpoint
        self._client = client
        self.contact_fields = contact_fields
        self.field_mask = build_field_mask(contact_fields)
        self.budget = MonthlyCallBudget(limit=monthly_limit, clock=clock)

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
            "X-Goog-FieldMask": self.field_mask,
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
        now = datetime.now(UTC)
        results: list[POI] = []
        page_token: str | None = None
        try:
            while len(results) < max_results:
                if not self.budget.allow():
                    if not results:
                        raise ProviderError(
                            f"Places monthly budget reached ({self.budget.limit})"
                        )
                    break
                body = dict(base_body)
                if page_token:
                    body["pageToken"] = page_token
                try:
                    resp = await client.post(self.endpoint, headers=headers, json=body)
                except httpx.HTTPError as exc:
                    raise ProviderError(f"Places request failed: {exc}") from exc
                self.budget.record()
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
