#!/usr/bin/env bash
# Add/change a basic-auth user in nginx/creds.htpasswd. Password via hidden input
# (does not get into history/ps/argv). Keeps the other users. Writes IN-PLACE (same inode) —
# the bind-mount in nginx sees the change, no reload needed (nginx reads htpasswd on every request).
set -euo pipefail
cd "$(dirname "$0")/.."
user="${1:-}"
test -n "$user" || { echo "USER is required: make htpasswd USER=<name>"; exit 1; }

printf 'Password for %s (input hidden): ' "$user"
stty -echo 2>/dev/null || true
trap 'stty echo 2>/dev/null || true' EXIT INT TERM
read -r pw
stty echo 2>/dev/null || true
trap - EXIT INT TERM
echo
test -n "$pw" || { echo "empty password — cancelled"; exit 1; }

hash="$(printf '%s' "$pw" | openssl passwd -apr1 -stdin)"
touch nginx/creds.htpasswd
{ grep -v "^$user:" nginx/creds.htpasswd 2>/dev/null || true; printf '%s:%s\n' "$user" "$hash"; } \
  > nginx/creds.htpasswd.tmp
cat nginx/creds.htpasswd.tmp > nginx/creds.htpasswd
rm -f nginx/creds.htpasswd.tmp
echo "nginx/creds.htpasswd: '$user' added/updated (others kept; password not in history/ps/argv)"
