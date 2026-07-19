"""Geo-condition filtering for POIs.

Providers already accept a location bias, but we always re-filter the returned
records client-side so behavior is deterministic and provider-independent.
"""

from __future__ import annotations

import math

from app.models import Area, BBoxArea, CircleArea, CityArea, POI, PrefectureArea

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two lat/lng points, in meters."""
    if lat1 == lat2 and lng1 == lng2:
        return 0.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def _matches_prefecture(poi: POI, value: str) -> bool:
    if poi.prefecture and value in poi.prefecture:
        return True
    return bool(poi.address and value in poi.address)


def _matches_city(poi: POI, value: str) -> bool:
    if poi.city and value in poi.city:
        return True
    return bool(poi.address and value in poi.address)


def _in_bbox(poi: POI, a: BBoxArea) -> bool:
    return a.min_lat <= poi.lat <= a.max_lat and a.min_lng <= poi.lng <= a.max_lng


def _in_circle(poi: POI, a: CircleArea) -> bool:
    return haversine_m(a.lat, a.lng, poi.lat, poi.lng) <= a.radius_m


def matches(poi: POI, area: Area | None) -> bool:
    if area is None:
        return True
    if isinstance(area, PrefectureArea):
        return _matches_prefecture(poi, area.value)
    if isinstance(area, CityArea):
        return _matches_city(poi, area.value)
    if isinstance(area, BBoxArea):
        return _in_bbox(poi, area)
    if isinstance(area, CircleArea):
        return _in_circle(poi, area)
    return True


def filter_pois(pois: list[POI], area: Area | None) -> list[POI]:
    if area is None:
        return pois
    return [p for p in pois if matches(p, area)]
