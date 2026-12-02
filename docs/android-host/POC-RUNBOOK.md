# POC-RUNBOOK — HYDRA Pocket (Samsung Galaxy S24 Ultra, Android 14+, 12 GB)

Wariant A2: PostgreSQL natywnie w Termux, API i nginx w PRoot Debian 12.
Wszystko lokalnie, bez roota, bez kontenera produkcyjnego na telefonie i bez
publicznej ekspozycji. Pierwszym urządzeniem testowym jest Galaxy S24 Ultra
(12 GB, Android 14+/One UI); minimalne wymagania to arm64, 4 GB RAM i
Android 7+. Galaxy S8 (4 GB, Android 9) zostaje opcjonalnym, słabszym testem.

Ten dokument prowadzi od czystego telefonu do działającej usługi i dowodów
AC1–AC16. Nie jest dowodem sam w sobie — dowody powstają na urządzeniu
(`POC-RESULTS.md` i logi w `~/.hydra/reports/`).

## 0. Co jest czym

| Element | Gdzie działa | Port | Uwagi |
|---|---|---|---|
| PostgreSQL 18 (Termux) | Termux, natywnie | 5432 na 127.0.0.1 | Bionic, patch termuxowy, tylko loopback |
| API (uvicorn + FastAPI) | PRoot Debian, venv `/opt/hydra-venv` | 8000 na 127.0.0.1 | ten sam kod co produkcja |
| nginx | PRoot Debian | 8443, TLS self-signed | jedyny port widoczny w LAN |
| runit (`termux-services`) | Termux | — | usługa `hydra` utrzymuje całość |
| Termux:Boot + Termux:API | Android | — | autostart i wake lock |

Pliki POC: `pocket/install.sh`, `pocket/start.sh`, `pocket/healthcheck.sh`,
`pocket/schema-check.sh`, `pocket/service/run`, `pocket/boot.sh`,
`pocket/measure.sh`, `pocket/nginx/pocket.conf`, `pocket/pocket.env.example`.

Repozytorium w tym katalogu jest źródłem prawdy. Telefon dostaje **kopię**
przez `adb push` lub `scp`; nie ma `git clone` na urządzeniu.

## 1. Telefon i system

1. Pierwsze urządzenie testowe: **Samsung Galaxy S24 Ultra, 12 GB RAM,
   Android 14+ (One UI)**. Wymagania minimalne: arm64, 4 GB RAM, Android 7+;
   Galaxy S8 (4 GB, Android 9) to opcjonalny, słabszy test.
2. Zainstaluj **Termux z F-Droid** (`com.termux`), nie z Google Play.
   Wersja z Play jest nieutrzymywana i nie dostaje aktualizacji pakietów.
3. Zainstaluj **Termux:Boot** i **Termux:API** z F-Droid (oba to osobne APK).
   Termux:API jest wymagany przez `termux-wake-lock`; bez niego AC12/AC13
   są zagrożone. Uruchom **oba** raz po instalacji — aplikacja, której nigdy nie
   otwarto, zostaje w stanie `notLaunched` i Android nie dostarcza jej
   `BOOT_COMPLETED`, więc autostart po restarcie po cichu nie zadziała
   (sprawdzenie: `dumpsys package com.termux.boot | grep notLaunched`).
   `install.sh` kopiuje skrypt startowy do `~/.termux/boot/hydra.sh` (tryb 700).
   Na Samsungu (One UI) dodatkowo **przenieś Termux i Termux:Boot do kubełka
   aktywnego**, inaczej system trzyma je w „rzadkich" i nie dostarcza
   `BOOT_COMPLETED` (objaw: po restarcie nic nie wstaje, choć `notLaunched=false`):
   `adb shell am set-standby-bucket com.termux.boot active` oraz
   `adb shell cmd deviceidle whitelist +com.termux.boot` (to samo dla `com.termux`).
   Sprawdzenie: `am get-standby-bucket com.termux.boot` musi dać `5`.
4. Wyłącz **Auto Blocker**: Ustawienia → Zabezpieczenia i prywatność →
   Auto Blocker → wyłącz. Blokuje on ADB i instalację aplikacji spoza sklepu,
   więc bez tego kroku `adb push` i sideloading nie zadziałają.
5. **Odblokuj ekran przed podłączeniem kabla USB** — One UI 7+ blokuje
   dostęp USB, gdy ekran jest zablokowany, i `adb` nie zobaczy urządzenia.
6. Włącz opcje programisty i **„Wyłącz ograniczenia procesów potomnych”**
   (Android 12+; Ustawienia → Opcje programisty). Bez tego system może
   ograniczać liczbę procesów potomnych PRoot.
7. Dla pracy 24/7 na ładowarce włącz **„Ochrona baterii”** (limit 85%):
   Ustawienia → Bateria → Ochrona baterii. Ogranicza to zużycie ogniwa przy
   ciągłym zasilaniu.
