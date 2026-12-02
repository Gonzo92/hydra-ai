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
| AC4 boot -> ready | Termux:Boot fired at 20:44:33, ready stamp 20:44:56 -> **23 s** (limit 180 s) |
| AC12 autostart | after a reboot and a manual unlock, postgres and the hub came up with no manual start; 23 s to ready; data intact (1 user, 4 devices) |
| AC10 TLS pinning | app 0.1.12, base `https://127.0.0.1:8443`, pin `AE:6A:…:A4` (`CN=hydra-pocket`, valid until 2029-03-01): onboarding reports `Połączono` + `TLS: przypięty odcisk`, profile `admin` reached by pairing code, device `okhttp/4.12.0` on the hub. Wrong pin (one hex digit changed) drops the session and the profile falls back to `—`; restoring the pin brings it back |

## Bugs found and fixed while verifying

0. **The first reboot proved autostart was broken**: nothing came up. `Termux:Boot` was
   installed and launched, but Samsung had it in the `RARE` standby bucket (40), so
   `BOOT_COMPLETED` was never delivered. Fixed with `am set-standby-bucket
   com.termux.boot active` plus the deviceidle whitelist; the second reboot then started
   postgres and the hub on its own in 23 s. The runbook now carries this step.
   `sshd` stays `normally down` on purpose - remote access is not opened by a reboot.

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

## Hub endpoint on the device (2026-12-02, 21:36-21:48)

Deployed the Hub backend to the phone snapshot (`2c33ebe` + earlier one-line fix),
without a full resync:

- `api/app/host_view.py` copied in; route `GET /assistant/api/host` appended to
  `assistant.py` (import list patched too). Backups left as `*.bak-HHMM`.
- Two compat fixes were needed on the older snapshot and are in the repo:
  `request_log` has no `user_id`, `task_queue` has no `owner_id`/`cancelled`, and
  `settings` has no `version`. `host_view` now falls back to hub-wide counters for
  the first two and to `HYDRA_VERSION`/`dev` for the third.
- Verified with the device cookie: `HTTP 200`,
  `requests_today: 2`, `devices_total: 5`, `database ok`, `gateway ok, 1 model`.
- `system` is still null (cpu/memory/disk/uptime): `HYDRA_HOST_PREFIX` defaults to
  `/hostfs`, which does not exist inside PRoot. Setting it to `/` did **not** take
  effect through `pocket.env` and was reverted; the APK fills phone sensors itself.

Problems seen while deploying (all pre-existing, none fixed):

- `sv` needs `SVDIR=$PREFIX/var/service`; `sv restart hydra` leaves the service in
  "got TERM" for minutes and the process tree survives, so a restart needs
  `sv down`, killing the PRoot process, then `sv up`.
- The `postgres` runit service is `down` while a PostgreSQL started earlier keeps
  running, and log/run for several services points at `/sv/<name>`, which is not
  writable in PRoot, so those logs never open. PostgreSQL stopped once during this
  work and had to be started with `pg_ctl`; until the service is fixed, nothing
  restarts it.
- The API answered 000 for about three minutes in that window (no database).
  Recovered; `/healthz` and the Hub endpoint are 200 again.

## Still open

- **AC13 / AC14**: clean window restarted 2026-12-02 20:45 after the reboot (`~/.hydra/ac-sampler.sh`,
  one line per minute: health, postgres, battery %, temperature, total RSS of
  postgres+nginx+python+proot, running peak in `<log>.peak`, hub pid). The routine reads it at
  2026-12-03 04:55. The 20:31-20:33 window was cut by the reboot and showed no fault
  (http 200, postgres up, peak 150 MB). RSS is a conservative stand-in for PSS: it counts
  shared pages per process.
- **Supervisor**: `runsvdir` was not running while the services ran (orphaned `runsv`
  kept hydra alive). Restarted with `service-daemon start`; postgres is now supervised too,
  so it is restarted if it dies. `boot.sh` covers this after a reboot.
- **AC16**: production `C:\AI\HYDRA` is not at the documented `2c33ebe` - HEAD is
  `b739592` with an untracked `tools/`. Untouched by this work, but the spec's assumption
  no longer holds.
- Data: 1 user (admin), 0 conversations, 0 messages. The 2026-11-27 test profiles were
  cleaned up.
