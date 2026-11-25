#!/usr/bin/env bash
# Encrypted backup of Postgres and service state. Run on the Pi.
set -euo pipefail

DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEST"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="backups/hydra-$STAMP.tar.gz.enc"
KEYFILE="secrets/backup.key"

mkdir -p backups
if [ ! -f "$KEYFILE" ]; then
  openssl rand -hex 32 > "$KEYFILE"
  chmod 600 "$KEYFILE"
  echo "generated backup key: $KEYFILE (store a copy off-device)"
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# shellcheck disable=SC1091
set -a; . ./.env; set +a

docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$WORK/hydra.dump"
tar -C "$WORK" -czf - . | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$KEYFILE" -out "$OUT"
sha256sum "$OUT" > "$OUT.sha256"

find backups -name 'hydra-*.tar.gz.enc' -mtime +7 -delete
find backups -name 'hydra-*.sha256' -mtime +7 -delete

echo "backup written: $OUT"
cat "$OUT.sha256"