8. Wyłącz optymalizację baterii dla Termux, Termux:Boot i Termux:API:
   Ustawienia → Aplikacje → Termux → Bateria → „Nieoptymalizowana”;
   Ustawienia → Opieka nad urządzeniem → Bateria → Aplikacje w uśpieniu:
   usuń Termux z listy. Wyłącz też „Automatyczne ograniczanie”, jeśli jest.
9. W Termux: `termux-setup-storage` i zezwól na dostęp do plików.
10. Sprawdź wake lock: `termux-wake-lock` nie powinien wypisać błędu
    (`termux-wake-unlock` zdejmuje blokadę).

## 2. Przeniesienie projektu na telefon

Na laptopie (PowerShell), z katalogu `C:\AI`:

```powershell
adb shell rm -rf /sdcard/Download/HYDRA-POCKET
adb push C:\AI\HYDRA-POCKET /sdcard/Download/HYDRA-POCKET
```

`rm -rf` przed `push` zapobiega zagnieżdżeniu
`/sdcard/Download/HYDRA-POCKET/HYDRA-POCKET`.

Na telefonie, w Termux:

```bash
termux-setup-storage
rm -rf ~/hydra
mkdir -p ~/hydra
cp -a /sdcard/Download/HYDRA-POCKET/. ~/hydra/
chmod +x ~/hydra/pocket/*.sh ~/hydra/pocket/service/run
cd ~/hydra
```

Alternatywa bez USB (ta sama sieć): w Termux `pkg install openssh` i `sshd`,
na laptopie `scp -P 8022 -r C:\AI\HYDRA-POCKET/* <użytkownik>@<ip-telefonu>:~/hydra/`.

Po każdej zmianie w `pocket/` na laptopie powtórz `adb push` (z `rm -rf`) i
kroki z sekcji 3; `install.sh` synchronizuje kopię do kontenera.

Sprawdź końce linii — skrypty muszą mieć LF, nie CRLF (inaczej `bash` zgłosi
`$'\r': command not found`):

```bash
file pocket/*.sh pocket/service/run
# jeśli zobaczysz CRLF:
sed -i 's/\r$//' pocket/*.sh pocket/service/run
```

## 3. Instalacja

```bash
cd ~/hydra
bash pocket/install.sh
```

Co robi (idempotentnie, można powtarzać):

1. `pkg install` pakietów Termux: `proot-distro`, `termux-services`,
   `termux-api`, `postgresql`, `openssl`, `curl`, `rsync`, `iproute2`,
   `procps`.
2. `proot-distro install debian:12 --name hydra` (pierwszy raz; później
   pomija, jeśli rootfs istnieje).
3. Tworzy `~/.hydra/pocket.env` z `pocket/pocket.env.example` i wpisuje
   wygenerowane sekrety (tryb 600). Istniejącego pliku **nie nadpisuje**.
   Sekrety trafiają do `sed` przez tymczasowy plik, nie przez argumenty.
4. Synchronizuje `~/hydra` → `/opt/hydra` w kontenerze (bez `.git`, `android/`,
   `.env`, `secrets/`). Bind do kontenera obejmuje tylko `pocket.env` i `logs/`;
   `pgdata/` zostaje poza kontenerem.
5. W kontenerze: `python3`, `python3-venv`, `nginx`, `openssl`, `curl`;
   venv `/opt/hydra-venv`; `pip install --only-binary=:all: -r api/requirements.txt`;
   `onnxruntime==1.23.2` (świadomy, konserwatywny pin — nie jest wymuszony
   przez resolver); `pytest>=8,<9` (AC15); certyfikat self-signed.
   Na końcu provisioning sprawdza `import psycopg, cryptography, argon2,
   fastapi, uvicorn` i wypisuje `imports ok` (AC3).
6. Renderuje `pocket/nginx/pocket.conf` z tokenem proxy do
   `/etc/nginx/sites-available/pocket.conf` i włącza go w `sites-enabled`.
7. Tworzy usługę runit `$PREFIX/var/service/hydra/run` **z plikiem `down`**,
   więc usługa nie wystartuje przed `initdb`.

Pierwszy przebieg pobiera kilkaset MB (apt + wheels). Oczekiwany czas:
20–60 min zależnie od Wi-Fi. Ostatnia linia to `[install] done.`

Sprawdź sekrety i importy:

```bash
ls -l ~/.hydra/pocket.env        # -rw-------
proot-distro login hydra -- /opt/hydra-venv/bin/python -c \
  'import psycopg, cryptography, argon2, fastapi, uvicorn; print("imports ok")'
proot-distro login hydra -- /opt/hydra-venv/bin/python -m pytest --version
```

Hasło administratora to pole `HYDRA_ADMIN_PASSWORD` w `pocket.env`. Odczytaj
je tylko na urządzeniu; nie wklejaj do czatu ani do repo.

`install.sh` zapisuje też `~/.pgpass` (tryb 600) z hasłem roli `hydra`, więc
`psql -h 127.0.0.1 -U hydra -d hydra` działa bez podawania hasła w argv.
To świadoma druga kopia hasła poza `~/.hydra`; przy sprzątaniu POC usuń
`~/.pgpass` (albo zostaw, jeśli psql ma dalej działać).

