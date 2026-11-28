# PHASE0-REVIEW — HYDRA Pocket (skrypty instalacji i uruchomienia, bez telefonu)

| Pole | Wartość |
| --- | --- |
| Recenzowane pliki | `pocket/install.sh`, `start.sh`, `healthcheck.sh`, `schema-check.sh`, `measure.sh`, `boot.sh`, `service/run`, `nginx/pocket.conf`, `pocket.env.example`, `docs/android-host/POC-RUNBOOK.md` |
| Specyfikacja | `docs/android-host/POC-SPEC.md` (16 AC) |
| Repozytorium | `C:\AI\HYDRA-POCKET`, HEAD `2c33ebe`, `git status`: tylko `?? docs/android-host/`, `?? pocket/` |
| Produkcja (odczyt) | `C:\AI\HYDRA`, HEAD `2c33ebe`, czyste drzewo |
| Data review | 2026-11-27 |
| Metoda | przegląd linia po linii, `bash -n`, porównanie z produkcją, weryfikacja źródeł zewnętrznych (README proot-distro, termux-services, PyPI, Docker Hub) |
| Zmiany | wyłącznie ten plik; brak commitów, brak zmian w skryptach i kodzie |

**Werdykt: GO z warunkami.** Architektura skryptów jest poprawna i spójna z produkcją, ale Faza 0 nie jest gotowa do przekazania w Fazę 1: 6 defektów blokujących uniemożliwia zebranie dowodów AC4, AC8, AC12, AC13 i AC15, a trzy skrypty raportują wyniki mylnie (licznik błędów schematu, pomiar zimnego startu, podwójne liczenie RSS). Wszystkie poprawki są lokalne i wykonalne bez telefonu.

## 0. Tabela werdyktów (12 punktów zlecenia)

| # | Punkt | Werdykt |
| --- | --- | --- |
| 1 | Składnia proot-distro (`install --name`, `login --bind`, rootfs) | POTWIERDZONE |
| 2 | runit / termux-services / `service/run` / `boot.sh` | POTWIERDZONE z poprawkami (SVDIR, duplikat runsvdir) |
| 3 | `start.sh`: kolejność, PG jako fake root, `wait -n`, trap | POTWIERDZONE z uwagami |
| 4 | `nginx/pocket.conf` vs produkcja | POTWIERDZONE (9/9 location, 4/4 nagłówki; geo −1 linia) |
| 5 | `install.sh`: idempotencja, sekrety, wheels, dashboard | POTWIERDZONE z defektami (sekrety w argv) |
| 6 | `pocket.env.example` vs `config.py`; wymagalność sekretów; Fernet | POTWIERDZONE (z korektą: SESSION_SECRET nie jest wymagany) |
| 7 | `measure.sh` / `healthcheck.sh` vs AC | OBALONE częściowo (AC4, AC13, licznik błędów) |
| 8 | POC-RUNBOOK kompletność | OBALONE częściowo (AC8, restart shell, Termux:API, AC6/7/10/11) |
| 9 | Bezpieczeństwo | POTWIERDZONE z uwagą (bind całego `~/.hydra` rw) |
| 10 | Ograniczenia misji (brak zmian, brak commitów, prod clean) | POTWIERDZONE |
| 11 | AC nieosiągalne lub sprzeczne ze skryptami | OBALONE częściowo (AC4, AC8, AC13, AC15) |
| 12 | Pozorne sprawdzenia / twierdzenia Buildera | OBALONE częściowo (licznik błędów schematu = zawsze 0) |

Bilans: 8 potwierdzonych (w tym 3 z poprawkami), 4 obalone częściowo, 0 całkowicie obalonych.

## 1. Defekty

Legenda priorytetu: **blokujący** = uniemożliwia zaliczenie AC lub poprawny przebieg Fazy 1; **ważny** = ryzyko błędu, kosztu lub bezpieczeństwa; **kosmetyczny** = porządkowy.

