#!/usr/bin/env bash
# Render the TLS config for nginx-certbot (prod): Spaceship creds → nginx/spaceship.ini (0600) and
# vhost nginx/bi.conf.template → nginx/user_conf.d/bi.conf (only $BI_DOMAIN is substituted,
# nginx variables are untouched). Both files are git-ignored. Secrets come from .env, the domain is a default.
set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck disable=SC1091
set -a; . ./.env; set +a
: "${SPACESHIP_API_KEY:?SPACESHIP_API_KEY is not set in .env}"
: "${SPACESHIP_API_SECRET:?SPACESHIP_API_SECRET is not set in .env}"
BI_DOMAIN="${BI_DOMAIN:-bi.apple-certificate.solutions}"

( umask 077; printf '[spaceship]\napi_key = %s\napi_secret = %s\n' \
    "$SPACESHIP_API_KEY" "$SPACESHIP_API_SECRET" > nginx/spaceship.ini )
mkdir -p nginx/user_conf.d
BI_DOMAIN="$BI_DOMAIN" envsubst '$BI_DOMAIN' < nginx/bi.conf.template > nginx/user_conf.d/bi.conf
echo "rendered: nginx/spaceship.ini (0600) + nginx/user_conf.d/bi.conf ($BI_DOMAIN)"
