#!/usr/bin/env bash
# Checks before starting the stack. Argument — mode: local | prod.
# Both modes require .env with MB_DB_PASS. prod additionally requires nginx/creds.htpasswd (basic-auth
# for nginx-tls) and Spaceship keys (cert issue via DNS-01). Locally there is no nginx — creds not needed.
# Does not print values.
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:-local}"

test -f .env || { echo "no .env — copy .env.example and fill in the secrets"; exit 1; }
# shellcheck disable=SC1091
set -a; . ./.env; set +a
: "${MB_DB_PASS:?MB_DB_PASS is not set in .env}"

if [ "$mode" = "prod" ]; then
  test -f nginx/creds.htpasswd || { echo "no nginx/creds.htpasswd — make htpasswd USER=admin"; exit 1; }
  : "${SPACESHIP_API_KEY:?SPACESHIP_API_KEY is not set in .env (needed for DNS-01)}"
  : "${SPACESHIP_API_SECRET:?SPACESHIP_API_SECRET is not set in .env}"
fi
echo "preflight ($mode): ok"
