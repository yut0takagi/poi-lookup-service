"""Unified data models for the POI Lookup Service.

The `POI` model is the single normalized schema all providers converge on
(see README section 6.1). Requests use a discriminated `Area` union so the
API can accept prefecture / city / bbox / circle geo-conditions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field

# Japan bounding box (rough) used to reject obviously bad coordinates.
JP_LAT_MIN, JP_LAT_MAX = 20.0, 46.0
JP_LNG_MIN, JP_LNG_MAX = 122.0, 154.0


class POI(BaseModel):
    """Normalized point-of-interest record returned to clients."""

    place_id: str
    name: str
    address: Optional[str] = None
    prefecture: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    lat: float = Field(..., ge=JP_LAT_MIN, le=JP_LAT_MAX)
    lng: float = Field(..., ge=JP_LNG_MIN, le=JP_LNG_MAX)
    category: list[str] = Field(default_factory=list)
    phone: Optional[str] = None
    website: Optional[str] = None
    source: str
    source_confidence: float = 1.0
    retrieved_at: datetime


# --- Area conditions (discriminated union on `type`) -----------------------


class PrefectureArea(BaseModel):
    type: Literal["prefecture"]
    value: str = Field(..., min_length=1)


class CityArea(BaseModel):
    type: Literal["city"]
    value: str = Field(..., min_length=1)


class BBoxArea(BaseModel):
    type: Literal["bbox"]
    min_lat: float = Field(..., ge=-90, le=90)
    min_lng: float = Field(..., ge=-180, le=180)
    max_lat: float = Field(..., ge=-90, le=90)
    max_lng: float = Field(..., ge=-180, le=180)


class CircleArea(BaseModel):
    type: Literal["circle"]
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    radius_m: float = Field(..., gt=0)


Area = Annotated[
    Union[PrefectureArea, CityArea, BBoxArea, CircleArea],
    Field(discriminator="type"),
]

OutputFormat = Literal["json", "csv"]
ExportFormat = Literal["csv", "jsonl"]


# --- Request / response models --------------------------------------------


class SearchRequest(BaseModel):
    keyword: str = Field(..., min_length=1)
    area: Optional[Area] = None
    max_results: int = Field(default=60, ge=1, le=200)
    format: OutputFormat = "json"


class QueryInfo(BaseModel):
    keyword: str
    normalized_keyword: str
    area: Optional[Area] = None
    retrieved_at: datetime


class SearchResponse(BaseModel):
    query: QueryInfo
    count: int
    results: list[POI]


class ExportRequest(BaseModel):
    keyword: str = Field(..., min_length=1)
    area: Optional[Area] = None
    format: ExportFormat = "csv"
    max_results: int = Field(default=200, ge=1, le=2000)
    delivery: Literal["inline", "signed_url"] = "inline"


class ExportJobResponse(BaseModel):
    job_id: str
    status: str
    poll_url: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    signed_url: Optional[str] = None
    download_path: Optional[str] = None
    expires_at: Optional[datetime] = None
    row_count: Optional[int] = None
    error: Optional[str] = None


class CategoryEntry(BaseModel):
    key: str
    aliases: list[str] = Field(default_factory=list)
    google_query: Optional[str] = None
    google_types: list[str] = Field(default_factory=list)


class CategoriesResponse(BaseModel):
    categories: list[CategoryEntry]
