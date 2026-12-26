#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <db-dump-file> <target-database-name>"
  exit 1
fi

DUMP_FILE="$1"
TARGET_DB="$2"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE="docker compose -f ${REPO_ROOT}/infra/docker-compose.prod.yml --env-file ${REPO_ROOT}/.env"

if [ ! -f "${DUMP_FILE}" ]; then
  echo "Error: dump file not found: ${DUMP_FILE}"
  exit 1
fi

read -r -p "Restore ${DUMP_FILE} into database '${TARGET_DB}'? This may overwrite existing data. [y/N] " CONFIRM
if [[ ! "${CONFIRM}" =~ ^[Yy]$ ]]; then
  echo "Aborted."
  exit 0
fi

${COMPOSE} exec -T db sh -c "createdb -U "\$POSTGRES_USER" "${TARGET_DB}" 2>/dev/null || true"
${COMPOSE} exec -T db sh -c "pg_restore -U "\$POSTGRES_USER" --clean --if-exists -d "${TARGET_DB}"" < "${DUMP_FILE}"

echo "[restore] Restored ${DUMP_FILE} into ${TARGET_DB}."
