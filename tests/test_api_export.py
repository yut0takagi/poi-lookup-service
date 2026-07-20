import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("POI_EXPORT_DIR", str(tmp_path))
    return TestClient(create_app())


def test_export_creates_job_and_completes(client):
    r = client.post("/v1/export", json={"keyword": "カフェ", "format": "csv"})
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued"
    job_id = body["job_id"]
    assert body["poll_url"] == f"/v1/jobs/{job_id}"

    # Starlette runs background tasks before returning, so the job is done now.
    s = client.get(f"/v1/jobs/{job_id}")
    assert s.status_code == 200
    sbody = s.json()
    assert sbody["status"] == "succeeded"
    assert sbody["row_count"] >= 3
    assert sbody["download_path"] == f"/v1/jobs/{job_id}/download"


def test_export_download_returns_csv(client):
    r = client.post("/v1/export", json={"keyword": "カフェ", "format": "csv"})
    job_id = r.json()["job_id"]
    d = client.get(f"/v1/jobs/{job_id}/download")
    assert d.status_code == 200
    assert d.headers["content-type"].startswith("text/csv")
    assert d.content.startswith(b"\xef\xbb\xbf")


def test_export_jsonl_download(client):
    r = client.post("/v1/export", json={"keyword": "コンビニ", "format": "jsonl"})
    job_id = r.json()["job_id"]
    d = client.get(f"/v1/jobs/{job_id}/download")
    assert d.status_code == 200
    assert d.headers["content-type"].startswith("application/x-ndjson")


def test_unknown_job_returns_404(client):
    assert client.get("/v1/jobs/job_missing").status_code == 404
    assert client.get("/v1/jobs/job_missing/download").status_code == 404


def test_export_rejects_empty_keyword(client):
    r = client.post("/v1/export", json={"keyword": ""})
    assert r.status_code == 422