| # | Priorytet | Defekt | Dowód | Poprawka |
| --- | --- | --- | --- | --- |
| B1 | blokujący | AC8: nie istnieje ścieżka wygenerowania **pierwszego** kodu parowania. Runbook każe wejść w dashboard do sekcji „urządzenia”, której nie ma. | `dashboard/app.js` i `index.html` nie zawierają „device/pair”; endpoint `POST /assistant/api/devices/pair-code` (`api/app/assistant.py:2628`) wymaga `require_user`, czyli sesji admina albo już sparowanego urządzenia; `POC-RUNBOOK.md:269–272` | Opisać w runbooku: logowanie `POST /admin/api/login`, zapis cookies, potem `POST /assistant/api/devices/pair-code` z ciasteczkiem sesji; albo zmienić AC8 (decyzja Product Partnera) |
| B2 | blokujący | AC15 niewykonalne: `pytest` nie jest nigdzie instalowany i runbook nie ma kroku testów. | `api/requirements.txt` bez pytest; `install.sh:147–165` instaluje tylko runtime; brak „pytest” w runbooku (`grep` = 0) | Dodać `pip install pytest` (i ewentualne pluginy) w provisioningu oraz krok `pytest api/tests` z zapisem wyniku |
| B3 | blokujący | AC4 nie da się zmierzyć: `--cold-start` liczy czas od uruchomienia skryptu, nie od startu usługi/bootu; przy działającym Termux:Boot zwróci 0 s. | `measure.sh:106–123` (zwraca 0, gdy `/healthz` już odpowiada), `:233–243`; brak odczytu `/proc/uptime` lub znacznika startu usługi | Zapisać timestamp startu w `start.sh` i czas bootu (`getprop ro.runtime.firstboot` lub `/proc/uptime`), liczyć różnicę; przy już działającej usłudze raportować `already_up`, nie 0 |
| B4 | blokujący | AC13 niekompletne: brak pomiaru poziomu baterii („spadek < 5%”) i brak licznika restartów usługi. | `measure.sh:125–144` mierzy tylko temperaturę; brak `dumpsys battery`; podsumowanie `:309–318` nie liczy przerw w `/healthz` ani restartów procesu | Dodać `dumpsys battery \| grep level` na starcie i końcu, liczyć próbki z `healthz != 200` i zmiany PID/uptime |
| B5 | blokujący | Brak kroków dowodowych dla AC5 (LAN), AC6 (streaming), AC7 (kontrakt asystenta), AC10 (odmowa bez pinu), AC11 (`ss`/porty). Runbook pokrywa tylko `/v1/models` z loopbacku. | `POC-RUNBOOK.md` sekcje 7–11; brak `curl` SSE, brak testu negatywnego TLS, brak sprawdzenia portów w całym `pocket/` (`ss`/`netstat` = 0 trafień) | Dodać po jednej komendzie na AC z oczekiwanym wynikiem (SSE: `... -N`, asystent: bootstrap→conversation→message, TLS: klient bez pinu, porty: `cat /proc/net/tcp` lub `pkg install iproute2` + `ss -ltn`) |
| B6 | blokujący | `boot.sh` nie eksportuje `SVDIR` i uruchamia `runsvdir` poza `service-daemon`; po otwarciu Termuxa profil startuje drugi `runsvdir` → dwa supervisory tej samej usługi. | `boot.sh:25–34`; `termux-services/start-services.sh` eksportuje `SVDIR=$PREFIX/var/service` i woła `service-daemon start`; `service-daemon` pilnuje tylko własnego PIDFILE | W `boot.sh`: `export SVDIR="$TERMUX_PREFIX/var/service"` i `service-daemon start` zamiast ręcznego `runsvdir`; dopiero potem `sv up` |
| W1 | ważny | Bind montuje całe `~/.hydra` (z `pgdata/`) rw do kontenera, mimo komentarza „read-only-ish”. API może czytać i pisać dane PostgreSQL oraz sekrety. | `pocket/service/run:77`; `start.sh:10–13` używa tego samego bindu na logi | Bindować tylko `pocket.env` i `logs/`, nie cały katalog z `pgdata` |
| W2 | ważny | Sekrety trafiają do **argumentów** `sed` podczas instalacji, wbrew komentarzowi „never passed on a command line”. | `install.sh:103–108` oraz `:202`; komentarz `:192–193` | Renderować env/nginx przez `python3`/`awk` czytające sekret z pliku lub przez `perl -pe` z env, nie przez argv |
| W3 | ważny | Licznik błędów schematu zawsze wynosi 0: regex nie pasuje do formatu psql. | `schema-check.sh:39,47` — `^(ERROR\|FATAL\|PANIC):`, a psql drukuje `psql:plik:linia: ERROR:`; symulacja: `grep -c` → 0 | Użyć `grep -cE 'ERROR:\|FATAL:\|PANIC:'` (bez `^`) albo parsować `PRIMARY_RC` i log |
| W4 | ważny | RSS liczony jako suma RSS procesów — pamięć współdzielona liczona wielokrotnie, wynik zawyżony; próg 1,5 GB może fałszywie Fail. | `measure.sh:277–282` | Użyć PSS (`/proc/*/smaps_rollup`) albo odjąć shared; udokumentować metodę w nagłówku tabeli |
| W5 | ważny | `measure.sh` domyślnie wysyła 20 realnych żądań `/v1/chat/completions`; przy błędnej konfiguracji dostawcy to koszt, a wynik (tylko HTTP 200) nie dowodzi AC6 (treść/SSE). | `measure.sh:198–216`; misja „zero kosztów”; AC6 wymaga niepustego `content` i ramki `done` | Domyślnie `--skip-chat`; osobny test AC6 ze streamingiem i walidacją treści |
| W6 | ważny | Po `pkg install termux-services` trzeba zrestartować shell; runbook każe od razu `sv up`, co w starej sesji kończy się „runsv not running”. | `POC-RUNBOOK.md:203–207`; README termux-services: „Restart your shell so that the service-daemon is started” | Dodać krok restartu sesji / `service-daemon start` przed `sv up` |
| W7 | ważny | Brak w wymaganiach aplikacji **Termux:API** (APK); `termux-wake-lock` nie zadziała, więc AC12/AC13 są zagrożone. | `POC-RUNBOOK.md` sekcja 1 (tylko Termux i Termux:Boot); `boot.sh:17–21` | Dodać instalację Termux:API z F-Droid i sprawdzenie `termux-wake-lock` |
| W8 | ważny | Usługa runit powstaje w `install.sh` przed `initdb`; runsvdir może ją od razu uruchomić i wpędzić w pętlę restartów do czasu utworzenia bazy. | `install.sh:211–214` vs `POC-RUNBOOK.md:116–179` | Tworzyć `down` w katalogu usługi i usuwać go po initdb, albo jawnie `sv down` do czasu gotowości bazy |
| W9 | ważny | AC3 nie ma dowodu: brak kroku importu `psycopg, cryptography, argon2, fastapi` po `pip install`. | `install.sh:157–165`; runbook sekcja 3 bez importu | Dodać jedną komendę importu i zapis jej wyniku |
| W10 | ważny | AC15 ma baseline „29 passed”, a w repo jest 71 funkcji testowych. | `POC-SPEC.md:92`; `grep '^def test_'` w `api/tests` = 71 | Ustalić baseline na Pi dla tego commita; do tego czasu AC15 jest niemierzalne |
| W11 | ważny | Geo w `pocket.conf` nie jest równoważne produkcji: brak `172.18.0.0/16 unknown`. | `nginx/templates/default.conf.template` geo vs `pocket/nginx/pocket.conf:18–26` | Dodać wpis (na telefonie nieszkodliwy, ale wtedy „równoważne” będzie prawdą) |
| K1 | kosmetyczny | `install.sh` robi `nginx -t` w provisioningu **przed** wrenderowaniem właściwej strony — test przechodzi trywialnie. | `install.sh:183–184` vs `:199–220` | Usunąć pierwszy `nginx -t` albo przenieść po renderze |
| K2 | kosmetyczny | `PD_RUNTIME_DIR` nie jest udokumentowaną zmienną proot-distro; działa tylko domyślna ścieżka. | `install.sh:19`; README proot-distro nie wymienia tej zmiennej | Zostawić domyślną ścieżkę lub opisać jako własne nadpisanie |
| K3 | kosmetyczny | `trap cleanup EXIT` jest ustawiany **po** starcie uvicorna; przy błędzie `nginx -t` API żyje do 10 s dłużej (ratuje je `--kill-on-exit` proota). | `start.sh:113–128` | Ustawić trap przed startem procesów |
| K4 | kosmetyczny | Runbook każe wkleić „odcisk SHA-256” z `openssl`, ale klient normalizuje tylko `sha256/`, spacje i wielkość liter — wklejenie całej linii „SHA256 Fingerprint=…” nie zadziała. | `Api.kt:512–516`; `POC-RUNBOOK.md:259–265` | Napisać „wklej tylko część hex po znaku `=`” |
| K5 | kosmetyczny | `adb push` katalogu do istniejącego katalogu może zagnieździć `HYDRA-POCKET/HYDRA-POCKET`; runbook tego nie zabezpiecza. | `POC-RUNBOOK.md:47–56` | Dodać `rm -rf` przed push albo sprawdzenie ścieżki |

