#!/usr/bin/env bash
set -uo pipefail
cd /opt/hydra
set -a; . ./.env; set +a
BASE=http://127.0.0.1:8080
PASS=$(cat secrets/admin-password.txt)
J=/tmp/ass.cookies
rm -f $J
pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2' want '$3')"; fail=$((fail+1)); fi; }

echo "=== auth ==="
ck "assistant api without session -> 401" "$(curl -sS -o /dev/null -m 10 -w '%{http_code}' $BASE/assistant/api/bootstrap)" "401"
curl -sS -m 10 -c $J -o /dev/null -X POST $BASE/admin/api/login -H 'Content-Type: application/json' -d "{\"password\":\"$PASS\"}"
ck "login" "$(curl -sS -m 10 -b $J -o /dev/null -w '%{http_code}' $BASE/assistant/api/bootstrap)" "200"

echo "=== webapp shell ==="
ck "app index" "$(curl -sS -o /dev/null -m 10 -w '%{http_code}' $BASE/app/)" "200"
ck "app manifest" "$(curl -sS -o /dev/null -m 10 -w '%{http_code}' $BASE/app/manifest.webmanifest)" "200"
ck "app service worker" "$(curl -sS -o /dev/null -m 10 -w '%{http_code}' $BASE/app/sw.js)" "200"
ck "app icon" "$(curl -sS -o /dev/null -m 10 -w '%{http_code}' $BASE/app/icons/icon.svg)" "200"

echo "=== conversation lifecycle ==="
CID=$(curl -sS -m 10 -b $J -X POST $BASE/assistant/api/conversations -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
echo "conversation: $CID"
curl -sS -m 90 -b $J -o /tmp/turn1.json -w 'turn1=%{http_code}\n' -X POST $BASE/assistant/api/conversations/$CID/messages \
  -H 'Content-Type: application/json' -d '{"content":"Odpowiedz jednym zdaniem: czym jest HYDRA?","stream":false,"model":"hydra-auto"}'
python3 - <<'PY'
import json
d = json.load(open('/tmp/turn1.json'))
print("  provider:", d.get("provider"), "| model:", d.get("model"), "| tokens:", d.get("tokens"))
print("  content:", (d.get("content") or "")[:120])
open('/tmp/turn1_ok','w').write('1' if d.get('content') else '0')
PY
ck "turn 1 answered" "$(cat /tmp/turn1_ok)" "1"

curl -sS -m 90 -b $J -o /tmp/turn2.json -w 'turn2=%{http_code}\n' -X POST $BASE/assistant/api/conversations/$CID/messages \
  -H 'Content-Type: application/json' -d '{"content":"A teraz jednym słowem: jaki model odpowiedział?","stream":false,"model":"hydra-auto"}'
python3 - <<'PY'
import json
d = json.load(open('/tmp/turn2.json'))
print("  provider:", d.get("provider"), "| content:", (d.get("content") or "")[:100])
PY

echo "=== persistence + context ==="
curl -sS -m 10 -b $J $BASE/assistant/api/conversations/$CID -o /tmp/conv.json
python3 - <<'PY'
import json
d = json.load(open('/tmp/conv.json'))
msgs = d["messages"]
print("  messages:", len(msgs), "| title:", d["conversation"]["title"][:60])
assert len(msgs) >= 4, "expected both turns persisted"
PY
ck "messages persisted" "$?" "0"

echo "=== rename / pin / search / export ==="
curl -sS -m 10 -b $J -o /dev/null -X PATCH $BASE/assistant/api/conversations/$CID -H 'Content-Type: application/json' -d '{"title":"Test HYDRA","pinned":true}'
ck "search finds it" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/conversations?q=Test%20HYDRA" | python3 -c 'import json,sys;print("ok" if len(json.load(sys.stdin)["conversations"])>=1 else "none")')" "ok"
ck "export markdown" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/conversations/$CID/export" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("ok" if d["markdown"].startswith("# ") else "no")')" "ok"

echo "=== memory ==="
MID=$(curl -sS -m 10 -b $J -X POST $BASE/assistant/api/memories -H 'Content-Type: application/json' -d '{"label":"projekt","value":"Użytkownik pracuje nad HYDRA na Raspberry Pi 5"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
ck "memory created" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/memories" | python3 -c "import json,sys;print(sum(1 for m in json.load(sys.stdin)['memories'] if m['id']==$MID))")" "1"
ck "memory search" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/memories?q=Raspberry" | python3 -c 'import json,sys;print("ok" if json.load(sys.stdin)["memories"] else "empty")')" "ok"
curl -sS -m 10 -b $J -o /dev/null -X DELETE $BASE/assistant/api/memories/$MID
ck "memory deleted" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/memories" | python3 -c "import json,sys;print(sum(1 for m in json.load(sys.stdin)['memories'] if m['id']==$MID))")" "0"

echo "=== tool loop: task creation via natural language ==="
curl -sS -m 120 -b $J -o /tmp/turn3.json -w 'tool_turn=%{http_code}\n' -X POST $BASE/assistant/api/conversations/$CID/messages \
  -H 'Content-Type: application/json' -d '{"content":"Utwórz zadanie w tle: przygotuj krótkie podsumowanie zalet zero-cost AI.","stream":false,"model":"hydra-auto"}'
python3 -c "
import json
d=json.load(open('/tmp/turn3.json'))
print('  tools used:', d.get('tools'))
print('  content:', (d.get('content') or '')[:160])
"
TASKS=$(curl -sS -m 10 -b $J $BASE/assistant/api/tasks)
ck "task created via assistant" "$(echo "$TASKS" | python3 -c 'import json,sys;print("yes" if json.load(sys.stdin)["tasks"] else "no")')" "yes"
TID=$(echo "$TASKS" | python3 -c 'import json,sys;print(json.load(sys.stdin)["tasks"][0]["id"])')

echo "=== task lifecycle ==="
ck "pause" "$(curl -sS -m 10 -b $J -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/tasks/$TID/pause)" "200"
ck "paused state" "$(curl -sS -m 10 -b $J $BASE/assistant/api/tasks/$TID | python3 -c 'import json,sys;print(json.load(sys.stdin)["status"])')" "paused"
ck "resume" "$(curl -sS -m 10 -b $J -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/tasks/$TID/resume)" "200"
ck "cancel" "$(curl -sS -m 10 -b $J -o /dev/null -w '%{http_code}' -X POST $BASE/assistant/api/tasks/$TID/cancel)" "200"
ck "cancelled state" "$(curl -sS -m 10 -b $J $BASE/assistant/api/tasks/$TID | python3 -c 'import json,sys;print(json.load(sys.stdin)["status"])')" "cancelled"
ck "detail has events" "$(curl -sS -m 10 -b $J $BASE/assistant/api/tasks/$TID | python3 -c 'import json,sys;print("yes" if json.load(sys.stdin)["events"] else "no")')" "yes"

echo "=== limits + workflows endpoints ==="
ck "limits" "$(curl -sS -m 15 -b $J -o /dev/null -w '%{http_code}' $BASE/assistant/api/limits)" "200"
ck "workflows" "$(curl -sS -m 10 -b $J "$BASE/assistant/api/workflows" | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["workflows"]))')" "5"

echo
echo "SUMMARY: pass=$pass fail=$fail"
[ "$fail" -eq 0 ] || exit 1
