# POC status on the phone (2026-12-02)

Device: Samsung Galaxy S24 Ultra, SM-S928B, Android 17, 214 GB free.
Host: Termux (F-Droid) + Termux:Boot + Termux:API, Debian 12 PRoot container `hydra`.
Committed code: `52d5111` (pocket fixes below). Deployed to the device by hand.

## What was found when the phone was reconnected

- The hub had been running for **5 days** since 2026-11-27 19:10 (AC6/AC7 candidate).
- **PostgreSQL had died** on 2026-11-27 21:44 (`FATAL: terminating connection due to
  unexpected postmaster exit`) and never came back. The API kept serving with a broken
  pool, and `/health` reported `database: ok` only after the manual restart below.
- The runit service for PostgreSQL did not exist in the repository; the copy on the
  device started `postgres -D ~/.postgres` (or `$PREFIX/var/lib/postgresql`), never
  `~/.hydra/pgdata`. That is why nothing restarted the database.
- `/health` probed `http://litellm:4000` although the pocket host runs
  `EXECUTION=direct`; it reported a permanent failure that had nothing to do with the
  device.
- Termux:Boot had never been opened (`notLaunched`), so the boot hook would not have
  fired (AC12).

## Fixed

- `pocket/service/postgres/run` starts PostgreSQL from `~/.hydra/pgdata` under runit and
  backs off instead of spinning when the data directory is missing.
- `install.sh` installs both services and enables them when `PG_VERSION` exists, so a
  reboot comes back without a manual `sv up`.
- `boot.sh` brings PostgreSQL up before the hub.
- `/health` probes LiteLLM only when `EXECUTION=litellm`; otherwise it reports
  `skipped: execution=direct`.

## Verified now (commands run on the device)

| Check | Result |
| --- | --- |
| `sv status postgres` | run, pid alive |
| `sv status hydra` | run, pid alive |
| `pg_isready -h 127.0.0.1 -p 5432` | accepting connections |
| Crash recovery | redo from 2026-11-27 21:21:35 completed, no data loss reported |
| `/healthz` (8000 and 8443) | `{"status":"ok"}` |
| `/health` | database ok, gateway ok (1 eligible model), litellm skipped |
| Schema | 30/30 tables in `public` |
| `pocket/healthcheck.sh` | health check: OK |
| Backend tests (AC15) | 71 passed in 2.46 s (repo snapshot on the device; the Pi has 96) |
| `termux-wake-lock` | works (Termux:API present) |
| Battery | 100%, FULL, plugged USB, 26.3 °C |
| Termux:Boot | opened once, `notLaunched=false`, `~/.termux/boot/hydra.sh` mode 700 |
| AC3 imports | `psycopg, cryptography, argon2, fastapi, uvicorn` -> imports ok |
| AC5 `/v1/models` | 200 on 127.0.0.1:8000 and via https://127.0.0.1:8443 |
| AC6 `/v1/chat/completions` | 200, content `pocket`, provider pollinations, zero_cost true, 816 ms |
| AC9 panel + SPA | `/` 200, `/app/` 200 |
| AC11 exposure | from the LAN only 8443 answers; 5432 and 8000 refused |
| AC7 assistant contract | bootstrap 200, conversation created, SSE message 200 with content `pocket`, conversation present in history, delete 200 |
| AC8 pairing | `pair-code` 8 chars, onboarding `via:"pairing"` into profile `admin`, device id recorded, then `/admin/api/overview` 401 / 401 / 200 (no cookie / device / admin) |
| Dashboard from LAN | `https://192.168.68.55:8443/` returns 200 |

## Bugs found and fixed while verifying

1. **Chat was dead on the device**: `orchestrator.complete()` passed `prefer_fast` to
   `candidates_for()` but never accepted it as a parameter, so every
   `/v1/chat/completions` and every assistant turn raised
   `NameError: name 'prefer_fast' is not defined`. Fixed in the repo (`7327a6e`) and on
   the device.
2. The device snapshot is `2c33ebe` while the checkout is newer; copying a newer
   `orchestrator.py` alone broke on `Provider.is_local`. The device now runs its own
   snapshot with only the one-line fix. A full resync needs a schema migration and a
   fresh `install.sh`, not a file copy.

## Admin panel

The dashboard is the master admin interface, served as a web page (PWA-installable) at
`/` on every hub. It is the same UI for the Pi, the Dell and the phone; the Android app
stays a client and does not carry admin controls.

Four screens added on 2026-12-02:

| Screen | What it does | Backing endpoint |
| --- | --- | --- |
| Devices & Pairing | paired devices with last-seen and revoke, one-time pairing code, invitation codes, registration switch | `/assistant/api/admin/devices`, `/assistant/api/devices/pair-code`, `/assistant/api/admin/enrollment` |
| Users & Invites | profiles with enable/disable, create, delete | `/assistant/api/users` |
| Backups | list dumps, create one on demand | `/admin/api/backups` (new, `api/app/admin_ops.py`) |
| Updates | version, schema table count, code timestamps, update procedure | `/admin/api/updates` (new) |

`admin_ops.py` depends only on `auth`, `db` and the database URL, so the same file mounts
on the older pocket snapshot and on the current checkout. `install.sh` now installs
`postgresql-client` in the container so `pg_dump` exists.

Verified on the phone: dump created (55 KB), `schema_tables: 30`, all four screens served
from `/usr/share/nginx/html` (nginx serves the dashboard copy there, not `/opt/hydra`),
panel 200 over LAN.

## Still open

- **AC10** (TLS pinning): needs the Android client against this host.
- **AC12 / AC4**: reboot the phone and confirm that postgres and the hub come back on
  their own, and measure boot -> ready time. Not done: it restarts the user's phone, and
  after a reboot Termux only starts once the phone is unlocked.
- **AC13 / AC14**: sampler restarted 2026-12-02 20:11 (`~/.hydra/ac-sampler.sh`, one line per
  minute: health, postgres, battery %, temperature, total RSS of postgres+nginx+python+proot,
  running peak in `<log>.peak`, hub pid). An OpenBot routine reads it at 2026-12-03 04:25.
  RSS is a conservative stand-in for PSS: it counts shared pages per process.
- **Supervisor**: `runsvdir` was not running while the services ran (orphaned `runsv`
  kept hydra alive). Restarted with `service-daemon start`; postgres is now supervised too,
  so it is restarted if it dies. `boot.sh` covers this after a reboot.
- **AC16**: production `C:\AI\HYDRA` is not at the documented `2c33ebe` - HEAD is
  `b739592` with an untracked `tools/`. Untouched by this work, but the spec's assumption
  no longer holds.
- Data: 1 user (admin), 0 conversations, 0 messages. The 2026-11-27 test profiles were
  cleaned up.
