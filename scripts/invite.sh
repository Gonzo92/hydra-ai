#!/usr/bin/env bash
# Create a single-use invitation code for a brand-new HYDRA profile.
#
#   ./scripts/invite.sh [ttl_hours] [label]
#
# The code is printed once so the administrator can hand it to the person who is
# setting up their own phone. It can never create an administrator account.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

BASE="${HYDRA_BASE:-http://127.0.0.1:8080}"
TTL="${1:-24}"
LABEL="${2:-invite}"
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

ADMIN="$(cat secrets/admin-password.txt)"
curl -sf -c "$JAR" -X POST "$BASE/admin/api/login" \
  -H 'Content-Type: application/json' -d "{\"password\":\"$ADMIN\"}" >/dev/null

RESP="$(curl -sf -b "$JAR" -X POST "$BASE/assistant/api/admin/enrollment/invites" \
  -H 'Content-Type: application/json' -d "{\"label\":\"$LABEL\",\"ttl_hours\":$TTL}")"

python3 - "$RESP" <<'PY'
import json, sys
d = json.loads(sys.argv[1])
print(f"kod zaproszenia : {d['code']}")
print(f"ważny do        : {d['expires_at']}  ({d['ttl_hours']} h)")
print("jednorazowy, tworzy profil ze zwykłymi uprawnieniami")
PY
