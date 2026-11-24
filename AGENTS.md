# AGENTS.md — handoff notes

Read this before touching anything. It encodes decisions that are not obvious
from the code alone.

## Environment

- Host `omarchy` = Raspberry Pi 5 rev 1.1, 8 GB RAM, 30 GB SD (btrfs), kernel
  `6.18.60-1-rpi`, Arch-based Omarchy, **headless** (`multi-user.target`).
- Working copy on the operator machine: `C:\AI\HYDRA` (never published).
- Deployed copy: `/opt/hydra` on the Pi, owned by `gonzo`, git repo local-only.
- SSH: `ssh -i ~/.ssh/id_ed25519_rpi gonzo@192.168.68.68` (key-only, no password).
- sudo on the Pi asks for the local account password; it is not stored anywhere.

## Non-negotiables

- Runtime inference budget is 0 PLN. Never add a provider to
  `FREE_VERIFIED` without an official-docs price of 0 **and** a successful live
  request. Never leave a billing-enabled provider routable.
- Do not use the user's OpenCode/Codex subscriptions as HYDRA backends.
- Do not expose ports to the internet. UFW allows LAN + tailnet only.
- Do not commit `.env`, `secrets/`, `data/`, `backups/`.

## Command cheatsheet

```bash
cd /opt/hydra
docker compose ps
docker compose logs -f api
docker compose up -d --build api        # after editing api/
bash scripts/backup.sh
bash scripts/gen_litellm_config.py      # after registry changes
```

Dashboard password: `cat /opt/hydra/secrets/admin-password.txt`.
HYDRA API key: `grep HYDRA_API_KEY /opt/hydra/.env`.

## Getting shell-state helpers right

`docker compose exec api python3 -c "from app import orchestrator"` runs
**without** the FastAPI lifespan, so the DB pool is not initialised. Use the HTTP
API (`/admin/api/...`) or psql instead of calling internals in a bare process.

## Known quirks

- PowerShell `Set-Content -Encoding utf8` adds a BOM that breaks SQL/Python.
  Write files without BOM (`UTF8Encoding($false)`) and strip BOMs after copying.
- The kernel has no memory cgroup controller; `mem_limit` is discarded. Do not
  re-add it expecting enforcement.
- Pollinations enforces 1 request / 45 s per IP on the anonymous tier and returns
  HTTP 402 with `Retry after Ns`; the orchestrator parses that into cooldown.
- `mock` service exposes `POST /_mock/mode {"mode":"ok|429|500|slow"}` on the
  internal network for failure-path tests.

## Resume protocol

1. `docker compose ps` and `curl -s 127.0.0.1:8080/health`.
2. Read `TASKS.md` → "Next".
3. Check `TEST_REPORT.md` for what is already proven so you do not re-run
   quota-consuming tests.
4. Record every completed stage in `CHANGELOG.md` and `TASKS.md`.