## 2. Ustalenia szczegółowe

### 2.1 proot-distro (punkt 1) — POTWIERDZONE

- `proot-distro install debian:12 --name hydra`: `install` przyjmuje `-n/--name` (`README` proot-distro, tabela opcji); `--name` po pozycyjnym obrazie jest akceptowane przez argparse. Tag `debian:12` istnieje w Docker Hub (sprawdzone API, `last_updated` 2026-11-24).
- `login --bind SRC[:DST]` istnieje i przyjmuje format `host:guest`; kolejność `login [OPTIONS] CONTAINER -- CMD` w `service/run:76–78` jest poprawna (`README`: `proot-distro login [OPTIONS] CONTAINER [-- COMMAND ...]`).
- Rootfs: nowy layout `containers/<name>/rootfs`, legacy `installed-rootfs/<name>` — `install.sh:47–59` sprawdza oba. Poprawnie.
- Brakujący katalog gościa dla bindu (`/run/hydra-secrets`): PRoot tworzy brakujący punkt montowania (dokumentacja PRoot: „When a host path is bound to a nonexistent guest path, PRoot tries to create this latter”), więc to nie jest blokujące; warto potwierdzić na S8.
- `PD_RUNTIME_DIR` (K2) nie jest standardem, ale domyślna ścieżka `$PREFIX/var/lib/proot-distro` jest właściwa.

