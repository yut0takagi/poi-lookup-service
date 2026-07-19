from datetime import datetime, timedelta, timezone

from app.cache import InMemoryCache, make_cache_key
from app.categories import CategoryDictionary, load_categories
from app.models import PrefectureArea

DICT = CategoryDictionary(load_categories())


class FakeClock:
    def __init__(self, start: datetime):
        self.t = start

    def advance(self, **kw):
        self.t = self.t + timedelta(**kw)

    def __call__(self) -> datetime:
        return self.t


def test_cache_key_is_deterministic_and_area_sensitive():
    n = DICT.normalize("くもん")
    k1 = make_cache_key("google_places", n, None, 60)
    k2 = make_cache_key("google_places", n, None, 60)
    k3 = make_cache_key("google_places", n, PrefectureArea(type="prefecture", value="東京都"), 60)
    assert k1 == k2
    assert k1 != k3


async def test_set_then_get_returns_results(poi_factory):
    cache = InMemoryCache(ttl_seconds=100)
    await cache.set("k", [poi_factory(place_id="a")])
    got = await cache.get("k")
    assert got is not None
    assert got[0].place_id == "a"


async def test_get_missing_key_returns_none():
    cache = InMemoryCache(ttl_seconds=100)
    assert await cache.get("nope") is None


async def test_entry_within_ttl_is_returned(poi_factory):
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    cache = InMemoryCache(ttl_seconds=30 * 86400, clock=clock)
    await cache.set("k", [poi_factory()])
    clock.advance(days=29)
    assert await cache.get("k") is not None


async def test_expired_entry_returns_none(poi_factory):
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    cache = InMemoryCache(ttl_seconds=30 * 86400, clock=clock)
    await cache.set("k", [poi_factory()])
    clock.advance(days=31)
    assert await cache.get("k") is None
