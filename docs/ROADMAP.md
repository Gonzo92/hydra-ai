# Roadmap

The project is a developer preview. Items are ordered by what makes it most
useful next, not by ambition.

## Now

- Paid providers as an explicit opt-in: add your own key and a paid model that
  never joins `hydra-auto` and is never used as a fallback. The default stays
  free-first.
- Admin pages for users, invites and devices (API exists, UI missing).
- CA-signed certificate with a SAN for the tailnet address, or one-command
  fingerprint pinning in the client.
- One-command install for the Android client from a release APK.

## Next

- Full test suite for the assistant and admin endpoints in CI.
- Backup and restore verification as a scheduled, reported job.
- Provider health page with live probes from the admin panel.
- Model capability matrix in the docs, generated from the registry.

## Later

- Optional local model runtime for offline use.
- Home Assistant and calendar skills.
- Multi-host: one client, several paired hosts with a host switcher.
- Signed container images and reproducible builds.