### 2.2 runit / termux-services (punkt 2) — POTWIERDZONE z poprawkami

- `service/run` ma poprawny shebang Termux, `set -euo pipefail`, nie forkuje — `exec proot-distro login` na końcu (`:76`). To poprawne dla runita.
- Brak pliku `down` w katalogu usługi (`install.sh:212–214`) oznacza autostart przy starcie runsvdir — dobre dla AC12, ale patrz B6/W8.
- `boot.sh` używa `runsvdir -P` (sesje dla runsv — poprawne), ale **nie eksportuje `SVDIR`**; `sv` bez `SVDIR` nie znajdzie `$PREFIX/var/service`, a ręczny `runsvdir` nie jest znany `service-daemon` (B6).
- `sv up hydra` w runbooku zadziała tylko w sesji po restarcie shella (W6).

### 2.3 start.sh (punkt 3) — POTWIERDZONE z uwagami

- PostgreSQL startuje w `service/run` (Termux, prawdziwy użytkownik), a nie w `start.sh`; to **świadome odstępstwo od POC-SPEC:54**, udokumentowane w runbooku (`:217–221`). Wymaga decyzji Product Partnera, ale jest technicznie poprawne: PG odmawia startu jako root, a PRoot raportuje uid 0. `start.sh:70–80` poprawnie rozróżnia „nie root” od „fake root”.
- `wait -n "$API_PID" "$NGINX_PID"` (`:132`) jest poprawne na bash 5.2 z Debian 12; `cleanup` + `trap EXIT` poprawnie ubija oba procesy.
- `nginx -t` przed startem (`:113`) jest realnym sprawdzeniem (poza K1 w install.sh).
- `DATABASE_URL` z `pocket.env.example` (`postgresql://hydra:…@127.0.0.1:5432/hydra`) zgadza się z bazą i rolą z runbooka (`CREATE ROLE hydra`, `createdb … -O hydra hydra`).
- API startuje z `/opt/hydra/api` i venv `/opt/hydra-venv` (istnieją po `install.sh`); `cd "$HYDRA_ROOT/api"` + `app.main:app` poprawne.
- Uvicorn dostaje `--proxy-headers`; nginx łączy się z loopbacku, więc domyślne `forwarded-allow-ips=127.0.0.1` wystarcza.
- Uwaga: trap `cleanup` ustawiany po starcie (K3); brak oczekiwania na `/healthz` przed nginx (świadome, 502 do 60 s — zgodne z runbookiem).

