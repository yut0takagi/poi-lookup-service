-- BigQuery DWH table for the POI catalog (README section 6.2).
-- partition_expiration_days = 30 enforces the Google Places 30-day cache TOS
-- automatically: rows older than 30 days are dropped by BigQuery.
--
-- Usage:
--   bq query --use_legacy_sql=false < deploy/bigquery_schema.sql
-- (set your project/dataset first, e.g. `bq mk poi_catalog`)

CREATE SCHEMA IF NOT EXISTS `poi_catalog`
OPTIONS (location = 'asia-northeast1');

CREATE TABLE IF NOT EXISTS `poi_catalog.pois` (
  place_id          STRING NOT NULL,
  name              STRING NOT NULL,
  address           STRING,
  prefecture        STRING,
  city              STRING,
  postal_code       STRING,
  location          GEOGRAPHY,          -- ST_GEOGPOINT(lng, lat)
  lat               FLOAT64,
  lng               FLOAT64,
  category          ARRAY<STRING>,
  phone             STRING,
  website           STRING,
  source            STRING,             -- google_places | osm | mock
  source_confidence FLOAT64,
  retrieved_at      TIMESTAMP NOT NULL,
  query_keyword     STRING              -- which keyword produced this row
)
PARTITION BY DATE(retrieved_at)
CLUSTER BY source, prefecture
OPTIONS (
  partition_expiration_days = 30,
  description = 'Business-category POI catalog. 30-day partition expiry per Google Places TOS.'
);
