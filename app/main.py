"""FastAPI application factory for the POI Lookup Service."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.container import Container, build_container
from app.routers import categories as categories_router
from app.routers import export as export_router
from app.routers import search as search_router
from app.services.search_service import SearchUnavailable

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app(container: Container | None = None) -> FastAPI:
    app = FastAPI(
        title="POI Lookup Service",
        version="0.1.0",
        description="キーワードから日本国内の店舗・施設 POI を取得し CSV/JSON で返すサービス",
    )
    app.state.container = container or build_container()

    app.include_router(search_router.router)
    app.include_router(categories_router.router)
    app.include_router(export_router.router)

    @app.exception_handler(SearchUnavailable)
    async def search_unavailable(_: Request, __: Exception) -> JSONResponse:
        detail = "検索先のサーバーが応答しませんでした。少し待ってからやり直してください"
        return JSONResponse({"detail": detail}, status_code=502)

    # Cloud Run reserves some paths ending in "z", so the UI reads /v1/health.
    @app.get("/v1/health", tags=["ops"])
    @app.get("/healthz", tags=["ops"])
    async def healthz():
        providers = [p.name for p in app.state.container.search_service.providers]
        return {"status": "ok", "providers": providers}

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def root():
        index = STATIC_DIR / "index.html"
        if index.exists():
            return FileResponse(str(index))
        return JSONResponse({"service": "POI Lookup Service", "docs": "/docs"})

    return app


app = create_app()