## 4. PostgreSQL: initdb, tuning, rola i baza

Wszystko w Termux (nie w PRoot — PostgreSQL odmawia startu jako root).

### 4.1 initdb (raz)

```bash
mkdir -p ~/.hydra
initdb -D ~/.hydra/pgdata -U postgres \
  --auth-local=trust --auth-host=scram-sha-256 \
  --encoding=UTF8 --locale=C
```

`--locale=C` unika problemów z locale Androida. Oczekiwany wynik:
`Success. You can now start the database server using: ...`

`--auth-local=trust` to świadoma decyzja dla lokalnego POC: socket widzi tylko
aplikacja Termux, a port TCP wymaga hasła (`scram-sha-256`).

### 4.2 Tuning

Dopisz na końcu `~/.hydra/pgdata/postgresql.conf` (ostatnia wartość wygrywa):

```conf
# HYDRA Pocket overrides
listen_addresses = '127.0.0.1'
port = 5432
unix_socket_directories = '/data/data/com.termux/files/usr/tmp'
shared_buffers = 96MB
max_connections = 15
work_mem = 4MB
maintenance_work_mem = 32MB
```

`dynamic_shared_memory_type`: zostaw domyślne `posix`. Jeśli start zakończy się
komunikatem o pamięci współdzielonej (`could not create shared memory segment`,
`/dev/shm`), to **decyzja do sprawdzenia na urządzeniu**, nie fakt: ustaw
`dynamic_shared_memory_type = 'mmap'` i spróbuj ponownie. Nie zmieniaj obu
wartości na raz.

Ścieżka `unix_socket_directories` musi odpowiadać `$PREFIX/tmp`; przy
standardowej instalacji to `/data/data/com.termux/files/usr/tmp`.

### 4.3 Start i weryfikacja (AC1)

```bash
pg_ctl -D ~/.hydra/pgdata -l ~/.hydra/postgres.log \
  -o "-k $PREFIX/tmp" start
pg_isready -h 127.0.0.1 -p 5432
psql -h "$PREFIX/tmp" -d postgres -U postgres -c 'select version()'
```

Oczekiwane: `accepting connections` i wersja `PostgreSQL 18.7` (albo nowsza
18.x z pakietu Termux). Czas od `initdb` do `accepting connections` zmierz
i zapisz — próg AC1 to < 15 min.

### 4.4 Rola i baza

Hasło bazy jest już w `DATABASE_URL` w `pocket.env`. Wyciągnij je bez echo:

```bash
DB_PASS="$(sed -n 's|^DATABASE_URL=postgresql://hydra:\([^@]*\)@.*|\1|p' ~/.hydra/pocket.env)"
if ! psql -h "$PREFIX/tmp" -U postgres -d postgres -tAc \
        "SELECT 1 FROM pg_roles WHERE rolname='hydra'" | grep -q 1; then
    # hasło w pliku 600, nie w argumentach psql
    (umask 077; printf "CREATE ROLE hydra LOGIN PASSWORD '%s';\n" "$DB_PASS" \
        > ~/.hydra/create-role.sql)
    psql -h "$PREFIX/tmp" -U postgres -d postgres -v ON_ERROR_STOP=1 \
        -f ~/.hydra/create-role.sql
    rm -f ~/.hydra/create-role.sql
fi
psql -h "$PREFIX/tmp" -U postgres -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='hydra'" | grep -q 1 || \
createdb -h "$PREFIX/tmp" -U postgres -O hydra hydra
```

Sprawdzenie połączenia tak, jak zrobi to API:

```bash
psql -w -h 127.0.0.1 -U hydra -d hydra -c 'select current_user, current_database()'
```

## 5. Schemat (AC2)

```bash
cd ~/hydra
bash pocket/schema-check.sh
```

Skrypt stosuje `api/app/schema.sql` z `-v ON_ERROR_STOP=1`, zapisuje log i
podsumowanie w `~/.hydra/reports/`, a przy błędzie robi drugi przebieg bez
`ON_ERROR_STOP`, żeby policzyć wszystkie błędy semantyki (licznik łapie format
`psql:plik:linia: ERROR:` oraz błędy połączenia `psql: error:`). Oczekiwane:
`error_count: 0`, 30 tabel w schemacie `public`.

Uwaga: API i tak wykonuje `db.migrate()` przy starcie, więc ten krok służy
diagnostyce i dowodowi AC2, nie jest warunkiem koniecznym startu.

## 6. Start usługi

Po `pkg install termux-services` **zamknij i otwórz Termux** (albo uruchom
`$PREFIX/bin/service-daemon start`), żeby `sv` miało działający supervisor.
`sv` szuka usług w `$SVDIR`, a nie w domyślnym katalogu, więc w każdej nowej
sesji ustaw je jawnie:

