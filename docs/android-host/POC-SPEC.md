# HYDRA Pocket — specyfikacja POC (do zatwierdzenia)

Wersja: 1.0 · Data: 2026-11-27 · Baza: `2c33ebe`, branch `experimental/android-host`
Wejście: `docs/android-host/ARCH-AUDIT.md` (Researcher) + `ARCH-REVIEW.md` (Verifier, werdykt
GO z warunkami, 8/11 potwierdzonych, 2 obalone, 1 nierozstrzygalne).
Właściciel specyfikacji: Product Partner. Implementacja: Builder. Weryfikacja: Verifier.

## 1. Cel i definicja sukcesu

Uruchomić istniejący backend HYDRA na fizycznym Androidzie bez roota — pierwsze urządzenie:
Samsung Galaxy S24 Ultra (12 GB, Android 14+); S8 opcjonalnie jako drugi, słabszy test — tak,
by ten sam APK klienta, dashboard i `/v1` działały bez zmian w kodzie aplikacji i serwera.

Sukces = POC zalicza wszystkie AC z sekcji 5 na fizycznym urządzeniu, a Verifier potwierdza
to niezależnie. Sam start usługi to nie sukces.

## 2. Architektura POC (wariant A2)

```
Android 14+ (bez roota)
├─ Termux
│  ├─ PostgreSQL 18.7 (natywnie, patch termuxowy)  127.0.0.1:5432
│  ├─ termux-services (runit)  → usługa "hydra"
│  └─ ~/.termux/boot/hydra     → termux-wake-lock + start usługi
└─ PRoot Debian 12 (proot-distro)
   ├─ Python 3.11 venv, wheels manylinux aarch64
   ├─ uvicorn app.main:app                         127.0.0.1:8000
   └─ nginx                                         8443 (TLS self-signed)
```

Świadomie poza POC: LiteLLM, n8n, mock provider, embeddingi, migracja danych produkcyjnych,
publiczna ekspozycja, backup, monitoring zewnętrzny.

## 3. Konfiguracja wymagana (korekta Verifiera — bez tego API nie wstanie)

| Zmienna | Wartość w POC | Dlaczego |
|---|---|---|
| `DATABASE_URL` | `postgresql://hydra:…@127.0.0.1:5432/hydra` | baza w Termux, nie w PRoot |
| `HYDRA_EXECUTION` | `direct` | LiteLLM nie istnieje |
| `HYDRA_ADMIN_PASSWORD` | losowe, spoza repo | na pustej bazie `auth.ensure_admin()` rzuca `RuntimeError` bez tego |
| `HYDRA_PROXY_TOKEN` | losowe, spoza repo | poprawne `X-Real-IP` i rate-limit za nginx; ta sama wartość w nginx i w API |
| `HYDRA_EMBED_ENABLED` | `false` | oszczędność ~300–450 MB w iteracji 1 |
| `HYDRA_HOST_PREFIX` | nieustawione | domyślne `/hostfs` daje puste metryki i panel pokazuje „-”, czyli zachowanie poprawne |
| `onnxruntime` | `==1.23.2` (jeśli embeddingi w ogóle) | `fastembed 0.9.1` na Pythonie 3.11/3.12 dopuszcza `>=1.17` poza 1.20.0, 1.24.0, 1.24.1, więc 1.32.0 też przejdzie; 1.23.2 to świadomy, konserwatywny pin, nie wymóg resolvera |

Sekrety trzymane w `~/.hydra/pocket.env` z `chmod 600`, poza repo, nie w logach.

## 4. Zakres pracy Buildera (Faza 0 — bez telefonu)

Builder dostarcza w worktree wyłącznie nowe pliki w `pocket/` i `docs/android-host/`:

