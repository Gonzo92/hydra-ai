#!/usr/bin/env bash
set -uo pipefail
cd /opt/hydra
set -a; . ./.env; set +a
BASE=http://127.0.0.1:8080
J=/tmp/e.cookies
pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2' want '$3')"; fail=$((fail+1)); fi; }

echo "=== seed realistic PL/EN memories ==="
seed() { curl -sS -b $J -o /dev/null -X POST $BASE/assistant/api/memories -H 'Content-Type: application/json' -d "$1"; }
seed '{"category":"project","value":"Projekt Atlas: aplikacja do monitoringu magazynów, MVP do 20 grudnia.","label":"Atlas","project":"Atlas"}'
seed '{"category":"decision","value":"Wybraliśmy PostgreSQL zamiast SQLite, ponieważ potrzebna jest współbieżność i JSONB.","label":"baza danych","project":"Atlas"}'
seed '{"category":"project","value":"Blokada projektu Atlas: brak dostępu do produkcyjnego API klienta.","label":"blokada","project":"Atlas"}'
seed '{"category":"behavioral","value":"Użytkownik woli zwięzłe odpowiedzi po polsku i nie znosi emoji.","label":"styl"}'
seed '{"category":"decision","value":"Odrzuciliśmy styl cyberpunk dla HYDRA, bo wyglądał tanio i generycznie.","label":"styl UI","project":"Atlas"}'
seed '{"category":"procedural","value":"Deploy HYDRA robimy przez docker compose z katalogu /opt/hydra.","label":"deploy"}'
seed '{"category":"semantic","value":"The warehouse client uses SAP for inventory exports.","label":"client stack","project":"Atlas"}'

echo "=== backfill embeddings ==="
curl -sS -m 900 -b $J -X POST $BASE/assistant/api/memories/reembed -H 'Content-Type: application/json' -d '{"limit":100}'
echo
ck "embeddings ready" "$(curl -sS -m 60 -b $J $BASE/assistant/api/embeddings/status | python3 -c 'import json,sys;print(json.load(sys.stdin)["status"])')" "ready"

echo "=== hybrid retrieval on paraphrases (no keyword overlap) ==="
q() { curl -sS -b $J "$BASE/assistant/api/memories?q=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$1")" | python3 -c 'import json,sys;d=json.load(sys.stdin)["memories"];print(d[0]["value"][:70] if d else "NONE")'; }
ck "PL paraphrase -> DB choice" "$(q 'jaki silnik bazy danych wybrano i dlaczego')" "$(echo 'Wybraliśmy PostgreSQL zamiast SQLite, ponieważ potrzebna jest współbieżność i JSONB.' | cut -c1-70)"
ck "PL paraphrase -> deadline" "$(q 'kiedy ma być gotowe pierwsze wdrożenie')" "$(echo 'Projekt Atlas: aplikacja do monitoringu magazynów, MVP do 20 grudnia.' | cut -c1-70)"
ck "EN paraphrase -> UI style rejected" "$(q 'why was the futuristic visual style dropped')" "$(echo 'Odrzuciliśmy styl cyberpunk dla HYDRA, bo wyglądał tanio i generycznie.' | cut -c1-70)"
ck "PL paraphrase -> blocker" "$(q 'co blokuje dalsze prace')" "$(echo 'Blokada projektu Atlas: brak dostępu do produkcyjnego API klienta.' | cut -c1-70)"

echo "=== isolation still enforced ==="
ck "admin cannot see other owners" "$(curl -sS -b $J "$BASE/assistant/api/memories?q=atlas" | python3 -c 'import json,sys;d=json.load(sys.stdin)["memories"];print("ok" if all("Atlas" in m["value"] or "HYDRA" in m["value"] or "SAP" in m["value"] or "Użytkownik" in m["value"] for m in d) else "leak")')" "ok"

echo
echo "SUMMARY: pass=$pass fail=$fail"
[ "$fail" -eq 0 ] || exit 1
