# CHANGELOG

## 2026-11-28 - Local provider, persistent local usage, deployed 33e0b46

**Local provider (own hardware)**

- `registry/local.yaml` (shipped with `enabled: false`) describes one
  OpenAI-compatible server: Ollama, LM Studio or llama.cpp. `base_url` must be
  an `http(s)` URL ending in `/v1`; `model` is the server-side model name.
- `Registry.load()` appends the local provider to `providers.yaml` without
  touching the cloud registry. Such providers get status `LOCAL`,
  `is_local`/`is_local` eligibility bypasses cloud payment and commercial-use
  rules, and cost is reported as `local_own_hardware`.
- Broken local files (invalid YAML, wrong structure, missing fields, bad URL)
  warn with the file name and are ignored; API startup is never blocked.
  `enabled` accepts booleans and quoted `true/false`, `1/0`, `yes/no`, `on/off`;
  other non-empty values are treated as enabled and produce a warning.
- `/assistant/api/bootstrap`, admin overview and dashboard show the local
  provider with a `local` tag.

**Statistics**

- `request_log.is_local` (migration: `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`,
  index included) marks local traffic at insert time. Cloud 24h totals exclude
  `is_local = true`, local totals exclude `synthetic = true`; history stays
  separate after `local.yaml` is disabled or removed.

**Verification**

- `python -m pytest tests -q` in `api/`: **96 passed, 0 skipped** (71
  pre-existing, 5 widget, 20 local-provider tests).
- `node --check dashboard/app.js`: OK.
- Not verified on the Pi: a real local model, because none is configured there.

**Deployed 2026-11-28 20:09** on the Pi (`/opt/hydra`, image rebuilt,
`hydra-api-1` healthy, `HYDRA_VERSION=33e0b46`). Backups:
`/tmp/hydra-app-backup-20261128-200928` and
`/tmp/hydra-env-backup-20261128-200928`. Verified: `/healthz` version
`33e0b46`, `/health` 200 with Postgres 16.16, `request_log.is_local` present,
widget endpoint 401 without auth, admin login 200, no errors in 2 minutes.

The Pi is **deployed, not committed**: `/opt/hydra` HEAD remains `2c33ebe` and
the 24 API files were copied from the worktree. Provenance, hashes and rollback
live in `/opt/hydra/DEPLOY-STATE.md`; see `docs/HANDOVER.md`.

## 2026-11-28 - Phase 10.1: briefing widget, one version across hosts

**Android widget (0.1.12, versionCode 13)**

- `BriefingWidgetProvider` + `WidgetUpdater`: two nearest trains from the
  morning window 06:30-07:45, rendered from a frozen snapshot.
- `updatePeriodMillis="0"`: no timer, no background polling. A redraw happens
  when the morning briefing notification arrives, when the app starts (only if
  the snapshot is from an earlier day), or when the user taps the widget.
- Offline: the last snapshot stays on screen with its date and time.

**Backend**

- `GET /assistant/api/briefing/widget` returns the snapshot stored during the
  briefing. It never calls PLK: `plk_calls` is 0 by construction, and a test
  fails if `departures()` is reached from that path.
- `build_widget_snapshot` filters by the configured window and keeps two trains;
  `briefing_notification` writes the snapshot right before sending the message.
- `GET /healthz` now reports `version` (from `HYDRA_VERSION`, default `dev`), and
  `GET /health` reports the Postgres server version, so three hosts can be
  compared instead of assumed.

**One version, one stack**

- `HYDRA_VERSION` is plumbed through `docker-compose.yml` and
  `pocket/pocket.env.example`; the value is the deployed commit.
- No host branches in shared code: `api/`, `dashboard/`, `nginx/` stay identical;
  Pocket-specific behaviour lives only in `pocket/`.

**Verification**

- `python -m pytest tests -q` in `api/`: 76 passed (71 before, 5 new widget tests).
- `gradlew assembleDebug`: BUILD SUCCESSFUL, APK 0.1.12, widget receiver present
  in the packaged manifest.
- Not verified on a physical device yet; AC-W1, AC-W2, AC-W4 and AC-W5 need the
  S24 Ultra.

**Deployed 2026-11-28 18:47** on the Pi (`/opt/hydra`, image rebuilt, container
`hydra-api-1` healthy, `HYDRA_VERSION=2c33ebe+widget`). This widget-only deploy
was **superseded at 20:09 by `33e0b46`**; the current production version is
`33e0b46` (see the entry above). Previous `api/app` kept at
`/tmp/hydra-app-backup-1846`. Verified on the S24 Ultra: widget placed on the home
screen, tap triggered `GET /assistant/api/briefing/widget` from the phone
(tailnet address) and the server answered 200; the widget rendered the frozen
snapshot window 06:30-07:45 with "Brak pociagow w oknie" because it was 18:50.
Two morning trains appear after the next briefing run.


## 2026-11-27 — Phase 11.1: delivery reliability and completion

**P0 — bounded retry, sweep, re-arming**

- Failed syncs schedule a retry alarm with exponential backoff (30 s, 60 s,
  2 min, 4 min, then 15 min cap). The counter is persisted, so a process death
  does not reset it, and it is cleared on the first success.
- New 15-minute **sweep** alarm, self-rearming, so a notification can never stay
  undelivered forever. It is a safety net, not the primary path: the exact alarm
  for the next scheduled run stays primary.
- Every receiver re-arms after execution (`primary`, `sweep`, `retry`), including
  after `BOOT_COMPLETED`.
- Deduplication preserved: the notification tag is derived from the server id.

**USE_EXACT_ALARM policy (reviewed, documented)**

`USE_EXACT_ALARM` is auto-granted and is what made delivery work on Android 13+,
but Google Play reserves it for apps whose core function is alarms or timers. A
public build of a general assistant must ship with `SCHEDULE_EXACT_ALARM` plus a
user-granted permission instead. This private build keeps `USE_EXACT_ALARM`; the
switch is recorded in `docs/DECISIONS.md` (D18).

**P1 — multi-device**

An alarm-only design cannot know about a reminder created on another device; no
amount of local scheduling fixes that without a push channel or polling. The
sweep bounds the delay: **≤ 15 minutes** when the phone is awake, longer under
Doze. No cloud dependency was introduced. Documented as a limitation, not a
promise.

**P2 — acknowledgment**

- `GET /notifications` now returns `delivered_at` and `acknowledged_at` alongside
  `read_at`; the Android client calls `/notifications/{id}/ack` when a
  notification is tapped (the intent carries the id).
- Delivery and acknowledgment stay separate states; history is available through
  the same endpoint.

**P3 — measured on the SM-S952B (screen locked, app backgrounded)**

| Reminder | Row created | Delivered | Delay |
| --- | --- | --- | --- |
| Sprawdził piec (+2 min) | 15:27:07 | 15:27:35 | 28 s |
| Wyrzucił karton (+4 min) | 15:29:07 | 15:29:35 | 28 s |
| Zamknął okno (cancelled) | — | never created | — |

Pending queue after the run: 0. Earlier verified: alarm → sync 173 ms.

