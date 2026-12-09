# Security policy

## Supported versions

HYDRA is a developer preview. Security fixes target the current `main` branch.

## Reporting a vulnerability

Do not open a public issue for a vulnerability. Send a private report with:

- affected component and version;
- reproduction steps or a proof of concept;
- impact and any suggested fix.

Expect an acknowledgement within a few days. Please give reasonable time for a
fix before publishing details.

## Threat model

HYDRA is designed for a **private network**: home LAN, VPN or Tailscale. It is
not hardened for direct exposure to the public internet.

| Asset | Protection |
| --- | --- |
| Provider API keys | Encrypted at rest with `HYDRA_SECRET_KEY`; never in git |
| Admin access | Password (argon2) over HTTPS, separate session cookie |
| Device access | Per-device credential issued at pairing; revocable |
| User data | PostgreSQL on the host; no third-party analytics |
| Transport | Self-signed TLS plus optional certificate pinning |

## Hardening checklist

- Keep ports 8080, 8443 and 5678 on LAN/VPN only.
- Replace the self-signed certificate with a CA-signed one that has a SAN for
  the host name, or pin the fingerprint in every client.
- Use a unique, long admin password and change the generated one on first login.
- Store `HYDRA_SECRET_KEY` in a password manager. Losing it means re-entering
  provider keys.
- Back up the database and secrets separately from the repository.
- Review provider terms before enabling a provider. The zero-cost policy checks
  price, not every legal condition.
- Keep Docker images and Termux packages updated.

## Known residual risks

- The default certificate does not match tailnet addresses; clients either pin
  it or disable verification, and disabling verification is unsafe on untrusted
  networks.
- The Android client stores its profile in app-private storage; a rooted device
  can read it.
- n8n, when enabled, runs with a shared database account. Treat it as an
  administrative tool.
