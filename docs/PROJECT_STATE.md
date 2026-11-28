# HYDRA — verified project state

Checkpoint: commit `31eba7b`, 2026-11-27.
Anything below is verified by a command, not assumed. Numbers are a snapshot.

## Runtime

| Check | Result |
| --- | --- |
| Containers | 6/6 `Up`, all `healthy` where a healthcheck exists, `restarts=0` |
| Restart policy | `unless-stopped`, Docker enabled at boot |
| Postgres | 16, shared with n8n (separate table namespaces) |
| RAM | 4.1 / 7.8 GB used |
| Disk | 14 / 30 GB (48%) |
| CPU | load 0.22 (idle) |
| Uptime | 1 day 12 h |

## Data (snapshot)

| Entity | Count |
| --- | --- |
| Users | 5 |
| Conversations | 23 |
| Messages | 121 |
| Active memories | 24 |
| Task queue rows | 13 |
| Devices (not revoked) | 14 |
| Stored provider credentials | 6 |
| Encrypted backups | 4 |

## Access

| Path | Verified |
| --- | --- |
| `http://192.168.68.68:8080/app/` | 200 |
| `https://192.168.68.68:8443/app/` | 200 |
| `https://hydra.taild490a1.ts.net/app/` | 200 |
| `https://hydra.taild490a1.ts.net/assistant/api/onboarding/status` | 200, `enrollment_allowed:false` |
| `https://hydra.taild490a1.ts.net/v1/models` | 404 (not exposed) |
| `https://hydra.taild490a1.ts.net/dashboard/` | 404 (not exposed) |
| `https://hydra.taild490a1.ts.net/health` | 404 (not exposed) |
| `http://192.168.68.68:5678` (n8n) | LAN only |

## Tests

| Suite | Result |
| --- | --- |
| `api/tests` unit + security (pytest, Windows `.venv-test`) | **96 passed, 0 skipped** (2026-11-28, `69de4f6`) |
| Onboarding security live checks (LAN / tailnet / forged headers) | **pass**, see `TESTS` below |

Pilot omarchy (Dell `192.168.68.65`, 2026-11-28): the clone at
`/home/gonzo/work/hydra-pocket` uses a **test-only** venv in the repo root
(`.venv`, Python 3.14.8) with the test dependencies only. It deliberately has no
`fastembed`, `onnxruntime`, `uvicorn` or `pywebpush`; tests do not need them
(imports are lazy). With that venv: `cd api &&
../.venv/bin/python -m pytest tests -q` -> **96 passed, 0 skipped**. This venv
cannot run the API; it is not a deployment environment.

Live onboarding evidence (2026-11-27, after `31eba7b`):

| Scenario | Response |
| --- | --- |
| LAN `192.168.68.57 → 192.168.68.68:8080` | `enrollment_allowed:true` |
| LAN + forged `X-Forwarded-For: 8.8.8.8` | `enrollment_allowed:true` (still LAN, correct) |
| Loopback (as tailscale serve appears to nginx) | `enrollment_allowed:false` |
| Tailnet + forged `X-Forwarded-For`/`X-Real-IP`/`X-Hydra-Origin: lan` | `enrollment_allowed:false` |
| Tailnet code-less `POST /onboarding` | `403 onboarding_requires_code` |
| Tailnet `POST /onboarding` with wrong code | `400 invalid_or_expired_code` |

## Android client (Phase 8.1)

| Check | Result |
| --- | --- |
| Source tree | `android/` (Kotlin 2.0.21, Compose BOM 2024.10.01, AGP 8.7.3) |
| Debug build | **BUILD SUCCESSFUL** with Gradle 8.11.1 + JDK 17 + SDK 35 |
| Artifact | `android/app/build/outputs/apk/debug/app-debug.apk` (17.3 MB) |
| Version | `0.1.2`, versionCode 3, `net.hydra.assistant`, Android Debug signing key |
| API flow replay against the Pi | pairing code → onboarding → bootstrap (6 aliases, 12 models) → conversation → SSE `done` (`groq`, `openai/gpt-oss-120b`, 350 tokens) → device revoked |
| First install on hardware | `0.1.0` on a Samsung device — app ran, paired, history loaded |
| `0.1.1` install | **NOT VERIFIED YET** — awaiting operator confirmation |
| `0.1.2` install | **NOT VERIFIED YET** — onboarding wizard not yet seen on hardware |

## Enrollment (Phase 8.2)

| Check | Result |
| --- | --- |
| Unit tests | **47 passed** (40 + 7 enrollment contract tests) |
| Live E2E `scripts/test-enrollment-live.sh` on the Pi | **22 / 22 passed** |
| LAN code-less enrollment (real LAN client) | `200 via=lan`, `role=user` |
| Tailnet code-less enrollment | refused (`403 onboarding_requires_code`), forged headers ignored |
| Invitation reuse / expiry | `400 invalid_or_expired_invite` both |
| Cross-profile read | `404` |
| Registration switch closed | `403 registration_closed` |
| Brute force | `429` after 10 attempts within 15 min |
| Cleanup | test profiles/devices/invites removed; users back to the pre-test set |


