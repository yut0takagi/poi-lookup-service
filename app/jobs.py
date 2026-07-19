"""In-memory async export job manager.

For local/dev the export bytes are held in memory and written to `export_dir`;
`download_path` points at the download endpoint. In production the same shape
maps onto GCS objects + signed URLs (delivery="signed_url").
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from app.categories import CategoryDictionary
from app.export import export_filename, to_csv, to_jsonl
from app.models import ExportRequest, JobStatusResponse, SearchRequest
from app.services.search_service import SearchService

JobStatus = str  # "queued" | "running" | "succeeded" | "failed"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Job:
    job_id: str
    request: ExportRequest
    status: JobStatus = "queued"
    created_at: datetime = field(default_factory=_utcnow)
    row_count: Optional[int] = None
    filename: Optional[str] = None
    download_path: Optional[str] = None
    signed_url: Optional[str] = None
    expires_at: Optional[datetime] = None
    error: Optional[str] = None
    content: Optional[bytes] = None
    media_type: Optional[str] = None

    def to_status_response(self) -> JobStatusResponse:
        return JobStatusResponse(
            job_id=self.job_id,
            status=self.status,
            signed_url=self.signed_url,
            download_path=self.download_path,
            expires_at=self.expires_at,
            row_count=self.row_count,
            error=self.error,
        )


class JobManager:
    def __init__(
        self,
        search_service: SearchService,
        category_dict: CategoryDictionary,
        export_dir: str = "./exports",
        ttl_seconds: int = 3600,
        clock: Callable[[], datetime] = _utcnow,
    ):
        self.search_service = search_service
        self.category_dict = category_dict
        self.export_dir = Path(export_dir)
        self.ttl_seconds = ttl_seconds
        self.clock = clock
        self._jobs: dict[str, Job] = {}

    def create(self, req: ExportRequest) -> Job:
        job_id = f"job_{uuid.uuid4().hex[:24]}"
        job = Job(job_id=job_id, request=req, created_at=self.clock())
        self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    async def run(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job.status = "running"
        try:
            req = job.request
            search_req = SearchRequest(
                keyword=req.keyword,
                area=req.area,
                max_results=req.max_results,
                format="json",
            )
            resp = await self.search_service.search(search_req)

            if req.format == "csv":
                content = to_csv(resp.results)
                ext, media = "csv", "text/csv; charset=utf-8"
            else:
                content = to_jsonl(resp.results)
                ext, media = "jsonl", "application/x-ndjson"

            slug = self.category_dict.normalize(req.keyword).key or "poi"
            filename = export_filename(slug, req.area, ext, self.clock())

            self.export_dir.mkdir(parents=True, exist_ok=True)
            (self.export_dir / filename).write_bytes(content)

            job.content = content
            job.media_type = media
            job.filename = filename
            job.row_count = len(resp.results)
            job.download_path = f"/v1/jobs/{job_id}/download"
            job.expires_at = self.clock() + timedelta(seconds=self.ttl_seconds)
            job.status = "succeeded"
        except Exception as exc:  # noqa: BLE001 - surface any failure to the client
            job.status = "failed"
            job.error = f"{type(exc).__name__}: {exc}"
