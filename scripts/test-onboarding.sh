#!/usr/bin/env bash
set -uo pipefail
cd /opt/hydra
set -a; . ./.env; set +a
BASE=http://192.168.68.68:8080
pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2' want '$3')"; fail=$((fail+1)); fi; }
A=/tmp/ona.cookies; B=/tmp/onb.cookies; C=/tmp/onc.cookies; AD=/tmp/ona_admin.cookies
rm -f $A $B $C $AD
NAME="Ola $(date +%s)"

echo "=== first launch ==="
ck "needs onboarding" "$(curl -sS $BASE/assistant/api/onboarding/status | python3 -c 'import json,sys;print(json.load(sys.stdin)["needs_onboarding"])')" "True"
ck "LAN enrollment allowed" "$(curl -sS $BASE/assistant/api/onboarding/status | python3 -c 'import json,sys;print(json.load(sys.stdin).get("enrollment_allowed"))')" "True"

echo "=== create profile A ==="
ck "onboard A" "$(curl -sS -c $A -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/onboarding -H 'Content-Type: application/json' -d "{\"display_name\":\"$NAME\"}")" "200"
ck "A authenticated without password session" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' $BASE/assistant/api/bootstrap)" "200"
ck "A is standard user" "$(curl -sS -b $A $BASE/assistant/api/bootstrap | python3 -c 'import json,sys;print(json.load(sys.stdin)["user"]["role"])')" "user"
ck "A sees own name" "$(curl -sS -b $A $BASE/assistant/api/bootstrap | python3 -c 'import json,sys;print(json.load(sys.stdin)["user"]["display_name"])')" "$NAME"

echo "=== identical display name -> separate profile ==="
ck "onboard B same name" "$(curl -sS -c $B -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/onboarding -H 'Content-Type: application/json' -d "{\"display_name\":\"$NAME\"}")" "200"
UA=$(curl -sS -b $A $BASE/assistant/api/bootstrap | python3 -c 'import json,sys;print(json.load(sys.stdin)["user"]["username"])')
UB=$(curl -sS -b $B $BASE/assistant/api/bootstrap | python3 -c 'import json,sys;print(json.load(sys.stdin)["user"]["username"])')
ck "usernames differ" "$([ "$UA" != "$UB" ] && echo yes || echo no)" "yes"

echo "=== isolation ==="
CA=$(curl -sS -b $A -X POST $BASE/assistant/api/conversations -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
ck "B cannot read A conversation" "$(curl -sS -b $B -o /dev/null -w '%{http_code}' $BASE/assistant/api/conversations/$CA)" "404"
ck "A conversation list = 1" "$(curl -sS -b $A $BASE/assistant/api/conversations | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["conversations"]))')" "1"
ck "B conversation list = 0" "$(curl -sS -b $B $BASE/assistant/api/conversations | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["conversations"]))')" "0"
curl -sS -b $A -o /dev/null -X POST $BASE/assistant/api/memories -H 'Content-Type: application/json' -d '{"category":"project","value":"Tajny projekt tylko dla A"}'
ck "B sees no A memory" "$(curl -sS -b $B $BASE/assistant/api/memories | python3 -c "import json,sys;print(sum(1 for m in json.load(sys.stdin)['memories'] if 'tylko dla A' in m['value']))")" "0"

echo "=== privileges ==="
ck "device cannot list users" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' $BASE/assistant/api/users)" "401"
ck "device cannot see admin dashboard api" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' $BASE/admin/api/overview)" "401"

echo "=== pairing another device ==="
CODE=$(curl -sS -b $A -X POST $BASE/assistant/api/devices/pair-code | python3 -c 'import json,sys;print(json.load(sys.stdin)["code"])')
ck "pair code issued" "$([ -n "$CODE" ] && echo yes || echo no)" "yes"
ck "pair device C" "$(curl -sS -c $C -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/onboarding -H 'Content-Type: application/json' -d "{\"code\":\"$CODE\"}")" "200"
ck "C shares A profile" "$(curl -sS -b $C $BASE/assistant/api/bootstrap | python3 -c 'import json,sys;print(json.load(sys.stdin)["user"]["username"])')" "$UA"
ck "C sees A conversation" "$(curl -sS -b $C -o /dev/null -w '%{http_code}' $BASE/assistant/api/conversations/$CA)" "200"
ck "code is single use" "$(curl -sS -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/onboarding -H 'Content-Type: application/json' -d "{\"code\":\"$CODE\"}")" "400"

echo "=== device revocation ==="
DIDA=$(curl -sS -b $A $BASE/assistant/api/devices | python3 -c 'import json,sys;d=json.load(sys.stdin)["devices"];print(d[-1]["id"] if d else "")')
ck "revoke A device" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' -X DELETE $BASE/assistant/api/devices/$DIDA)" "200"
ck "revoked device rejected" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' $BASE/assistant/api/bootstrap)" "401"
ck "sibling device still works" "$(curl -sS -b $C -o /dev/null -w '%{http_code}' $BASE/assistant/api/bootstrap)" "200"

echo "=== persistence across api restart ==="
docker compose restart api >/dev/null 2>&1
sleep 16
ck "device session survives restart" "$(curl -sS -b $C -o /dev/null -w '%{http_code}' $BASE/assistant/api/bootstrap)" "200"

echo "=== cleanup (admin) ==="
PASS=$(cat secrets/admin-password.txt)
curl -sS -c $AD -o /dev/null -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"username\":\"admin\",\"password\":\"$PASS\"}"
for u in $(curl -sS -b $AD $BASE/assistant/api/users | python3 -c "import json,sys;print(' '.join(x['id'] for x in json.load(sys.stdin)['users'] if x['display_name']=='$NAME'))"); do
  curl -sS -b $AD -o /dev/null -X DELETE $BASE/assistant/api/users/$u
done
ck "admin still logs in" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' $BASE/admin/api/overview)" "200"

echo
echo "SUMMARY: pass=$pass fail=$fail"
[ "$fail" -eq 0 ] || exit 1
