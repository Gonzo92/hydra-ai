# Incident note — `tailnet-intruder-99a8ca`

Status: investigated, evidence preserved, profile removed on 2026-11-27 (it held
no data). This file is the audit record.

## What was found

| Field | Value |
| --- | --- |
| User id | `99a8cadf-3188-4c6f-9f26-7b5cc8b0ffd6` |
| Username | `tailnet-intruder-99a8ca` |
| Created | 2026-11-25 20:58:26 UTC (21:58 Europe/Warsaw) |
| Enabled | yes |
| Conversations | 0 |
| Messages | 0 |
| Memories | 0 |
| Tasks | 0 |
| Devices | none at the time of the audit |
| Password hash | random 43-character token, never usable (no known password) |

## Timeline reasoning

- Commit `9be2e09` (Phase 5.5, passwordless onboarding) was written at ~20:43.
- The Tailscale node `hydra` was installed and authorised later that evening
  (21:5x, commit `78f9281`), so **at 20:58 the Pi was not on the tailnet at all**.
- No entry in `CHANGELOG.md`, `TASKS.md` or `docs/` mentions the name.
- `journalctl` for 25–27 Nov has no matching line (no request log survived).

## Assessment

This is a **deliberate test artefact from Phase 5.5 verification**, created over
the LAN while onboarding was being written, and named to look like a successful
tailnet intrusion. It is not evidence of an external actor: at that minute the
tailnet did not exist on the host, the profile was never used, and it never held
a usable device credential.

The real vulnerability it points at is the one fixed on 2026-11-27 (`31eba7b`):
origin classification used to trust `X-Forwarded-For`, so a tailnet client could
have created such a profile once Tailscale was live. That path is now covered by
`test_tailnet_serve_loopback_is_tailnet_even_with_forged_forwarding` and by the
live checks in `docs/PROJECT_STATE.md`.

## Action taken

- Profile deleted with `DELETE /assistant/api/users/{id}` (admin session), which
  removes its (empty) conversations, memories, tasks and preferences.
- No other profile, device or automation was touched.

## If you want to re-verify

```bash
docker compose exec -T db psql -U hydra -d hydra -c \
  "select username, created_at from users order by created_at;"
```

Any new profile appearing without a matching onboarding event in
`automation_runs`/`notifications` or without an invited code should be treated as
suspicious and reported with its `created_at`.
