from datetime import datetime, timezone

from app.normalizer import normalize_osm_element

NOW = datetime(2026, 7, 19, tzinfo=timezone.utc)


def test_normalize_node_with_name_and_amenity():
    el = {
        "type": "node",
        "id": 123,
        "lat": 35.6598,
        "lon": 139.7024,
        "tags": {
            "name": "公文式 渋谷宮下教室",
            "amenity": "school",
            "addr:postcode": "150-0002",
            "addr:province": "東京都",
            "addr:city": "渋谷区",
        },
    }
    poi = normalize_osm_element(el, retrieved_at=NOW)
    assert poi is not None
    assert poi.place_id == "osm:node/123"
    assert poi.name == "公文式 渋谷宮下教室"
    assert "school" in poi.category
    assert poi.postal_code == "150-0002"
    assert poi.source == "osm"


def test_normalize_way_uses_center_coords():
    el = {
        "type": "way",
        "id": 456,
        "center": {"lat": 35.4657, "lon": 139.6220},
        "tags": {"name": "マルハン 横浜西口店", "shop": "amusement"},
    }
    poi = normalize_osm_element(el, retrieved_at=NOW)
    assert poi is not None
    assert poi.lat == 35.4657
    assert poi.place_id == "osm:way/456"


def test_normalize_element_without_name_is_skipped():
    el = {"type": "node", "id": 1, "lat": 35.0, "lon": 139.0, "tags": {"amenity": "school"}}
    assert normalize_osm_element(el, retrieved_at=NOW) is None


def test_normalize_element_without_coords_is_skipped():
    el = {"type": "node", "id": 1, "tags": {"name": "x"}}
    assert normalize_osm_element(el, retrieved_at=NOW) is None
