#!/usr/bin/env bash
# Phase 5.1 multi-user isolation tests. Two throwaway users, no destructive ops on admin.
set -uo pipefail
cd /opt/hydra
set -a; . ./.env; set +a
BASE=http://127.0.0.1:8080
PASS=$(cat secrets/admin-password.txt)
SUF=$(date +%s)
UA="alice$SUF"; UB="bob$SUF"
PA="alice-pass-$SUF-xx"; PB="bob-pass-$SUF-yy"
pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2' want '$3')"; fail=$((fail+1)); fi; }

A=/tmp/a.cookies; B=/tmp/b.cookies; AD=/tmp/adm.cookies
rm -f $A $B $AD
curl -sS -c $AD -o /dev/null -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"username\":\"admin\",\"password\":\"$PASS\"}"

echo "=== admin creates two users ==="
ck "create alice" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/users -H 'Content-Type: application/json' -d "{\"username\":\"$UA\",\"password\":\"$PA\",\"role\":\"user\"}")" "200"
ck "create bob" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/users -H 'Content-Type: application/json' -d "{\"username\":\"$UB\",\"password\":\"$PB\",\"role\":\"user\"}")" "200"
ck "short password rejected" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/users -H 'Content-Type: application/json' -d "{\"username\":\"x$SUF\",\"password\":\"short\"}")" "400"
ck "public registration absent" "$(curl -sS -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/users -H 'Content-Type: application/json' -d '{"username":"anon","password":"1234567890"}')" "401"

echo "=== logins ==="
ck "alice login" "$(curl -sS -c $A -o /dev/null -w '%{http_code}' -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"username\":\"$UA\",\"password\":\"$PA\"}")" "200"
ck "bob login" "$(curl -sS -c $B -o /dev/null -w '%{http_code}' -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"username\":\"$UB\",\"password\":\"$PB\"}")" "200"
ck "wrong password" "$(curl -sS -o /dev/null -w '%{http_code}' -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"username\":\"$UA\",\"password\":\"nope\"}")" "401"

echo "=== role separation ==="
ck "user cannot list users" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' $BASE/assistant/api/users)" "403"
ck "admin can list users" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' $BASE/assistant/api/users)" "200"

echo "=== data isolation ==="
CA=$(curl -sS -b $A -X POST $BASE/assistant/api/conversations -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
CB=$(curl -sS -b $B -X POST $BASE/assistant/api/conversations -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
ck "alice list sees only hers" "$(curl -sS -b $A $BASE/assistant/api/conversations | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["conversations"]))')" "1"
ck "bob list sees only his" "$(curl -sS -b $B $BASE/assistant/api/conversations | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["conversations"]))')" "1"
ck "bob cannot read alice conversation" "$(curl -sS -b $B -o /dev/null -w '%{http_code}' $BASE/assistant/api/conversations/$CA)" "404"
ck "alice cannot delete bob conversation" "$(curl -sS -b $A -o /dev/null -w '%{http_code}' -X DELETE $BASE/assistant/api/conversations/$CB)" "404"

MA=$(curl -sS -b $A -X POST $BASE/assistant/api/memories -H 'Content-Type: application/json' -d "{\"value\":\"Alice prefers dark UI $SUF\",\"category\":\"behavioral\"}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
curl -sS -b $B -o /dev/null -X POST $BASE/assistant/api/memories -H 'Content-Type: application/json' -d "{\"value\":\"Bob works on marine robotics $SUF\",\"category\":\"project\"}"
ck "alice memories isolated" "$(curl -sS -b $A $BASE/assistant/api/memories | python3 -c "import json,sys;d=json.load(sys.stdin)['memories'];print(sum(1 for m in d if 'Alice' in m['value']))")" "1"
ck "bob sees no alice memory" "$(curl -sS -b $B $BASE/assistant/api/memories | python3 -c "import json,sys;d=json.load(sys.stdin)['memories'];print(sum(1 for m in d if 'Alice' in m['value']))")" "0"
ck "bob cannot patch alice memory" "$(curl -sS -b $B -o /dev/null -w '%{http_code}' -X PATCH $BASE/assistant/api/memories/$MA -H 'Content-Type: application/json' -d '{"value":"hijacked"}')" "404"
ck "bob cannot delete alice memory" "$(curl -sS -b $B -o /dev/null -w '%{http_code}' -X DELETE $BASE/assistant/api/memories/$MA)" "404"

TA=$(curl -sS -b $A -X POST $BASE/assistant/api/tasks -H 'Content-Type: application/json' -d '{"objective":"alice task"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["task_id"])')
ck "bob cannot read alice task" "$(curl -sS -b $B -o /dev/null -w '%{http_code}' $BASE/assistant/api/tasks/$TA)" "404"
ck "bob task list isolated" "$(curl -sS -b $B $BASE/assistant/api/tasks | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["tasks"]))')" "0"

echo "=== memory features ==="
ck "categories endpoint" "$(curl -sS -b $A $BASE/assistant/api/memories/summary | python3 -c 'import json,sys;d=json.load(sys.stdin);print("ok" if "behavioral" in d["by_category"] else "no")')" "ok"
ck "correction supersedes" "$(curl -sS -b $A -X PATCH $BASE/assistant/api/memories/$MA -H 'Content-Type: application/json' -d '{"value":"Alice now prefers a light UI"}' | python3 -c 'import json,sys;print("ok" if json.load(sys.stdin).get("superseded") else "no")')" "ok"
ck "consolidate idempotent" "$(curl -sS -b $A -X POST $BASE/assistant/api/memories/consolidate -H 'Content-Type: application/json' -d '{}' | python3 -c 'import json,sys;d=json.load(sys.stdin);print("ok" if d["scanned"]>=1 else "no")')" "ok"
ck "export" "$(curl -sS -b $A $BASE/assistant/api/memories/export | python3 -c 'import json,sys;d=json.load(sys.stdin);print("ok" if d["memories"] else "no")')" "ok"
ck "temporary conversation flag" "$(curl -sS -b $A -X POST $BASE/assistant/api/conversations -H 'Content-Type: application/json' -d '{"temporary":true}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["temporary"])')" "True"

echo "=== cleanup ==="
AID=$(curl -sS -b $AD $BASE/assistant/api/users | python3 -c "import json,sys;print([u['id'] for u in json.load(sys.stdin)['users'] if u['username']=='$UA'][0])")
BID=$(curl -sS -b $AD $BASE/assistant/api/users | python3 -c "import json,sys;print([u['id'] for u in json.load(sys.stdin)['users'] if u['username']=='$UB'][0])")
ck "delete alice" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' -X DELETE $BASE/assistant/api/users/$AID)" "200"
ck "delete bob" "$(curl -sS -b $AD -o /dev/null -w '%{http_code}' -X DELETE $BASE/assistant/api/users/$BID)" "200"

echo
echo "SUMMARY: pass=$pass fail=$fail"
[ "$fail" -eq 0 ] || exit 1
