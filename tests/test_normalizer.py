from datetime import datetime, timezone

from app.normalizer import normalize_google_place, parse_japanese_address

NOW = datetime(2026, 7, 19, 10, 30, tzinfo=timezone.utc)


def test_parse_address_tokyo_ward():
    pref, city = parse_japanese_address("東京都渋谷区渋谷1-2-3")
    assert pref == "東京都"
    assert city == "渋谷区"


def test_parse_address_with_country_and_postal_prefix():
    pref, city = parse_japanese_address("日本、〒150-0002 東京都渋谷区渋谷１丁目2-3")
    assert pref == "東京都"
    assert city == "渋谷区"


def test_parse_address_hokkaido_designated_city():
    pref, city = parse_japanese_address("北海道札幌市中央区北1条西2丁目")
    assert pref == "北海道"
    assert city == "札幌市"


def test_parse_address_osaka():
    pref, city = parse_japanese_address("大阪府大阪市北区梅田1-1")
    assert pref == "大阪府"
    assert city == "大阪市"


def test_parse_address_unknown_returns_none():
    pref, city = parse_japanese_address("Somewhere, Nowhere")
    assert pref is None
    assert city is None


def test_normalize_google_place_maps_all_fields():
    raw = {
        "id": "ChIJabc",
        "displayName": {"text": "公文式 渋谷宮下教室", "languageCode": "ja"},
        "formattedAddress": "日本、〒150-0002 東京都渋谷区渋谷1-2-3",
        "location": {"latitude": 35.6598, "longitude": 139.7024},
        "types": ["school", "primary_school"],
        "nationalPhoneNumber": "03-1234-5678",
        "websiteUri": "https://example.com",
    }
    poi = normalize_google_place(raw, retrieved_at=NOW)
    assert poi is not None
    assert poi.place_id == "ChIJabc"
    assert poi.name == "公文式 渋谷宮下教室"
    assert poi.prefecture == "東京都"
    assert poi.city == "渋谷区"
    assert poi.postal_code == "150-0002"
    assert poi.lat == 35.6598
    assert poi.category == ["school", "primary_school"]
    assert poi.phone == "03-1234-5678"
    assert poi.source == "google_places"


def test_normalize_google_place_without_location_is_skipped():
    raw = {"id": "x", "displayName": {"text": "n"}}
    assert normalize_google_place(raw, retrieved_at=NOW) is None


def test_normalize_google_place_outside_japan_is_skipped():
    raw = {
        "id": "x",
        "displayName": {"text": "n"},
        "location": {"latitude": 48.85, "longitude": 2.35},  # Paris
    }
    assert normalize_google_place(raw, retrieved_at=NOW) is None