## Railway (live, 2026-11-27)

| Check | Result |
| --- | --- |
| Credential | existing encrypted key, now active (no PENDING_ACTIVATION) |
| Source | `live` — `/api/v1/schedules` + `/api/v1/operations` |
| Example | `10972 17:30→17:31 (+1 min), peron 2` · `93738 19:30→19:42 (+12 min), peron 2` |
| Quota headers | `x-ratelimit-hourly-remaining 77/100`, `x-ratelimit-daily-remaining 977/1000` |
| Briefing | enabled for the admin at 06:30, weekdays |

## Automations

| Check | Result |
| --- | --- |
| Unit tests | 66 passed (59 + drafts/specs) |
| Live E2E `scripts/test-automations-live.sh` | **13 / 13 passed** |
| Manual run | real summary: `Do pracy: 12:00, peron 2 (za 5 min); 12:30, peron 2 (za 35 min)` |
| Scheduler | due automation executed within one tick, `next_run_at` advanced |
| Chat | model proposed an automation; approval flipped it to `active` |
| Safety | `skill: "shell"` rejected with 400 |

## Android client

| Check | Result |
| --- | --- |
| Version | `0.1.3`, versionCode 4, `net.hydra.assistant`, Android Debug key |
| Install on hardware | **NOT VERIFIED** — awaiting operator confirmation |

## Personal context and determinism (2026-11-27)

| Check | Result |
| --- | --- |
| `Za ile mam pociąg do pracy?` | `skill:railway`, saved route, real times, 0 tokens, ~1.0–1.4 s |
| `Jak wrócę do domu?` | reverse route derived from the saved one |
| `Ursus Płn do Stadionu około 13.` | override resolved (`Warszawa Stadion`), abbreviation + declension, time window |
| `Zapamiętaj, że do pracy jeżdżę na Ochotę.` | memory written and route destination updated |
| `Co o mnie pamiętasz?` | lists real memories |
| `pociąga mnie ten pomysł` | not hijacked; normal LLM answer |
| Stream vs stored | streamed text === `done.content` === stored message |
| Latency (internal, mock) | TTFT p50 57 ms / p95 71 ms; full turn p50 152 ms / p95 176 ms |
| Latency (real providers) | TTFT p50 753 ms / p95 3485 ms; full turn p50 910 ms / p95 3562 ms |

Known: free-tier provider latency dominates and swings by seconds between runs;
n=20 samples are indicative, not a guarantee.

## Multimodal (Phase 10, part 1)

| Check | Result |
| --- | --- |
| Stage events | `context`, `routing`, `generating`, `skill` — Android + web |
| Cold first message | 24 622 ms → **13 ms** (warm-up + greeting skip) |
| Image upload / fetch | owner-scoped, 415 on bad MIME, dedupe by SHA-256 |
| EXIF / metadata | stripped; a planted `tEXt` chunk does not survive |
| Vision turn | `nvidia/nemotron-3.5-super-vl:free` → "Czerwony" |
| History | attachment persisted in `messages.meta` |
| APK | `0.1.4`, versionCode 5 |
| Tests | 66 unit · 13/13 personal context · 6/6 media |

Not implemented yet: image generation, STT, TTS, voice mode, camera capture.


## Voice (Phase 10.2)

| Check | Result |
| --- | --- |
| STT provider | Groq `whisper-large-v3-turbo`, pl/en, audio never persisted |
| Live STT call | HTTP 200, `language=pl`, 381 ms (synthetic clip) |
| TTS | Android system engine, pl/en, rate 0.5–2.0, audio focus |
| Voice mode | turn-based LISTEN→TRANSCRIBE→THINK→SPEAK→LISTEN |
| Image generation | capability `available=false` (no zero-cost provider) |
| Media quotas | 200 MB / 500 items per owner, 90-day retention, referenced files kept |
| APK | `0.1.5`, versionCode 6 |
| Device validation | **NOT DONE** — requires a physical phone |



## Voice quality (Phase 10.3)

| Check | Result |
| --- | --- |
| Crash after STT | fixed: `PatternSyntaxException` in `cleanForSpeech` (unmatched `}`) |
| Metadata in replies | prompt forbids it; stripped in backend and before TTS |
| Language | profile language injected; greetings deterministic in Polish |
| STT language | `?language=pl` on every call (21/21 in the API log) |
| Silent / hallucinated audio | rejected ("Nie słyszę Cię") |
| Device run 0.1.7 | 0 FATAL, 0 ANR; 6-turn Polish voice conversation |
| Android regression tests | 5/5 (`SpeechCleanTest`) |



## Voice experience (Phase 10.4)

