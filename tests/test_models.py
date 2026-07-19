from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models import (
    POI,
    BBoxArea,
    CircleArea,
    ExportRequest,
    PrefectureArea,
    SearchRequest,
)


def _poi(**overrides):
    base = dict(
        place_id="ChIJ_test",
        name="公文式 渋谷宮下教室",
        address="東京都渋谷区渋谷1-2-3",
        lat=35.6598,
        lng=139.7024,
        source="google_places",
        retrieved_at=datetime(2026, 7, 19, 10, 30, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return base


def test_poi_accepts_valid_japan_record():
    poi = POI(**_poi())
    assert poi.name == "公文式 渋谷宮下教室"
    assert poi.source_confidence == 1.0  # default
    assert poi.category == []  # default


def test_poi_rejects_latitude_outside_japan():
    with pytest.raises(ValidationError):
        POI(**_poi(lat=10.0))  # below Japan's ~20 lower bound


def test_poi_rejects_longitude_outside_japan():
    with pytest.raises(ValidationError):
        POI(**_poi(lng=100.0))  # west of Japan's ~122 lower bound


def test_search_request_defaults_to_json_and_bounded_max():
    req = SearchRequest(keyword="くもん")
    assert req.format == "json"
    assert req.max_results == 60
    assert req.area is None


def test_search_request_rejects_empty_keyword():
    with pytest.raises(ValidationError):
        SearchRequest(keyword="")


def test_search_request_rejects_unknown_format():
    with pytest.raises(ValidationError):
        SearchRequest(keyword="くもん", format="xml")


def test_area_discriminates_prefecture():
    req = SearchRequest(keyword="くもん", area={"type": "prefecture", "value": "東京都"})
    assert isinstance(req.area, PrefectureArea)
    assert req.area.value == "東京都"


def test_area_discriminates_bbox():
    req = SearchRequest(
        keyword="くもん",
        area={"type": "bbox", "min_lat": 35.0, "min_lng": 139.0, "max_lat": 36.0, "max_lng": 140.0},
    )
    assert isinstance(req.area, BBoxArea)
    assert req.area.max_lat == 36.0


def test_area_discriminates_circle():
    req = SearchRequest(
        keyword="くもん",
        area={"type": "circle", "lat": 35.66, "lng": 139.70, "radius_m": 3000},
    )
    assert isinstance(req.area, CircleArea)
    assert req.area.radius_m == 3000


def test_circle_area_rejects_nonpositive_radius():
    with pytest.raises(ValidationError):
        CircleArea(type="circle", lat=35.0, lng=139.0, radius_m=0)


def test_export_request_defaults():
    req = ExportRequest(keyword="パチンコ", area={"type": "prefecture", "value": "神奈川県"})
    assert req.format == "csv"
    assert req.delivery in ("inline", "signed_url")
