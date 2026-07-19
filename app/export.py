"""Serialize POIs to CSV / JSONL.

CSV follows README section 6.3: UTF-8 with BOM (Excel opens Japanese cleanly),
CRLF line endings, and `|`-joined category tags.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import Optional

from app.models import Area, BBoxArea, CircleArea, CityArea, POI, PrefectureArea

CSV_COLUMNS = [
    "place_id",
    "name",
    "address",
    "prefecture",
    "city",
    "postal_code",
    "lat",
    "lng",
    "category",
    "phone",
    "website",
    "source",
    "source_confidence",
    "retrieved_at",
]


def _row(poi: POI) -> list[str]:
    return [
        poi.place_id,
        poi.name,
        poi.address or "",
        poi.prefecture or "",
        poi.city or "",
        poi.postal_code or "",
        f"{poi.lat}",
        f"{poi.lng}",
        "|".join(poi.category),
        poi.phone or "",
        poi.website or "",
        poi.source,
        f"{poi.source_confidence}",
        poi.retrieved_at.isoformat(),
    ]


def to_csv(pois: list[POI]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for poi in pois:
        writer.writerow(_row(poi))
    # utf-8-sig prepends the BOM for Excel compatibility.
    return buf.getvalue().encode("utf-8-sig")


def to_jsonl(pois: list[POI]) -> bytes:
    lines = [p.model_dump_json() for p in pois]
    text = "\n".join(lines)
    if text:
        text += "\n"
    return text.encode("utf-8")


def _area_slug(area: Optional[Area]) -> str:
    if area is None:
        return "all"
    if isinstance(area, (PrefectureArea, CityArea)):
        return _slug(area.value)
    if isinstance(area, BBoxArea):
        return "bbox"
    if isinstance(area, CircleArea):
        return "circle"
    return "area"


def _slug(text: str) -> str:
    # Keep ascii word chars; map known prefectures to romaji-ish handled by caller.
    s = re.sub(r"[^0-9A-Za-z_]+", "", text)
    return s or _romaji_pref(text)


_PREF_ROMAJI = {
    "東京都": "tokyo",
    "大阪府": "osaka",
    "神奈川県": "kanagawa",
    "北海道": "hokkaido",
    "愛知県": "aichi",
    "京都府": "kyoto",
    "福岡県": "fukuoka",
}


def _romaji_pref(text: str) -> str:
    return _PREF_ROMAJI.get(text, "area")


def export_filename(keyword_slug: str, area: Optional[Area], ext: str, now: datetime) -> str:
    date = now.strftime("%Y%m%d")
    kw = re.sub(r"[^0-9A-Za-z_]+", "", keyword_slug) or "poi"
    return f"{kw}_{_area_slug(area)}_{date}.{ext}"