### 2.4 nginx/pocket.conf (punkt 4) — POTWIERDZONE

- 9/9 location zgodnych z produkcją: `/app/`, `/app/sw.js`, `/healthz`, `/assistant/api/`, `/admin/api/`, `/v1/`, `/health`, `~* \.(css|js)$`, `/`. Nagłówki bezpieczeństwa 4/4 identyczne (`pocket.conf:51–54` vs `nginx/hydra-locations.conf:1–4`).
- `geo` jest przeniesione z produkcji, z jedną różnicą: brak `172.18.0.0/16 unknown` (W11). `set_real_ip_from`/`real_ip_header` są takie same jak w produkcji (`default.conf.template:4–7`).
- `listen 8443 ssl http2;` jest poprawne dla nginx 1.22 z Debian 12 (`http2` jako parametr `listen`); dopiero nginx ≥1.25 preferuje osobną dyrektywę, ale nie jest to błąd.
- Token: `install.sh` renderuje `__HYDRA_PROXY_TOKEN__` z pliku env (`:196–205`); ponowny install nadpisuje plik z tym samym tokenem (env nie jest nadpisywany). `chmod 600` na pliku konfiguracji jest bezpieczny — nginx czyta go jako ten sam użytkownik. API i nginx dostają tę samą wartość z jednego pliku.
- `rm -f sites-enabled/default` (`:206`) jest bezpieczne: usuwa domyślną stronę Debiana, zostawia tylko `pocket.conf`.

### 2.5 install.sh (punkt 5) — POTWIERDZONE z defektami

- Idempotencja: env tworzony raz i nie nadpisywany (`:84–88`); certyfikat tylko gdy brak (`:169`; brak sprawdzenia klucza — W/K); `rsync --delete` odświeża `/opt/hydra`; `pip install` powtarzalny; usługa i site linkowane `-sfn`.
- `--only-binary=:all:` jest użyte poprawnie; po `requirements.txt` dochodzi `onnxruntime==1.23.2` (`:158–165`).
- Dashboard i webapp kopiowane do `/usr/share/nginx/{html,webapp}` (`:178–181`) — zgodne z wolumenami produkcji.
- Sekrety: env 600, katalog 700, brak wartości w logach — ale **są w argv `sed`** (W2), co przeczy komentarzowi w `:192–193`.
- Kolejność: `pkg install` → env → rsync → provisioning → site → usługa (W8: usługa przed initdb).
- Brak weryfikacji importów (W9); brak `pytest` (B2).
- Poza tym brak kroku, bez którego usługa nie wstanie: `initdb`/rola/baza są w runbooku (sekcja 4), nie w skrypcie — zgodne z podziałem pracy.

### 2.6 env vs config.py (punkt 6) — POTWIERDZONE z korektą

