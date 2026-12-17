"""Cost-control behavior: minimal (Pro-tier) field mask by default, an in-app
monthly call budget, and graceful fallback to the next provider on error."""

from datetime import UTC, datetime

import httpx
import pytest

from app.cache import InMemoryCache
from app.categories import CategoryDictionary, NormalizedKeyword, load_categories
from app.models import POI, SearchRequest
from app.providers.base import ProviderError
from app.providers.google_places import GooglePlacesProvider
from app.services.search_service import SearchService, SearchUnavailable

DICT = CategoryDictionary(load_categories())


def norm(kw):
    return DICT.normalize(kw)


def _places_response():
    return httpx.Response(
        200,
        json={
            "places": [
                {
                    "id": "p1",
                    "displayName": {"text": "カフェ A"},
                    "formattedAddress": "東京都渋谷区1-1",
                    "location": {"latitude": 35.66, "longitude": 139.70},
                    "types": ["school"],
                }
            ]
        },
    )


def _client_capturing(captured):
    def handler(request: httpx.Request) -> httpx.Response:
        captured["field_mask"] = request.headers.get("X-Goog-FieldMask", "")
        captured["calls"] = captured.get("calls", 0) + 1
        return _places_response()

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_default_field_mask_is_pro_tier_only():
    captured = {}
    client = _client_capturing(captured)
    provider = GooglePlacesProvider(api_key="k", client=client)
    await provider.search(norm("カフェ"), area=None, max_results=20)
    await client.aclose()
    mask = captured["field_mask"]
    assert "places.location" in mask
    assert "places.types" in mask
    # Enterprise (contact) fields must NOT be requested by default.
    assert "nationalPhoneNumber" not in mask
    assert "websiteUri" not in mask


async def test_contact_fields_opt_in_adds_enterprise_fields():
    captured = {}
    client = _client_capturing(captured)
    provider = GooglePlacesProvider(api_key="k", client=client, contact_fields=True)
    await provider.search(norm("カフェ"), area=None, max_results=20)
    await client.aclose()
    assert "websiteUri" in captured["field_mask"]
    assert "nationalPhoneNumber" in captured["field_mask"]


async def test_monthly_budget_stops_calls_and_raises_when_exhausted():
    captured = {}
    client = _client_capturing(captured)
    fixed = datetime(2026, 7, 1, tzinfo=UTC)
    provider = GooglePlacesProvider(
        api_key="k", client=client, monthly_limit=1, clock=lambda: fixed
    )
    # First search consumes the single allowed call.
    r1 = await provider.search(norm("カフェ"), area=None, max_results=20)
    assert len(r1) == 1
    # Second search is over budget -> raises so the service can fall back.
    with pytest.raises(ProviderError):
        await provider.search(norm("書店"), area=None, max_results=20)
    await client.aclose()
    assert captured["calls"] == 1  # no extra billable call made


class _RaisingProvider:
    name = "google_places"

    async def search(self, query: NormalizedKeyword, area, max_results):
        raise ProviderError("budget reached")


class _OkProvider:
    name = "osm"

    async def search(self, query: NormalizedKeyword, area, max_results):
        return [
            POI(
                place_id="osm:1",
                name="OSM店舗",
                address="東京都渋谷区1-1",
                lat=35.66,
                lng=139.70,
                source="osm",
                retrieved_at=datetime(2026, 7, 19, tzinfo=UTC),
            )
        ]


class _FlakyProvider(_OkProvider):
    """1 回目だけ失敗する。"""

    calls = 0

    async def search(self, query: NormalizedKeyword, area, max_results):
        self.calls += 1
        if self.calls == 1:
            raise ProviderError("busy")
        return await super().search(query, area, max_results)


async def test_service_falls_back_when_a_provider_errors():
    svc = SearchService(
        providers=[_RaisingProvider(), _OkProvider()],
        cache=InMemoryCache(),
        category_dict=DICT,
    )
    resp = await svc.search(SearchRequest(keyword="カフェ"))
    assert resp.count == 1
    assert resp.results[0].source == "osm"


async def test_service_raises_only_if_all_providers_error():
    svc = SearchService(
        providers=[_RaisingProvider()],
        cache=InMemoryCache(),
        category_dict=DICT,
    )
    # 0 件と区別できるよう、全部だめだったときはエラーにする
    with pytest.raises(SearchUnavailable):
        await svc.search(SearchRequest(keyword="カフェ"))


async def test_failure_is_not_cached():
    """失敗を空の結果として覚えると、直ったあとも 30 日間 0 件のままになる。"""
    flaky = _FlakyProvider()
    svc = SearchService(providers=[flaky], cache=InMemoryCache(), category_dict=DICT)
    with pytest.raises(SearchUnavailable):
        await svc.search(SearchRequest(keyword="カフェ"))
    resp = await svc.search(SearchRequest(keyword="カフェ"))
    assert resp.count == 1
