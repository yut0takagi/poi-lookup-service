"""Offline provider backed by JSON fixtures.

This is the default provider so the service is fully runnable and testable with
no API key and no network. Fixtures live in data/fixtures/mock_pois.json.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.categories import NormalizedKeyword
from app.models import Area, POI
from app.normalizer import extract_postal_code, parse_japanese_address

DEFAULT_FIXTURES_PATH = (
    Path(__file__).resolve().parent.parent.parent / "data" / "fixtures" / "mock_pois.json"
)


class MockProvider:
    name = "mock"

    def __init__(self, fixtures_path: Path | str | None = None):
        path = Path(fixtures_path) if fixtures_path else DEFAULT_FIXTURES_PATH
        with open(path, encoding="utf-8") as f:
            self._records: list[dict] = json.load(f)

    def _to_poi(self, rec: dict, retrieved_at: datetime) -> POI:
        address = rec.get("address")
        prefecture, city = parse_japanese_address(address)
        return POI(
            place_id=rec["place_id"],
            name=rec["name"],
            address=address,
            prefecture=prefecture,
            city=city,
            postal_code=extract_postal_code(address) if address else None,
            lat=rec["lat"],
            lng=rec["lng"],
            category=list(rec.get("types", [])),
            phone=rec.get("phone"),
            website=rec.get("website"),
            source="mock",
            source_confidence=0.5,
            retrieved_at=retrieved_at,
        )

    def _select(self, query: NormalizedKeyword) -> list[dict]:
        if query.matched and query.key:
            return [r for r in self._records if r.get("category_key") == query.key]
        # Passthrough: substring match against name / types / category_key.
        needle = query.original.strip()
        if not needle:
            return []
        selected = []
        for r in self._records:
            haystack = " ".join(
                [r.get("name", ""), r.get("category_key", ""), *r.get("types", [])]
            )
            if needle in haystack:
                selected.append(r)
        return selected

    async def search(
        self,
        query: NormalizedKeyword,
        area: Optional[Area],
        max_results: int,
    ) -> list[POI]:
        now = datetime.now(timezone.utc)
        return [self._to_poi(r, now) for r in self._select(query)]
