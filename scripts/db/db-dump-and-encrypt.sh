#!/usr/bin/env bash
# Dump of the Metabase metadata DB (bi-postgres) → AES-256 encryption → file.
# bash (not sh): pipefail is needed — dash does not support it.
# PG* (PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE) come from the environment (Makefile passes them from .env).
# ENCRYPT_PASSWORD is a separate backup encryption secret (NOT the DB password).
set -euo pipefail

ENCRYPT_PASSWORD=${ENCRYPT_PASSWORD:?ENCRYPT_PASSWORD required}
BACKUP_PATH=${BACKUP_PATH:-/backups/metabase_db_$(date -u +%Y%m%dT%H%M%SZ).dump.enc}

if ! pg_isready >/dev/null; then
    echo "PostgreSQL (bi-postgres) is unavailable, aborting." >&2
    exit 1
fi

# --format=custom → pg_restore supports --clean/--if-exists; query_cache is excluded by DATA
# (it is regenerated, saves space); compression 9.
pg_dump \
    --format=custom \
    --no-password \
    --no-comments \
    --compress=9 \
    --exclude-table-data=query_cache \
| openssl enc -aes-256-cbc -pbkdf2 -pass env:ENCRYPT_PASSWORD -out "$BACKUP_PATH"

echo "Backup written: $BACKUP_PATH ($(du -h "$BACKUP_PATH" | cut -f1))"
