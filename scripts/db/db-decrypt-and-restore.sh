#!/usr/bin/env bash
# Decrypt a backup → restore the Metabase metadata DB (bi-postgres). ⚠ DESTRUCTIVE:
# pg_restore --clean --if-exists recreates objects (current metadata is overwritten).
# bash (not sh): pipefail is needed.
# ⚠ Stop Metabase before restore (otherwise it holds connections/schema): docker compose stop metabase.
set -euo pipefail

ENCRYPT_PASSWORD=${ENCRYPT_PASSWORD:?ENCRYPT_PASSWORD required}
BACKUP_PATH=${BACKUP_PATH:?BACKUP_PATH required (path to .dump.enc)}
PGDATABASE=${PGDATABASE:-metabase}

if ! pg_isready >/dev/null; then
    echo "PostgreSQL (bi-postgres) is unavailable, aborting." >&2
    exit 1
fi
if [ ! -r "$BACKUP_PATH" ]; then
    echo "Backup file not found/not readable: $BACKUP_PATH" >&2
    exit 1
fi

openssl enc -d -aes-256-cbc -pbkdf2 -pass env:ENCRYPT_PASSWORD -in "$BACKUP_PATH" \
| pg_restore --clean --if-exists --no-owner --dbname="$PGDATABASE"

echo "Restored from: $BACKUP_PATH → DB $PGDATABASE"
