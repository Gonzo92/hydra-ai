# AGENTS.md — handoff notes

Read this before touching anything. It encodes decisions that are not obvious
from the code alone.

**Deeper context lives in `docs/`:** `PROJECT_CONTEXT.md` (what HYDRA is),
`PROJECT_STATE.md` (verified numbers), `DECISIONS.md` (why), `ROADMAP.md`
(what is next), `HANDOVER.md` (resume point). Read those five before a large
change; this file is the short operational checklist.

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

## Provider ops scripts (never print credentials)

```bash
docker compose exec -T api python /app/scripts/probe_providers.py    # auth + model discovery
docker compose exec -T api python /app/scripts/inventory_models.py   # filtered candidates
docker compose exec -T api python /app/scripts/smoke_models.py       # real request per candidate
docker compose exec -T api python /app/scripts/evidence.py           # pricing/context evidence
docker compose exec -T api python /app/scripts/vision_test.py        # image capability
bash scripts/acceptance.sh                                           # 20 live checks
```

## The Groq lesson

A working key is not proof of free inference. Groq authenticates and returns
free-tier-looking rate headers (1000 req / 8000 tok per minute), yet its
`/models` payload advertises real prices ($0.15 / $0.60 per 1M for gpt-oss-120b).
It is therefore `FREE_UNVERIFIED` and non-routable. Do not flip it to
`FREE_VERIFIED` without operator confirmation from the Groq console.

Mistral and Cohere also authenticate but stay `PAID_BLOCKED` by policy. Do not
"just try" them.

## Assistant (Phase 5)

- Backend: `api/app/assistant.py`, mounted at `/assistant/api/*`. Session auth
  only (same cookie as the admin dashboard).
- Frontend: `webapp/` served at `/app/`; nginx needs the `/assistant/api/`
  proxy block, otherwise the SPA fallback answers JSON with HTML.
- Tools are a closed registry in `assistant.py` (`TOOLS`) with server-side
  validation. The tool loop is bounded to `MAX_TOOL_STEPS = 4`. Never add shell
  or arbitrary HTTP tools.
- Conversations send only the last 20 messages within a 12k character budget,
  plus memories and a summary. Do not resend full transcripts.
- Screenshots: `screenshots/`. Regenerate with a temporary `HYDRA_DEV_LOGIN_TOKEN`
  and the `/app/frame.html?w=390&v=home` harness, then remove the token and the
  dev-login route (it is intentionally not shipped).
- Task states are derived: `cancelled` > `paused` > `waiting_quota` > raw status.
  Never invent progress percentages.

## Multi-user + memory (Phase 5.1)

- Every query on conversations/memories/tasks/preferences MUST filter by
  `owner_id`. Use `auth.require_user(request)` and pass `str(user["id"])`.
- Admin-only actions use `auth.require_admin`. Never derive role from the UI.
- `auth.ensure_admin()` runs at startup: creates the first admin from
  `HYDRA_ADMIN_PASSWORD`/`admin_hash` and adopts orphan rows. It is idempotent.
- Memory writes go through `_save_memory`, which rejects short values and
  anything matching `SECRET_RE` / `SECRET_WORDS_RE`. Do not bypass it.
- Corrections must supersede, never overwrite: keep the old row with
  `status='superseded'` and `superseded_by`.
- Extraction is deterministic on purpose. Do not add automatic LLM extraction
  without an explicit per-user opt-in and a quota conversation.
- Retrieval is FTS + category + project + relevance; there are no embeddings yet.
## Known quirks

- Onboarding origin is decided by nginx from `$realip_remote_addr` and forwarded
  as `X-Hydra-Origin`; `proxy_set_header` overwrites any inbound copy. The API
  trusts it only when `X-HYDRA-Proxy` matches `HYDRA_PROXY_TOKEN`. Never make an
  authorization decision from `X-Forwarded-For`/`X-Real-IP` alone. Code-less
  onboarding is LAN-only by design; the tailnet always needs a pairing code.
- `HYDRA_PROXY_TOKEN` is injected into `nginx/templates/default.conf.template` by
  the nginx image's envsubst entrypoint. There is no `nginx/default.conf` any
  more; edit the template.
- `api` builds use `network: host` (see DECISIONS D16); without it pip fails with
  "Temporary failure in name resolution".
- PowerShell `Set-Content -Encoding utf8` adds a BOM that breaks SQL/Python and
  mangles non-ASCII when the file is read back with the default codepage. Use the
  editor tools, or `UTF8Encoding($false)`, and never round-trip a UTF-8 file
  through `Get-Content | Set-Content`.
- The kernel has no memory cgroup controller; `mem_limit` is discarded. Do not
  re-add it expecting enforcement.
- Pollinations enforces 1 request / 45 s per IP on the anonymous tier and returns
  HTTP 402 with `Retry after Ns`; the orchestrator parses that into cooldown.
- `mock` is `synthetic` and excluded from routing/statistics. Exact
  `mock/mock-chat` requests still work for failure tests.
- Container DNS needs explicit resolvers because the host's resolv.conf once
  pointed at a dead `192.168.0.1`; api/mock/litellm/n8n pin
  `dns: [192.168.68.1, 1.1.1.1]`.
- nginx resolves `api` through `resolver 127.0.0.11` + `upstream … resolve`; a 502
  now means the API is genuinely down, not a stale IP.
- Running `n8n execute` inside the live container fails on the task-broker port;
  use the UI or a separate container.

## Tests

```bash
# unit (needs pip; containers have no DNS by default on this host)
docker run --rm --dns 1.1.1.1 -v /opt/hydra/api:/src -w /src hydra-api:local \
  sh -c 'pip install -q pytest && python -m pytest -q tests'

# live acceptance (spends one real Pollinations request, respects 45 s)
bash /tmp/acceptance-phase2.sh   # or copy from the operator workspace
```

## Resume protocol

1. `docker compose ps` and `curl -s 127.0.0.1:8080/health`.
2. Read `TASKS.md` → "Next".
3. Check `TEST_REPORT.md` for what is already proven so you do not re-run
   quota-consuming tests.
4. Record every completed stage in `CHANGELOG.md` and `TASKS.md`.
