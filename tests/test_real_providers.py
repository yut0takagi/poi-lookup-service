import httpx
import pytest

from app.categories import CategoryDictionary, load_categories
from app.models import PrefectureArea
from app.providers.base import ProviderError
from app.providers.google_places import GooglePlacesProvider
from app.providers.osm import OverpassProvider

DICT = CategoryDictionary(load_categories())


def norm(kw):
    return DICT.normalize(kw)


# --- Google Places ---------------------------------------------------------


def test_google_requires_api_key():
    with pytest.raises(ValueError):
        GooglePlacesProvider(api_key=None)


async def test_google_parses_places_and_sends_auth():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = request.headers
        captured["body"] = request.read().decode()
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "ChIJx",
                        "displayName": {"text": "公文式 渋谷教室"},
                        "formattedAddress": "日本、〒150-0002 東京都渋谷区渋谷1-2-3",
                        "location": {"latitude": 35.6598, "longitude": 139.7024},
                        "types": ["school"],
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GooglePlacesProvider(api_key="secret", client=client)
    results = await provider.search(
        norm("くもん"), area=PrefectureArea(type="prefecture", value="東京都"), max_results=20
    )
    await client.aclose()

    assert len(results) == 1
    assert results[0].source == "google_places"
    assert results[0].prefecture == "東京都"
    assert captured["headers"]["X-Goog-Api-Key"] == "secret"
    assert "displayName" in captured["headers"]["X-Goog-FieldMask"]
    assert "東京都" in captured["body"]  # prefecture appended to textQuery


async def test_google_raises_on_http_error():
    def handler(request):
        return httpx.Response(403, json={"error": {"message": "denied"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GooglePlacesProvider(api_key="secret", client=client)
    with pytest.raises(ProviderError):
        await provider.search(norm("くもん"), area=None, max_results=20)
    await client.aclose()


async def test_google_follows_pagination():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "places": [
                        {
                            "id": "p1",
                            "displayName": {"text": "店1"},
                            "location": {"latitude": 35.6, "longitude": 139.7},
                            "types": ["school"],
                        }
                    ],
                    "nextPageToken": "tok",
                },
            )
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "p2",
                        "displayName": {"text": "店2"},
                        "location": {"latitude": 35.7, "longitude": 139.8},
                        "types": ["school"],
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GooglePlacesProvider(api_key="k", client=client)
    results = await provider.search(norm("くもん"), area=None, max_results=100)
    await client.aclose()
    assert calls["n"] == 2
    assert {r.place_id for r in results} == {"p1", "p2"}


# --- OSM Overpass ----------------------------------------------------------


async def test_osm_parses_elements():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "node",
                        "id": 1,
                        "lat": 35.6598,
                        "lon": 139.7024,
                        "tags": {
                            "name": "公文式 渋谷",
                            "amenity": "school",
                            "addr:province": "東京都",
                            "addr:city": "渋谷区",
                        },
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OverpassProvider(client=client)
    results = await provider.search(norm("くもん"), area=None, max_results=60)
    await client.aclose()
    assert len(results) == 1
    assert results[0].source == "osm"


async def test_osm_raises_on_http_error():
    def handler(request):
        return httpx.Response(504, text="gateway timeout")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OverpassProvider(client=client)
    with pytest.raises(ProviderError):
        await provider.search(norm("くもん"), area=None, max_results=60)
    await client.aclose()
