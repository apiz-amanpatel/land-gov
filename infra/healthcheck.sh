#!/usr/bin/env bash
set -euo pipefail

URL="${HEALTHCHECK_URL:-http://127.0.0.1:8000/health}"
LOG_FILE="${HEALTHCHECK_LOG:-/var/log/landgov-healthcheck.log}"

if ! curl -fsS --max-time 5 "${URL}" > /dev/null; then
  echo "$(date -Iseconds) HEALTHCHECK_FAILED url=${URL}" >> "${LOG_FILE}"
  exit 1
fi