```bash
export SVDIR="$PREFIX/var/service"   # bez tego: "unable to change to service directory"
$PREFIX/bin/service-daemon start     # alternativa bez zamykania sesji
rm -f "$PREFIX/var/service/hydra/down"
sv up hydra
sv status hydra
```

`service-daemon` uruchomiony z wnętrza skryptu ginie razem z sesją, która go
wywołała. Jeśli `sv status` odpowiada `unable to open supervise/ok`, supervisor
nie żyje — podnieś go w oderwanej sesji i sprawdź ponownie:

```bash
pgrep -f "runsvdir $SVDIR" || \
  setsid nohup "$PREFIX/bin/runsvdir" "$SVDIR" >>~/.hydra/logs/runsvdir.log 2>&1 &
sleep 3 && sv status hydra
```

`pocket/boot.sh` robi to samo przy starcie systemu: najpierw `service-daemon`,
a gdy ten nie zostaje w tle — oderwany `runsvdir`.

`down` jest usuwany dopiero teraz, po `initdb` i schemacie — wcześniej
chroni przed pętlą restartów.

Kolejność w usłudze:

1. `pocket/service/run` (Termux) startuje natywny PostgreSQL, czeka na
   `pg_isready` i wchodzi do kontenera z bindem tylko `pocket.env` oraz `logs/`.
2. `pocket/start.sh` (PRoot) sprawdza bazę, zapisuje znacznik startu,
   uruchamia `uvicorn app.main:app` na `127.0.0.1:8000`, potem `nginx` na
   `0.0.0.0:8443`; po pierwszym `/healthz` 200 zapisuje `ready.stamp`.
   Kończy się, gdy którykolwiek proces padnie (`wait -n`), a runit podnosi
   usługę ponownie.

Dlaczego PostgreSQL startuje w Termux, a nie w `start.sh`: PostgreSQL odmawia
pracy jako root, a PRoot zgłasza uid 0. `start.sh` próbuje `pg_ctl` tylko poza
PRoot; w kontenerze wymaga działającej bazy i kończy się czytelnym błędem.
To świadome odstępstwo od kolejności „Postgres w start.sh”.

Podgląd logów:

```bash
tail -f ~/.hydra/logs/api.log
tail -f ~/.hydra/logs/nginx.log
tail -f ~/.hydra/postgres.log
```

## 7. Health check i publiczne API

```bash
cd ~/hydra
bash pocket/healthcheck.sh
```

Cztery sprawdzenia: `pg_isready`, `/healthz` przez nginx (TLS), `nginx -t`
w kontenerze, liczba tabel schematu (liczona z `schema.sql`; można nadpisać
`HYDRA_EXPECTED_TABLES`). Oczekiwane `health check: OK`.
Pierwszy start API może trwać do 60 s (`db.wait_ready` ma 30 prób × 2 s);
w tym czasie `/healthz` przez nginx zwraca 502.

AC5 — `/v1/models` z loopbacku i z LAN. Na telefonie:

```bash
AUTH="$HOME/.hydra/api-auth"
(umask 077; printf 'Authorization: Bearer %s\n' \
  "$(sed -n 's|^HYDRA_API_KEY=||p' ~/.hydra/pocket.env)" >"$AUTH")
curl -k -H @"$AUTH" https://127.0.0.1:8443/v1/models
```

Klucz jest w pliku 600, nie w argumentach `curl`. Na laptopie w tej samej
sieci (IP telefonu z `ip addr` albo Ustawienia → Wi-Fi) zrób to samo lokalnie:

```bash
(umask 077; printf 'Authorization: Bearer <HYDRA_API_KEY>\n' > ~/.hydra-api-auth)
curl -k -H @~/.hydra-api-auth https://<ip-telefonu>:8443/v1/models
```

Oczekiwane: HTTP 200 i JSON z listą modeli. Zapisując dowód, nie wklejaj klucza
do repo — podaj kod HTTP i pierwsze znaki JSON.

## 8. Certyfikat i klient Android

Eksport certyfikatu do wpięcia w klienta:

```bash
proot-distro login hydra -- cat /etc/nginx/certs/hydra.crt > ~/hydra.crt
cp ~/hydra.crt /sdcard/Download/
openssl x509 -in ~/hydra.crt -noout -fingerprint -sha256 | sed 's/^.*=//'
```

Ostatnia komenda wypisuje **tylko hex** (z dwukropkami). Wklej do klienta
wyłącznie tę część — cała linia `SHA256 Fingerprint=...` nie zadziała. Pin
można też podać bez dwukropków; klient normalizuje spacje i wielkość liter.

W kliencie:

1. `baseUrl = https://127.0.0.1:8443`
2. pin certyfikatu = hex z powyższej komendy (bez „insecure”)
3. onboarding **kodem parowania** — loopback jest klasyfikowany jako `tailnet`,
   więc rejestracja bez kodu nie przejdzie.

## 9. Pierwszy kod parowania (AC8)

Panel nie ma ekranu urządzeń, więc pierwszy kod generuje się przez admin API.
Na telefonie:

