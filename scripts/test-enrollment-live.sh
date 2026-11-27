#!/usr/bin/env bash
# Live enrollment validation. Runs on the Pi, talks to the API over loopback,
# cleans up every artefact it creates.
set -uo pipefail
cd /opt/hydra

BASE=http://127.0.0.1:8080
ADMIN_JAR=$(mktemp)
ADMIN=$(cat secrets/admin-password.txt)
PASS=0; FAIL=0
ok()   { echo "PASS  $1"; PASS=$((PASS+1)); }
bad()  { echo "FAIL  $1 :: $2"; FAIL=$((FAIL+1)); }
BODY=/tmp/hydra-e2e-body.json
code() { curl -s -o "$BODY" -w '%{http_code}' "$@"; }
jget() { python3 -c "import json;d=json.load(open('$BODY'));print($1)" 2>/dev/null; }

# ---------------------------------------------------------------- A. status
st=$(code "$BASE/assistant/api/onboarding/status")
apis=$(jget "d['api']['name']")
ver=$(jget "d['api']['version']")
reg=$(jget "d['registration_open']")
lan=$(jget "d['enrollment_allowed']")
[ "$st" = "200" ] && ok "anonymous status 200" || bad "anonymous status" "$st"
[ "$apis" = "hydra" ] && ok "server identifies as hydra" || bad "server name" "$apis"
[ "$ver" = "2" ] && ok "API version 2 advertised" || bad "API version" "$ver"
[ "$reg" = "True" ] && ok "registration open by default" || bad "registration_open" "$reg"
[ "$lan" = "False" ] && ok "loopback/tailnet is not LAN" || bad "enrollment_allowed" "$lan"

# ---------------------------------------------------------------- admin session
curl -s -c "$ADMIN_JAR" -X POST "$BASE/admin/api/login" -H 'Content-Type: application/json' \
  -d "{\"password\":\"$ADMIN\"}" -o /dev/null
adm=$(curl -s -b "$ADMIN_JAR" "$BASE/assistant/api/bootstrap" | python3 -c 'import sys,json;print(json.load(sys.stdin)["user"]["role"])')
[ "$adm" = "admin" ] && ok "admin session" || bad "admin session" "$adm"

invite() {  # $1 label -> prints code
  curl -s -b "$ADMIN_JAR" -X POST "$BASE/assistant/api/admin/enrollment/invites" \
    -H 'Content-Type: application/json' -d "{\"label\":\"$1\",\"ttl_hours\":24}" \
    | python3 -c 'import sys,json;print(json.load(sys.stdin)["code"])'
}

# ---------------------------------------------------------------- C. invite -> new profile
INV1=$(invite "e2e-a")
case "$INV1" in INV-????-????) ok "invite code format $INV1";; *) bad "invite format" "$INV1";; esac
JA=$(mktemp)
st=$(code -b "$JA" -c "$JA" -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"E2E Alfa\",\"code\":\"$INV1\"}")
via=$(jget "d['via']"); role=$(jget "d['user']['role']")
[ "$st" = "200" ] && ok "invite onboarding 200" || bad "invite onboarding" "$st $(cat /tmp/body.$$)"
[ "$via" = "invite" ] && ok "onboarded via invite" || bad "via" "$via"
[ "$role" = "user" ] && ok "invite never grants admin" || bad "invite role" "$role"
AID=$(curl -s -b "$JA" "$BASE/assistant/api/bootstrap" | python3 -c 'import sys,json;print(json.load(sys.stdin)["user"]["username"])')

# ---------------------------------------------------------------- D. duplicate
st=$(code -b "$JA" -c "$JA" -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"E2E Alfa\",\"code\":\"$INV1\"}")
[ "$st" = "400" ] && ok "invite cannot be reused (400)" || bad "duplicate invite" "$st"
grep -q 'invalid_or_expired_invite' "$BODY" && ok "duplicate rejected with invite error" || bad "duplicate body" "$(cat /tmp/body.$$)"

# ---------------------------------------------------------------- E. expired
INV2=$(invite "e2e-expired")
docker compose exec -T db psql -U hydra -d hydra -q -c \
  "UPDATE invite_codes SET expires_at = now() - interval '1 minute' WHERE code='$INV2';" </dev/null
st=$(code -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"E2E Expired\",\"code\":\"$INV2\"}")
[ "$st" = "400" ] && ok "expired invite rejected (400)" || bad "expired invite" "$st"