- `api/app/config.py:34–52` czyta: `DATABASE_URL`, `HYDRA_API_KEY`, `HYDRA_USAGE_KEY`, `HYDRA_SECRET_KEY`, `HYDRA_SESSION_SECRET`, `HYDRA_ADMIN_PASSWORD`, `HYDRA_STRICT_ZERO_COST`, `HYDRA_ALLOW_RESTRICTED_TERMS`, `HYDRA_DEDUPE_WINDOW`, `HYDRA_REGISTRY`, `HYDRA_HOST_PREFIX`, `HYDRA_REQUEST_TIMEOUT`, `HYDRA_MAX_ATTEMPTS`. `pocket.env.example` pokrywa wszystkie potrzebne; `LITELLM_*` są w `config.py`, ale w trybie `direct` nieużywane (env przykład to komentuje).
- **HYDRA_API_KEY jest wymagany** dla `/v1/*` (`auth.py:143` → 503 bez klucza). **HYDRA_SECRET_KEY jest wymagany** przy dodawaniu klucza dostawcy (`crypto.py:23,29` → RuntimeError; `Fernet` waliduje klucz przy imporcie). **HYDRA_SESSION_SECRET nie jest ściśle wymagany** — kod ma fallback `"insecure-dev"` (`auth.py:18`), więc env przykład opisuje go zbyt mocno jako wymagany; bezpieczniej zostawić wygenerowany.
- Fernet: `openssl rand -base64 32 | tr '+/' '-_' | tr -d '\r\n'` daje 44-znakowy urlsafe base64 z 32 bajtami — poprawny klucz `Fernet` (`crypto.py:10–14`).
- `SECRETS_DIR` 700 i plik 600 są spójne z AC „sekrety poza repo”.

### 2.7 measure.sh / healthcheck.sh (punkt 7) — OBALONE częściowo

- `healthcheck.sh` robi 4 realne sprawdzenia (pg_isready, `/healthz`, `nginx -t`, liczba tabel = 30). Nie zmyśla: brak curl/psql daje `[FAIL]`.
- `schema-check.sh` **źle liczy błędy** (W3): przy niepowodzeniu raportuje `error_count: 0`, mimo że `PRIMARY_RC != 0` i skrypt kończy się błędem. To pozorne sprawdzenie licznika; próg „> 3 błędy semantyki” jest przez to nieużywalny.
- `measure.sh` mierzy RSS, dumpsys, temperaturę, `/healthz`, 20 requestów, pierwszy embedding i dopisuje tabelę do `POC-RESULTS.md` — wynik trafia do pliku w formacie tabeli (`:262–318`). Brak: baterii %, restartów (B4), poprawnego cold-startu (B3), PSS zamiast RSS (W4), walidacji treści/SSE (W5). Nie zmyśla: brak danych → `n/a`.
- Model `hydra-auto` użyty w measure jest prawidłowym aliasem (`api/app/main.py:452`).

### 2.8 POC-RUNBOOK (punkt 8) — OBALONE częściowo

Kroki są dobre od zera do startu, ale brakuje:
1. Ścieżki pierwszego kodu parowania (B1) — dashboard nie ma UI urządzeń.
2. Restartu shella / `service-daemon start` po `pkg install termux-services` (W6).
3. Termux:API (APK) dla `termux-wake-lock` (W7).
4. Komend dla AC5 (LAN), AC6 (SSE), AC7 (asystent), AC10 (odmowa bez pinu), AC11 (porty) (B5).
5. `pytest` i baseline’u AC15 (B2/W10).
6. Pomiaru baterii i restartów (B4) oraz poprawnego cold-startu (B3).
7. Uwagi o formacie pinu (K4) i o `adb push` (K5).

Runbook **nie obiecuje** rzeczy, których skrypty nie robią poza AC8 (B1) i pomiarami (B3/B4) — reszta to brakujące kroki, nie kłamstwa.

### 2.9 Bezpieczeństwo (punkt 9) — POTWIERDZONE z uwagą

- Brak sekretów w repo: skan `pocket/`, `pocket/nginx/`, `pocket/service/`, `docs/android-host/` znajduje tylko `CHANGE_ME_*` i wzorce w komentarzach.
- Uprawnienia: `~/.hydra` 700, `pocket.env` 600, klucz TLS 600, site config 600.
- Sieć: PG `listen_addresses='127.0.0.1'` (runbook), API `127.0.0.1:8000`, nginx `0.0.0.0:8443` — jedyny port LAN, zgodnie z AC11. Brak publicznej ekspozycji.
- Uwaga W1: bind całego `~/.hydra` (z `pgdata/`) rw do kontenera; komentarz „read-only-ish” wprowadza w błąd.
- Uwaga W2: sekrety w argv `sed` w trakcie instalacji.
- `initdb --auth-local=trust` (runbook) jest akceptowalne dla lokalnego POC, ale warto to nazwać świadomą decyzją.