```bash
BASE=https://127.0.0.1:8443
JAR=~/.hydra/admin-cookies.txt
DEV_JAR=~/.hydra/device-cookies.txt
PW="$(sed -n 's|^HYDRA_ADMIN_PASSWORD=||p' ~/.hydra/pocket.env)"

# hasło nie trafia do argv: payload idzie z pliku 600
(umask 077; printf '{"username":"admin","password":"%s"}' "$PW" > ~/.hydra/.login.json)
curl -sk -c "$JAR" -H 'Content-Type: application/json' \
  --data-binary @~/.hydra/.login.json "$BASE/admin/api/login"
rm -f ~/.hydra/.login.json
chmod 600 "$JAR"
# oczekiwane: {"ok":true,"user":"admin","role":"admin"}

CODE="$(curl -sk -b "$JAR" -X POST "$BASE/assistant/api/devices/pair-code" \
  | sed -n 's/.*"code": *"\([^"]*\)".*/\1/p' | head -n 1)"
echo "pairing code: $CODE"
# oczekiwane: 8 znaków hex, ważne 10 minut

# Ten sam kod zużywa osobny klient curl: dostaje ciasteczko URZĄDZENIA,
# nie sesję admina. To jest dowód AC7.
(umask 077; printf '{"code":"%s","display_name":"runbook-device"}' "$CODE" \
  > ~/.hydra/.onboard.json)
curl -sk -c "$DEV_JAR" -H 'Content-Type: application/json' \
  --data-binary @~/.hydra/.onboard.json "$BASE/assistant/api/onboarding"
rm -f ~/.hydra/.onboard.json
chmod 600 "$DEV_JAR"
# oczekiwane: {"ok":true,...,"via":"pairing"}; zapisz pole "role" z odpowiedzi
```

Kod jest jednorazowy. Wpisz go też w kliencie Android (AC8). Parowanie
dostaje ciasteczko urządzenia i trafia do profilu, który kod wygenerował —
w POC jest to profil admina. Nie zakładaj z góry roli; zapisz faktyczną.
Sesja hasłem admina nadal jest jedynym dostępem do `/admin/api`, czego dowodzi
poniższe:

```bash
# 1) bez ciasteczka: 401
curl -sk -o /dev/null -w 'bez cookie: %{http_code}\n' "$BASE/admin/api/overview"
# 2) z ciasteczkiem urządzenia: nadal 401 (urządzenie nie jest sesją admina)
curl -sk -b "$DEV_JAR" -o /dev/null -w 'device cookie: %{http_code}\n' "$BASE/admin/api/overview"
# 3) z sesją admina: 200
curl -sk -b "$JAR" -o /dev/null -w 'admin cookie: %{http_code}\n' "$BASE/admin/api/overview"
```

Dowód AC8: odpowiedź `pair-code`, `via":"pairing"` i `device_id` z onboardingu,
zapisana rola, oraz 401/401/200 powyżej.

## 10. Dowody AC6, AC7, AC10, AC11

### AC6 — `/v1/chat/completions` i streaming

Niepusty `content`:

```bash
AUTH="$HOME/.hydra/api-auth"
(umask 077; printf 'Authorization: Bearer %s\n' \
  "$(sed -n 's|^HYDRA_API_KEY=||p' ~/.hydra/pocket.env)" >"$AUTH")
curl -sk -H @"$AUTH" -H 'Content-Type: application/json' \
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"Odpowiedz jednym slowem"}]}' \
  https://127.0.0.1:8443/v1/chat/completions > ~/.hydra/chat.json
grep -o '"content":"[^"]*"' ~/.hydra/chat.json | head -n 1
```

Oczekiwane: HTTP 200 i niepuste `content`. Streaming (SSE):

```bash
curl -skN -H @"$AUTH" -H 'Content-Type: application/json' \
  -d '{"model":"hydra-auto","stream":true,"messages":[{"role":"user","content":"Policz do 3"}]}' \
  https://127.0.0.1:8443/v1/chat/completions | tee ~/.hydra/chat.sse | tail -n 5
grep -c '^data: ' ~/.hydra/chat.sse
```

Oczekiwane: wiele ramek `data:` i ostatnia ramka `data: [DONE]` (standard
OpenAI-compatible; jeśli dostawca kończy inaczej, zapisz to jako odstępstwo).
AC6 jest spełnione tylko wtedy, gdy treść nie jest pusta.

### AC7 — kontrakt asystenta (ciasteczko urządzenia)

Użyj `DEV_JAR` z sekcji 9 — ciasteczka urządzenia wydanego przez onboarding.
Sesja admina nie jest dowodem AC7.

