from datetime import datetime, timezone

from app.cache import InMemoryCache
from app.categories import CategoryDictionary, load_categories
from app.jobs import JobManager
from app.models import ExportRequest
from app.providers.mock import MockProvider
from app.services.search_service import SearchService

DICT = CategoryDictionary(load_categories())


def make_manager(export_dir):
    svc = SearchService(providers=[MockProvider()], cache=InMemoryCache(), category_dict=DICT)
    return JobManager(search_service=svc, category_dict=DICT, export_dir=str(export_dir))


def test_create_returns_queued_job(tmp_path):
    mgr = make_manager(tmp_path)
    job = mgr.create(ExportRequest(keyword="くもん", format="csv"))
    assert job.status == "queued"
    assert job.job_id
    assert mgr.get(job.job_id) is job


async def test_run_csv_produces_bom_and_rows(tmp_path):
    mgr = make_manager(tmp_path)
    job = mgr.create(ExportRequest(keyword="くもん", format="csv"))
    await mgr.run(job.job_id)
    done = mgr.get(job.job_id)
    assert done.status == "succeeded"
    assert done.row_count >= 3
    assert done.content.startswith(b"\xef\xbb\xbf")
    assert done.expires_at is not None
    # file written to disk
    assert (tmp_path / done.filename).exists()


async def test_run_jsonl_format(tmp_path):
    mgr = make_manager(tmp_path)
    job = mgr.create(ExportRequest(keyword="くもん", format="jsonl"))
    await mgr.run(job.job_id)
    done = mgr.get(job.job_id)
    assert done.status == "succeeded"
    assert done.filename.endswith(".jsonl")
    assert not done.content.startswith(b"\xef\xbb\xbf")


async def test_run_area_filter_applies(tmp_path):
    mgr = make_manager(tmp_path)
    job = mgr.create(
        ExportRequest(keyword="くもん", area={"type": "prefecture", "value": "大阪府"}, format="csv")
    )
    await mgr.run(job.job_id)
    done = mgr.get(job.job_id)
    assert done.status == "succeeded"
    assert done.row_count == 1  # only 梅田 fixture


async def test_get_unknown_returns_none(tmp_path):
    mgr = make_manager(tmp_path)
    assert mgr.get("nope") is None


def test_status_response_shape(tmp_path):
    mgr = make_manager(tmp_path)
    job = mgr.create(ExportRequest(keyword="くもん"))
    resp = job.to_status_response()
    assert resp.job_id == job.job_id
    assert resp.status == "queued"