| Plik | Zawartość |
|---|---|
| `pocket/install.sh` | idempotentna instalacja: pakiety Termux, `proot-distro install debian:12 --name hydra`, venv, `pip install --only-binary=:all:`, nginx w PRoot, cert self-signed |
| `pocket/start.sh` | weryfikacja env, czekanie na gotowy Postgres (startuje go usługa Termux, bo PG nie działa jako fake root), potem uvicorn i nginx; kończy się, gdy którykolwiek padnie (`wait -n`) |
| `pocket/healthcheck.sh` | `/healthz`, `pg_isready`, `nginx -t`, wersja schematu |
| `pocket/schema-check.sh` | `psql -v ON_ERROR_STOP=1 -f api/app/schema.sql`, zlicza błędy i zapisuje je do raportu |
| `pocket/service/run` | usługa runit wywołująca `proot-distro login hydra -- /opt/hydra/pocket/start.sh` |
| `pocket/boot.sh` | `termux-wake-lock` + start usługi, do `~/.termux/boot/` |
| `pocket/measure.sh` | pomiary: PSS (nie RSS) per proces i `dumpsys meminfo`, temperatura i poziom baterii, czas do `/healthz`, czas pierwszego embeddingu, 20× `/v1/chat/completions`, wpis do `POC-RESULTS.md` |
| `pocket/nginx/pocket.conf` | upstream `127.0.0.1:8000` zamiast `hydra_api`, port 8443, te same `location` co produkcja |
| `docs/android-host/POC-RUNBOOK.md` | kroki od zera do działającej usługi, z oczekiwanymi wynikami i punktami odcięcia |

Zasady:
- Zero zmian w `api/`, `android/`, `scripts/`, `nginx/`, `dashboard/` produkcji. Jeśli POC
  wymaga zmiany kodu, Builder zatrzymuje się i zgłasza — decyzja wraca do mnie.
- Skrypty muszą być idempotentne i mieć `set -euo pipefail`.
- Żadnych sekretów w repo, żadnych commitów.
- Weryfikowalne lokalnie przed telefonem: `bash -n` każdego skryptu, przegląd ścieżek,
  spójność konfiguracji nginx z produkcją (diff lokalizacji), brak odwołań do Dockera.

## 5. Kryteria akceptacji

Wszystkie obowiązkowe. Pomiar na S24 Ultra, dowód w `docs/android-host/POC-RESULTS.md`
(komenda + wynik + data), potem niezależne powtórzenie przez Verifiera.

