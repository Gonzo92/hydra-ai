# Commit history

On 2026-11-27 two loose git objects (old revisions of `SECURITY.md` and
`api/app/orchestrator.py`) were found corrupt on the Raspberry Pi SD card.
`HEAD` and the working tree were healthy; the damage only affected those
historical blobs, but it broke `git fsck`, `git gc` and `git clone`.

The three commits that contained the damaged blobs were rewritten with the
nearest good revisions, which changed every SHA from the root commit forward.
The pre-rewrite repository is archived off-device:
`C:\Users\Gozno\OpenCode-Backups\hydra-git-full-20261127.tgz`.

References in `CHANGELOG.md`, `TASKS.md` and other docs were updated to the
new hashes. This table is the only place that keeps the old ones.

| Old | New | Subject |
| --- | --- | --- |
| `fdd8ccb` | `53b66b4` | docs: record the git object corruption and the safe workarounds |
| `3abcabe` | `0691654` | phase8.1: native Android client (Kotlin + Compose) |
| `c8581b5` | `2794490` | docs: durable project memory and phase 8.0 record |
| `8416a1d` | `31eba7b` | phase8.0: harden onboarding origin classification |
| `c5aebc3` | `2852328` | ops: final checkpoint after independent power and clean boot |
| `a20b125` | `0c5c539` | ops: tailscale serve for app+api paths only, SSE route metadata, CGNAT onboarding guard, real client IP behind proxy |
| `78f9281` | `d0fc7ec` | ops: tailscale static install, final deployment checkpoint, power-swap runbook |
| `d9f1a49` | `ae619e8` | phase7.1: structured railway settings, pending-activation error mapping, reverse route, briefing config |
| `7611f56` | `835f756` | phase7: railway skill on PKP PLK API, per-user routes, home briefing, admin data integrations |
| `9be2e09` | `f4b3589` | phase5.5: passwordless device onboarding, pairing codes, device revocation, admin-only privileges |
| `b5610c3` | `ab64f6a` | phase5.3: desktop sidebar, 16px typography, composer/keyboard polish, refreshed screenshots |
| `5f624f5` | `b7aa223` | phase5.2: local multilingual embeddings, hybrid retrieval, opt-in LLM extraction, consolidation scheduler |
| `cad2579` | `082ae1c` | phase5.1: multi-user isolation, six-category local memory, extraction, consolidation, admin UI |
| `0b5d1ea` | `941c7e4` | phase5: persistent assistant, validated tools, task lifecycle, Obsidian PWA, screenshots |
| `a1912bc` | `b60a150` | phase4: account-aware policy, groq+gemini activation, per-model quota engine, mobile panel |
| `d401a8a` | `954bf06` | docs: note per-provider cooldown limitation |
| `e310758` | `a363415` | phase3: activate openrouter+gemini free models, block groq/mistral/cohere per policy, capacity intelligence |
| `bd4336f` | `b2d36a5` | docs: record cert rotation and phase 2 test evidence |
| `9252b21` | `d9cdd43` | security: stop tracking certs/, rotate the self-signed TLS key |
| `69cf513` | `1a82fea` | phase2: read-only usage API, quota intelligence, synthetic isolation, TLS, mobile UI, n8n workflows |
| `abff18b` | `cd3ab09` | fix: admin usage query used reserved word window |
| `c546e6a` | `1d02527` | ops: nightly backup timer, reboot verification, quieter n8n |
| `91c780d` | `9761fda` | hydra: initial zero-cost gateway deployment on Raspberry Pi 5 |
