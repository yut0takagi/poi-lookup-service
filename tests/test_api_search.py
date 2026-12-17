import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.base import ProviderError


@pytest.fixture
def client():
    return TestClient(create_app())


@pytest.mark.parametrize("path", ["/healthz", "/v1/health"])
def test_healthz(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_search_cafe_returns_results(client):
    r = client.post("/v1/search", json={"keyword": "カフェ"})
    assert r.status_code == 200
    body = r.json()
    assert body["query"]["normalized_keyword"] == "カフェ"
    assert body["count"] >= 3
    assert all("カフェ" in p["name"] for p in body["results"])


def test_search_with_prefecture_area_filters(client):
    r = client.post(
        "/v1/search",
        json={"keyword": "カフェ", "area": {"type": "prefecture", "value": "神奈川県"}},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 1
    assert all(p["prefecture"] == "神奈川県" for p in body["results"])


def test_search_csv_format_returns_csv(client):
    r = client.post("/v1/search", json={"keyword": "カフェ", "format": "csv"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith(b"\xef\xbb\xbf")  # BOM


def test_search_rejects_empty_keyword(client):
    r = client.post("/v1/search", json={"keyword": ""})
    assert r.status_code == 422


def test_categories_endpoint(client):
    r = client.get("/v1/categories")
    assert r.status_code == 200
    keys = {c["key"] for c in r.json()["categories"]}
    assert "cafe" in keys
    assert "convenience_store" in keys


def test_search_unknown_keyword_returns_empty(client):
    r = client.post("/v1/search", json={"keyword": "存在しない業態xyz"})
    assert r.status_code == 200
    assert r.json()["count"] == 0


def test_search_returns_502_when_providers_fail(client, monkeypatch):
    async def fail(*_args):
        raise ProviderError("busy")

    provider = client.app.state.container.search_service.providers[0]
    monkeypatch.setattr(provider, "search", fail)
    r = client.post("/v1/search", json={"keyword": "カフェ"})
    assert r.status_code == 502
    assert "検索先のサーバー" in r.json()["detail"]
