#!/usr/bin/env bash
set -euo pipefail

MIGRATIONS_DIR="/docker-entrypoint-initdb.d/migrations"

if [ -d "${MIGRATIONS_DIR}" ]; then
  for f in "${MIGRATIONS_DIR}"/*.sql; do
    if [ -f "$f" ]; then
      echo "[db-init] Applying migration: $(basename "$f")"
      psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname "${POSTGRES_DB}" -f "$f"
    fi
  done
fi