**Not executed in this pass:** reboot, airplane mode with recovery, removal from
recent apps, Raspberry Pi restart, battery measurement. They remain open items;
no claim is made about them.


## 2026-11-27 — Phase 11.1: native delivery verified on the device

**First attempt failed and why**

`SCHEDULE_EXACT_ALARM` was declared but not granted on Android 13+ (`cmd appops
get … SCHEDULE_EXACT_ALARM` → *Default mode: default*). The alarm was registered
as an inexact `RTC_WAKEUP` and Doze deferred it while the phone was locked; the
notification row stayed `delivered_at = NULL`.

**Fix**

- Declared `USE_EXACT_ALARM`, which is auto-granted for reminder-style apps:
  `USE_EXACT_ALARM: granted=true`.
- Alarm margin raised from 20 s to 45 s, because the server scheduler ticks every
  30 s and could create the notification after the alarm had already fired.
- Reminders now carry `kind="reminder"`, so they land in the **Przypomnienia**
  channel instead of "Zadania".
- The receiver logs `HYDRA_NOTIFY: alarm fired` / `alarm sync done`, so delivery
  is observable instead of assumed.

**Measured on the SM-S952B, screen locked, app backgrounded**

| Event | Time |
| --- | --- |
| Reminder created („wyniósł śmieci”, +2 min) | 15:13:44 |
| `schedule at=… exact=true` | 15:13:47 |
| `alarm fired` | 15:16:04.859 |
| `alarm sync done` | 15:16:05.032 |
| notification row created | 15:16:11 |
| notification posted (second alarm, `hydra-13`) | 15:16:10–15 |
| `delivered_at` | 15:16:15 |

Alarm-to-sync latency **173 ms**; notification row to system post **≤ 5 s**.
Pending backlog drained to 0. Notification visible on the lock screen
(`LockNotifManager` / `PluginAODManager` events).

**Still not verified:** reboot, airplane mode with Tailscale off, recent-apps
removal, and battery impact. Manual acknowledgement is stored (`ack` endpoint).


## 2026-11-27 — Phase 11: native notification delivery

**Architecture (docs/DECISIONS.md D17)**

Server-authoritative state + one exact local alarm per event. No FCM, no
UnifiedPush distributor, no polling loop, no foreground service.

**Backend**

- `notifications.delivered_at` / `acknowledged_at`, partial index for pending.
- `GET /notifications/pending` (oldest first), `POST /notifications/{id}/delivered`,
  `POST /notifications/{id}/ack`, `GET /automations/next` (soonest run).
- Verified live: pending list → delivered → pending count drops (11 → 10).

**Android 0.1.10**

- Channels: reminders (high), tasks (default), alerts (high); sound, vibration
  and private lock-screen visibility.
- `POST_NOTIFICATIONS` requested on first launch, `SCHEDULE_EXACT_ALARM` with a
  graceful fallback to an inexact alarm when the OS forbids exact ones.
- `NotificationAlarmReceiver` wakes for one sync; `BootReceiver` re-arms after a
  reboot. Sync posts, then marks delivered, so a repeat cannot double-post
  (fixed notification tag keyed by the server id).
- Sync runs after bootstrap and after every chat turn; the alarm carries the
  next scheduled time.
- Deep link: tapping opens the app on the Automations tab.

**Not verified:** installation and physical delivery. The device dropped off
ADB right before `adb install`, so no delivery evidence exists yet. The APK is
built and signed; the test matrix (background, locked, recent-apps removed,
network loss, reboot, mobile data) still has to run.

## 2026-11-27 — Phase 10.6: deterministic reminders and recurring commands

**Reported**

> „Przypomnij mi za 5 minut, żebym sprawdził pranie.” → „Nie ma za co.”

**Root cause (measured, not guessed)**

Reproduced against the live API: `_greeting_reply` and every other deterministic
handler returned `None` for that sentence, so it fell through to the LLM tool
loop. The model answered conversationally — the transcription was correct, the
routing was missing. Two secondary findings:

1. `Jakie mam przypomnienia?` and `Anuluj…` also had no deterministic path.
2. `Codziennie o 7:00 sprawdzaj moje pociągi.` matched the railway skill, which
   answered **once** instead of creating an automation.

**Fixes**

- New deterministic reminder skill: create (relative and absolute time),
  list and cancel. Supports `za N minut/godzinę`, `jutro/dzisiaj o HH:MM`,
  `o HH:MM` (past time rolls to tomorrow), Polish inflection in cancellation
  (`praniu` → `Sprawdził pranie`) and a 15-minute duplicate guard.
- New deterministic recurring-command skill: `codziennie` / `w dni robocze` /
  `co tydzień` + `o HH:MM` with a railway or news objective creates a real
  automation instead of a one-off answer.
- Greeting/gratitude matching extended to `dziękuję` variants; it remains
  anchored to the whole utterance, so a command can never be swallowed.
- Reminder confirmation is emitted **only after** the row is persisted; the
  created automation is returned in the `done` payload as a card.

**Verified end to end**

| Request | Result |
| --- | --- |
| Przypomnij mi za 5 minut… | `skill:reminder`, row in `automations`, card in `done` |
| same request again | „Już mam takie przypomnienie… nie dubluję.” |
| Przypomnij mi jutro o 8:00… | next run 28.11 08:00 Europe/Warsaw |
| Codziennie o 7:00 sprawdzaj moje pociągi | automation created, first run 28.11 07:00 |
| Jakie mam przypomnienia? | list with dates |
| Anuluj przypomnienie o praniu | matched by stem, deleted |
| Dziękuję / Halo? | deterministic Polish replies |

