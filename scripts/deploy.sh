#!/usr/bin/env bash
# HYDRA deployment. Run on the Raspberry Pi as a user with sudo.
# Usage: sudo -v && bash scripts/deploy.sh
set -euo pipefail

DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEST"

say() { printf '\n\033[36m== %s\033[0m\n' "$1"; }

say "layout"
mkdir -p data/postgres data/n8n secrets backups workflows
chmod 700 secrets

say "environment"
if [ ! -f .env ]; then
  python3 - <<'PY'
import base64, os, secrets, string
from pathlib import Path

root = Path(".")
template = (root / ".env.example").read_text()
alphabet = string.ascii_letters + string.digits

def hexkey(n): return secrets.token_hex(n)
def fernet(): return base64.urlsafe_b64encode(os.urandom(32)).decode()
def password(): return "".join(secrets.choice(alphabet) for _ in range(20))

generators = {
    "POSTGRES_PASSWORD": lambda: hexkey(18),
    "LITELLM_MASTER_KEY": lambda: "sk-" + hexkey(24),
    "HYDRA_API_KEY": lambda: "sk-hydra-" + hexkey(24),
    "HYDRA_USAGE_KEY": lambda: "sk-usage-" + hexkey(24),
    "HYDRA_SECRET_KEY": fernet,
    "HYDRA_SESSION_SECRET": lambda: hexkey(32),
    "HYDRA_ADMIN_PASSWORD": password,
    "N8N_ENCRYPTION_KEY": lambda: hexkey(24),
}

admin = None
out = []
for line in template.splitlines():
    key, sep, value = line.partition("=")
    if sep and value.strip() == "__GENERATED__":
        if key in generators:
            gen = generators[key]()
            if key == "HYDRA_ADMIN_PASSWORD":
                admin = gen
            out.append(f"{key}={gen}")
            continue
        out.append(f"{key}=")
        continue
    if sep and key == "HYDRA_ADMIN_HASH":
        out.append("HYDRA_ADMIN_HASH=")
        continue
    out.append(line)

(root / ".env").write_text("\n".join(out) + "\n")
Path("secrets/admin-password.txt").write_text(admin + "\n")
PY
  chmod 600 .env secrets/admin-password.txt
  echo "generated .env and secrets/admin-password.txt"
else
  echo ".env already exists, keeping it"
fi

say "environment keys (migrate existing .env)"
python3 - <<'PY'
import base64, os, secrets
from pathlib import Path

path = Path(".env")
text = path.read_text()
lines = text.splitlines()
present = {ln.split("=", 1)[0] for ln in lines if "=" in ln and not ln.startswith("#")}

needed = {
    "HYDRA_USAGE_KEY": lambda: "sk-usage-" + secrets.token_hex(24),
    "HYDRA_SYNTHETIC_ROUTING": lambda: "false",
    "HYDRA_EXECUTION": lambda: "direct",
}
added = []
for key, gen in needed.items():
    if key not in present:
        lines.append(f"{key}={gen()}")
        added.append(key)
if added:
    path.write_text("\n".join(lines) + "\n")
    print("added:", ", ".join(added))
else:
    print("no missing keys")
PY
chmod 600 .env

say "litellm config"
python3 scripts/gen_litellm_config.py

say "tls certificate"
bash scripts/gen-tls.sh

say "container images"
docker compose build api
docker compose pull db litellm web

say "start"
docker compose up -d
sleep 6
docker compose ps

say "readiness"
for i in $(seq 1 40); do
  if curl -fsS -m 3 http://127.0.0.1:8080/healthz >/dev/null 2>&1; then
    echo "dashboard reachable on port 8080"
    break
  fi
  sleep 3
done
curl -fsS -m 5 http://127.0.0.1:8080/health || true
echo
echo "deploy complete"
