# HYDRA — handover checkpoint

Last verified: 2026-11-27, commit `31eba7b`, all six containers healthy.

If you are a new session, read in this order: `docs/PROJECT_CONTEXT.md` →
`docs/PROJECT_STATE.md` → this file → `AGENTS.md`. Then run the two commands in
"First five minutes" before changing anything.

## First five minutes

```bash
ssh -i ~/.ssh/id_ed25519_rpi gonzo@192.168.68.68
cd /opt/hydra
git log --oneline -1
docker compose ps
curl -s 127.0.0.1:8080/health
```

If the Pi is unreachable on the LAN, try the tailnet name
`hydra.taild490a1.ts.net`. If both fail, the Pi is off or off-network — that is a
physical/operator issue, not a code issue.

## Where things live

| What | Where |
| --- | --- |
| Production checkout | `/opt/hydra` on the Pi (git repo, branch `master`) |
| Operator checkout | `C:\AI\HYDRA` (Windows) |
| Android client | `android/` in the same repo |
| Secrets | `/opt/hydra/.env`, `/opt/hydra/secrets/` (never committed) |
| Backups | `/opt/hydra/backups/*.tar.gz.enc`, nightly systemd timer |
| Session history (legacy) | `C:\Users\Gozno\OpenCode-Backups\opencode-20261127-101028.db` |

## Deploy loop

```bash
# rebuild API after touching api/
docker compose up -d --build api

# reload nginx config after touching nginx/
docker compose up -d --force-recreate web
docker compose exec web nginx -t

# unit tests (pytest is not in the image; install it in a throwaway container)
docker run --rm --dns 1.1.1.1 -v /opt/hydra/api:/src -w /src hydra-api:local \
  sh -c 'pip install -q pytest 2>&1 | tail -1; python -m pytest -q tests'
```

`api` builds use `network: host` because the Docker daemon resolver on this host
is unreliable. Do not remove that without proving builds still resolve DNS.

## Synchronising with the Windows checkout

The Pi repository has no remote. Two working methods:

1. On the Pi: `git bundle create /tmp/hydra.bundle --all`, copy the bundle, then
   `git fetch /path/hydra.bundle master`.
2. Tar the tree (excluding `data/`, `secrets/`, `certs/`, `backups/`), extract
   locally, and keep the local clone's `origin` pointed at
   `ssh://gonzo@192.168.68.68/opt/hydra` for fetches.

Git over SSH from Windows needs an explicit ssh path:

```powershell
git config core.sshCommand "C:/Windows/System32/OpenSSH/ssh.exe -i C:/Users/Gozno/.ssh/id_ed25519_rpi -o BatchMode=yes"
```

Commits are made on the Pi. Pushing to a non-bare checkout is refused by
default; use `receive.denyCurrentBranch=updateInstead` only if you accept that
the working tree is updated under a running stack.

## Security invariants (check these after any auth change)

1. Tailnet code-less onboarding must stay refused
   (`/assistant/api/onboarding/status` → `enrollment_allowed:false`).
2. A forged `X-Forwarded-For`, `X-Real-IP` or `X-Hydra-Origin` must not change
   that answer.
3. `X-Hydra-Origin` is computed by nginx from `$realip_remote_addr`; never trust
   a client-supplied value.
4. `/v1/*`, `/dashboard/` and `/health` must stay 404 over the tailnet.

## Automations (Phase 9)

| Step | Command / endpoint |
| --- | --- |
| Create through chat | “Codziennie o 6:30 sprawdzaj pociągi i powiadom mnie” → proposal card |
| Approve / reject | `POST /assistant/api/automations/{id}/approve` · `/reject` |
| Run now | `POST /assistant/api/automations/{id}/run` |
| Pause / resume | `POST …/pause` · `/resume` |
| History | `GET …/{id}/runs` |
| Scheduler | in-process loop, 30 s tick, skips over the daily budget |

Skills are a closed registry in `automations.SKILLS`. Adding one means a callable,
typed arguments and a test — never a shell command.

## Enrolling a new phone (Phase 8.2)

| Situation | What to do |
| --- | --- |
| New profile, phone on the house LAN | App → server URL → *Nowy profil* → name. No code needed. |
| New profile, phone on mobile data | `ssh` to the Pi, run `bash scripts/invite.sh 24 "imię"`, give the person the `INV-…` code, enter it in the app. |
| Existing profile on an extra device | Settings → *Kod parowania* on a device that already has the profile; enter the 8-character code. |
| Closing registration | `PUT /assistant/api/admin/enrollment {"registration_open": false}` with an admin password session. |
| Checking invites | `GET /assistant/api/admin/enrollment` returns the switch and the invite list. |

Invitation codes and pairing codes are different namespaces on purpose: the first
creates a **user**, the second joins an **existing** profile. Neither can mint an
administrator.

## Open items, in priority order

0. **Repository** — the 2026-11-27 object corruption is repaired; `git fsck` is
   clean and `git clone` works. Old→new SHAs: `docs/HISTORY.md`.
1. **Operator confirmation** — APK 0.1.3 (onboarding wizard, admin panel,
   automations) has not been run on hardware yet.
2. Railway is live — re-read `skills.departures()` before touching the parser;
   the field names come from the real API, not from assumptions.
3. n8n owner account, then deliberate activation of the imported workflows.
4. Cloudflare token reissue (needs usage read + workers AI) before any attempt to
   route Cloudflare inference.
5. Postgres 17 upgrade window, SD → NVMe.

## Do not

- Reset the production database or delete user rows.
- Disable the zero-cost policy to "just test" a provider.
- Expose anything beyond the three Tailscale Serve paths.
- Commit `.env`, `secrets/`, `certs/`, `backups/`, `data/`.
- Claim a device test that did not run on a device.
