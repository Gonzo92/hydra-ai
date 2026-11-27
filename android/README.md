# HYDRA Android client

Native Kotlin + Jetpack Compose client for the HYDRA assistant running on the
Raspberry Pi. No WebView, no PWA wrapper, no second backend.

## Build

Requirements that were actually used:

- JDK 17 (`JAVA_HOME` pointing at a 17 release)
- Android SDK: `platforms/android-35`, `build-tools;35.0.1`
- Gradle 8.11.1 via the wrapper (generated in this directory)

```powershell
# one-time: point the build at the local SDK
"C:\path\to\Android\Sdk" | Out-File -Encoding ascii local.properties -Append
# or create local.properties with: sdk.dir=C\:\\Users\\<you>\\AppData\\Local\\Android\\Sdk

cd android
.\gradlew.bat assembleDebug
```

Artifact: `android/app/build/outputs/apk/debug/app-debug.apk`

Install on a device with `adb install -r app-debug.apk`.

## What the client talks to

All calls go to the existing HYDRA API (`/assistant/api/*`). Nothing else.

| Screen | Endpoints |
| --- | --- |
| Connect | `GET /onboarding/status`, `POST /onboarding` |
| Home | `GET /bootstrap`, `GET /briefing`, `GET /skills/railway/departures` |
| Conversations | `GET/POST /conversations`, `GET/PATCH/DELETE /conversations/{id}` |
| Chat | `POST /conversations/{id}/messages` (SSE) |
| Settings | `GET /preferences`, `PUT /preferences`, `GET /devices`, `POST /devices/pair-code`, `DELETE /devices/{id}` |

## Identity and storage

- The server sets the `hydra_device` cookie (HttpOnly). The client persists it in
  an AES/GCM blob encrypted with a hardware-backed Android Keystore key.
- No token is stored in plain SharedPreferences, no fingerprinting, no device ID
  sent to the server.
- "Wyloguj to urządzenie" only drops the local token; revoke the device on the
  server from Settings to invalidate it server-side.

## TLS

| Situation | Behavior |
| --- | --- |
| Tailscale HTTPS (`https://hydra.taild490a1.ts.net`) | normal system trust |
| LAN TLS with the self-signed cert | paste the SHA-256 fingerprint in Settings (pins the leaf) |
| Plain HTTP LAN (`http://192.168.68.68:8080`) | allowed; cleartext is enabled in `network_security_config.xml` |
| "Bez weryfikacji TLS" | accepts anything; the UI marks it as LAN-only and unsafe |

## Status — what is and is not verified

Verified:

- Debug build compiles and produces an APK (0.1.1, versionCode 2).
- The exact API flow the client uses was replayed against the live Pi:
  admin login, pairing-code issue, device onboarding, `bootstrap` (6 aliases,
  12 models), `devices` (`current_via: device`), conversation create, SSE
  streaming (`done` frame: `provider=groq`, `model=openai/gpt-oss-120b`), and
  device revocation. The test conversation and device were removed afterwards.
- Operator reported that 0.1.0 installed and paired on a Samsung device and
  showed existing history.

**Not verified in this environment:** the 0.1.1 build on hardware. Fixes for
insets, back navigation, model identity and tool-call rendering are code-level
changes validated only by compilation and by the backend tests that cover the
sanitizer. Do not treat 0.1.1 as device-tested until the operator confirms.
