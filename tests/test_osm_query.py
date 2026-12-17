"""Overpass への問い合わせの組み立てと、応答の読み方。"""

from urllib.parse import parse_qs

import httpx
import pytest

from app.categories import CategoryDictionary, load_categories
from app.models import CityArea, PrefectureArea
from app.providers.base import ProviderError
from app.providers.osm import OverpassProvider

DICT = CategoryDictionary(load_categories())

# 住所のタグが無い要素。OSM の店の多くはこの形
NO_ADDRESS = {
    "type": "node",
    "id": 1,
    "lat": 35.44,
    "lon": 139.64,
    "tags": {"name": "みなと書房", "shop": "books"},
}


async def run(keyword, area=None, *, response=None, **kwargs):
    """1 回検索して、送ったリクエストと結果を返す。"""
    sent = []

    def handler(request):
        sent.append(request)
        return response or httpx.Response(200, json={"elements": [NO_ADDRESS]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OverpassProvider(client=client, **kwargs)
        results = await provider.search(DICT.normalize(keyword), area, 60)
    query = parse_qs(sent[0].content.decode())["data"][0]
    return sent[0], query, results


async def test_sends_user_agent():
    """既定の python-httpx のままだと、overpass-api.de は 406 を返す。"""
    request, _, _ = await run("書店", user_agent="example/1.0")
    assert request.headers["user-agent"] == "example/1.0"


async def test_known_category_searches_by_tag():
    _, query, _ = await run("本屋")
    assert 'nwr["shop"="books"]["name"]' in query
    assert "~" not in query.split("->.a;")[1]


async def test_category_with_two_tags_searches_both():
    _, query, _ = await run("薬局")
    assert 'nwr["shop"="chemist"]' in query
    assert 'nwr["amenity"="pharmacy"]' in query


async def test_free_text_searches_by_name_literally():
    """正規表現の記号や引用符は、文字として扱う。"""
    _, query, _ = await run('A+B "店"')
    assert 'nwr["name"~"A\\\\+B \\"店\\"",i]' in query


async def test_prefecture_is_narrowed_on_the_server():
    area = PrefectureArea(type="prefecture", value="神奈川県")
    _, query, results = await run("書店", area)
    assert 'area["admin_level"="4"]["name"~"^神奈川県(都|道|府|県)?$"]->.a;' in query
    assert "(area.a)" in query
    # 住所のタグが無くても、範囲の中だと分かっているので都道府県を埋める（埋めないと後の絞り込みで消える）
    assert results[0].prefecture == "神奈川県"


async def test_city_is_narrowed_on_the_server():
    _, query, results = await run("書店", CityArea(type="city", value="横浜市"))
    assert 'area["admin_level"~"^(7|8)$"]["name"="横浜市"]->.a;' in query
    assert results[0].city == "横浜市"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(406, text="Not Acceptable"),
        httpx.Response(200, text="<html>busy</html>"),
        # 時間切れは 200 と空の結果で返り、remark にだけ理由が入る
        httpx.Response(
            200, json={"elements": [], "remark": "runtime error: Query timed out in ..."}
        ),
    ],
)
async def test_failures_raise_provider_error(response):
    with pytest.raises(ProviderError):
        await run("書店", response=response)
