#!/usr/bin/env bash
# Restore a HYDRA backup into the running stack. Run on the Pi.
# Usage: bash scripts/restore.sh backups/hydra-YYYYmmddTHHMMSSZ.tar.gz.enc
set -euo pipefail

DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEST"
ARCHIVE="${1:?usage: restore.sh <backup.tar.gz.enc>}"
KEYFILE="secrets/backup.key"
[ -f "$ARCHIVE" ] || { echo "no such archive: $ARCHIVE"; exit 1; }
[ -f "$KEYFILE" ] || { echo "missing $KEYFILE"; exit 1; }

# shellcheck disable=SC1091
set -a; . ./.env; set +a

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$KEYFILE" -in "$ARCHIVE" | tar -C "$WORK" -xzf -

echo "stopping api + web so nothing writes during restore"
docker compose stop api web

docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres -c \
  "DROP DATABASE IF EXISTS ${POSTGRES_DB}_restore;" -c \
  "CREATE DATABASE ${POSTGRES_DB}_restore OWNER ${POSTGRES_USER};"
docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d "${POSTGRES_DB}_restore" --no-owner < "$WORK/hydra.dump"

echo "restored into ${POSTGRES_DB}_restore — verify, then swap:"
echo "  docker compose exec db psql -U $POSTGRES_USER -d postgres -c 'ALTER DATABASE $POSTGRES_DB RENAME TO ${POSTGRES_DB}_old;' -c 'ALTER DATABASE ${POSTGRES_DB}_restore RENAME TO $POSTGRES_DB;'"
echo "  docker compose start api web"