Scheduler and delivery: reminder created at 14:53:42, executed at **14:54:42**
(`automation_runs.status=success`, summary = the user's sentence), a
`notifications` row was written, and the one-shot automation disabled itself.

**Limitation, stated explicitly:** there is no Android system notification
channel yet. Reminders are persisted and executed server-side and land in
HYDRA's notification table, but the phone will not buzz until a channel and a
polling/push path exist. No delivery to the status bar is claimed.

71 backend tests pass (5 new intent-routing regressions).


## 2026-11-27 — Phase 10.5: barge-in investigation (not delivered)

**Goal:** interrupt HYDRA by voice, without a button.

**What was built and measured**

- `AudioEngine`: AudioRecord 16 kHz PCM, 20 ms frames, 16 s ring buffer,
  pre-roll, local RMS/peak detection — no audio leaves the device until an
  utterance is complete.
- AEC/NS probing: `AcousticEchoCanceler.isAvailable()=true`,
  `NoiseSuppressor.isAvailable()=true` on the SM-S952B, and both really engage
  (`EffectPreProcessing: createSessionAcoustic Echo Canceler`).
- Continuous capture with a sensitivity setting, an echo-calibrated threshold and
  a state machine (LISTENING / TRANSCRIBING / THINKING / SPEAKING / INTERRUPTED).

**What the device showed**

| Source | Capture while idle | Result |
| --- | --- | --- |
| `VOICE_COMMUNICATION` + AEC + NS | peak 4–83 of 32767 (≈ −52 dBFS) | unusable: the effects silence the input |
| `VOICE_RECOGNITION`, no effects | rms 55–439, peak 114–1301, level 7–37 | usable |

With `VOICE_RECOGNITION` the detector fires on ambient noise before the user
starts speaking, so the captured window lands on silence and the transcript is
empty or wrong ("it no longer hears what I say"). With `VOICE_COMMUNICATION` the
microphone is effectively muted, which is why barge-in never triggered at all.

**Decision**

Voice barge-in is **not delivered** on this hardware. Rather than ship a
half-working loop that breaks recognition, the validated 0.1.8 pipeline is
restored (MediaRecorder for each turn, streaming TTS, deterministic skills) and
the automatic-interruption switch is disabled with an explanation in the UI.
Manual **Przerwij** remains the supported interruption path.

**Kept from this phase:** nothing else changed — streaming sentence-level TTS,
voice settings, adaptive end-of-speech, time/date skills and the measured
latency all remain as validated in 10.4.

**Next step if barge-in is still wanted:** WebRTC APM (AEC3) processing a raw
`UNPROCESSED`/`VOICE_RECOGNITION` stream locally, which does not depend on the
vendor effect chain; that needs a native dependency and a benchmark on the
device before it can be claimed.


## 2026-11-27 — Phase 10.4: streaming speech, adaptive VAD, context

**Streaming speech (P0)**

TTS no longer waits for the whole answer. The voice loop reads
`vm.draftAssistant`, cuts complete sentences (>= 25 chars, terminator followed by
space), queues them with `QUEUE_ADD` and tracks how much was already spoken, so
nothing is repeated or skipped. Measured on the device: the longest turn had its
first audible output at 2 463 ms while the turn ended at 17 634 ms — speech
started ~15 s before generation finished. History still stores the complete
sanitised text.

**Adaptive VAD (P1)**

Replaced the fixed amplitude threshold with a per-turn noise floor (median of the
first 420 ms) and a threshold of `max(7, floor * 2.5)`; end-of-speech is
configurable (600–2500 ms) and the pre-roll is inherent because recording starts
before the detector decides. A clip whose peak never crosses the threshold is
discarded with "Nie słyszę Cię" instead of being sent to Whisper. WebRTC VAD and
Silero were evaluated but not adopted: both need native binaries and neither
could be benchmarked on the device within this phase.

**Voice settings (P2)**

Settings → Głos: conversation language, speed (0.5–2.0), pitch (0.6–1.6),
end-of-speech sensitivity, automatic spoken replies (also in text chat), response
length (short/normal/detailed → `voice_length` sent to the server) and the list
of **actually installed** offline voices with preview. No voice is invented.

**Context awareness (P3)**

Deterministic skills for time, date, weekday and relative dates (jutro, wczoraj,
pojutrze, „w poniedziałek”, „za N dni”), using the profile timezone
(`user_preferences.timezone`, default Europe/Warsaw). The verified date/time is
also injected into the model context. Live: „Która godzina?” → `Jest 14:22
(Europe/Warsaw).`, „Jaki dziś dzień?” → `Dziś piątek, 27 listopada 2026.`

**Interruption (P4)**

Przerwij stops TTS, clears the queue, cancels inference (`stopStreaming`) and
returns to listening. Voice-based interruption and echo cancellation were **not**
implemented — not verified on hardware, so not claimed.

**Conversation (P5)**

The spoken prompt forbids repeated greetings, asks for one to three short
sentences and keeps memory/skills. Follow-ups work: after a railway question the
model referenced the saved commute route.

**Image generation (P6)**

Still unavailable; no genuinely free provider was verified. Capability stays
`available: false`.

**Device measurements (0.1.8, SM-S952B)**

| Metric | p50 | p95 |
| --- | --- | --- |
| Speech end → transcription (n=6) | 453 ms | 488 ms |
| Transcription → first token (n=4) | 2 269 ms | 2 579 ms |
| Transcription → first audible speech (deterministic) | 128 ms | — |
| Transcription → first audible speech (LLM turns) | ~2 400 ms | 2 583 ms |
| Full turn including playback (n=5) | 12 615 ms | 17 634 ms |

0 FATAL / ANR in 15 MB of logcat across 5 turns, dictation, interruption and the
settings screen.

**Still open:** WebRTC/Silero VAD benchmark, acoustic echo cancellation,
voice-based interruption, sentence-level timing of the very first token on
deterministic replies (they arrive as one message, not chunks).


## 2026-11-27 — Phase 10.3: voice quality and the crash root cause

**The crash (0.1.5/0.1.6)**

```
java.util.regex.PatternSyntaxException: Syntax error in regexp pattern near index 36
\{[^{}]*"(tool|arguments|ok)"[^{}]*}
  at SpeechPlayer.cleanForSpeech(SpeechEngine.kt:130)
  at SpeechPlayer.speak(...)
  at VoiceModeScreenKt.awaitSpeak(...)   ← after STT returned
```

Android's ICU engine rejects the unmatched `}`. TTS only starts after a
transcription and an answer, which is why the app died "after recognising
speech". Fixed by escaping braces, compiling the patterns once, and wrapping
`speak()` so no engine error can kill the process.

**Metadata leak**

The system prompt itself invited it ("the provider/model is attached as
metadata"), so models printed `metadata: provider: …`. The prompt now forbids
metadata, and `_visible_content()` strips metadata blocks before storage; the
Android TTS cleaner strips them again before speaking.

**Language**

The profile language (`user_preferences.language`) is injected into the system
prompt in Polish *and* English, with an extra hint for very short inputs.
Greetings ("Halo?", "Cześć", "Siema", "Dziękuję") are answered deterministically
in Polish with zero tokens — that removes the "Halo?" → Indonesian failure.
TTS is configured with the same locale.

**Spoken profile**

`voice: true` adds a spoken-style instruction: one to three short sentences, no
markdown, no lists, no metadata. Speech output is flattened (`for_speech_style`).

**STT quality**

- `language=pl` is sent from the profile (verified in the API log: every call is
  `?language=pl`).
- Obvious hallucinations ("Dziękuję za oglądanie", "Zdjęcia", "Napisy…") are
  rejected instead of shown.
- The client refuses to send a silent clip (peak < 5) and says "Nie słyszę Cię".
- Root cause for truncated words: AppOps forces `RECORD_AUDIO: foreground`; when
  recording starts outside that state the OS silences it. The recorder now
  reports failure instead of producing an empty file.

**Verified on the device (SM-S952B, 0.1.7)**

- 0 FATAL / ANR / PatternSyntaxException / "Already resumed" in 3.6 MB of logcat.
- 8 recording cycles, 21 `POST /stt?language=pl` → all HTTP 200.
- One 6-turn voice conversation, Polish throughout, correct skills:
  `skill:greeting` → "Słucham — o co chodzi?", `skill:railway` → real 15:00
  departure, free-form answers in Polish.
- 5/5 Android regression tests (`SpeechCleanTest`).

**Still open:** sentence-level TTS streaming (we speak after the full answer),
true VAD (amplitude heuristic), and full-duplex audio.


## 2026-11-27 — Phase 10.2: native voice

**P0 — completed the previous milestone**

- Stage frames now carry `state: "start"` as well as the completed step, so the
  client can show "working on it" without inventing progress.
- Camera capture on Android through a FileProvider `cache-path` + `TakePicture`.
- Media quotas enforced per owner (`HYDRA_MEDIA_QUOTA_BYTES` 200 MB,
  `HYDRA_MEDIA_QUOTA_ITEMS` 500) with explicit 413 codes.
- Retention job: media older than `HYDRA_MEDIA_RETENTION_DAYS` (90) is deleted
  **only when no message references it** (`messages.meta -> attachments`), so
  conversation history can never lose an image behind the user's back.
- `GET /capabilities` reports what this instance can actually do.

**P1 — speech to text**

- `api/app/stt.py`: provider-independent `transcribe()`; today Groq
  `whisper-large-v3-turbo`, Polish and English, audio processed in memory and
  never written to disk.
- `POST /assistant/api/stt` with explicit error codes (`stt_unavailable` 503,
  `rate_limited` 429, `audio_too_large` 413, `stt_credentials` 502).
- Android: microphone button in the composer, permission requested on demand,
  recording state + duration, cancel, transcript inserted into the composer for
  editing before sending, file deleted after transcription.

**P2 — text to speech**

- `SpeechPlayer`: Android system TTS, pl/en, speech rate 0.5–2.0, prefers the
  installed engine, requests transient audio focus (music ducks, Bluetooth
  routing follows the system), `stop()` for interruption.
- Tool payloads, code fences and markdown markers are stripped before speaking.

**P3/P4 — voice mode**

- Dedicated screen: LISTEN → TRANSCRIBE → THINK → SPEAK → LISTEN, strictly
  sequential so the microphone never hears our own speaker.
- Real amplitude-driven orb, live transcript, last answer, mute, interrupt, end.
- Uses the same conversation, memory, skills and automations as text chat.
- Turn-taking uses amplitude + silence (1.2 s) with a 20 s cap; this is a
  heuristic, not full duplex and not claimed as such.

**P6 — image generation**

- Capability registry exposes `image_generation.available = false` with the
  reason. No verified zero-cost provider exists, so nothing is enabled.

**Verification**

- `POST /stt` live: HTTP 200, `whisper-large-v3-turbo`, `language=pl`,
  381 ms on a synthetic clip; audio not persisted.
- 66 unit tests, 13/13 personal context, 6/6 media.
- APK `0.1.5` (versionCode 6), same signing key.

**Not verified:** the voice loop on a physical device; turn-taking quality and
TTS voices need a real phone.


## 2026-11-27 — Phase 10 (part 1): stages, media, vision

**P0 — real processing states**

- The backend now emits `{"type":"stage"}` frames only *after* a step actually
  finished: `context`, `routing`, `generating`, `skill`. Both clients render
  them; nothing is invented. `routing` measures provider connect, which is why
  it looked like "routing is slow".
- Measuring the stages found the real first-message stall: `context` was
  **24 622 ms** because the embedding model loaded on the first request. The
  model is now warmed in the background at startup and greetings skip memory
  retrieval entirely → cold `context` is **13 ms**.
- Cancelling a stream now persists the partial answer with a `…[przerwane]`
  marker instead of leaving the user message unanswered.
- Fast turns skip the per-candidate quota query (headroom is only a tie-breaker)
  and provider keys are memoised for 2 minutes.

**P1 — typed content**

`messages.meta` (jsonb) carries attachments; the API returns it in history, so
images survive reloads and sync across devices. Old rows are untouched.

**P2 — image understanding (verified live)**

- Per-user `media` table + private directory, owner-scoped fetch, SHA-256
  dedupe, 8 MB cap, 40 MP cap, MIME allow-list.
- EXIF stripped without re-encoding (JPEG APP1, PNG eXIf/tEXt chunks) — verified
  that a planted `Comment` chunk does not survive.
- Attachments force `hydra-vision`; images are inlined as data URLs for
  providers that cannot fetch private URLs. No eligible model → explicit 503.
- Android: photo picker, preview with remove, attachment-only messages, images in
  bubbles, full-screen viewer. APK 0.1.4.

Live evidence: 128×128 red PNG uploaded, `nvidia/nemotron-3.5-super-vl:free`
answered "Czerwony", attachment persisted in history (6/6 checks).

**Not done in this pass (next):** image generation, speech-to-text,
text-to-speech, voice mode, camera capture, web attachment UI.

## 2026-11-27 — Personal context, deterministic skills, stream integrity

**Why HYDRA asked for a station it already knew**

Two independent causes, both fixed:

1. a plain railway question never reached the skill — the tool gate only knew
   "monitoruj/zaplanuj/…", so `Za ile mam pociąg do pracy?` went to the plain
   LLM path, which had no idea a route existed (routes live in `skill_configs`,
   not in memory);
2. there was no deterministic layer at all: every such turn paid an LLM call and
   could still answer "podaj stację".

**Deterministic intents (no LLM, 0 tokens)**

- railway, memory write, memory recall and route preference are handled by code
  before the model is considered; responses carry `provider=skill:*`.
- reverse route ("Jak wrócę do domu?") is derived from the saved one;
- temporary overrides ("Ursus Płn do Stadionu około 13") do not touch saved
  preferences;
- station resolution is abbreviation-aware, declension-aware and fuzzy
  ("Płn" → Północny, "Stadionu" → Stadion, typos via difflib), with the city of
  the known endpoint used to disambiguate (Warszawa Stadion, not Lubin Stadion);
- "około 13" filters to a ±45 min window and says so when nothing matches;
- "Zapamiętaj, że …" writes a real memory; "Co o mnie pamiętasz?" lists it;
- "pociąga mnie ten pomysł" is *not* hijacked by the railway path.

**Stream integrity (the "Tak, H" bug)**

- provider SSE bytes were parsed per TCP chunk, so any JSON line split across
  reads was discarded. The assistant now buffers across chunks and flushes the
  tail — no more silently dropped tokens.
- `finish_reason` is captured; a `length` stop appends an explicit
  "…[odpowiedź przerwana limitem modelu]" instead of pretending it finished.
- an empty completion triggers one non-streaming retry (with the offending model
  cooled down for 2 min and a larger budget) before admitting failure.
- first-token (15 s) and inter-chunk (20 s) timeouts end a hung stream with an
  explicit error instead of hanging the UI.

**Latency**

| Measurement | p50 | p95 |
| --- | --- | --- |
| Internal overhead (mock provider, 20 req) TTFT | 57 ms | 71 ms |
| Internal overhead, full turn | 152 ms | 176 ms |
| Real providers, TTFT (20 req) | 753 ms | 3485 ms |
| Real providers, full turn | 910 ms | 3562 ms |

Internal routing/preprocessing is well inside the 200/500 ms targets; the rest is
provider time on the free tier, which varies by seconds between samples. Short
turns now route latency-first (`prefer_fast`), unmeasured models sort last.

**Tests**

66 unit tests and 13/13 live personal-context checks
(`scripts/test-personal-context.sh`) pass; benchmark harness is
`scripts/bench_chat.py`.

## 2026-11-27 — Phase 9: personal automation engine

**P0 — Railway went live**

The PKP PLK key was activated by the provider. Live validation found that the
old parser had been written against assumptions, not the real payload:

- `/schedules` (not `/operations`) is the source of planned departures with
  train number, carrier, category, platform and track;
- `/operations` adds real-time delays/cancellations, keyed by `orderId` **and**
  `operatingDate` (an `orderId` repeats daily, which had produced two-day-old
  "departures");
- the `since` parameter is a `dataVersion` UUID, not a timestamp;
- station search matches full names only ("Ursus" returns nothing,
  "Warszawa Ursus" returns three stations).

Rewrote `departures()` around two calls per refresh (schedules + operations),
cached station ids for a week, and verified: `10972 17:30→17:31, +1 min, peron 2`,
`93738 19:30→19:42, +12 min, peron 2`, quota headers `77/100 h`, `977/1000 d`.
Morning briefing restored for the admin at 06:30 on weekdays.

**P1 — administration from the phone**

- The app unlocks the admin API with the administrator **password**; device
  credentials still cannot call admin endpoints (`require_admin` unchanged).
- Admin screen: registration switch, invitation create/copy/share/revoke, user
  enable/disable, every device of every profile with revoke.
- New `GET /assistant/api/admin/devices` and `DELETE /admin/devices/{id}`.

**P2 — conversational automations**

- New `automations` + `automation_runs` tables; spec = name, objective, trigger,
  timezone, skill, actions, conditions, notification, budget, retry.
- Closed skill registry: `railway_departures`, `reminder`, `web_watch`,
  `news_digest`, `ai_news`. No shell, no generated code, no n8n dependency.
- `propose_automation` stores a proposal that does nothing until approved;
  approve/reject/edit through the conversation or the Automations screen.
- Deterministic fallback: if the model ignores the tool, the request is parsed
  locally into a valid proposal (`draft_from_text`), so the feature never
  silently degrades into prose.
- Scheduler runs due automations every 30 s, writes an audit row per run,
  notifies in-app, respects a daily run budget and reschedules.
- Android: Automations tab (run, pause/resume, history, delete) and approval
  cards in chat. Web: Automations view with the same actions.

**P3 — public readiness**

`docs/PUBLIC_ARCHITECTURE.md`: what never ships, the configuration surface for
another operator, onboarding modes, extension points and the release checklist.
Nothing was published.

**Incident**

`tailnet-intruder-99a8ca` investigated: created 2026-11-25 20:58 UTC over the LAN,
before Tailscale existed on the host, empty, never paired. Evidence kept in
`docs/INCIDENT-2026-11-25-tailnet-probe.md`; profile removed afterwards.

**Validation**

- 66 unit tests (was 59): automations, drafts, specs.
- Live automations E2E 13/13: create, invalid skill rejected, manual run with a
  real departure summary, run history, notification, pause/resume, scheduler
  tick, reschedule, chat proposal, approve.
- Enrollment regression 22/22 still green.

## 2026-11-27 — Phase 8.2: mobile-first onboarding

A phone alone can now set up HYDRA — no laptop, no browser, no pre-existing
profile.

**Flow**

- Connect → verify → choose: the client checks `GET /assistant/api/onboarding/status`
  for TLS success, reachability and an explicit API descriptor
  (`{"name":"hydra","version":2,"features":[…]}`). An instance that answers but
  advertises an older contract is reported as such and only pairing is offered.
- Two clearly separated paths: **new profile** (display name only) and
  **existing profile** (pairing code).

**Enrollment security**

- New `invite_codes` table, deliberately separate from `pairing_codes`; the
  `INV-XXXX-XXXX` prefix distinguishes them and the schema enforces
  `CHECK (role = 'user')`, so an invitation can never create an administrator.
- Invitation and pairing codes are single-use, atomic (`UPDATE … RETURNING`),
  expire (default 24 h / 10 min) and are rate limited in separate buckets
  (5 and 10 attempts per 15 min).
- New `instance_settings` table backs an administrator switch for new-profile
  registration (`PUT /assistant/api/admin/enrollment`). When it is closed, both
  code-less LAN enrollment and invitation redemption are refused.
- Code-less enrollment still requires a LAN origin; the tailnet classification
  from `31eba7b` is unchanged and re-verified.
- `scripts/invite.sh` issues an invitation from the Pi without exposing the
  admin password.

**Client**

- No hardcoded host anywhere: the address is empty on first launch and the
  placeholder is generic.
- Errors are mapped to actionable Polish messages (closed registration, wrong
  or expired code, rate limit, TLS, DNS, timeout, incompatible API).
- Existing paired devices keep working: the stored cookie is untouched, and the
  update keeps the same application id and signing key.

**Validation**

- 47 unit tests pass (was 40): invite namespace, schema guard, API version,
  rate-limit bucket, registration switch.
- Live E2E on the Pi, 22/22: invite onboarding, duplicate rejection, expired
  rejection, two isolated identities, cross-user read → 404, cookie persistence,
  pairing onto an existing profile, registration switch, brute-force 429,
  cleanup.
- LAN path verified from the real LAN client: `enrollment_allowed: true`,
  onboarding `200 via=lan`, `role=user`. From the tailnet the same request is
  refused.

## 2026-11-27 — Phase 8.1.1: physical-device hotfix

Reported after installing 0.1.0 on a Samsung device.

**P0 — insets and system navigation**

- One inset owner: the activity root applies `WindowInsets.safeDrawing`, and
  `Scaffold` runs with `contentWindowInsets = 0`. Per-screen `imePadding` /
  `navigationBarsPadding` were removed, which is what double-padded some
  screens and pushed the chat toolbar under the status bar.
- All primary controls are at least 48 dp: back, send, model chip, bottom-bar
  items, list actions and dialog dismissals.
- `BackHandler`: system back / gesture leaves the chat, then returns to Home,
  then exits — instead of closing the app from a conversation.

**P1 — model identity**

- System prompt now forbids self-identifying as a model or vendor and points to
  the routing metadata.
- The chat toolbar shows `alias → provider · model` from runtime metadata, and
  every assistant bubble is labelled `odpowiedział: provider · model`.
- When the answer text contains a vendor claim ("I am GPT-4", "jestem Claude"),
  the backend flags `identity_claim` and the client shows a notice that the
  claim is not authoritative.

**P1 — internal tool traffic**

- `role='tool'` / `kind='tool'` rows are excluded from conversation history,
  conversation export and the LLM context. Verified against the 12 rows that
  already existed in production.
- Tool-call JSON is stripped from visible content unless the user explicitly
  asked for JSON (`json` / fenced output).
- Task UUIDs are rewritten as „title” in both stored history and new answers.
- A tool that returns `ok:false` is no longer wrapped in `ok:true`; a success
  claim that contradicts a failed `create_task` is replaced with the real error,
  and other failures are appended as an honest line.
- New `tasks` field in the `done` event renders a card (title, status,
  „Odśwież”, „Anuluj”) instead of a raw identifier.

**P2 — polish**

- Secondary text contrast raised (`#5E656C` → `#7C858E`, muted `#8A9199` →
  `#A8B0B8`), composer fixed to 52 dp minimum with 4-line growth, message
  spacing 16 dp, assistant metadata 8 dp below the text.

- Version `0.1.1` (versionCode 2), same application id and debug signing key.
- Backend regressions: 40 unit tests pass (29 + 11 sanitizer tests).

## 2026-11-27 — Phase 8.1: native Android client

- Added `android/`: Kotlin 2.0.21 + Jetpack Compose (Material 3) client in the
  Obsidian visual language. Package `net.hydra.assistant`, minSdk 26, target 35.
- Screens: Connect (server + TLS + pairing), Home (status, Railway card, recent
  conversations), Conversations (search, delete), Chat (SSE streaming, model
  selector, stop), Settings (memory toggle, devices, pairing code, TLS).
- Device credential cookie persisted in an AES/GCM blob keyed by the Android
  Keystore; nothing sensitive in plain SharedPreferences.
- TLS options: system trust (tailnet), SHA-256 leaf pinning for the LAN
  self-signed certificate, or explicit no-verification mode for LAN only.
- Built `app-debug.apk` (17.3 MB) with Gradle 8.11.1 / JDK 17 / SDK 35.
- Verified the exact client flow against production: pairing code issue,
  device onboarding, `bootstrap` (6 aliases, 12 models), `devices`
  (`current_via: device`), conversation create, SSE `done` frame
  (`provider=groq`, `model=openai/gpt-oss-120b`, 350 tokens), device revocation.
  Test conversation and device removed afterwards.
- Not verified: install/runtime on a physical device — none was attached and no
  AVD exists on the build machine. Recorded as an open item, not a PASS.
- Fixed during the phase: an unanchored `data/` pattern in `.gitignore` silently
  excluded `android/.../assistant/data/` (Api.kt, Dto.kt, SecureStore.kt), so a
  fresh clone did not compile. Runtime paths are now anchored (`/data/` etc.).

## 2026-11-27 — Phase 8.0: onboarding security

- Onboarding origin is now classified by nginx from `$realip_remote_addr` and
  forwarded as `X-Hydra-Origin`; `proxy_set_header` overwrites any inbound value.
  Code-less onboarding stays LAN-only; the tailnet always needs a pairing code.
- API trusts `X-Hydra-Origin` / `X-Real-IP` only with a matching proxy token.
- Pairing codes are redeemed with a single `UPDATE ... RETURNING` (no double use).
- Onboarding/pairing rate limits are enforced; they were previously dead code.
- `HYDRA_PROXY_TOKEN` moved from the committed nginx config into `.env` + envsubst
  template and rotated.
- `api` builds use `network: host` (daemon resolver is unreliable on this host).
- 9 new security tests; 29 tests total pass in `hydra-api:local`.
- Live evidence: LAN → allowed, tailnet → refused, including forged
  `X-Forwarded-For` / `X-Real-IP` / `X-Hydra-Origin`.

## 2026-11-25 — Final deployment checkpoint (Tailscale, power)

- Installed Tailscale 1.104.7 on the Pi from the official **static** ARM64
  tarball (no pacman transaction, no partial upgrade) with a `tailscaled.service`
  unit enabled at boot. Node pending interactive authorization as `hydra`.
- Verified tailnet on ASUS: `galaz92@gmail.com`, MagicDNS suffix
  `taild490a1.ts.net`, MagicDNS enabled.
- Verified network independence: the Pi is on Wi-Fi `Martin Router King`
  (`wld0`, 192.168.68.68) and does not depend on the ASUS host.
- Verified all six containers run `unless-stopped`, Docker is enabled at boot,
  the nightly backup timer is enabled, and three encrypted backups exist.
- Temperatures at idle 38.6 °C (SoC) with no undervoltage lines in the journal.
- Railway credential preserved; zero authentication attempts spent (rate 0/100 h,
  0/1000 d) while PKP PLK activation is pending.
- Added the post-authorization procedure and power-swap runbook to
  `DEPLOYMENT.md`. No new application features.

## 2026-11-25 — Phase 5.3: Obsidian product experience (frontend only)

- Desktop shell: collapsible 288px sidebar with pinned and recent conversations,
  navigation, user identity and logout; state persisted in localStorage.
- Typography raised to 16px with 1.72 line height in messages; content column
  capped at 780px (840px on very wide screens) and centred.
- Composer: Enter sends on every layout, Shift+Enter inserts a newline, stop
  button during streaming, model selector under the composer.
- Messages render Markdown with code blocks; copy/regenerate remain per message
  and the actual provider/model is shown in muted type.
- Mobile: full-height `100dvh` shell, safe-area padding, dynamic viewport
  keyboard offset (`--kb`) and no horizontal overflow.
- Screenshots regenerated: desktop 1440 (home, chat, memory, tasks) and mobile
  390 (home, chat, memory) in `screenshots/`.
- The temporary `webapp/qa.html` used to obtain authenticated screenshots was
  deleted after capture; no QA login route exists on the server.
## 2026-11-25 — Phase 5.2: local semantic memory

- **Local embeddings** with `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
  via fastembed/ONNX (384 dims, Polish + English). No external embedding API.
  Stored as `jsonb` in the existing `memories` table; similarity is computed in
  the API process, so **PostgreSQL was not migrated and its image was not
  replaced** (no pgvector extension is available in `postgres:16-alpine`).
- **Hybrid retrieval**: FTS + cosine similarity + project + relevance, with FTS as
  a hard fallback when the model is unavailable. Bounded context is unchanged.
- **Benchmark** (real, on the Pi, `scripts/embed_bench.py`): 5/6 hit@1 and 6/6
  hit@3 versus 2/6 for keyword overlap; 20 ms/doc, 15 ms/query, +638 MB RSS.
- **Optional LLM extraction**: `llm_extract` preference (default **off**), one
  bounded call through the gateway, JSON validated, secrets rejected, max 4
  memories, heuristics still run when quotas are unavailable.
- **Incremental consolidation scheduler** inside the API process (no new service,
  no worker): every 30 min, per user with `auto_extract`, only rows updated since
  the last `memory_runs` checkpoint, bounded to 200 rows, no inference.
- **Auth investigation**: cookie is `HttpOnly; SameSite=lax; Max-Age=12h` and now
  `Secure` when served over HTTPS (X-Forwarded-Proto). Session reuse across new
  TCP connections verified. Login form guards a missing `#username` field, which
  is the likely cause of stale-PWA login failures; service-worker cache bumped to
  `v2` so old shells are evicted.
- Fixed `docker compose build` failing because build containers had no DNS:
  the image is built with `docker build --network=host -t hydra-api:local ./api`.

## 2026-11-25 — Phase 5.1: multi-user + local memory

- **Multi-user auth**: `users` table (uuid, username, argon2 hash, role
  admin/user, enabled). Sessions carry uid+role; `require_user` / `require_admin`
  enforced server-side. No public registration endpoint exists.
- **Owner isolation**: conversations, memories, tasks, preferences and per-user
  usage are all scoped by `owner_id` in SQL. Cross-user reads return 404.
  Existing Phase 5 data was adopted by the first admin (idempotent migration).
- **Per-user quota accounting**: `request_log.user_id` is now recorded by the
  gateway; a configurable `daily_request_cap` returns 429 with a clear payload.
- **Six memory categories** (episodic, semantic, behavioral, decision, project,
  procedural) with source refs, project, confidence, explicit/inferred origin,
  status, superseded_by and relevance.
- **Automatic extraction** runs after each non-temporary turn using deterministic
  heuristics (decisions, preferences, project statements, episodic result
  summaries). Secrets are rejected by regex. **No inference is spent** on
  extraction; an LLM extractor is intentionally not enabled.
- **Consolidation** endpoint: bounded scan, dedupes exact duplicates by
  superseding them (never silently overwriting), logs to `memory_runs`.
- **Corrections** create a new record and mark the old one `superseded`, keeping
  history instead of overwriting.
- **Temporary conversations** exclude extraction and can be created from the UI.
- **Context-used view** returns the exact memories injected into each response.
- UI: login with username, memory screen with category chips, summary, project
  list, add/edit/delete/export/consolidate, temporary-chat toggle, context button,
  and an admin users sheet (create, role, enable/disable, delete).
- Tests: `scripts/test-multiuser.sh` (26 checks) + Phase 4/5 regressions.

### Deferred with evidence (not done)

- **pgvector / local embeddings**: not enabled. The `postgres:16-alpine` image
  does not ship the `vector` extension, and adding it means replacing the
  database image (destructive migration) or loading ~250-500 MB of ONNX runtime
  on a Pi already at 4.2/7.9 GB. Retrieval therefore stays hybrid **FTS +
  category + project + recency + relevance**, which is a documented limitation,
  not a silent downgrade.
- Push notifications, n8n owner setup and Tailscale login remain blocked.

### Fixed in Phase 5.1

- `DELETE /memories/{id}` returned 200 for a foreign id (it deleted nothing but
  did not refuse). It now 404s after an ownership check.
- Regex with an inline `(?i)` flag crashed the API at import; split into two
  patterns plus a helper.

## 2026-11-25 — Phase 5: personal assistant + Obsidian PWA

- Added a persistent conversation engine: conversations, message history,
  auto-titles, search, pin, rename, archive, delete, Markdown export, and
  context-window management that sends only the recent turns plus a summary and
  relevant memories instead of the full transcript.
- Added the HYDRA Assistant layer with a bounded, validated tool loop
  (max 4 steps). Tool arguments are parsed server-side; nothing is executed as
  code. Available tools: create_task, list_tasks, get_task_status, pause/resume/
  cancel/retry_task, get_task_results, get_provider_status, get_available_quotas,
  search_memory, save_explicit_memory, list_workflows, run_approved_workflow
  (the latter deliberately refuses until n8n has an owner and a registered URL).
- Extended the task queue with title, priority, pause, cancel, schedule time and
  audit events. The worker skips paused/cancelled tasks and honours schedules.
- Added explicit long-term memory (Postgres full-text search, enable/disable,
  edit, delete) kept separate from conversation context.
- Built the Obsidian app (`/app/`): near-black monochrome surface, hairline
  borders, circular controls, animated wireframe sphere, bottom tab bar on
  mobile and a side rail on desktop. Screens: home, chat (streaming, markdown,
  copy, regenerate, stop), history, tasks, limits, memory, settings.
- Ships as a PWA: manifest, maskable icons, service worker that caches only the
  shell (API traffic is never cached), offline banner, install prompt, and PWA
  deep links (`/app/#tasks`).
- Added `scripts/test-assistant.sh` (22 checks) covering auth, shell assets,
  two-turn conversation with real inference, persistence, search, export, memory
  lifecycle, tool-driven task creation, and the full task lifecycle.

### Fixed in Phase 5

- nginx had no `/assistant/api/` location, so the SPA fallback answered JSON
  requests with HTML (405 on POST). Added a dedicated proxy block with buffering
  off for streaming.
- The bottom tab bar rendered above content because the flex order was not set;
  fixed with `order: 2` and horizontal overflow hardening.
- The search test asserted an exact count and broke across repeated runs; it now
  asserts presence.

## 2026-11-25 — Phase 4: maximum free capacity & account-aware routing

- Rewrote the cost policy to be **account-aware**: a non-zero catalog price no
  longer blocks a provably free account, and a "Free" label alone never permits
  chargeable inference. Unknown plan/billing/overage fails closed. Catalog prices
  are preserved, never rewritten.
- Activated **Groq** on the operator-verified Free plan: 4 general models, 2
  Whisper STT models and 3 safety classifiers, each with console-verified
  RPM/RPD/TPM/TPD. All four general models smoke-tested through the gateway.
- Expanded **Gemini** to `gemini-3.5-flash-lite` (500 RPD primary),
  `gemini-2.5-flash-lite` and `gemini-3.8-flash` (scarce, reserved).
- Confirmed **Cloudflare stays blocked**: the stored token is rejected (401/403)
  for the account and Workers AI endpoints, `/ai/usage` returns 404, and overage
  is billable — zero-cost operation cannot be enforced.
- Kept **Mistral** and **Cohere** blocked despite working keys (no free API /
  trial-only), and did not activate Cerebras or LLM7.
- New quota engine: per-model/per-provider/per-group counters, atomic
  reservations with rollback and token settlement, minute/day/month windows,
  background interactive reserve (`HYDRA_RESERVE_PCT`), model-level cooldown and
  provider cooldown only for provider-wide signals (401/402/403/429).
- Capability-aware routing: capabilities now include json, tools, stt and safety;
  safety/STT are excluded from alias routing but reachable by exact id.
- Workload priorities via `X-HYDRA-Priority` (background/normal/high/interactive);
  background requests are throttled by a configurable reserve.
- Capacity reporting separated into user-verified per-model sums, theoretical
  aggregate, unknown, STT seconds and neurons — the verified aggregate stays
  `null` because quota independence was intentionally not exhausted and proven.
- Dashboard: per-model quota matrix (RPM/RPD/TPM/TPD, remaining, reset, limits
  provenance) and a dedicated AMOLED **mobile control panel** with auto-refresh.
- n8n: two new inactive workflows (reusable inference, research pipeline with
  deterministic dedupe) alongside the existing three read-only monitors.
- Tests: 20 unit tests (account-aware policy, capacity honesty, quota math) and a
  23-check live acceptance suite (0 fail, 0 skip).

### Fixed in Phase 4

- Model-scoped failures (413/400/404/5xx) no longer put the whole provider into
  cooldown — only 401/402/403/429 do.
- `usage_counter.window` hit the PostgreSQL reserved word again; renamed to
  `window_kind` and the `ON CONFLICT` target was fixed as well.
- Added pruning of minute/day counter rows so the table cannot grow unbounded.

## 2026-11-25 — Phase 3: live provider activation

- Probed all six configured credentials without printing them. Authentication
  succeeded for Groq, OpenRouter, Gemini, Cloudflare (token), Mistral and Cohere.
- Activated **OpenRouter** (4 `:free` models, `usage.cost = 0` verified live),
  **Gemini** (`gemini-2.5-flash-lite`, free tier) and kept **Pollinations**.
  All six aliases now resolve: auto, code, reasoning, fast, long-context, vision.
- Added a **vision** path: `nvidia/nemotron-3.5-super-vl:free` passed a real
  32x32 image test (HTTP 200, cost 0).
- Blocked **Groq** as `FREE_UNVERIFIED`: its `/models` advertises non-zero prices
  while its rate headers look like the free tier — the key works, but free
  inference cannot be proven, so it stays out of routing with its real prices
  recorded (which keeps it blocked by construction).
- **Cloudflare** detected as missing `CLOUDFLARE_ACCOUNT_ID`; **Mistral** and
  **Cohere** remain `PAID_BLOCKED` per policy despite valid keys.
- Added capacity intelligence to `/v1/usage`: per-provider source
  (`provider-headers` / `derived` / `unknown`), daily and monthly estimates,
  aggregate computed from provider-level values only, plus 24 h and 30 d usage.
- New dashboard cards: aggregate daily/monthly capacity, 24h/30d usage, a
  capacity table, and auto-refresh extended to the Usage page.
- Added provider ops scripts (`probe_providers`, `inventory_models`,
  `smoke_models`, `evidence`, `vision_test`) that never print credentials.
- Versioned `scripts/acceptance.sh` (20 checks) with an explicit SKIP class for
  upstream free-tier throttling; 15 unit tests pass.

## 2026-11-25 — Phase 2: provider activation & quota intelligence

- Added a dedicated read-only `GET /v1/usage` with a scoped `HYDRA_USAGE_KEY`
  (cannot run inference) and an admin mirror at `GET /admin/api/quotas`.
- Added quota intelligence: provider/model totals, reset countdowns,
  availability, and explicit `provider` / `estimated` / `unknown` provenance with
  a confidence label. Missing values are never filled in.
- Added real quota-header parsing (`x-ratelimit-*`, `Retry-After`, duration, ISO
  and epoch reset formats) persisted to `quota_snapshot`, plus a
  `provider_cooldown_log` audit trail.
- Reclassified providers: Cerebras, Mistral and Cohere moved to `PAID_BLOCKED`
  per operator directive; Cohere added. Cloudflare now requires both a token and
  an account id. OpenRouter is restricted to `:free` model ids by policy.
- Marked the mock provider `synthetic`: excluded from alias routing, from
  `/v1/usage` and from real statistics behind `HYDRA_SYNTHETIC_ROUTING=false`.
  `request_log.synthetic` records provenance and the historical mock rows were
  backfilled.
- Revalidated Pollinations on 2026-11-25 (200, anonymous tier, 45 s spacing).
- Rewrote the nginx proxy to resolve the api container dynamically and added
  a self-signed TLS listener on 8443 (SAN: 192.168.68.68, omarchy.local).
- Responsive mobile layout for 360 px portrait (Galaxy S8): scrollable nav,
  single-column cards, horizontal table scroll, hidden low-value columns.
- Shipped, imported and left **inactive** three n8n workflows: provider monitor,
  quota manager and daily report; all read from `/v1/usage` only.
- Added 12 unit tests and a 17-check live acceptance script (all passing).

### Fixed in Phase 2

- `/admin/api/usage` 500 caused by a leftover reserved-word `ORDER BY ... window`.
- Container DNS failure from a dead `192.168.0.1` nameserver (host pinning plus
  explicit compose `dns:` entries).
- nginx 502 after api recreation (static upstream IP).
- litellm/n8n not restarting after a docker daemon restart.

## 2026-11-25

- Verified automatic startup after a real power cycle: systemd reached
  `multi-user.target` in 3.9 s, every container returned with `restarts=0`,
  `/health` was `ok` and the request ledger still held 13 rows.
- Documented the RTC/NTP clock-skew artifact that makes Docker print an inflated
  container uptime right after boot.
- Added a nightly encrypted backup timer (systemd) and disabled n8n template and
  telemetry fetches to stop DNS noise in its logs.
- Fixed `/admin/api/usage` returning 500: a leftover `ORDER BY ... window`
  survived the reserved-word rename and now uses `window_kind`. All eleven admin
  endpoints returned 200 in the post-reboot smoke test.

## 2026-11-24 — initial deployment

- Discovered the Pi at 192.168.68.68 (`omarchy.local`, Pi 5 rev 1.1, 8 GB).
- Established key-only SSH as `gonzo`; confirmed Pi 5 USB-C is power-only.
- Converted the machine to headless: `sddm` disabled, `multi-user.target`,
  `fstrim.timer` enabled, Docker group granted, Docker enabled at boot.
- Deployed the stack: PostgreSQL 16, HYDRA API (FastAPI), nginx + dashboard,
  mock provider, LiteLLM, and n8n behind an opt-in profile.
- Implemented the zero-cost policy engine, capability aliases, latency-ordered
  routing, failover, cooldowns, 429/402 recovery with `Retry after` parsing,
  response dedupe, token ledger and a persistent async queue.
- Built the dashboard with eleven operational views, argon2 session auth and
  masked provider credentials encrypted with Fernet.
- Verified provider evidence: Pollinations free anonymous tier works with no key;
  LLM7 is a paid aggregator and was blocked.
- Hardened the host: UFW LAN/tailnet only, SSH key-only, root login disabled.
- Added encrypted backup and verified a real restore into a throwaway database.
- Documented architecture, providers, deployment, security, tasks and tests.

### Fixed during the deployment

- `window` is a reserved word in PostgreSQL — quota column renamed to `window_kind`.
- PowerShell-written files carried a UTF-8 BOM that broke SQL and Python parsing —
  BOM stripped and the migration reader made BOM-tolerant.
- `docker compose pull` tried to fetch the locally built API image — pull list
  narrowed to registry images.
- Kernel exposes no memory cgroup controller, so `mem_limit` was removed rather
  than leaving silently-ignored limits in the compose file.

## 2026-11-25 22:16 — final post-reboot checkpoint

Power supply replaced with an independent unit. Full clean-boot verification:

- systemd: kernel 1.66 s + userspace 11.24 s, `multi-user.target`, uptime 89 s.
- `tailscaled` enabled/active, node `hydra` online, MagicDNS `hydra.taild490a1.ts.net`.
- Docker enabled; 6/6 containers running with `restarts=0` and `unless-stopped`.
- LAN: `/health` 200, `/app/` 200, TLS 8443 200.
- Tailnet (tested from ASUS): `/app/`, `app.js`, `sw.js` 200; `/assistant/api/bootstrap`
  401 anonymous; login + session 200; SSE `done` frame reported
  `provider=groq, model=openai/gpt-oss-120b, tokens=278`; `/v1/models`,
  `/dashboard/`, `/health` all 404 (not exposed).
- Data intact: users=4, conversations=18, messages=93, active memories=24,
  tasks=13, devices=18; embeddings present locally.
- No under-voltage entries in the journal; SoC 40 °C; RAM 4.1/7.9 GB; disk 49%.
- Backup timer enabled and active; 4 encrypted backups on disk.
- PKP PLK key preserved; state remains PENDING_ACTIVATION.
