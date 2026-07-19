import json
from datetime import datetime, timezone

from app.export import CSV_COLUMNS, export_filename, to_csv, to_jsonl
from app.models import PrefectureArea

NOW = datetime(2026, 7, 19, 10, 30, tzinfo=timezone.utc)


def test_csv_has_utf8_bom(poi_factory):
    data = to_csv([poi_factory()])
    assert data.startswith(b"\xef\xbb\xbf")


def test_csv_uses_crlf_line_endings(poi_factory):
    data = to_csv([poi_factory()])
    assert b"\r\n" in data


def test_csv_header_columns(poi_factory):
    text = to_csv([poi_factory()]).decode("utf-8-sig")
    header = text.splitlines()[0]
    assert header.split(",") == CSV_COLUMNS


def test_csv_joins_categories_with_pipe(poi_factory):
    text = to_csv([poi_factory(category=["school", "primary_school"])]).decode("utf-8-sig")
    assert "school|primary_school" in text


def test_csv_preserves_japanese(poi_factory):
    text = to_csv([poi_factory(name="公文式 渋谷宮下教室")]).decode("utf-8-sig")
    assert "公文式 渋谷宮下教室" in text


def test_csv_empty_has_header_only(poi_factory):
    text = to_csv([]).decode("utf-8-sig")
    lines = [ln for ln in text.split("\r\n") if ln]
    assert len(lines) == 1  # header only


def test_jsonl_one_object_per_line(poi_factory):
    pois = [poi_factory(place_id="a"), poi_factory(place_id="b")]
    data = to_jsonl(pois).decode("utf-8")
    lines = [ln for ln in data.split("\n") if ln]
    assert len(lines) == 2
    assert json.loads(lines[0])["place_id"] == "a"


def test_jsonl_has_no_bom(poi_factory):
    data = to_jsonl([poi_factory()])
    assert not data.startswith(b"\xef\xbb\xbf")


def test_export_filename_includes_date_and_area():
    name = export_filename("kumon", PrefectureArea(type="prefecture", value="東京都"), "csv", NOW)
    assert name.endswith(".csv")
    assert "20260719" in name
    assert "kumon" in name
