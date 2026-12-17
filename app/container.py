"""Wires concrete implementations together based on Settings.

Kept separate from FastAPI so tests can build a container directly and swap
providers without going through HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.cache import Cache, InMemoryCache
from app.categories import CategoryDictionary, load_categories
from app.config import Settings
from app.jobs import JobManager
from app.providers.base import Provider
from app.providers.mock import MockProvider
from app.services.search_service import SearchService


def build_providers(settings: Settings) -> list[Provider]:
    providers: list[Provider] = []
    for name in settings.provider_names:
        if name == "mock":
            providers.append(MockProvider())
        elif name == "google":
            from app.providers.google_places import GooglePlacesProvider

            providers.append(
                GooglePlacesProvider(
                    api_key=settings.places_api_key,
                    timeout_s=settings.request_timeout_s,
                    contact_fields=settings.places_contact_fields,
                    monthly_limit=settings.places_monthly_limit,
                )
            )
        elif name == "osm":
            from app.providers.osm import OverpassProvider

            providers.append(
                OverpassProvider(
                    endpoint=settings.osm_overpass_url,
                    timeout_s=settings.request_timeout_s,
                    user_agent=settings.osm_user_agent,
                )
            )
        else:
            raise ValueError(f"Unknown provider: {name}")
    if not providers:
        providers.append(MockProvider())
    return providers


@dataclass
class Container:
    settings: Settings
    category_dict: CategoryDictionary
    cache: Cache
    search_service: SearchService
    job_manager: JobManager


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings()
    category_dict = CategoryDictionary(load_categories())
    cache = InMemoryCache(ttl_seconds=settings.cache_ttl_seconds)
    providers = build_providers(settings)
    search_service = SearchService(
        providers=providers, cache=cache, category_dict=category_dict
    )
    job_manager = JobManager(
        search_service=search_service,
        category_dict=category_dict,
        export_dir=settings.export_dir,
    )
    return Container(
        settings=settings,
        category_dict=category_dict,
        cache=cache,
        search_service=search_service,
        job_manager=job_manager,
    )
