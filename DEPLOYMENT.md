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

## TLS

A self-signed certificate is generated on first deploy into `certs/`
(SAN: `192.168.68.68`, `omarchy.local`, `localhost`) and served on **8443**.
Port 8080 stays available for quick LAN access.

```bash
bash scripts/gen-tls.sh          # idempotent, prints subject and fingerprint
openssl x509 -in certs/hydra.crt -noout -fingerprint -sha256
```

The browser will warn once about the self-signed certificate; that is expected.
Receive it on the phone/laptop once and it will be trusted for the session.

## Usage API for automation

```bash
UK=$(grep '^HYDRA_USAGE_KEY=' .env | cut -d= -f2)
curl -s http://127.0.0.1:8080/v1/usage -H "Authorization: Bearer $UK"
curl -s "http://127.0.0.1:8080/v1/usage?include_synthetic=1" -H "Authorization: Bearer $UK"
```

The usage key cannot run inference — it is safe to give to n8n.

## n8n workflows

Three read-only workflows ship in `workflows/` and are imported, inactive:

```bash
for f in provider-monitor quota-manager daily-report; do
  docker compose exec -T n8n n8n import:workflow --input="/workflows/$f.json"
done
```

Create the n8n owner account first (http://192.168.68.68:5678), then activate a
workflow deliberately. They only call `GET /v1/usage`, which spends no quota.

## Activating a provider

1. Paste the key in **API Credentials** (stored Fernet-encrypted in Postgres).
2. Probe authentication and discover models — nothing is printed except status:

```bash
cd /opt/hydra
docker compose exec -T api python /app/scripts/probe_providers.py
docker compose exec -T api python /app/scripts/inventory_models.py
docker compose exec -T api python /app/scripts/smoke_models.py
```

3. Confirm zero cost from the provider's own data (OpenRouter returns
   `usage.cost` and `pricing`), **not** just from a working key.
4. Edit `registry/providers.yaml`: `status: FREE_VERIFIED`, `verified_at`, and a
   model entry with `pricing_input_per_1m: 0.0` / `pricing_output_per_1m: 0.0`.
5. Restart the api (or POST `/admin/api/registry/reload` from the dashboard).
6. Run `bash scripts/acceptance.sh`.

Providers that authenticate but cannot be proven free stay `FREE_UNVERIFIED` or
`PAID_BLOCKED`; see `PROVIDERS.md` for Groq, Cloudflare, Mistral and Cohere.

## Assistant app and PWA

The app lives at `/app/` and is served from `webapp/` by nginx. Install on
Android: open the URL over HTTPS, accept the certificate once, then
"Add to Home screen". The service worker caches only the shell; conversations
and credentials are never cached.

Deep links: `/app/#home`, `#chat`, `#history`, `#tasks`, `#limits`, `#memory`,
`#settings`. `#chat` opens the most recent conversation.

## Remote access (Tailscale)

The firewall already allows `100.64.0.0/10`. Tailscale itself is not installed.

```bash
# on the Pi, once, interactive
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --ssh
tailscale status
```

Then install Tailscale on the phone, sign in to the same tailnet, and use
`https://<pi-tailnet-name>:8443/app/` (or enable Tailscale HTTPS certificates
with `tailscale cert` for a trusted certificate and working PWA install).
Do not open ports on the router.

## Tailscale (remote access)

Installed from the static ARM64 tarball into `/opt/tailscale`, with
`tailscaled.service` enabled at boot. No distro package manager was used.

```bash
# one-time, interactive: open the URL printed by the command
/opt/tailscale/tailscale up --hostname hydra --accept-dns=false --ssh

# after authorization: trusted HTTPS on the tailnet only (no Funnel)
sudo /opt/tailscale/tailscale serve --bg --https=443 http://127.0.0.1:8080
sudo /opt/tailscale/tailscale serve status
```

Expected URL once authorized: `https://hydra.taild490a1.ts.net/app/`

Cookies are host-scoped, so on the new hostname the device credential does not
apply. Open the URL on the phone once and either sign in with the administrator
password or pair the device with a code generated from a LAN session
(Settings → Urządzenia → Sparuj inne urządzenie).

Never enable Funnel (`--funnel`) or router port forwarding.

## Power swap runbook

1. `sudo poweroff` (only after the operator confirms).
2. Wait for the green LED to stop, disconnect the current cable, connect the
   independent supply.
3. After boot, verify: `systemctl is-active tailscaled docker`,
   `docker compose ps`, `curl -s localhost:8080/health`,
   `/opt/tailscale/tailscale status`.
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
| 502 from nginx | `docker compose ps api`; nginx re-resolves `api` every 10 s, so a 502 means the API is really down |
| 503 `no_eligible_model` | Providers page — look for `missing_api_key`, `provider_cooldown`, `pricing_unknown`, `synthetic_excluded` |
| Container DNS fails (`EAI_AGAIN`) | `cat /etc/resolv.conf` on the host must not list unreachable nameservers; api/mock/litellm/n8n pin `192.168.68.1` + `1.1.1.1` in compose |
| Everything in cooldown | Wait for `cooldown_until`, or Providers → Enable to clear |
| Dashboard login fails | `cat secrets/admin-password.txt`; hash lives in `app_config` |
| Disk filling | `docker system df`; backups prune at 7 days; logs capped at 10 MB × 3 |
| n8n warns about Postgres 16 | Cosmetic today; plan a Postgres 17 upgrade before n8n drops compatibility |
