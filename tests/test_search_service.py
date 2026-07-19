from datetime import datetime, timezone

from app.cache import InMemoryCache
from app.categories import CategoryDictionary, NormalizedKeyword, load_categories
from app.models import POI, PrefectureArea, SearchRequest
from app.services.search_service import SearchService

DICT = CategoryDictionary(load_categories())
NOW = datetime(2026, 7, 19, tzinfo=timezone.utc)


def _poi(place_id, prefecture="東京都", city="渋谷区", lat=35.66, lng=139.70):
    return POI(
        place_id=place_id,
        name=f"店舗 {place_id}",
        address=f"{prefecture}{city}1-1",
        prefecture=prefecture,
        city=city,
        lat=lat,
        lng=lng,
        source="fake",
        retrieved_at=NOW,
    )


class FakeProvider:
    def __init__(self, name, pois):
        self.name = name
        self._pois = pois
        self.calls = 0

    async def search(self, query: NormalizedKeyword, area, max_results):
        self.calls += 1
        return list(self._pois)


def make_service(providers, cache=None):
    return SearchService(providers=providers, cache=cache or InMemoryCache(), category_dict=DICT)


async def test_search_sets_normalized_keyword():
    svc = make_service([FakeProvider("fake", [_poi("a")])])
    resp = await svc.search(SearchRequest(keyword="くもん"))
    assert resp.query.normalized_keyword == "公文式 教室"
    assert resp.count == 1


async def test_search_filters_by_area():
    provider = FakeProvider(
        "fake",
        [_poi("tokyo", prefecture="東京都"), _poi("osaka", prefecture="大阪府", lat=34.70, lng=135.50)],
    )
    svc = make_service([provider])
    resp = await svc.search(
        SearchRequest(keyword="くもん", area=PrefectureArea(type="prefecture", value="東京都"))
    )
    assert [p.place_id for p in resp.results] == ["tokyo"]


async def test_search_truncates_to_max_results():
    provider = FakeProvider("fake", [_poi(str(i)) for i in range(10)])
    svc = make_service([provider])
    resp = await svc.search(SearchRequest(keyword="くもん", max_results=3))
    assert resp.count == 3


async def test_second_identical_search_hits_cache():
    provider = FakeProvider("fake", [_poi("a")])
    svc = make_service([provider])
    req = SearchRequest(keyword="くもん")
    await svc.search(req)
    await svc.search(req)
    assert provider.calls == 1  # second call served from cache


async def test_different_area_does_not_share_cache():
    provider = FakeProvider("fake", [_poi("a")])
    svc = make_service([provider])
    await svc.search(SearchRequest(keyword="くもん"))
    await svc.search(
        SearchRequest(keyword="くもん", area=PrefectureArea(type="prefecture", value="東京都"))
    )
    assert provider.calls == 2


async def test_multiple_providers_are_deduped_by_place_id():
    primary = FakeProvider("primary", [_poi("shared"), _poi("only_primary")])
    fallback = FakeProvider("fallback", [_poi("shared"), _poi("only_fallback")])
    svc = make_service([primary, fallback])
    resp = await svc.search(SearchRequest(keyword="くもん", max_results=100))
    ids = sorted(p.place_id for p in resp.results)
    assert ids == ["only_fallback", "only_primary", "shared"]
