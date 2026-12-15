#!/bin/sh
# First-start setup for Superset: DB migrations, an admin user, and a DuckDB connection
# to the dbt warehouse (read-only, so it never blocks the Dagster pipeline).
set -e
superset db upgrade
superset fab create-admin --username admin --password admin \
  --firstname Admin --lastname User --email admin@example.com || true
superset init
superset set-database-uri -d "TrendScope warehouse" \
  -u "duckdb:////data/warehouse.duckdb?access_mode=read_only" || true
exec superset run -h 0.0.0.0 -p 8088 --with-threads
