#!/usr/bin/env bash
# ⚠ DESTRUCTIVE: restore metadata from backups/<FILE>. Stops metabase for the duration of the restore,
# then starts it again. One-shot postgres container on network bi (scripts/db/db-decrypt-and-restore.sh).
# Secrets do NOT go into argv (`-e NAME` without a value); BACKUP_PATH is a file name, not a secret.
set -euo pipefail
cd "$(dirname "$0")/.."
file="${1:-}"
test -n "$file" || { echo "FILE is required: make restore FILE=<name in backups/>"; exit 1; }
backup_dir="${BACKUP_DIR:-backups}"

# shellcheck disable=SC1091
set -a; . ./.env; set +a
: "${MB_DB_PASS:?MB_DB_PASS is not set in .env}"
: "${BI_BACKUP_ENCRYPT_PASSWORD:?BI_BACKUP_ENCRYPT_PASSWORD is not set in .env}"
export PGPASSWORD="$MB_DB_PASS"
export ENCRYPT_PASSWORD="$BI_BACKUP_ENCRYPT_PASSWORD"

echo "⚠ Will overwrite the current metadata. Stopping metabase for the duration of the restore."
docker compose -f docker-compose.makefile.yaml stop metabase
docker run --rm --network bi \
  -v "$PWD/scripts/db:/scripts:ro" -v "$PWD/$backup_dir:/backups:ro" \
  -e PGHOST=bi-postgres -e PGPORT=5432 \
  -e PGUSER="${MB_DB_USER:-metabase}" -e PGDATABASE="${MB_DB_DBNAME:-metabase}" \
  -e PGPASSWORD -e ENCRYPT_PASSWORD -e BACKUP_PATH="/backups/$file" \
  "postgres:${POSTGRES_TAG:-16.11}" bash /scripts/db-decrypt-and-restore.sh
docker compose -f docker-compose.makefile.yaml start metabase
