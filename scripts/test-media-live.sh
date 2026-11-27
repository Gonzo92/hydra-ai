#!/usr/bin/env bash
# Media / vision validation.
set -uo pipefail
cd /opt/hydra

BASE=http://127.0.0.1:8080
BODY=/tmp/hydra-media-body.json
PASS=0; FAIL=0
ok()  { echo "PASS  $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL  $1 :: $2"; FAIL=$((FAIL+1)); }
code() { curl -s -o "$BODY" -w '%{http_code}' "$@"; }

python3 - <<'PY'
import struct, zlib
def chunk(t, d):
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
w = h = 128
raw = b"".join(b"\x00" + b"\xff\x00\x00" * w for _ in range(h))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
       + chunk(b"tEXt", b"Comment\x00secret-gps-52.2297,21.0122")
       + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
open("/tmp/red.png", "wb").write(png)
open("/tmp/bad.bin", "wb").write(b"not an image")
print("png bytes:", len(png))
PY

JAR=$(mktemp)
ADMIN=$(cat secrets/admin-password.txt)
curl -s -c "$JAR" -X POST "$BASE/admin/api/login" \
  -H 'Content-Type: application/json' -d "{\"password\":\"$ADMIN\"}" -o /dev/null

st=$(code -b "$JAR" -F "file=@/tmp/red.png;type=image/png" "$BASE/assistant/api/media")
MID=$(python3 -c "import json;print(json.load(open('$BODY'))['id'])" 2>/dev/null)
[ "$st" = "200" ] && [ -n "$MID" ] && ok "upload accepted (${MID:0:8})" || bad "upload" "$st $(cat $BODY)"

st=$(code -b "$JAR" "$BASE/assistant/api/media/$MID")
[ "$st" = "200" ] && ok "owner can fetch the image" || bad "fetch" "$st"

st=$(code -b "$JAR" -F "file=@/tmp/bad.bin;type=application/octet-stream" "$BASE/assistant/api/media")
[ "$st" = "415" ] && ok "unsupported MIME rejected (415)" || bad "mime" "$st"

CID=$(curl -s -b "$JAR" -X POST "$BASE/assistant/api/conversations" \
  -H 'Content-Type: application/json' -d '{"model":"hydra-auto"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')

echo "--- vision turn ---"
curl -s -N -b "$JAR" -X POST "$BASE/assistant/api/conversations/$CID/messages" \
  -H 'Content-Type: application/json' \
  -d "{\"content\":\"Jaki kolor ma ten obraz? Odpowiedz jednym slowem.\",\"model\":\"hydra-auto\",\"stream\":true,\"attachments\":[\"$MID\"]}" \
  > /tmp/vis.txt
python3 - <<'PY'
import json
done=None; text=""
for line in open("/tmp/vis.txt", encoding="utf-8", errors="replace"):
    if line.startswith("data: "):
        try: ev=json.loads(line[6:])
        except Exception: continue
        if ev.get("type")=="chunk": text += ev.get("text") or ""
        if ev.get("type")=="done": done=ev
print("provider:", (done or {}).get("provider"), "| model:", (done or {}).get("model"))
print("answer:", (text or (done or {}).get("content") or "")[:160])
PY
ans=$(python3 - <<'PY'
import json
t=""
for line in open("/tmp/vis.txt", encoding="utf-8", errors="replace"):
    if line.startswith("data: "):
        try: ev=json.loads(line[6:])
        except Exception: continue
        if ev.get("type")=="chunk": t += ev.get("text") or ""
        if ev.get("type")=="done" and not t: t = ev.get("content") or ""
print(t.lower())
PY
)
case "$ans" in *"czerw"*|*"red"*) ok "vision model identified the colour";; *) bad "vision answer" "$ans";; esac
case "$ans" in *"secret-gps"*) bad "metadata leak" "text chunk survived";; *) ok "image metadata stripped";; esac

meta=$(curl -s -b "$JAR" "$BASE/assistant/api/conversations/$CID" | python3 -c '
import sys, json
d = json.load(sys.stdin)["messages"]
u = [m for m in d if m["role"] == "user"][-1]
print("attachments:", len((u.get("meta") or {}).get("attachments") or []))')
echo "      $meta"
case "$meta" in *": 1"*) ok "attachment persisted in history";; *) bad "history meta" "$meta";; esac

curl -s -b "$JAR" -X DELETE "$BASE/assistant/api/conversations/$CID" -o /dev/null
rm -f "$JAR" "$BODY" /tmp/vis.txt /tmp/red.png /tmp/bad.bin
echo "-----------------------------------------"
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