```bash
BASE=https://127.0.0.1:8443
DEV_JAR=~/.hydra/device-cookies.txt

curl -sk -b "$DEV_JAR" "$BASE/assistant/api/bootstrap" | head -c 300
# oczekiwane: 200 i JSON z preferencjami/rolą

CID="$(curl -sk -b "$DEV_JAR" -H 'Content-Type: application/json' -d '{}' \
  "$BASE/assistant/api/conversations" | sed -n 's/.*"id": *"\([^"]*\)".*/\1/p' | head -n 1)"
echo "$CID"

curl -skN -b "$DEV_JAR" -H 'Content-Type: application/json' \
  -d '{"content":"Czesc z runbooka","stream":true}' \
  "$BASE/assistant/api/conversations/$CID/messages" | tee ~/.hydra/assistant.sse | tail -n 5
grep -m1 '"type": "done"' ~/.hydra/assistant.sse

curl -sk -b "$DEV_JAR" "$BASE/assistant/api/conversations/$CID" \
  | grep -o '"content":"[^"]*"' | head -n 3
```

Oczekiwane: bootstrap 200, `POST /conversations` zwraca `id`, strumień kończy
się ramką `"type": "done"`, a `GET /conversations/{id}` zawiera wysłaną treść.
Zapisz `CID` i wynik `grep`; to dowód, że rozmowa trafiła do historii.

### AC10 — TLS bez pinu jest odrzucany

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://127.0.0.1:8443/healthz
```

Oczekiwane: błąd certyfikatu (curl exit 60, `SSL certificate problem:
self-signed certificate`), a nie 200. `curl -k` daje 200 — to dowód, że
certyfikat nie jest publicznie zaufany.

Test w aplikacji (wykonany 2026-12-02 na S24 Ultra, klient 0.1.12):

1. Ustawienia → POŁĄCZENIE: adres `https://127.0.0.1:8443`, odcisk SHA-256
   certyfikatu, przełącznik „Bez weryfikacji TLS" **wyłączony**.
2. „Zapisz i połącz ponownie" → onboarding pokazuje `Połączono`,
   `HYDRA API v2 · hydra`, `TLS: przypięty odcisk`. Profil wchodzi kodem
   parowania z sekcji 9.
3. Negatyw: zmień **jeden** znak odcisku i zapisz. Aplikacja traci sesję —
   profil wraca do `—`, a po restarcie procesu nie ma połączenia. Przywróć
   właściwy odcisk i zapisz; profil `admin` wraca.

Bez pinu i bez „insecure" aplikacja nie łączy się wcale, więc samo
`checked=false` na przełączniku to za mało — dowodem jest krok 3.

### AC11 — brak ekspozycji portów

```bash
ss -ltn
```

Oczekiwane: `5432` i `8000` tylko na `127.0.0.1`; `8443` na `0.0.0.0`/`*`.
Z laptopa:

```powershell
Test-NetConnection <ip-telefonu> -Port 5432   # False
Test-NetConnection <ip-telefonu> -Port 8000   # False
Test-NetConnection <ip-telefonu> -Port 8443   # True
```

Jeśli `ss` nie ma, `pkg install iproute2` (install.sh już go instaluje).

## 11. Autostart po restarcie (AC12)

```bash
mkdir -p ~/.termux/boot
cp ~/hydra/pocket/boot.sh ~/.termux/boot/hydra
chmod 700 ~/.termux/boot/hydra
```

`boot.sh` zapisuje znacznik bootu (`~/.hydra/boot.stamp`), bierze
`termux-wake-lock`, uruchamia supervisor przez `service-daemon` (nigdy
`runsvdir` ręcznie — inaczej powstanie drugi supervisor) i robi `sv up hydra`.

Przed restartem zapisz stan do porównania (AC12):

```bash
psql -w -h 127.0.0.1 -U hydra -d hydra -tAc 'select count(*) from conversations' \
  | tee ~/.hydra/conversations-before.txt
```

Zrestartuj telefon. Po restarcie sprawdź:

```bash
pgrep -a runsvdir      # dokładnie jeden proces; bez pgrep: ps -A | grep '[r]unsvdir'
sv status hydra
bash ~/hydra/pocket/healthcheck.sh
psql -w -h 127.0.0.1 -U hydra -d hydra -tAc 'select count(*) from conversations' \
  | tee ~/.hydra/conversations-after.txt
diff ~/.hydra/conversations-before.txt ~/.hydra/conversations-after.txt && echo "dane bez zmian"
```

Liczby przed i po muszą być równe (AC12: dane przeżywają restart). `procps`
jest w pakietach `install.sh`; jeśli `pgrep` mimo to nie istnieje, użyj
`ps -A | grep '[r]unsvdir'`. Jeśli usługa nie wstaje: `~/.hydra/logs/boot.log`.
Termux:Boot, Termux:API i Termux muszą mieć wyłączoną optymalizację baterii.

## 12. Pomiar czasu startu (AC4)

Znaczniki zapisują same skrypty: `boot.sh` → `~/.hydra/boot.stamp`,
`start.sh` → `~/.hydra/logs/start.stamp` i po pierwszym `/healthz` 200
`~/.hydra/logs/ready.stamp`. `measure.sh` liczy różnice, a nie czas od
uruchomienia siebie.

Procedura:

