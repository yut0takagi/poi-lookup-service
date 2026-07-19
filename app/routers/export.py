"""Async export endpoints.

POST /v1/export           -> create a job, run it in the background, return 202
GET  /v1/jobs/{id}        -> job status
GET  /v1/jobs/{id}/download -> the generated CSV/JSONL bytes
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response

from app.container import Container
from app.models import ExportJobResponse, ExportRequest, JobStatusResponse
from app.routers.deps import get_container, require_api_key

router = APIRouter(prefix="/v1", tags=["export"])


@router.post("/export", status_code=202, response_model=ExportJobResponse)
async def create_export(
    req: ExportRequest,
    background: BackgroundTasks,
    container: Container = Depends(get_container),
    _: None = Depends(require_api_key),
) -> ExportJobResponse:
    job = container.job_manager.create(req)
    background.add_task(container.job_manager.run, job.job_id)
    return ExportJobResponse(
        job_id=job.job_id, status=job.status, poll_url=f"/v1/jobs/{job.job_id}"
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def job_status(
    job_id: str, container: Container = Depends(get_container)
) -> JobStatusResponse:
    job = container.job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job.to_status_response()


@router.get("/jobs/{job_id}/download")
async def job_download(job_id: str, container: Container = Depends(get_container)):
    job = container.job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.status != "succeeded" or job.content is None:
        raise HTTPException(status_code=409, detail=f"job not ready (status={job.status})")
    return Response(
        content=job.content,
        media_type=job.media_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{job.filename}"'},
    )
