#!/usr/bin/env bash
# Load a JSONL export (from POST /v1/export {"format":"jsonl"}) into BigQuery.
# The JSONL fields map 1:1 onto poi_catalog.pois columns; GEOGRAPHY `location`
# is derived after load from lat/lng.
#
# Usage:
#   ./deploy/load_bigquery.sh gs://your-bucket/pachinko_kanagawa_20260719.jsonl "パチンコ"
set -euo pipefail

SRC="${1:?usage: load_bigquery.sh <gs://.../file.jsonl | local.jsonl> [query_keyword]}"
QUERY_KEYWORD="${2:-}"
TABLE="${BQ_TABLE:-poi_catalog.pois}"

echo ">> Loading ${SRC} -> ${TABLE}"
bq load \
  --source_format=NEWLINE_DELIMITED_JSON \
  --ignore_unknown_values \
  "${TABLE}" \
  "${SRC}"

echo ">> Backfilling GEOGRAPHY location + query_keyword for today's partition"
bq query --use_legacy_sql=false <<SQL
UPDATE \`${TABLE}\`
SET location = ST_GEOGPOINT(lng, lat)
    $( [ -n "${QUERY_KEYWORD}" ] && printf ", query_keyword = '%s'" "${QUERY_KEYWORD}" )
WHERE location IS NULL
  AND DATE(retrieved_at) = CURRENT_DATE();
SQL

echo ">> Done."