```bash
# 1. zrestartuj telefon i odblokuj go; Termux:Boot startuje usługę
# 2. po ok. 2 minutach otwórz Termux i uruchom:
cd ~/hydra && bash pocket/measure.sh --cold-start --duration 2
```

W wyniku (`POC-RESULTS.md`) są dwie liczby:

- **boot → /healthz** (próg AC4: < 180 s), mierzona od `boot.stamp`,
- **start usługi → /healthz** (próg AC4: < 60 s), mierzona od `start.stamp`
  (czyli od początku `start.sh`; to zaostrzenie progu, bo obejmuje cały start,
  nie tylko jego koniec).

Jeśli brakuje `ready.stamp`, wynik AC4 to **n/a** z podaniem źródła — skrypt
nie podstawia bieżącego czasu, bo to zawyżałoby wynik. `/proc/uptime` służy
tylko jako fallback dla znacznika bootu, gdy brak `boot.stamp`.

## 13. Pomiary (AC13, AC14)

Godzina (AC14):

```bash
cd ~/hydra
bash pocket/measure.sh --duration 60
```

8 h bezczynności na zasilaniu (AC13):

```bash
bash pocket/measure.sh --duration 480 --interval 30
```

Co 30 s zapisywane są: PSS grup procesów (postgres, python/uvicorn, nginx,
proot), `dumpsys meminfo` (surowy plik + Used RAM), temperatura SoC i baterii,
poziom baterii wraz ze źródłem (`dumpsys` albo `termux-api`, albo `n/a`), oraz
kod `/healthz`. Podsumowanie zawiera szczyt PSS, min/max temperatury, spadek
baterii w punktach procentowych, liczbę restartów API (zmiana PID uvicorna)
i liczbę próbek z `/healthz != 200`. Na S24 Ultra (12 GB) próg AC14 pozostaje
1,5 GB — jest dużo zapasu, ale raportujemy faktyczny szczyt, nie tylko PASS.
Embeddingi pozostają wyłączone w iteracji 1.

`measure.sh` **nie wysyła** domyślnie żądań do dostawcy. 20 requestów włącza
się jawnie:

```bash
bash pocket/measure.sh --duration 10 --chat
```

Uruchamiaj `--chat` tylko z providerem o gwarantowanym zerowym koszcie
(`HYDRA_STRICT_ZERO_COST=true`); to nie jest dowód AC6 (treść i SSE sprawdza
się w sekcji 10).

Uwagi:

- `dumpsys meminfo` co 30 s przez 8 h to 960 wywołań; mogą lekko podnosić
  zużycie CPU. Jeśli `dumpsys` nie ma uprawnień, kolumna pokaże `n/a`.
- `dumpsys battery` na Androidzie 14 często nie ma uprawnienia DUMP; wtedy
  poziom baterii pochodzi z `termux-battery-status` (Termux:API), a kolumna
  „bateria źródło” mówi, skąd. Gdy oba zawiodą, wartość to `n/a`, nie guess.
- `--duration 480` przy 30 s daje ~960 wierszy; plik wyników będzie duży.
- PSS z `smaps` jest dokładniejszy niż RSS, ale wolniejszy; to świadomy wybór
  (próg 1,5 GB nie może być zawyżony przez podwójne liczenie `shared_buffers`).

Po pomiarach skopiuj wyniki na laptopa:

```bash
cp ~/hydra/docs/android-host/POC-RESULTS.md /sdcard/Download/
# na laptopie:
adb pull /sdcard/Download/POC-RESULTS.md C:\AI\HYDRA-POCKET\docs\android-host\
```

## 14. Testy backendu (AC15)

`pytest` jest instalowany przez `install.sh` do venv. Uruchom na urządzeniu:

```bash
cd ~/hydra
mkdir -p ~/.hydra/reports
proot-distro login hydra -- bash -lc \
  'cd /opt/hydra/api && /opt/hydra-venv/bin/python -m pytest tests -q -rs' \
  | tee ~/.hydra/reports/pytest-$(date +%Y%m%d-%H%M%S).log
```

Raport musi zawierać **liczbę zebranych, zaliczonych i pominiętych** testów
oraz uzasadnienie każdego pominięcia (`-rs`). `python -m pytest` (a nie samo
`pytest`) dodaje bieżący katalog do `sys.path`, więc `from app import ...`
działa z `/opt/hydra/api`. Nie zakładaj z góry liczby zaliczonych testów: w tym
drzewie jest 71 funkcji `test_`, a realny wynik (zebrane/zaliczone/pominięte)
podaje dopiero uruchomienie na urządzeniu. Porównanie z Pi robi się po
pierwszym przebiegu, na tych samych wersjach zależności. Jeśli testy wymagają bazy, użyj działającej
bazy POC (API i tak trzyma pulę połączeń; testy z `api/tests` są jednostkowe
i nie powinny jej potrzebować).

### Po zebraniu dowodów — usuń pliki z sekretami

