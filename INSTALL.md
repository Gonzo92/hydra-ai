# Installation and operation

HYDRA has two host targets and one client:

1. **Linux host** with Docker Compose. The recommended setup.
2. **Android host** ("Pocket") with Termux. Portable and battery-backed.
3. **Android client** that connects to either host.

Windows is not supported on purpose: the host layer is Linux or Android.

---

## 1. Linux host (Raspberry Pi or any 64-bit Linux)

### Requirements

| Item | Minimum | Recommended |
| --- | --- | --- |
| Hardware | Raspberry Pi 4 (4 GB) or x86_64 mini PC | Raspberry Pi 5, 8 GB |
| OS | Debian 12 / Raspberry Pi OS 64-bit | Raspberry Pi OS Lite 64-bit |
| Docker | Engine 24+, Compose v2 | Current stable |
| Disk | 10 GB free | 14 GB free |
| Network | LAN access to ports 8080 and 8443 | Tailscale for remote access |

### Steps

```bash
git clone https://github.com/Gonzo92/hydra-ai.git /opt/hydra
cd /opt/hydra
sudo -v && bash scripts/deploy.sh
```

`deploy.sh` creates `.env`, generates all secrets, writes
`secrets/admin-password.txt`, creates a self-signed certificate and starts the
stack. It is safe to re-run: an existing `.env` is kept.

```bash
docker compose ps
docker compose logs -f api
curl -k https://127.0.0.1:8443/healthz
```

Expected: `{"status":"ok"}`. The detailed health endpoint:

```bash
curl -k https://127.0.0.1:8443/health
```

`database.ok` and `gateway.ok` must both be `true`.

### First login

1. Open `https://<host>:8443/`.
2. Log in with the password from `secrets/admin-password.txt`.
3. Change it in **Settings -> Change admin password**.
4. Add provider keys in **Providers**. Keys are encrypted in PostgreSQL.
5. Create an invite code in **Enrollment** and use it to pair a client.

### Optional services

```bash
# n8n automation
docker compose --profile automation up -d n8n
```

n8n listens on port 5678. Keep it on the private network.

### Upgrades

```bash
cd /opt/hydra
bash scripts/backup.sh          # database + config snapshot
git pull
docker compose up -d --build
curl -k https://127.0.0.1:8443/health
```

### Backup and restore

```bash
bash scripts/backup.sh                 # writes a timestamped archive
bash scripts/restore.sh <archive>      # restore on a clean host
```

Keep `HYDRA_SECRET_KEY` with your backups. Without it, encrypted provider keys
cannot be recovered.

---

## 2. Android host (Pocket, Termux)

Pocket runs the same backend without Docker: PostgreSQL and the API run inside
a Debian PRoot container, supervised by runit.

### Requirements

- Android 12 or newer, arm64.
- Termux, Termux:Boot, Termux:API from F-Droid.
- About 3 GB free storage. A full disk is the most common cause of a host that
  stops answering.
- No root.

### Steps

```bash
pkg update
pkg install proot-distro postgresql openssh git
git clone https://github.com/Gonzo92/hydra-ai.git ~/hydra
cd ~/hydra
bash pocket/install.sh
bash pocket/start.sh
curl -k https://127.0.0.1:8443/healthz
```

`install.sh` is idempotent. It installs the container, a wheel-only virtual
environment, nginx with a self-signed certificate, and registers the runit
services. Re-running it updates the code copy and leaves `pocket.env` intact.

### Autostart

Create `~/.termux/boot/hydra.sh`:

```bash
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
sv up postgres
sv up hydra
```

Then disable battery optimisation for Termux and enable Termux:Boot in the
system settings. Verify with a real reboot, not just a service restart.

### Operation

```bash
sv status hydra
sv restart hydra
tail -f ~/.hydra/logs/api.log
```

### Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Health times out | Disk full | Free space, then `sv restart hydra` |
| Service restarts in a loop | PostgreSQL not ready | `pg_isready`, check `~/.hydra/postgres.log` |
| Works after start, dies later | Android killed Termux | Wake lock, battery exemption, Termux:Boot |
| TLS handshake fails | Certificate changed | Re-pin or reinstall the client profile |

---

## 3. Android client

### Build

```bash
cd android
./gradlew assembleDebug
# output: app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Requirements: JDK 17+, Android SDK 35, Android device with API 26+.

### Pair

1. On the host, create an invite code in the admin panel.
2. In the app, enter the host URL, for example `https://100.x.y.z:8443`.
3. Enter your name and the invite code.
4. The app stores a device credential and opens the command center.

### Certificate

The shipped host certificate is self-signed. Two safe options:

- **Pin** the certificate SHA-256 fingerprint in the app settings. Recommended.
- Put a real certificate with a SAN matching the host name in front of nginx.

Disabling verification is available for local testing only. Do not use it on a
network you do not control.

---

## Verification checklist

1. `GET /healthz` returns 200 and `{"status":"ok"}`.
2. `GET /health` returns 200 with `database.ok` and `gateway.ok` true.
3. `GET /v1/models` with the API key returns the model list; without a key it
   returns 401.
4. The admin panel loads and accepts the generated password.
5. The client pairs, shows the command center as OK, and answers one real
   prompt.
6. After a host reboot, the service comes back without manual steps.

## Ports

| Port | Service | Exposure |
| --- | --- | --- |
| 8080 | HTTP (redirects and admin) | LAN / Tailscale |
| 8443 | HTTPS (app, admin, gateway) | LAN / Tailscale |
| 5678 | n8n, optional | LAN / Tailscale |
| 8000 | HYDRA API | internal only |
| 4000 | LiteLLM | internal only |
| 5432 | PostgreSQL | internal only |