# ---------------------------------------------------------------- F. second profile
INV3=$(invite "e2e-b")
JB=$(mktemp)
st=$(code -c "$JB" -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"E2E Beta\",\"code\":\"$INV3\"}")
BID=$(curl -s -b "$JB" "$BASE/assistant/api/bootstrap" | python3 -c 'import sys,json;print(json.load(sys.stdin)["user"]["username"])')
[ "$st" = "200" ] && [ "$AID" != "$BID" ] && ok "two isolated identities ($AID / $BID)" || bad "identity split" "$AID $BID"

# ---------------------------------------------------------------- G. isolation
CONV=$(curl -s -b "$JA" -X POST "$BASE/assistant/api/conversations" -H 'Content-Type: application/json' \
       -d '{"model":"hydra-auto"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
st_own=$(code -b "$JA" "$BASE/assistant/api/conversations/$CONV")
st_other=$(code -b "$JB" "$BASE/assistant/api/conversations/$CONV")
[ "$st_own" = "200" ] && ok "owner reads own conversation" || bad "owner read" "$st_own"
[ "$st_other" = "404" ] && ok "other user cannot read it (404)" || bad "cross-user read" "$st_other"

# ---------------------------------------------------------------- H. persistent device auth
sleep 1
st=$(code -b "$JA" "$BASE/assistant/api/bootstrap")
conv_for=$(curl -s -b "$JA" "$BASE/assistant/api/conversations" | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["conversations"]))' 2>/dev/null)
[ "$st" = "200" ] && [ "$conv_for" = "1" ] && ok "device cookie persists across requests" || bad "cookie persistence" "$st/$conv_for"

# ---------------------------------------------------------------- I. existing-profile pairing
PAIR=$(curl -s -b "$ADMIN_JAR" -X POST "$BASE/assistant/api/devices/pair-code" | python3 -c 'import sys,json;print(json.load(sys.stdin)["code"])')
JP=$(mktemp)
st=$(code -c "$JP" -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"paired device\",\"code\":\"$PAIR\"}")
via=$(jget "d['via']")
[ "$st" = "200" ] && [ "$via" = "pairing" ] && ok "pairing attaches to existing profile" || bad "pairing" "$st/$via"
same=$(curl -s -b "$JP" "$BASE/assistant/api/bootstrap" | python3 -c 'import sys,json;print(json.load(sys.stdin)["user"]["username"])')
[ "$same" = "admin" ] && ok "paired device sees the same profile" || bad "paired identity" "$same"

# ---------------------------------------------------------------- J. registration switch
INV4=$(invite "e2e-toggle")
curl -s -b "$ADMIN_JAR" -X PUT "$BASE/assistant/api/admin/enrollment" -H 'Content-Type: application/json' \
  -d '{"registration_open":false}' -o /dev/null
st=$(code -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
     -d "{\"display_name\":\"E2E Closed\",\"code\":\"$INV4\"}")
closed=$(grep -c registration_closed "$BODY")
curl -s -b "$ADMIN_JAR" -X PUT "$BASE/assistant/api/admin/enrollment" -H 'Content-Type: application/json' \
  -d '{"registration_open":true}' -o /dev/null
[ "$st" = "403" ] && [ "$closed" = "1" ] && ok "registration switch blocks new profiles" || bad "registration switch" "$st/$closed"

# ---------------------------------------------------------------- K. rate limit (pair bucket)
last=""
for i in $(seq 1 12); do
  last=$(code -X POST "$BASE/assistant/api/onboarding" -H 'Content-Type: application/json' \
         -d '{"display_name":"rl","code":"DEADBEEF"}')
  [ "$last" = "429" ] && break
done
[ "$last" = "429" ] && ok "brute force is rate limited after $i attempts" || bad "rate limit" "$last"

# ---------------------------------------------------------------- L. cleanup
for u in $(curl -s -b "$ADMIN_JAR" "$BASE/assistant/api/users" | python3 -c '
import sys,json
print(" ".join(u["id"] for u in json.load(sys.stdin)["users"] if u["display_name"].startswith("E2E ")))'); do
  curl -s -b "$ADMIN_JAR" -X DELETE "$BASE/assistant/api/users/$u" -o /dev/null
done
docker compose exec -T db psql -U hydra -d hydra -q -c \
  "DELETE FROM invite_codes WHERE label LIKE 'e2e-%';" </dev/null
leftover=$(docker compose exec -T db psql -U hydra -d hydra -t -A -c \
  "select count(*) from users where display_name like 'E2E %';" </dev/null)
[ "$leftover" = "0" ] && ok "cleanup removed test users" || bad "cleanup" "$leftover users left"

rm -f "$ADMIN_JAR" "$JA" "$JB" "$JP" "$BODY"
echo "-----------------------------------------"
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
