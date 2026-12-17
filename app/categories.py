"""Category dictionary: maps free-text keywords to a normalized business
category, a provider query string, and a Google Places `types` whitelist.

Matching strategy (in priority order):
1. Exact match (case-insensitive, trimmed) against the category key or any alias.
2. Substring match: the longest alias that appears inside the keyword wins.
3. No match -> passthrough (use the keyword verbatim as the query).
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from app.models import CategoryEntry

DEFAULT_CATEGORIES_PATH = Path(__file__).resolve().parent.parent / "data" / "categories.yaml"


class NormalizedKeyword(BaseModel):
    original: str
    key: str | None = None
    google_query: str
    google_types: list[str] = []
    osm_tags: list[str] = []
    matched: bool = False


def load_categories(path: Path | str | None = None) -> list[CategoryEntry]:
    p = Path(path) if path else DEFAULT_CATEGORIES_PATH
    with open(p, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return [CategoryEntry(**item) for item in raw.get("categories", [])]


class CategoryDictionary:
    def __init__(self, entries: list[CategoryEntry]):
        self.entries = entries
        # Flatten (alias_lower, entry) including the key itself as an alias.
        self._alias_index: list[tuple[str, CategoryEntry]] = []
        for e in entries:
            self._alias_index.append((e.key.lower(), e))
            for alias in e.aliases:
                self._alias_index.append((alias.lower(), e))

    def _query_for(self, e: CategoryEntry) -> str:
        return e.google_query or (e.aliases[0] if e.aliases else e.key)

    def normalize(self, keyword: str) -> NormalizedKeyword:
        original = keyword
        kw = keyword.strip().lower()

        # 1. Exact match.
        for alias_lower, entry in self._alias_index:
            if alias_lower == kw:
                return NormalizedKeyword(
                    original=original,
                    key=entry.key,
                    google_query=self._query_for(entry),
                    google_types=list(entry.google_types),
                    osm_tags=list(entry.osm_tags),
                    matched=True,
                )

        # 2. Substring match — longest alias contained in the keyword wins.
        best: tuple[int, CategoryEntry] | None = None
        for alias_lower, entry in self._alias_index:
            if alias_lower and alias_lower in kw:
                score = len(alias_lower)
                if best is None or score > best[0]:
                    best = (score, entry)
        if best is not None:
            entry = best[1]
            return NormalizedKeyword(
                original=original,
                key=entry.key,
                google_query=self._query_for(entry),
                google_types=list(entry.google_types),
                osm_tags=list(entry.osm_tags),
                matched=True,
            )

        # 3. Passthrough.
        return NormalizedKeyword(
            original=original,
            key=None,
            google_query=original.strip(),
            google_types=[],
            matched=False,
        )

    def as_response_entries(self) -> list[CategoryEntry]:
        return self.entries