| Id | Kryterium | Próg / dowód |
|---|---|---|
| AC1 | Termuxowy PostgreSQL 18.7 startuje | `pg_ctl start` < 15 min od `initdb`, potem `psql -c 'select version()'` |
| AC2 | Schemat HYDRA przyjmuje się na PG 18 | `psql -v ON_ERROR_STOP=1 -f schema.sql`: 0 błędów semantyki (poprawki kosmetyczne dozwolone tylko po mojej zgodzie) |
| AC3 | Wheels instalują się bez kompilacji | `pip install --only-binary=:all:` bez `gcc`/`rustc`; import `psycopg, cryptography, argon2, fastapi` |
| AC4 | API wstaje i `/healthz` = 200 | < 60 s od zakończenia startu usług; < 180 s liczony od znacznika czasu zapisanego przez `boot.sh` przy starcie telefonu (nie od startu skryptu pomiarowego) |
| AC5 | `/v1/models` zwraca 200 JSON | z klienta w LAN i z `127.0.0.1` |
| AC6 | `/v1/chat/completions` działa | 200, niepusty `content`; stream SSE kończy się ramką `done` |
| AC7 | Kontrakt asystenta | `GET /assistant/api/bootstrap` 200 z ciasteczkiem urządzenia; `POST /conversations` → `POST /conversations/{id}/messages` (SSE) → rozmowa w historii |
| AC8 | Onboarding kodem parowania | kod wygenerowany z panelu **lub przez admin API** (panel nie ma UI urządzeń — dopuszczalny `curl` z sesją admina); klient (`https://127.0.0.1:8443`, pin) paruje, dostaje ciasteczko urządzenia i trafia do profilu, który kod wygenerował (w POC: `admin`, bo innego profilu nie ma); dostęp do `/admin/api` nadal wymaga hasła, nie urządzenia |
| AC9 | Panel i SPA | `GET /` (dashboard) 200, `GET /app/` 200; logowanie admina hasłem z `HYDRA_ADMIN_PASSWORD` działa |
| AC10 | Pin TLS wymuszony | klient z pinem łączy się; klient bez pinu i bez `insecure` odrzuca certyfikat |
| AC11 | Brak ekspozycji | `ss -ltn` w Termux/PRoot: 5432 i 8000 tylko na `127.0.0.1`; z LAN dostępny wyłącznie 8443; brak publicznego adresu |
| AC12 | Trwałość po restarcie | restart telefonu → usługa wraca bez ręcznego logowania, rozmowa i ustawienia nadal w bazie |
| AC13 | 8 h bezczynności na zasilaniu | brak restartu, `/healthz` 200, temperatura SoC < 45 °C, spadek baterii < 5% |
| AC14 | Pamięć | szczyt PSS zestawu (postgres + python + nginx + proot) < 1,5 GB w pierwszej godzinie, próbki co 30 s |
| AC15 | Testy backendu | `cd api && python -m pytest tests -q -rs` w venv na urządzeniu: wszystkie zebrane testy przechodzą, pominięcia wypisane z powodem; brak założonego z góry baseline'u (liczba testów w repo jest większa niż 29) |
| AC16 | Produkcja nietknięta | `C:\AI\HYDRA`: HEAD `2c33ebe`, czyste drzewo; brak zmian w kodzie poza `pocket/` i `docs/android-host/` |

## 6. Punkty odcięcia (stop, nie brnij dalej)

1. PostgreSQL nie startuje w żadnym wariancie po 2 dniach pracy.
2. Schemat na PG 18 wymaga więcej niż kosmetycznych poprawek.
3. Android zabija Termux mimo wyłączonej optymalizacji baterii i wyłączenia „sleeping apps”.
4. Szczyt PSS > 1,7 GB albo OOM w pierwszej godzinie.
5. `/v1` wolniejsze niż 3× od Pi przy tym samym modelu (tylko orientacyjnie, inna sieć).
6. Temperatura > 45 °C lub oznaki degradacji baterii.

Po punkcie odcięcia: raport z dowodami, decyzja użytkownika, żadnego „próbuję dalej”.

## 7. Kolejność i własność

| Krok | Właściciel | Wynik |
|---|---|---|
| Faza 0: skrypty i runbook | Builder | `pocket/`, `POC-RUNBOOK.md`; bez telefonu |
| Faza 1: wykonanie na S24 Ultra | Builder + operator przy urządzeniu | `POC-RESULTS.md` z dowodami |
| Faza 2: niezależna weryfikacja | Verifier | `POC-VERDICT.md`, każde AC osobno |
| Faza 3: decyzja i commit | Product Partner | commit tylko po zaliczonych AC |

Faza 1 wymaga obecności urządzenia i Twojej zgody na instalację na tym konkretnym telefonie.
Na Samsungu z One UI 6+ przed instalacją trzeba wyłączyć Auto Blocker (blokuje ADB), odblokować
ekran przy podłączaniu kabla i włączyć „Ochronę baterii” na 85%.
Faza 0 startuje bez telefonu.

## 8. Czego ta specyfikacja nie obiecuje

- Że telefon utrzyma 24/7 — to hipoteza do obalenia w AC13.
- Że wydajność wystarczy do rozmów głosowych — poza POC.
- Że dane produkcyjne da się przenieść — poza POC, osobna decyzja.
- Że embeddingi się zmieszczą — wyłączone w iteracji 1, włączane tylko po pomiarze AC14.
