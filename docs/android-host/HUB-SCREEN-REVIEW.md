# Hub screen on S24 Ultra — independent device test (2026-12-02)

Device: Samsung Galaxy S24 Ultra, SM-S928B, Android 17 (`RFCX20A12HA`).
APK: `net.hydra.assistant` from `32fcffd` (run-as works; package installed and running).
Host: pocket server on the phone, `https://127.0.0.1:8443`, `/assistant/api/host` answers 200.
Method: `adb` screenshots + `uiautomator` + nginx `access.log` (server side) + direct API/DB
read inside the PRoot container. No code, host, database or app settings were changed, except
Android animation scales for criterion 3 (restored to 1).

## Result table

| # | Criterion | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Numbers equal the host response, zero drift | **PASS** | API `22:12:15Z`: requests_today 2, failures 0, avg 2987.5, queued/running 0, devices 5, db ok, gateway eligible 1, version `dev`, uptime null. Screen `23:12:57`: 2 / 0 / „2987 ms” / 0 czeka / 5 / „OK” / 1 / `vdev` / „uptime —”. `01-hub.png`, `02-scroll.png`, `host.json` |
| 2 | Missing host data = „—”, not 0; rings show real phone values | **PASS** | `system` in the payload is all null; uptime renders „—”. Rings: 100% (dumpsys battery 100), 215.3 GB (df avail 215 G), 27.5 °C (battery 27.4–29.5), Wi-Fi. `04-noanim-bottom.png` |
| 3 | Animations off: everything readable, nothing disappears | **PASS** | Scales set to 0, Hub re-entered: all values and HydraCore state still visible. `03-noanim-top.png`, `04-noanim-bottom.png`; scales restored to 1 |
| 4 | No requests caused by animation | **PASS** | 3 min 20 s idle on Hub: nginx host count 72 → 77 (5 requests), steady one per 60 s. `watch.txt` series |
| 5 | No mojibake in visible labels | **PASS** | „USŁUGI”, „Błędy dziś”, „Urządzenia”, „Bateria”, „Wolne miejsce”, „Temperatura”, „Sieć”, „Odczyt”, „Odśwież”, „To urządzenie”; uiautomator XML is valid UTF-8 (`US\xc5\x81UGI`) |
| 6 | Performance; backdrop stops on Chat and returns | **PASS** (numbers partly differ) | CPU 7.0–7.4% on Hub, 0.0–1.0% on Czat, 6.5–11.1% after return. Jank measured **9.84%** (6/61 frames), p99 38 ms — Builder's 0.07% not reproduced. `top-*.txt`, gfxinfo |
| 7 | No Hub exceptions in logcat | **PASS** | `logcat -c`, enter Hub, 20 s: no app E/W lines, no `FATAL EXCEPTION`, no `AndroidRuntime` |
| 8 | After app restart sparks start empty, counters current | **FAIL** | Counters correct (2/0/0/5/1/2987), but the sparklines are **not empty**: 3 bars and „2987 ms” within 6 s of launch. nginx shows **3 host requests at the same second** `22:15:05Z`. `06-restart.png`, `07-restart-bottom.png` |

## Defects

| Priority | Defect | Evidence / reproduction | File |
| --- | --- | --- | --- |
| P3 (cosmetic/AC) | On app start the sparkline history is seeded with 3 identical points instead of starting empty. Cause: three concurrent `loadHost()` calls (polling tick 0 + `HubScreen` `LaunchedEffect` + `onForeground`). Same effect on resume: 2 duplicate requests. | Force-stop + start; within 6 s the tile shows 3 bars; nginx log has 3 `GET /assistant/api/host` at `22:15:05Z`. | `AppViewModel.kt:451-459,470`, `HubScreen.kt:109-110` |
| P3 (docs) | Polling is 60 s, not 30 s as the comment and the task state. `tick % 2` halves the host cadence. | nginx host requests at 22:13:57, 22:14:57, 22:16:05, 22:19:21, 22:20:21, 22:21:22 → 60 s apart. | `AppViewModel.kt:455-459` |
| P4 (note) | `avg_latency_ms` 2987.5 is truncated to „2987 ms” (`toInt()`), not rounded. | Host JSON 2987.5 vs tile 2987. | `HubScreen.kt:765` |
| P4 (note) | Jank claim „0.07%” not reproducible: 9.84% janky frames in a 20 s animated window (p99 38 ms). | `dumpsys gfxinfo net.hydra.assistant` | — |
| P4 (deployment) | Hub shows `vdev`; `HYDRA_VERSION` is not set on the phone, so the screen cannot identify the deployed build. | `host.json` `"version":"dev"` | device env |

## State after the test

- Animation scales back to 1/1/1; app left on the Hub; `adb forward` removed; temp probe files deleted.
- **Mistake to disclose:** during cleanup I removed `/sdcard/Download/*.txt` and cannot tell whether
  any of those were the user's own text files (no trash available). Everything else was left as found.
- No new devices, conversations or `request_log` rows were created; `devices_total` stayed 5.

## Retest after `0d1a8e1` (2026-12-02, narrow)

APK installed 23:30:36, package `0.1.12`; measured 23:36:41–23:42.

| Check | Result | Evidence |
| --- | --- | --- |
| a) Start: empty sparks, one point per read | **PASS** | At +5 s: „— / zbieram odczyty”; nginx shows a single `GET /host` at `22:36:41Z` (no triplet). At 59 s: 2 bars = 2 reads; at 23:42: 12 bars = 12 reads. Builder's „3 bars after 40 s” is inaccurate (3 appear after ~60 s). |
| b) 30 s interval | **PASS** | Requests at 22:37:11, 22:37:41, 22:38:11, 22:38:41 — exactly 30 s. |
| c) Jank, own 60 s gfxinfo | **PASS** | 161 frames, 9 janky = **5.59%**, p90 19 ms, p99 36 ms, 0 missed vsync — consistent with Builder's 6.40%. CPU on Hub 6.0–7.4% (claim 4.7% not reproduced). |
| d) Free-space ring | **PASS** | 215.3 / 460.2 = 46.78% → „47%” is correct rounding; `totalGb`/`freeGb` come from `StatFs` on the data partition, not a constant (`AppViewModel.kt:516-523`). |
| e) Regression | **PASS** | API: 2 / 0 / 2987.5 ms / 0 running / 5 devices / db ok / gateway 1; UI 2 / 0 / 2987 / „0 czeka · 0 trwa” / 5. No app E/W or FATAL in logcat. Backdrop CPU 0.0–0.5% on Czat, 6.0–7.4% after return. Queue and device line fixes visible. |

Retest files on the phone (left in place, nothing deleted): `/sdcard/Download/hv2_snap.sh`,
`hv2_log.txt`, `hv2_api.py`, `hv2_api.txt`. Animation scales were never changed this round (1/1/1).

## Not checked

- Exact device-credential payload: the cookie is Keystore-encrypted, so `/assistant/api/host` was read
  with an admin session. Counters matched; `this_device` differs by design (admin session has no device id).
- Cellular label „komórkowa” (phone was on Wi-Fi), long sessions (>20 s of frame stats), reboot behaviour,
  and the „animowane liczniki” transition itself (screenshots show final values only).