```bash
rm -f ~/.hydra/admin-cookies.txt ~/.hydra/device-cookies.txt \
      ~/.hydra/api-auth ~/.hydra/.login.json ~/.hydra/.onboard.json \
      ~/.hydra/create-role.sql
# ~/.pgpass zostaw, jeśli psql ma dalej działać; inaczej: rm -f ~/.pgpass
```

`measure.sh` sam usuwa swój plik nagłówka `.api-auth-*` (trap EXIT), także
przy przerwaniu.

## 15. Typowe błędy

| Objaw | Przyczyna | Co zrobić |
|---|---|---|
| `proot-distro: command not found` | brak pakietu | `pkg install proot-distro` |
| `sv: runsv not running` | brak supervisora w tej sesji | zamknij/otwórz Termux albo `$PREFIX/bin/service-daemon start` |
| `apt-get update` nie łączy się | DNS/Wi-Fi | sprawdź sieć, `ping deb.debian.org`; ponów `install.sh` |
| `pip` nie znajduje wheels | brak manylinux dla wersji | **stop**, zgłoś; nie instaluj kompilatora |
| `pg_ctl: cannot be run as root` | uruchomienie w PRoot | uruchamiaj PostgreSQL tylko w Termux (usługa robi to sama) |
| `could not create shared memory segment` | brak `/dev/shm` | w `postgresql.conf` ustaw `dynamic_shared_memory_type = 'mmap'` i zrestartuj |
| `pg_isready` milczy | baza nie wstała | `tail -50 ~/.hydra/postgres.log`; port zajęty? |
| nginx: `setuid(...) failed` | PRoot + `user www-data` | w kontenerze zmień `user www-data;` na `user root;` w `/etc/nginx/nginx.conf`, `sv restart hydra` |
| 502 z nginx | API jeszcze nie wstało albo padło | `tail -f ~/.hydra/logs/api.log`; `curl -k http://127.0.0.1:8000/healthz` |
| `nginx -t` wskazuje `unknown directive "http2"` | nginx < 1.25 | użyj składni `listen 8443 ssl http2;` (tak jest w `pocket.conf`) |
| certyfikat odrzucany w przeglądarce | self-signed | to oczekiwane; w kliencie użyj pinu |
| `Permission denied` na `pocket.env` w kontenerze | zły bind lub tryb | sprawdź `--bind` w `pocket/service/run` i `chmod 600` |
| usługa restartuje się w pętli | brak bazy, `down` usunięty za wcześnie | `sv status hydra`, logi w `~/.hydra/logs/`; odtwórz `down` do czasu initdb |
| Termux znika w tle | optymalizacja baterii/Samsung | sekcja 1, punkty 7-8; sprawdź `dumpsys deviceidle` |

## 16. Punkty odcięcia (ze specyfikacji)

1. PostgreSQL nie startuje w żadnym wariancie po 2 dniach pracy.
2. Schemat na PostgreSQL 18 wymaga więcej niż kosmetycznych poprawek.
3. Android zabija Termux mimo wyłączonej optymalizacji.
4. Szczyt PSS > 1,7 GB albo OOM w pierwszej godzinie.
5. `/v1` wolniejsze niż 3× od Pi przy tym samym modelu.
6. Temperatura > 45 °C lub oznaki degradacji baterii.

Po punkcie odcięcia: raport z dowodami, decyzja użytkownika, żadnego
„próbuję dalej”.

## 17. Otwarte pytania do Fazy 1

1. Czy zainstalowana wersja `proot-distro` przyjmuje `--name` i wielokrotny
   `--bind` (nowa linia) — sprawdzić `proot-distro --help` przed `install.sh`.
2. Czy nginx w PRoot startuje z domyślnym `user www-data;` (setuid).
3. Czy termuxowy PostgreSQL startuje z `dynamic_shared_memory_type=posix`,
   czy wymaga `mmap`.
4. Czy schemat HYDRA przechodzi na PostgreSQL 18 bez poprawek (AC2).
5. Czy `uvicorn[standard]` (uvloop, httptools, watchfiles) ma wheels
   aarch64 dla Pythona 3.11 — jeśli nie, instalacja zatrzyma się zgodnie
   z `--only-binary`.
6. Czy LAN widzi port 8443 bez dodatkowej konfiguracji Androida 14+/One UI.
7. Czy Termux:Boot + `service-daemon` dają dokładnie jeden `runsvdir` (AC12).
8. Czy `dumpsys meminfo`, `dumpsys battery` i odczyt `/sys/class/thermal`
   są dozwolone dla Termux na tym ROM-ie (AC13/AC14).
9. Czy metryki hosta w panelu pokazują „-” (oczekiwane przy braku
   `HYDRA_HOST_PREFIX`), a nie fałszywe wartości.
10. Czy argon2 przy pierwszym logowaniu admina mieści się w budżecie RAM
    (chwilowy skok ~64 MB).
11. Czy `proot-distro login --bind plik:plik` mapuje pojedynczy `pocket.env`
    (a nie cały katalog) i czy API widzi plik z trybem 600.
