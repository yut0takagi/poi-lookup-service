"""Convert raw provider payloads into the unified `POI` schema, and normalize
Japanese addresses into (prefecture, city) parts.

Address parsing is best-effort: prefecture is matched against the canonical 47,
and city is the first 市/区/町/村 token that follows. Designated-city wards
(e.g. 横浜市西区) collapse to the city (横浜市).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from pydantic import ValidationError

from app.models import POI

PREFECTURES = [
    "北海道",
    "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
    "岐阜県", "静岡県", "愛知県", "三重県",
    "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
    "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県",
    "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

_POSTAL_RE = re.compile(r"〒?\s*(\d{3}-\d{4})")
# City token: capture up to the first 市/区/町/村 that follows the prefecture.
# Non-greedy so "札幌市中央区" -> "札幌市" and "渋谷区渋谷" -> "渋谷区".
_CITY_RE = re.compile(r"^(.+?[市区町村])")


def extract_postal_code(address: str) -> Optional[str]:
    m = _POSTAL_RE.search(address)
    return m.group(1) if m else None


def parse_japanese_address(address: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not address:
        return None, None
    # Strip common Places prefixes: "日本、" and postal code.
    cleaned = address.replace("日本、", "").replace("日本 ", "")
    cleaned = _POSTAL_RE.sub("", cleaned).strip()

    prefecture: Optional[str] = None
    idx = -1
    for pref in PREFECTURES:
        pos = cleaned.find(pref)
        if pos != -1:
            prefecture = pref
            idx = pos + len(pref)
            break
    if prefecture is None:
        return None, None

    rest = cleaned[idx:].strip()
    m = _CITY_RE.match(rest)
    city = m.group(1) if m else None
    return prefecture, city


def normalize_google_place(
    place: dict,
    retrieved_at: datetime,
    query_keyword: Optional[str] = None,
) -> Optional[POI]:
    """Map a Google Places (New) `place` object to a `POI`, or None if unusable."""
    place_id = place.get("id")
    if not place_id:
        return None

    display = place.get("displayName")
    if isinstance(display, dict):
        name = display.get("text")
    else:
        name = display
    if not name:
        return None

    location = place.get("location") or {}
    lat = location.get("latitude")
    lng = location.get("longitude")
    if lat is None or lng is None:
        return None

    address = place.get("formattedAddress")
    prefecture, city = parse_japanese_address(address)
    postal = extract_postal_code(address) if address else None
    phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")

    try:
        return POI(
            place_id=place_id,
            name=name,
            address=address,
            prefecture=prefecture,
            city=city,
            postal_code=postal,
            lat=lat,
            lng=lng,
            category=list(place.get("types", [])),
            phone=phone,
            website=place.get("websiteUri"),
            source="google_places",
            source_confidence=0.95,
            retrieved_at=retrieved_at,
        )
    except ValidationError:
        # e.g. coordinates outside the Japan bounding box.
        return None


# OSM tag keys whose *values* describe the business category.
_OSM_CATEGORY_KEYS = ("shop", "amenity", "leisure", "tourism", "office")


def normalize_osm_element(element: dict, retrieved_at: datetime) -> Optional[POI]:
    """Map an Overpass API element (node/way/relation) to a `POI`, or None."""
    tags = element.get("tags") or {}
    name = tags.get("name") or tags.get("brand")
    if not name:
        return None

    if "lat" in element and "lon" in element:
        lat, lng = element["lat"], element["lon"]
    else:
        center = element.get("center") or {}
        lat, lng = center.get("lat"), center.get("lon")
    if lat is None or lng is None:
        return None

    place_id = f"osm:{element.get('type', 'node')}/{element.get('id')}"

    prefecture = tags.get("addr:province") or tags.get("addr:state")
    city = tags.get("addr:city")
    address_parts = [
        tags.get("addr:province") or tags.get("addr:state"),
        tags.get("addr:city"),
        tags.get("addr:suburb"),
        tags.get("addr:neighbourhood"),
        tags.get("addr:block_number"),
        tags.get("addr:housenumber"),
    ]
    address = tags.get("addr:full") or "".join(p for p in address_parts if p) or None
    if (prefecture is None or city is None) and address:
        p2, c2 = parse_japanese_address(address)
        prefecture = prefecture or p2
        city = city or c2

    category = [tags[k] for k in _OSM_CATEGORY_KEYS if k in tags]

    try:
        return POI(
            place_id=place_id,
            name=name,
            address=address,
            prefecture=prefecture,
            city=city,
            postal_code=tags.get("addr:postcode"),
            lat=lat,
            lng=lng,
            category=category,
            phone=tags.get("phone") or tags.get("contact:phone"),
            website=tags.get("website") or tags.get("contact:website"),
            source="osm",
            source_confidence=0.6,
            retrieved_at=retrieved_at,
        )
    except ValidationError:
        return None