### 2.10 Ograniczenia misji (punkt 10) — POTWIERDZONE

- `C:\AI\HYDRA`: HEAD `2c33ebe`, `git status --porcelain` puste.
- `C:\AI\HYDRA-POCKET`: HEAD `2c33ebe`, tylko `?? docs/android-host/` i `?? pocket/`; brak zmian w `api/`, `android/`, `scripts/`, `nginx/`, `dashboard/`; brak commitów.
- W skryptach brak odwołań do Dockera (grep = 0).

### 2.11 AC a skrypty (punkt 11) — OBALONE częściowo

| AC | Pokrycie przez skrypty/runbook | Werdykt |
| --- | --- | --- |
| AC1 | runbook 4.3 (initdb, start, weryfikacja) | OK |
| AC2 | `schema-check.sh` (ale licznik błędów W3) | częściowo |
| AC3 | `pip --only-binary` w install; brak importu (W9) | częściowo |
| AC4 | `measure.sh --cold-start` — błędny pomiar (B3) | **nieosiągalne** |
| AC5 | tylko `/v1/models` z loopbacku; brak LAN (B5) | częściowo |
| AC6 | brak testu SSE/treści (B5, W5) | **brak kroku** |
| AC7 | brak kroków asystenta (B5) | **brak kroku** |
| AC8 | dashboard bez UI parowania (B1) | **nieosiągalne** |
| AC9 | runbook 8 (dashboard/login) | częściowo |
| AC10 | tylko „użyj pinu”; brak testu negatywnego (B5) | częściowo |
| AC11 | brak sprawdzenia portów (B5) | **brak kroku** |
| AC12 | `boot.sh` + runbook 9; ryzyko duplikatu runsvdir (B6); brak sprawdzenia danych | częściowo |
| AC13 | brak baterii % i restartów (B4) | **nieosiągalne** |
| AC14 | `measure.sh` (RSS zawyżony, W4) | częściowo |
| AC15 | brak pytest i baseline (B2, W10) | **nieosiągalne** |
| AC16 | zweryfikowane (sekcja 2.10) | OK |

Dodatkowo: AC4 jest sprzeczne z własnym progiem „<60 s od zakończenia startu usług”, bo `db.wait_ready` (30 × 2 s) potrafi zjeść cały budżet; AC15 ma baseline 29, którego nie da się odnieść do 71 funkcji testowych.

### 2.12 Pozorne sprawdzenia i twierdzenia (punkt 12) — OBALONE częściowo

- **Pozorne:** licznik `ERRORS` w `schema-check.sh` (W3); `nginx -t` w provisioning przed renderem (K1); `--cold-start` zwracający 0 s (B3).
- **Twierdzenia Buildera sprawdzone:** `bash -n` 7/7 — potwierdzone (bash 5.2.26, exit 0 dla wszystkich plików); „location i nagłówki 9/9” — potwierdzone; „brak Dockera” — potwierdzone; „env pokrywa config.py” — potwierdzone dla wymaganych zmiennych (LITELLM_* nieużywane w direct).
- **Twierdzenie wewnątrz skryptu, nie Buildera:** komentarz „token is never passed on a command line” w `install.sh:192–193` jest nieprawdziwy (W2).

## 3. Korekta do mojego wcześniejszego ARCH-REVIEW

W `ARCH-REVIEW.md` napisałem, że `onnxruntime 1.32.0` jest niezgodny z `fastembed 0.9.1`, bo wymaga `<1.24`. To było błędne: ograniczenie `<1.24` dotyczy **tylko Pythona 3.10**; dla 3.11–3.12 fastembed wymaga `>=1.17` z wykluczeniem 1.20.0, 1.24.0 i 1.24.1, więc 1.32.0 **jest** dopuszczalne. POC-SPEC:43 i `install.sh:161–165` mają rację; pin 1.23.2 to świadoma, konserwatywna decyzja, nie wymóg resolvera. Audyt (ARCH-AUDIT:45) mylił się w drugą stronę. Korekta nie zmienia werdyktu GO z warunkami.

