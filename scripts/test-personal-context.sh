#!/usr/bin/env bash
# Personal-context + skill-routing checks against the live API.
set -uo pipefail
cd /opt/hydra

BASE=http://127.0.0.1:8080
BODY=/tmp/hydra-ctx-body.json
PASS=0; FAIL=0
ok()  { echo "PASS  $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL  $1 :: $2"; FAIL=$((FAIL+1)); }
code() { curl -s -o "$BODY" -w '%{http_code}' "$@"; }

JAR=$(mktemp)
ADMIN=$(cat secrets/admin-password.txt)
curl -s -c "$JAR" -X POST "$BASE/admin/api/login" \
  -H 'Content-Type: application/json' -d "{\"password\":\"$ADMIN\"}" -o /dev/null

CID=$(curl -s -b "$JAR" -X POST "$BASE/assistant/api/conversations" \
  -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')

ask() {  # $1 text -> sets LAST_PROVIDER, LAST_CONTENT, LAST_MS
  local start
  start=$(date +%s%N)
  curl -s -N -b "$JAR" -X POST "$BASE/assistant/api/conversations/$CID/messages" \
    -H 'Content-Type: application/json' \
    -d "$(python3 -c "import json,sys;print(json.dumps({'content':sys.argv[1],'model':'hydra-auto','stream':True}))" "$1")" \
  > /tmp/hydra-sse.txt
  LAST_MS=$(( ($(date +%s%N) - start) / 1000000 ))
  LAST_PROVIDER=$(python3 - <<'PY'
import json
p=None
for line in open('/tmp/hydra-sse.txt', encoding='utf-8', errors='replace'):
    if line.startswith('data: '):
        try: ev=json.loads(line[6:])
        except Exception: continue
        if ev.get('type')=='done': p=ev.get('provider')
print(p or '')
PY
)
  LAST_CONTENT=$(python3 - <<'PY'
import json
c=''
for line in open('/tmp/hydra-sse.txt', encoding='utf-8', errors='replace'):
    if line.startswith('data: '):
        try: ev=json.loads(line[6:])
        except Exception: continue
        if ev.get('type')=='done': c=ev.get('content') or ''
print(c.replace('\n',' | ')[:220])
PY
)
}

echo "--- 1. saved route is used, no question back ---"
ask "Za ile mam pociąg do pracy?"
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
case "$LAST_PROVIDER" in skill:railway) ok "railway skill invoked deterministically";; *) bad "railway intent" "$LAST_PROVIDER";; esac
case "$LAST_CONTENT" in *"Warszawa Ochota"*) ok "used the saved destination";; *) bad "saved route" "$LAST_CONTENT";; esac
case "$LAST_CONTENT" in *"peron"*) ok "real departure details in the answer";; *) bad "details" "$LAST_CONTENT";; esac
[ "$LAST_MS" -lt 4000 ] && ok "railway answer under 4 s ($LAST_MS ms)" || bad "railway latency" "$LAST_MS"

echo "--- 2. reverse route (home) ---"
ask "Jak wrócę do domu?"
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
case "$LAST_CONTENT" in *"do Warszawa Ursus Północny"*) ok "reverse route derived from the saved one";; *) bad "reverse" "$LAST_CONTENT";; esac

echo "--- 3. loose wording, abbreviation, declension, approximate time ---"
ask "Ursus Płn do Stadionu około 13."
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
[ "$LAST_PROVIDER" = "skill:railway" ] && ok "override routed to the skill" || bad "override routing" "$LAST_PROVIDER"
case "$LAST_CONTENT" in *Stadion*) ok "declined station name resolved";; *) bad "declension" "$LAST_CONTENT";; esac
case "$LAST_CONTENT" in *13:*) ok "approximate time honoured";; *) bad "time window" "$LAST_CONTENT";; esac

echo "--- 4. explicit memory write ---"
ask "Zapamiętaj, że do pracy jeżdżę na Ochotę."
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
[ "$LAST_PROVIDER" = "skill:memory" ] && ok "memory write is deterministic" || bad "memory write" "$LAST_PROVIDER"

echo "--- 5. memory recall ---"
ask "Co o mnie pamiętasz?"
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
case "$LAST_CONTENT" in *"Ochot"*) ok "recall lists the stored preference";; *) bad "recall" "$LAST_CONTENT";; esac

echo "--- 6. false positives are not hijacked ---"
ask "pociąga mnie ten pomysł"
echo "      [$LAST_MS ms] $LAST_PROVIDER: $LAST_CONTENT"
case "$LAST_PROVIDER" in skill:railway) bad "false positive" "railway";; *) ok "casual sentence not routed to the skill";; esac

echo "--- 7. no duplicated or empty messages ---"
dup=$(curl -s -b "$JAR" "$BASE/assistant/api/conversations/$CID" | python3 -c '
import sys, json
d = json.load(sys.stdin)["messages"]
empty = [m for m in d if m["role"] == "assistant" and not (m["content"] or "").strip()]
users = [m["content"] for m in d if m["role"] == "user"]
print(f"{len(d)}|{len(empty)}|{len(users)-len(set(users))}")')
IFS='|' read -r total empties dupes <<< "$dup"
[ "$empties" = "0" ] && ok "no empty assistant messages" || bad "empty messages" "$empties"
[ "$dupes" = "0" ] && ok "no duplicated user messages" || bad "duplicates" "$dupes"
echo "      (conversation has $total messages)"

curl -s -b "$JAR" -X DELETE "$BASE/assistant/api/conversations/$CID" -o /dev/null
rm -f "$JAR" "$BODY" /tmp/hydra-sse.txt
echo "-----------------------------------------"
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