| Check | Result |
| --- | --- |
| Streaming TTS | sentence by sentence; first audio 2 463 ms vs turn end 17 634 ms |
| VAD | adaptive noise floor + configurable 600–2500 ms end-of-speech |
| Voice settings | language, speed, pitch, voices (installed only), auto-speak, length |
| Time/date skills | deterministic, profile timezone, 0 tokens |
| Interruption | stops TTS, clears queue, cancels inference |
| Device run 0.1.8 | 0 FATAL / ANR, 5 turns + dictation |
| STT latency | p50 453 ms / p95 488 ms |
| TTFT | p50 2 269 ms / p95 2 579 ms (free-tier providers) |



## Barge-in (Phase 10.5 — blocked)

| Check | Result |
| --- | --- |
| AEC available on SM-S952B | yes, and it engages |
| AEC + VOICE_COMMUNICATION capture | peak 4–83/32767 — effectively muted |
| VOICE_RECOGNITION capture | rms 55–439, peak 114–1301 — usable |
| Voice interruption | **not working**; VAD window lands on noise |
| Fallback | manual "Przerwij" button; switch disabled with explanation |



## Reminders and recurring commands

| Check | Result |
| --- | --- |
| "Przypomnij mi za 5 minut…" | deterministic, persisted, card in `done` |
| Duplicate retry | refused ("nie dubluję") |
| "jutro o 8:00" | correct Warsaw time |
| "Codziennie o 7:00 sprawdzaj pociągi" | automation, first run next 07:00 |
| List / cancel | works, inflection-aware |
| Scheduler | fired 60 s later, `success`, notification row written |
| Android status-bar notification | **not implemented** — in-app/server only |



## Notification delivery (Phase 11)

| Check | Result |
| --- | --- |
| Architecture | exact local alarm + server-authoritative sync (D17) |
| Backend pending/delivered/ack | verified live (11 → 10 pending) |
| Next-alarm endpoint | returns the soonest scheduled run |
| Channels / permission / deep link | implemented in 0.1.10 |
| Duplicate prevention | notification tag keyed by server id |
| Physical delivery | **NOT VERIFIED** — device dropped off ADB before install |



## Notification delivery (Phase 11) — verified

| Check | Result |
| --- | --- |
| Architecture | exact local alarm + server-authoritative sync (D17) |
| Exact alarms | `USE_EXACT_ALARM: granted=true`, `exact=true` in the log |
| Locked screen, app in background | notification posted and visible |
| Alarm → sync latency | **173 ms** |
| Notification row → system post | ≤ 5 s |
| Pending backlog | 0 |
| Channels | reminders / tasks / alerts; reminders now use their own |
| Not yet tested | reboot, offline, recent-apps removal, battery |



## Delivery reliability (Phase 11.1)

| Check | Result |
| --- | --- |
| Retry with backoff | 30 s → 15 min cap, persisted counter, cleared on success |
| Sweep | 15 min, self-rearming; bounds cross-device delivery |
| Re-arm after execution / boot | yes, all three alarm kinds |
| Multiple reminders close together | both delivered, 28 s after creation |
| Cancelled reminder | no run, no notification |
| Pending queue | 0 |
| Acknowledgment | tap → `/ack`; delivery and ack are separate |
| USE_EXACT_ALARM | private build only; distribution needs SCHEDULE_EXACT_ALARM (D18) |


## Known limitations

- **Git object corruption — repaired 2026-11-27.** Two loose objects in `.git`
  (the 2026-11-24/25 revisions of `SECURITY.md` and `api/app/orchestrator.py`)
  were damaged at the storage layer and could not be inflated. `HEAD` and the
  working tree were always intact; `git fsck`/`gc`/`clone` failed because of the
  historical blobs. The three affected commits were rewritten with the nearest
  good file revisions, and every commit SHA from the root forward changed.
  `git fsck` is clean, `git clone` from the Pi works. Old → new SHA map:
  `docs/HISTORY.md`. The pre-rewrite `.git` is archived on the operator machine
  (`C:\Users\Gozno\OpenCode-Backups\hydra-git-full-20261127.tgz`). Underlying
  cause: SD-card storage, not git. Watch for repeat corruption and migrate to
  NVMe before trusting the card with long-lived history.
- PKP PLK railway API key is `PENDING_ACTIVATION` (provider side, HTTP 401).
  No authentication attempts are being spent while it waits.
- n8n has no owner account registered; `run_approved_workflow` refuses on
  purpose. All inference workflows stay inactive.
- Cloudflare Workers AI stays blocked: token lacks usage permissions, so
  neuron overage cannot be bounded.
- Postgres 16 will need a 17 upgrade before n8n drops support.
- Git history still contains the pre-rotation proxy token value. It is treated
  as public and useless; history is not rewritten.
- Android client: none existed before `phase8.1`.

## Not verified / do not claim

- Live PKP PLK response schema (key inactive).
- Anything about Galaxy AI or Samsung SDK features.
- Installed APK on a physical phone (no device was attached during the build).