## 4. Czego nie da się sprawdzić bez S8

| # | Hipoteza | Test | Próg |
| --- | --- | --- | --- |
| 1 | PRoot tworzy punkt bindu `/run/hydra-secrets` i env jest czytelny | `sv up hydra`, `sv status`, log usługi | brak `env file not readable` |
| 2 | `proot-distro install debian:12 --name hydra` przechodzi na tym Termuxie | `install.sh`, potem `proot-distro list` | kontener `hydra` istnieje |
| 3 | nginx startuje w PRoot z `user www-data` bez setuid | `nginx -t`, `sv status`, `curl -k /healthz` | brak pętli restartów |
| 4 | Termuxowy PG startuje z `dynamic_shared_memory_type=posix` | `pg_ctl start`, `pg_isready` | < 15 min, bez błędu shm |
| 5 | `--only-binary=:all:` instaluje komplet bez kompilacji | log `pip`, potem import (W9) | brak `gcc`/`rustc` |
| 6 | Termux:Boot + `boot.sh` podnoszą usługę bez duplikatu runsvdir | restart, `pgrep -a runsvdir`, `sv status` | jeden runsvdir, usługa `up` |

## 5. Warunki go/no-go dla Fazy 1

**GO** po naprawie B1–B6 i co najmniej W1–W3, W6–W8 (wszystko bez telefonu), oraz po decyzji Product Partnera w dwóch kwestiach specyfikacji:

1. **AC8** — czy pierwszy kod parowania ma być generowany curlem z sesją admina (bez zmian w dashboardzie), czy AC8 wymaga nowej funkcji dashboardu (poza zakresem POC).
2. **AC15 / kolejność startu** — baseline testów (29 vs 71) oraz formalne przyjęcie, że PostgreSQL startuje w `service/run`, a nie w `start.sh` (świadome odstępstwo od POC-SPEC:54).

**NO-GO dla Fazy 1**, dopóki:
- runbook prowadzi do nieistniejącego UI parowania (B1),
- nie ma zainstalowanego pytest (B2),
- pomiar AC4/AC13 nie jest w stanie dać dowodu (B3/B4),
- brakuje komend dla AC5/6/7/10/11 (B5),
- `boot.sh` może uruchomić drugi runsvdir (B6).

Żaden z defektów nie podważa architektury A2; wszystkie są naprawialne w `pocket/` i runbooku.

## 6. Źródła sprawdzone w tym review

- Lokalne: wszystkie pliki `pocket/`, `POC-SPEC.md`, `POC-RUNBOOK.md`, `api/app/{config,auth,crypto,assistant,main}.py`, `api/requirements.txt`, `nginx/{hydra-locations.conf,templates/default.conf.template}`, `dashboard/*`, `api/tests/*`, `android/.../Api.kt`.
- Zewnętrzne (2026-11-27): README proot-distro (install/login/`--name`/`--bind`/rootfs/`--sysvipc`), termux-services (`README`, `service-daemon`, `sv-enable`, `start-services.sh`), termux-packages `postgresql/build.sh`, Docker Hub API (`debian:12`), PyPI JSON (`fastembed 0.9.1`), manpage `runsvdir(8)`.
- Weryfikacja lokalna: `bash -n` 7/7 (bash 5.2.26), brak CRLF w 9 plikach, symulacja `grep` na błędzie psql (0 trafień).

## 7. Ograniczenia

- Brak urządzenia: nie testowano instalacji, PRoot, nginx, PG, runit.
- Nie uruchamiano `pip install` ani `pytest` (zakaz instalacji); dostępność wheels oceniana z metadanych PyPI.
- Nie weryfikowano `packages.debian.org` (blokada automatycznego dostępu) — wersje Pythona/glibc w bookworm pozostają niepotwierdzone w tym review.
