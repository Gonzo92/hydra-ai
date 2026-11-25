#!/usr/bin/env bash
# HYDRA acceptance suite (Phase 2 + Phase 3). Run on the Pi.
# Spends two real free requests and respects provider spacing.
set -uo pipefail
cd /opt/hydra
set -a; . ./.env; set +a
BASE=http://127.0.0.1:8080
API="Authorization: Bearer $HYDRA_API_KEY"
USAGE="Authorization: Bearer $HYDRA_USAGE_KEY"
pass=0; fail=0; skip=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2', want '$3')"; fail=$((fail+1)); fi }
code() { curl -sS -o /tmp/acc.json -m 120 -w '%{http_code}' "$@"; }

# Free tiers rate-limit aggressively. Retry, and if the provider still says 429,
# record SKIP rather than a false failure (the gateway handled it correctly).
exact_model() {
  local model="$1" status
  for attempt in 1 2 3; do
    status=$(code -H "$API" -H 'Content-Type: application/json' \
      -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"OK\"}],\"max_tokens\":12}" \
      "$BASE/v1/chat/completions")
    [ "$status" = "200" ] && { echo "PASS  $model"; pass=$((pass+1)); return; }
    grep -q '"status": 429\|rate-limited\|FREE_LIMIT\|temporarily' /tmp/acc.json 2>/dev/null && \
      { echo "SKIP  $model (upstream rate limit, gateway cooled down)"; skip=$((skip+1)); return; }
    sleep 6
  done
  echo "FAIL  $model (got '$status')"; fail=$((fail+1))
}

echo "=== authentication scope ==="
check "usage without key -> 401" "$(code "$BASE/v1/usage")" "401"
check "usage with API key -> 200" "$(code -H "$API" "$BASE/v1/usage")" "200"
check "usage with usage key -> 200" "$(code -H "$USAGE" "$BASE/v1/usage")" "200"
check "usage rejects garbage key" "$(code -H 'Authorization: Bearer nope' "$BASE/v1/usage")" "401"
check "chat without key -> 401" "$(code -X POST -H 'Content-Type: application/json' -d '{"model":"hydra-auto","messages":[{"role":"user","content":"x"}]}' "$BASE/v1/chat/completions")" "401"

echo "=== payload invariants ==="
curl -sS -m 20 -H "$USAGE" "$BASE/v1/usage" -o /tmp/usage.json
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/usage.json"))
bad = []
for p in d["providers"]:
    q = p["quota"]
    if q["source"] not in {"provider", "estimated", "unknown"}:
        bad.append(f"{p['id']}: bad source")
    if q["source"] in {"estimated", "unknown"}:
        for k in ("requests_limit", "requests_remaining", "tokens_limit", "tokens_remaining"):
            if q.get(k) is not None:
                bad.append(f"{p['id']}: {q['source']} exposed {k}")
    for m in p["models"]:
        day = (m.get("quota") or {}).get("day") or {}
        if day.get("requests_limit") is None and day.get("requests_remaining") is not None:
            bad.append(f"{p['id']}/{m['id']}: remaining without a limit")
ok = (not bad and "capacity" in d and "theoretical_daily_requests" in d["capacity"] and "independence_verified" in d["capacity"]
      and d["policy"]["strict_zero_cost"] is True)
print(("PASS  " if ok else "FAIL  ") + "quota/capacity provenance invariants")
for b in bad:
    print("      " + b)
sys.exit(0 if ok else 1)
PY

echo "=== synthetic isolation ==="
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/usage.json"))
ids = [p["id"] for p in d["providers"]]
ok = "mock" not in ids
print(("PASS  " if ok else "FAIL  ") + "mock absent from /v1/usage")
sys.exit(0 if ok else 1)
PY
check "mock only with include_synthetic (+flagged)" \
  "$(curl -sS -m 20 -H "$USAGE" "$BASE/v1/usage?include_synthetic=1" | python3 -c 'import json,sys; p=[x for x in json.load(sys.stdin)["providers"] if x["id"]=="mock"]; print("ok" if p and p[0]["synthetic"] else "no")')" "ok"

echo "=== alias coverage ==="
curl -sS -m 20 -H "$API" "$BASE/v1/models" -o /tmp/models.json
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/models.json"))
aliases = {m["id"]: m for m in d["data"] if m["id"].startswith("hydra-")}
want = {"hydra-auto", "hydra-code", "hydra-reasoning", "hydra-fast", "hydra-long-context", "hydra-vision"}
missing = want - set(aliases)
providers = set()
for m in aliases.values():
    providers.update(m.get("providers", []))
bad = "mock" in providers or any(m["id"].startswith("mock/") for m in d["data"])
ok = not missing and not bad and len(aliases) > 0
print(("PASS  " if ok else "FAIL  ") + f"aliases={sorted(aliases)} providers={sorted(providers)}")
sys.exit(0 if ok else 1)
PY

