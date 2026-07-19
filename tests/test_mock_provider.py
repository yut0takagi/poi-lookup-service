import pytest

from app.categories import CategoryDictionary, load_categories
from app.providers.mock import MockProvider

DICT = CategoryDictionary(load_categories())


@pytest.fixture
def provider():
    return MockProvider()


def norm(keyword: str):
    return DICT.normalize(keyword)


async def test_provider_name(provider):
    assert provider.name == "mock"


async def test_search_matched_category_returns_only_that_category(provider):
    results = await provider.search(norm("くもん"), area=None, max_results=100)
    assert len(results) >= 3
    assert all("公文" in p.name for p in results)
    assert all(p.source == "mock" for p in results)


async def test_search_parses_prefecture_and_city(provider):
    results = await provider.search(norm("くもん"), area=None, max_results=100)
    yokohama = next(p for p in results if p.place_id == "mock_kumon_003")
    assert yokohama.prefecture == "神奈川県"
    assert yokohama.city == "横浜市"


async def test_search_passthrough_matches_name_substring(provider):
    results = await provider.search(norm("マルハン"), area=None, max_results=100)
    assert any(p.place_id == "mock_pachinko_001" for p in results)


async def test_search_unknown_returns_empty(provider):
    results = await provider.search(norm("宇宙ステーション"), area=None, max_results=100)
    assert results == []


async def test_search_returns_valid_poi_objects(provider):
    results = await provider.search(norm("コンビニ"), area=None, max_results=100)
    assert len(results) >= 2
    for p in results:
        assert p.lat and p.lng
        assert p.retrieved_at is not None
