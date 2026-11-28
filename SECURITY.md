# Security

## Applied

| Control | State |
| --- | --- |
| Firewall | `ufw` deny incoming; 22/8080/5678 allowed only from `192.168.68.0/22` and `100.64.0.0/10` |
| Internet exposure | none — no WAN rule, no port forward, no tunnel published by HYDRA |
| SSH | key-only (`PasswordAuthentication no`), `PermitRootLogin no`, `MaxAuthTries 4`, `sshd -t` validated before reload |
| Admin surface | argon2 password hash in Postgres, signed HttpOnly session cookie (12 h) |
| API surface | constant-time bearer comparison; 401 without a valid `HYDRA_API_KEY` |
| Read-only scope | `HYDRA_USAGE_KEY` can only read `/v1/usage`; it cannot run inference or reach `/admin/api/*` |
| TLS | self-signed certificate on 8443 (SAN `192.168.68.68`, `omarchy.local`); 8080 remains plain HTTP for LAN convenience |
| Provider secrets | Fernet-encrypted in Postgres with `HYDRA_SECRET_KEY`; never serialised to the browser (masked preview only). Ops scripts report key **presence and length only**, never the value |
| Secrets on disk | `.env` 0600, `secrets/` 0700, `certs/` 0700 with key 0600; all excluded from git (gitignore enforced) |
| Transport | LAN-only plain HTTP today; SSH tunnels or Tailscale recommended off-LAN |
| Input handling | request bodies validated; provider errors truncated and stored, never executed |
| Untrusted content | provider/web text is data only; no shell interpolation anywhere in the request path |
| Logging | secrets are not logged; docker json-file capped at 10 MB × 3 |

## Verified in this deployment

- SSH password auth disabled and a fresh key-only session still works.
- `ufw` active with exactly the six LAN/tailnet rules and a deny default.
- Dashboard and `/v1` return 401 without credentials; `/admin/api/overview` 401 without cookie.
- Paid and unknown models return 503 before any outbound request.

## Residual risks and required follow-ups

1. **Local account password is weak.** SSH password login is off, but `sudo`
   still asks for it. Change it locally:
   `passwd` (on the console), then update any notes.
2. **TLS is self-signed.** Off-LAN, prefer SSH tunnels or the tailnet over
   exposing 8443. The certificate lives in `certs/` (key 0600) and is not a
   substitute for a real CA-signed certificate.
3. **No fail2ban.** Key-only SSH removes the brute-force surface; adding
   fail2ban needs a pacman transaction on a rolling distro, which was avoided
   deliberately during this deployment.
4. **SD card, not SSD.** Backups exist; an NVMe migration would improve
   durability. Watch the System Health page for I/O stalls.
5. **No memory cgroup.** A runaway container cannot be RAM-capped by the kernel
   here. Watch memory on the dashboard; zram swap is the safety net.
6. **Free tiers change.** Registry entries carry `verified_at`. Re-verify and
   update `PROVIDERS.md` on a schedule.
7. **Pollinations commercial terms unknown.** Marked `commercial_use: unknown`.
   Resolve before commercial use, or set `HYDRA_ALLOW_RESTRICTED_TERMS=false`
   (default) and rely on other providers.
8. **Provider keys are decryptable by anyone with root on the Pi.** This is
   inherent to server-side key storage; protect the host and rotate keys if the
   device leaves your control.
9. **A valid provider key does not imply free usage.** Groq, Mistral and Cohere
   authenticate successfully but are deliberately non-routable because their
   terms or advertised prices conflict with the zero-cost policy. This is a
   control, not a defect.

## Old TLS private key in git history (2026-11-28)

`certs/hydra.key` and `certs/hydra.crt` were committed in `1a82fea`
(2026-11-25 19:19:11) and removed from HEAD 18 seconds later in `d9cdd43`
("security: stop tracking certs/, rotate the self-signed TLS key"). The key is
**not** in the current working tree or HEAD, but it is still recoverable from
`.git`; any clone with history contains it.

Old certificate: `CN=192.168.68.68, O=HYDRA`, valid 2026-11-25 to 2029-02-27,
SHA-256 fingerprint
`3E:52:A0:DF:AF:20:43:43:B3:8F:25:DC:3A:E2:8F:12:B6:3F:93:09:62:CD:22:BA:38:78:08:7A:01:02:55:2A`.

- No tracked file references that fingerprint.
- The current Pi certificate could not be compared during this check
  (192.168.68.68 and the tailnet name timed out); clients that pinned the old
  certificate before rotation may still trust it.
- Before distributing this repository outside trusted machines: rewrite history
  (`git filter-repo`) or ship the tree without `.git`, then make sure every
  client uses the new pin. Do not rewrite shared history without the owner's
  explicit decision.

## Operator checklist

- [ ] Change the generated admin password after first login
- [ ] Copy `secrets/backup.key` off-device
- [ ] Run `bash scripts/backup.sh` once manually and verify the archive opens
- [ ] Decide on Tailscale for off-LAN access
- [ ] Re-verify free-tier terms monthly
