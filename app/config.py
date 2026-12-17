"""Runtime settings, sourced from env vars (prefix POI_) or a .env file."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.cache import THIRTY_DAYS_SECONDS


class Settings(BaseSettings):
    # "mock" | "google" | "osm" | combinations joined with "+" (e.g. "google+osm")
    provider: str = "mock"
    places_api_key: str | None = None
    # Request Enterprise-tier contact fields (phone/website). Default False keeps
    # requests in the cheaper Text Search Pro SKU (5,000 free calls/month).
    places_contact_fields: bool = False
    # In-app monthly billable-call cap for Google Places (0 = unlimited). When
    # reached, the service falls back to free providers (OSM) if configured.
    places_monthly_limit: int = 0
    osm_overpass_url: str = "https://overpass-api.de/api/interpreter"
    # Sent to Overpass. Its usage policy asks for a name that identifies the app.
    osm_user_agent: str = "poi-search-client/0.1"
    cache_ttl_seconds: int = THIRTY_DAYS_SECONDS
    request_timeout_s: float = 15.0
    export_dir: str = "./exports"
    # Comma-separated list of accepted API keys. Empty => no auth (local dev).
    api_keys_raw: str = ""

    model_config = SettingsConfigDict(env_prefix="POI_", env_file=".env", extra="ignore")

    @property
    def api_keys(self) -> list[str]:
        return [k.strip() for k in self.api_keys_raw.split(",") if k.strip()]

    @property
    def provider_names(self) -> list[str]:
        return [p.strip() for p in self.provider.split("+") if p.strip()]
