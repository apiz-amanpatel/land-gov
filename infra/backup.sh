#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-${REPO_ROOT}/backups}"
STAMP="$(date +%F-%H%M%S)"
COMPOSE="docker compose -f ${REPO_ROOT}/infra/docker-compose.prod.yml --env-file ${REPO_ROOT}/.env"

mkdir -p "${BACKUP_DIR}"

DB_DUMP="${BACKUP_DIR}/db-${STAMP}.dump"
UPLOADS_TAR="${BACKUP_DIR}/uploads-${STAMP}.tar.gz"

echo "[backup] Dumping PostgreSQL database to ${DB_DUMP}..."
${COMPOSE} exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "${DB_DUMP}"
test -s "${DB_DUMP}"

echo "[backup] Archiving uploads volume to ${UPLOADS_TAR}..."
${COMPOSE} exec -T backend tar -czf - -C /data uploads > "${UPLOADS_TAR}"
test -s "${UPLOADS_TAR}"

echo "[backup] Pruning backups older than the 7 most recent..."
ls -1t "${BACKUP_DIR}"/db-*.dump 2>/dev/null | tail -n +8 | xargs -r rm -f
ls -1t "${BACKUP_DIR}"/uploads-*.tar.gz 2>/dev/null | tail -n +8 | xargs -r rm -f

echo "[backup] Done: ${DB_DUMP} and ${UPLOADS_TAR}"