echo "=== account-aware activation ==="
curl -sS -m 20 -H "$USAGE" "$BASE/v1/usage" -o /tmp/usage4.json
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/usage4.json"))
by = {p["id"]: p for p in d["providers"]}
problems = []
groq = by.get("groq", {})
if groq.get("account", {}).get("plan") != "free": problems.append("groq plan not free")
if groq.get("account", {}).get("billing_enabled") is not False: problems.append("groq billing not proven off")
if groq.get("quota_relationship") != "assumed_independent": problems.append("groq quota relationship not declared")
if not groq.get("routable_models"): problems.append("groq has no routable models")
cap = d["capacity"]
if cap.get("independence_verified") is not False: problems.append("independence must stay unverified")
if cap.get("aggregate_daily_requests") is not None: problems.append("aggregate must be null while unverified")
if not cap.get("theoretical_daily_requests"): problems.append("theoretical capacity missing")
if not cap.get("stt_audio_seconds_per_day"): problems.append("stt capacity missing")
ok = not problems
print(("PASS  " if ok else "FAIL  ") + f"account-aware policy (theoretical rpd={cap.get('theoretical_daily_requests')}, tpd={cap.get('verified_model_tpd_sum')}, stt={cap.get('stt_audio_seconds_per_day')})")
for p in problems: print("      ", p)
sys.exit(0 if ok else 1)
PY

echo "=== per-model quota provenance ==="
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/usage4.json"))
console = [(p["id"], m["id"], m["limits"]) for p in d["providers"] for m in p["models"]
           if m["limits_source"] == "user_verified_console"]
ok = len(console) >= 10 and any(m.get("rpd") for _, _, m in console)
print(("PASS  " if ok else "FAIL  ") + f"{len(console)} models carry console-verified limits")
sys.exit(0 if ok else 1)
PY

echo "=== blocked providers stay blocked ==="
check "mistral model blocked" "$(code -H "$API" -H 'Content-Type: application/json' -d '{"model":"mistral/mistral-small-latest","messages":[{"role":"user","content":"no"}]}' "$BASE/v1/chat/completions")" "503"
check "cohere model blocked" "$(code -H "$API" -H 'Content-Type: application/json' -d '{"model":"cohere/command-r-08-2024","messages":[{"role":"user","content":"no"}]}' "$BASE/v1/chat/completions")" "503"
check "cloudflare model blocked" "$(code -H "$API" -H 'Content-Type: application/json' -d '{"model":"cloudflare/@cf/meta/llama-3-8b-instruct","messages":[{"role":"user","content":"no"}]}' "$BASE/v1/chat/completions")" "503"
check "safety model reachable only by exact id" "$(code -H "$API" -H 'Content-Type: application/json' -d '{"model":"groq/openai/gpt-oss-safeguard-20b","messages":[{"role":"user","content":"hello"}],"max_tokens":8}' "$BASE/v1/chat/completions")" "200"

echo "=== real inference through hydra-auto ==="
sleep 46
code -H "$API" -H 'Content-Type: application/json' \
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"Reply with exactly OK"}],"max_tokens":24}' \
  "$BASE/v1/chat/completions" >/dev/null
python3 - <<'PY' && pass=$((pass+1)) || fail=$((fail+1))
import json, sys
d = json.load(open("/tmp/acc.json"))
h = d.get("hydra", {})
ok = h.get("provider") in {"openrouter", "gemini", "groq", "pollinations"} and h.get("zero_cost") is True
print(("PASS  " if ok else "FAIL  ") + f"hydra-auto -> {h.get('provider')} zero_cost={h.get('zero_cost')} {h.get('latency_ms')}ms")
sys.exit(0 if ok else 1)
PY

echo "=== exact free models per provider ==="
for m in "openrouter/liquid/lfm-3-1.7b:free" "gemini/gemini-2.5-flash-lite"; do
  exact_model "$m"
  sleep 3
done

echo "=== TLS / mobile / n8n ==="
check "TLS 8443" "$(curl -sk -o /dev/null -m 10 -w '%{http_code}' https://127.0.0.1:8443/healthz)" "200"
if grep -q "max-width: 520px" dashboard/styles.css; then echo "PASS  mobile breakpoint"; pass=$((pass+1)); else echo "FAIL  mobile breakpoint"; fail=$((fail+1)); fi
if grep -q "admin/api/quotas" dashboard/app.js; then echo "PASS  dashboard consumes quotas API"; pass=$((pass+1)); else echo "FAIL  dashboard quotas"; fail=$((fail+1)); fi
TOTAL=$(docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -A -t -c "SELECT count(*) FROM workflow_entity;")
ACTIVE=$(docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -A -t -c "SELECT count(*) FROM workflow_entity WHERE active;")
check "workflows imported" "$(echo $TOTAL | tr -d ' ')" "5"
check "no workflow active" "$(echo $ACTIVE | tr -d ' ')" "0"

echo "=== services ==="
docker compose ps --format 'table {{.Service}}\t{{.Status}}'

echo
echo "SUMMARY: pass=$pass fail=$fail skip=$skip"
[ "$fail" -eq 0 ] || exit 1
