#!/usr/bin/env bash
# Live automation validation: API, executor, scheduler, chat proposal.
set -uo pipefail
cd /opt/hydra

BASE=http://127.0.0.1:8080
BODY=/tmp/hydra-auto-body.json
PASS=0; FAIL=0
ok()  { echo "PASS  $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL  $1 :: $2"; FAIL=$((FAIL+1)); }
code() { curl -s -o "$BODY" -w '%{http_code}' "$@"; }
jget() { python3 -c "import json;d=json.load(open('$BODY'));print($1)" 2>/dev/null; }

JAR=$(mktemp)
ADMIN=$(cat secrets/admin-password.txt)
curl -s -c "$JAR" -X POST "$BASE/admin/api/login" \
  -H 'Content-Type: application/json' -d "{\"password\":\"$ADMIN\"}" -o /dev/null

# ---------------------------------------------------------------- create
st=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations" -H 'Content-Type: application/json' -d '{
  "name":"E2E pociagi","objective":"Dwa najblizsze pociagi","skill":"railway_departures",
  "trigger":{"kind":"schedule","at":"06:30","weekdays":[1,2,3,4,5]},"actions":{"count":2}}')
AID=$(jget "d['automation']['id']")
[ "$st" = "200" ] && [ -n "$AID" ] && ok "create automation 200" || bad "create" "$st $(cat "$BODY")"
next=$(jget "d['automation']['next_run_at']")
[ -n "$next" ] && [ "$next" != "None" ] && ok "next_run_at scheduled ($next)" || bad "next_run_at" "$next"

# ---------------------------------------------------------------- invalid spec
st=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations" -H 'Content-Type: application/json' \
     -d '{"name":"zle","objective":"zle","skill":"shell","trigger":{"kind":"schedule","at":"06:30"}}')
[ "$st" = "400" ] && ok "shell skill rejected (400)" || bad "invalid spec" "$st"

# ---------------------------------------------------------------- manual run
st=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations/$AID/run")
status=$(jget "d['status']"); summary=$(jget "d['summary']")
[ "$st" = "200" ] && [ "$status" = "success" ] && ok "manual run succeeded" || bad "manual run" "$st/$status"
echo "      summary: ${summary:0:110}"
case "$summary" in *:*[0-9][0-9]:[0-9][0-9]*) ok "summary contains a real departure time";; *) bad "summary" "$summary";; esac

st=$(code -b "$JAR" "$BASE/assistant/api/automations/$AID/runs")
n=$(jget "len(d['runs'])")
[ "$n" -ge 1 ] && ok "run history recorded ($n)" || bad "history" "$n"

# ---------------------------------------------------------------- notifications
notif=$(docker compose exec -T db psql -U hydra -d hydra -t -A -c \
  "select count(*) from notifications where ref like 'automation-%';" </dev/null)
[ "$notif" -ge 1 ] && ok "notification delivered ($notif)" || bad "notification" "$notif"

# ---------------------------------------------------------------- pause / resume
st=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations/$AID/pause")
s1=$(jget "d['status']")
st2=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations/$AID/resume")
s2=$(jget "d['status']")
[ "$s1" = "paused" ] && [ "$s2" = "active" ] && ok "pause/resume" || bad "pause/resume" "$s1/$s2"

# ---------------------------------------------------------------- scheduler
RID=$(curl -s -b "$JAR" -X POST "$BASE/assistant/api/automations" -H 'Content-Type: application/json' \
  -d '{"name":"E2E przypomnienie","objective":"Test schedulera","skill":"reminder",
       "trigger":{"kind":"interval","every_minutes":30},"actions":{"text":"test"}}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["automation"]["id"])')
docker compose exec -T db psql -U hydra -d hydra -q -c \
  "UPDATE automations SET next_run_at = now() - interval '1 minute' WHERE id='$RID';" </dev/null
echo "      waiting for the scheduler tick..."
for i in $(seq 1 12); do
  sleep 5
  runs=$(docker compose exec -T db psql -U hydra -d hydra -t -A -c \
    "select count(*) from automation_runs where automation_id='$RID';" </dev/null)
  [ "$runs" -ge 1 ] && break
done
[ "${runs:-0}" -ge 1 ] && ok "scheduler executed a due automation (${runs} run)" || bad "scheduler" "no run after 60s"
nxt=$(docker compose exec -T db psql -U hydra -d hydra -t -A -c \
  "select (next_run_at > now()) from automations where id='$RID';" </dev/null)
[ "$nxt" = "t" ] && ok "next_run_at advanced" || bad "reschedule" "$nxt"

# ---------------------------------------------------------------- chat proposal
CID=$(curl -s -b "$JAR" -X POST "$BASE/assistant/api/conversations" -H 'Content-Type: application/json' \
  -d '{"model":"hydra-auto"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
proposal=$(curl -s -N -b "$JAR" -X POST "$BASE/assistant/api/conversations/$CID/messages" \
  -H 'Content-Type: application/json' \
  -d '{"content":"Codziennie o 6:30 sprawdzaj dwa najblizsze pociagi i powiadom mnie","model":"hydra-auto","stream":true}' \
  | python3 -c '
import sys, json
final = None
for line in sys.stdin:
    if line.startswith("data: "):
        try: ev = json.loads(line[6:])
        except Exception: continue
        if ev.get("type") == "done": final = ev
auto = (final or {}).get("automations") or []
print(auto[0]["id"] if auto else "")')
if [ -n "$proposal" ]; then
  ok "chat produced a proposal (${proposal:0:8})"
  st=$(code -b "$JAR" -X POST "$BASE/assistant/api/automations/$proposal/approve")
  s=$(jget "d['status']")
  [ "$st" = "200" ] && [ "$s" = "active" ] && ok "proposal approved -> active" || bad "approve" "$st/$s"
else
  bad "chat proposal" "model did not call propose_automation"
fi

# ---------------------------------------------------------------- cleanup
for a in $AID $RID $proposal; do
  [ -n "$a" ] && curl -s -b "$JAR" -X DELETE "$BASE/assistant/api/automations/$a" -o /dev/null
done
curl -s -b "$JAR" -X DELETE "$BASE/assistant/api/conversations/$CID" -o /dev/null
left=$(docker compose exec -T db psql -U hydra -d hydra -t -A -c \
  "select count(*) from automations where name like 'E2E%';" </dev/null)
[ "$left" = "0" ] && ok "cleanup" || bad "cleanup" "$left left"

rm -f "$JAR" "$BODY"
echo "-----------------------------------------"
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
