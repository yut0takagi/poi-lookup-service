"""Shared FastAPI dependencies: container access and optional API-key auth."""

from __future__ import annotations

from fastapi import Header, HTTPException, Request

from app.container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    keys = request.app.state.container.settings.api_keys
    if not keys:
        return  # auth disabled (local dev)
    if x_api_key not in keys:
        raise HTTPException(status_code=401, detail="invalid or missing API key")
