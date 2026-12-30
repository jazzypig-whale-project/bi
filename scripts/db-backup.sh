#!/usr/bin/env bash
# Encrypted backup of the metadata DB (bi-postgres) → backups/. One-shot postgres container on network bi:
# dump + AES-256 (scripts/db/db-dump-and-encrypt.sh inside the container). Secrets do NOT go into argv —
# passed as `-e NAME` without a value (docker takes it from the environment). DB name/user/tag — defaults (as in compose).
set -euo pipefail
cd "$(dirname "$0")/.."
backup_dir="${BACKUP_DIR:-backups}"
mkdir -p "$backup_dir"

# shellcheck disable=SC1091
set -a; . ./.env; set +a
: "${MB_DB_PASS:?MB_DB_PASS is not set in .env}"
: "${BI_BACKUP_ENCRYPT_PASSWORD:?BI_BACKUP_ENCRYPT_PASSWORD is not set in .env}"
export PGPASSWORD="$MB_DB_PASS"
export ENCRYPT_PASSWORD="$BI_BACKUP_ENCRYPT_PASSWORD"

docker run --rm --network bi \
  -v "$PWD/scripts/db:/scripts:ro" -v "$PWD/$backup_dir:/backups" \
  -e PGHOST=bi-postgres -e PGPORT=5432 \
  -e PGUSER="${MB_DB_USER:-metabase}" -e PGDATABASE="${MB_DB_DBNAME:-metabase}" \
  -e PGPASSWORD -e ENCRYPT_PASSWORD \
  "postgres:${POSTGRES_TAG:-16.11}" bash /scripts/db-dump-and-encrypt.sh
