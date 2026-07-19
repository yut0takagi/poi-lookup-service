"""GET /v1/categories — the supported business-category dictionary."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.container import Container
from app.models import CategoriesResponse
from app.routers.deps import get_container

router = APIRouter(prefix="/v1", tags=["categories"])


@router.get("/categories", response_model=CategoriesResponse)
async def categories(container: Container = Depends(get_container)) -> CategoriesResponse:
    return CategoriesResponse(categories=container.category_dict.as_response_entries())
