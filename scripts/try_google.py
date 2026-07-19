#!/usr/bin/env python
"""Live check for the Google Places provider.

Runs one real Places API (New) Text Search using POI_PLACES_API_KEY and prints
the normalized results. Use it to confirm your key/billing/API are set up.

Usage:
    export POI_PLACES_API_KEY=xxxxx
    python scripts/try_google.py "くもん" 東京都
    python scripts/try_google.py "パチンコ" 神奈川県 --max 30

Args:
    keyword          business keyword (e.g. くもん, パチンコ, セブンイレブン)
    prefecture       optional prefecture to bias/append (e.g. 東京都)
    --max N          max results (default 20)
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from app.categories import CategoryDictionary, load_categories
from app.models import PrefectureArea
from app.providers.base import ProviderError
from app.providers.google_places import GooglePlacesProvider


async def main() -> int:
    parser = argparse.ArgumentParser(description="Live Google Places check")
    parser.add_argument("keyword")
    parser.add_argument("prefecture", nargs="?", default=None)
    parser.add_argument("--max", type=int, default=20)
    args = parser.parse_args()

    api_key = os.environ.get("POI_PLACES_API_KEY")
    if not api_key:
        print("ERROR: set POI_PLACES_API_KEY first.\n"
              "  export POI_PLACES_API_KEY=your-key", file=sys.stderr)
        return 2

    dict_ = CategoryDictionary(load_categories())
    normalized = dict_.normalize(args.keyword)
    area = PrefectureArea(type="prefecture", value=args.prefecture) if args.prefecture else None

    provider = GooglePlacesProvider(api_key=api_key)
    print(f"keyword={args.keyword!r} -> query={normalized.google_query!r} "
          f"(matched={normalized.matched}) area={args.prefecture or '-'} max={args.max}")
    try:
        results = await provider.search(normalized, area=area, max_results=args.max)
    except ProviderError as exc:
        print(f"\nProviderError: {exc}\n", file=sys.stderr)
        print("Checklist:\n"
              "  - Enable 'Places API (New)' in the GCP project\n"
              "  - Billing must be enabled\n"
              "  - API key restrictions must allow places.googleapis.com\n", file=sys.stderr)
        return 1

    print(f"\n{len(results)} results:")
    for p in results[:20]:
        pref = p.prefecture or "-"
        print(f"  [{p.source}] {p.name}  |  {pref} {p.city or ''}  |  "
              f"({p.lat:.5f}, {p.lng:.5f})  {p.category}")
    if not results:
        print("  (no results — try a broader keyword or different prefecture)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
