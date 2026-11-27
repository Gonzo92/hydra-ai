# HYDRA — verified project state

Checkpoint: commit `8416a1d`, 2026-11-27.
Anything below is verified by a command, not assumed. Numbers are a snapshot.

## Runtime

| Check | Result |
| --- | --- |
| Containers | 6/6 `Up`, all `healthy` where a healthcheck exists, `restarts=0` |
| Restart policy | `unless-stopped`, Docker enabled at boot |
| Postgres | 16, shared with n8n (separate table namespaces) |
| RAM | 4.1 / 7.8 GB used |
| Disk | 14 / 30 GB (48%) |
| CPU | load 0.22 (idle) |
| Uptime | 1 day 12 h |

## Data (snapshot)

| Entity | Count |
| --- | --- |
| Users | 5 |
| Conversations | 23 |
| Messages | 121 |
| Active memories | 24 |
| Task queue rows | 13 |
| Devices (not revoked) | 14 |
| Stored provider credentials | 6 |
| Encrypted backups | 4 |

## Access

| Path | Verified |
| --- | --- |
| `http://192.168.68.68:8080/app/` | 200 |
| `https://192.168.68.68:8443/app/` | 200 |
| `https://hydra.taild490a1.ts.net/app/` | 200 |
| `https://hydra.taild490a1.ts.net/assistant/api/onboarding/status` | 200, `enrollment_allowed:false` |
| `https://hydra.taild490a1.ts.net/v1/models` | 404 (not exposed) |
| `https://hydra.taild490a1.ts.net/dashboard/` | 404 (not exposed) |
| `https://hydra.taild490a1.ts.net/health` | 404 (not exposed) |
| `http://192.168.68.68:5678` (n8n) | LAN only |

## Tests

| Suite | Result |
| --- | --- |
| `api/tests` unit + security (pytest, in `hydra-api:local`) | **29 passed** |
| Onboarding security live checks (LAN / tailnet / forged headers) | **pass**, see `TESTS` below |

Live onboarding evidence (2026-11-27, after `8416a1d`):

| Scenario | Response |
| --- | --- |
| LAN `192.168.68.57 → 192.168.68.68:8080` | `enrollment_allowed:true` |
| LAN + forged `X-Forwarded-For: 8.8.8.8` | `enrollment_allowed:true` (still LAN, correct) |
| Loopback (as tailscale serve appears to nginx) | `enrollment_allowed:false` |
| Tailnet + forged `X-Forwarded-For`/`X-Real-IP`/`X-Hydra-Origin: lan` | `enrollment_allowed:false` |
| Tailnet code-less `POST /onboarding` | `403 onboarding_requires_code` |
| Tailnet `POST /onboarding` with wrong code | `400 invalid_or_expired_code` |

## Android client (Phase 8.1)

| Check | Result |
| --- | --- |
| Source tree | `android/` (Kotlin 2.0.21, Compose BOM 2024.10.01, AGP 8.7.3) |
| Debug build | **BUILD SUCCESSFUL** with Gradle 8.11.1 + JDK 17 + SDK 35 |
| Artifact | `android/app/build/outputs/apk/debug/app-debug.apk` (17.3 MB) |
| API flow replay against the Pi | pairing code → onboarding → bootstrap (6 aliases, 12 models) → conversation → SSE `done` (`groq`, `openai/gpt-oss-120b`, 350 tokens) → device revoked |
| Install on hardware | **NOT VERIFIED** — no device attached, no AVD/system image installed |

## Known limitations

- **Git object corruption (2026-11-27):** `.git` contains two damaged loose
  objects — the 2026-11-24/25 revisions of `SECURITY.md` (`b5423be…`) and
  `api/app/orchestrator.py` (`8fa7630…`), referenced by commits `91c780d`,
  `c546e6a`, `abff18b`. `HEAD` and the working tree are healthy; only those old
  revisions are unreadable. Consequence: `git fsck`/`git gc`/`git clone` fail.
  A full copy of `.git` is archived on the operator machine
  (`C:\Users\Gozno\OpenCode-Backups\hydra-git-full-20261127.tgz`). Repair option
  under discussion: rewrite those three commits (changes every SHA from
  `abff18b` forward) or keep history and sync by tar.
- PKP PLK railway API key is `PENDING_ACTIVATION` (provider side, HTTP 401).
  No authentication attempts are being spent while it waits.
- n8n has no owner account registered; `run_approved_workflow` refuses on
  purpose. All inference workflows stay inactive.
- Cloudflare Workers AI stays blocked: token lacks usage permissions, so
  neuron overage cannot be bounded.
- Postgres 16 will need a 17 upgrade before n8n drops support.
- Git history still contains the pre-rotation proxy token value. It is treated
  as public and useless; history is not rewritten.
- Android client: none existed before `phase8.1`.

## Not verified / do not claim

- Live PKP PLK response schema (key inactive).
- Anything about Galaxy AI or Samsung SDK features.
- Installed APK on a physical phone (no device was attached during the build).
