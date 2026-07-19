"""POST /v1/search — synchronous keyword search returning JSON or CSV."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response

from app.container import Container
from app.export import export_filename, to_csv
from app.models import SearchRequest
from app.routers.deps import get_container, require_api_key

router = APIRouter(prefix="/v1", tags=["search"])


@router.post("/search")
async def search(
    req: SearchRequest,
    container: Container = Depends(get_container),
    _: None = Depends(require_api_key),
):
    resp = await container.search_service.search(req)

    if req.format == "csv":
        normalized = container.category_dict.normalize(req.keyword)
        slug = normalized.key or "poi"
        filename = export_filename(slug, req.area, "csv", datetime.now(timezone.utc))
        return Response(
            content=to_csv(resp.results),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return resp
