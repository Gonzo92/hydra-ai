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

## Still open

- **AC12 / AC4**: reboot the phone and confirm that postgres and the hub come back on
  their own, and measure boot→ready time. Not done yet: it restarts the user's phone.
- **AC13 / AC14**: Doze and battery measurements over hours, not minutes.
- The device repo copy is the 2026-11-27 snapshot (`2c33ebe`); the fixes above were
  applied to it by hand. A fresh `install.sh` run from the current checkout would
  resync the code copy.
- Data: 1 user (admin), 0 conversations, 0 messages. The 2026-11-27 test profiles were
  cleaned up.
