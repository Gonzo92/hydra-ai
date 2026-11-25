# Deployment

Everything lives in `/opt/hydra` on the Pi and is driven by Docker Compose.

## Layout

```
/opt/hydra
├── docker-compose.yml
├── .env                    # 0600, generated, never committed
├── registry/providers.yaml # provider truth
├── litellm/config.generated.yaml
├── api/                    # FastAPI orchestrator
├── dashboard/              # static SPA served by nginx
├── nginx/default.conf
├── scripts/                # deploy, backup, restore, config generator
├── workflows/              # n8n workflow stubs
├── data/postgres, data/n8n
├── backups/                # encrypted dumps
└── secrets/                # 0700: admin password, backup key
```

## First install / full redeploy

```bash
cd /opt/hydra
bash scripts/deploy.sh
```

The script creates missing directories, generates `.env` with random secrets
**only if absent**, regenerates the LiteLLM config, builds the API image, pulls
the other images, starts the stack and waits for readiness.

## Routine operations

```bash
cd /opt/hydra
docker compose ps                     # state
docker compose logs -f api            # trace
docker compose restart api            # config-free restart
docker compose up -d --build api      # after code changes
docker compose down                   # stop (data is preserved)
```

## Apply dashboard-edited provider keys

Keys are used immediately by the direct execution path — no restart needed.
Only the optional LiteLLM path needs:

```bash
docker compose up -d litellm
```

## Backup

```bash
bash scripts/backup.sh
```

Creates `backups/hydra-<UTC>.tar.gz.enc` (AES-256, key in
`secrets/backup.key`), keeps 7 days. **Copy `secrets/backup.key` off-device** —
without it the archive is unrecoverable.

Nightly automation (installed by default on this host):

```bash
sudo bash scripts/install-timers.sh      # install + enable + run once
systemctl list-timers hydra-backup.timer
journalctl -u hydra-backup.service -n 20
```

Schedule: `03:15` local with a randomised 10-minute delay, `Persistent=true` so a
missed run (powered off) fires after boot. Runs as `gonzo` with `Nice=10` and
idle I/O priority.

## Restore

`scripts/restore.sh` restores into a **separate** database so nothing is
overwritten until you verify:

```bash
bash scripts/restore.sh backups/hydra-20261124T213206Z.tar.gz.enc
```

Then follow the printed `ALTER DATABASE ... RENAME` swap.

## n8n

Off by default. Enable deliberately:

```bash
docker compose --profile automation up -d n8n
```

First launch asks you to create the owner account. Import workflows from
`workflows/` manually. Nothing is scheduled until you activate it.

## Recovery after a bad reboot

```bash
cd /opt/hydra && docker compose up -d
curl -s http://127.0.0.1:8080/health
```

If `api` is unhealthy, `docker compose logs --tail=50 api`. The schema is applied
idempotently at startup (`CREATE TABLE IF NOT EXISTS`).

## Startup / shutdown

- Boot: Docker service is enabled; all containers use `restart: unless-stopped`.
- Shutdown: `sudo poweroff`. On next boot the stack returns on its own.
- Desktop is disabled (`multi-user.target`, `sddm` masked) — headless only.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| 502 from nginx | `docker compose ps api`, then API logs |
| 503 `no_eligible_model` | Providers page — look for `missing_api_key`, `provider_cooldown`, `pricing_unknown` |
| Everything in cooldown | Wait for `cooldown_until`, or Providers → Enable to clear |
| Dashboard login fails | `cat secrets/admin-password.txt`; hash lives in `app_config` |
| Disk filling | `docker system df`; backups prune at 7 days; logs capped at 10 MB × 3 |
