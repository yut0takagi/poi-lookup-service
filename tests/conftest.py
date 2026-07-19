from datetime import UTC, datetime

import pytest

from app.models import POI


def make_poi(**overrides) -> POI:
    base = dict(
        place_id="ChIJ_test",
        name="テスト店舗",
        address="東京都渋谷区渋谷1-2-3",
        prefecture="東京都",
        city="渋谷区",
        lat=35.6598,
        lng=139.7024,
        category=["school"],
        source="mock",
        retrieved_at=datetime(2026, 7, 19, 10, 30, tzinfo=UTC),
    )
    base.update(overrides)
    return POI(**base)


@pytest.fixture(autouse=True)
def _force_mock_provider(monkeypatch):
    # Keep tests deterministic and offline regardless of a local .env
    # (e.g. POI_PROVIDER=google + a real API key). Env vars outrank .env
    # in pydantic-settings, so this pins the mock provider everywhere.
    monkeypatch.setenv("POI_PROVIDER", "mock")
    monkeypatch.delenv("POI_PLACES_API_KEY", raising=False)


@pytest.fixture
def poi_factory():
    return make_poi
