# ARCH-AUDIT — HYDRA Pocket (host na Androidzie)

| Pole | Wartość |
| --- | --- |
| Repozytorium referencyjne | `C:\AI\HYDRA`, master `2c33ebe` (tylko czytanie) |
| Miejsce pracy | `C:\AI\HYDRA-POCKET`, branch `experimental/android-host`, ten sam commit |
| Data audytu | 2026-11-27 |
| Urządzenie docelowe | Samsung Galaxy S8, 4 GB RAM, Android 9 (API 28), bez roota |
| Metoda | analiza kodu i konfiguracji repozytorium + oficjalna dokumentacja i rejestry pakietów; **żadnego pomiaru na urządzeniu** |
| Objętość | 283 linie, 22 źródła |
| Status | audyt statyczny; wszystkie liczby dotyczące zużycia pamięci i wydajności są szacunkami, nie pomiarami |

## 0. Kategorie pewności

- **POTWIERDZONE** — istnieje wskazane źródło (plik + miejsce lub URL), sprawdzone 2026-11-27. Twierdzenie nie wykracza poza treść źródła.
- **PRAWDOPOBNE** — wynika logicznie z co najmniej jednego POTWIERDZONEGO faktu, ale nie ma bezpośredniego źródła dla całego twierdzenia.
- **NIEWERYFIKOWANE** — brak źródła albo wymaga fizycznego urządzenia. Nie wolno tego traktować jako założenia projektowego.
- **SZACUNEK** — liczba porządkowa podana po to, by oszacować rząd wielkości. Nie jest dowodem i musi zostać zastąpiona pomiarem w POC.

## 1. Streszczenie decyzji

1. Kontrakt klientów da się zachować: serwer nie wymaga Dockera, a klient Android przyjmuje `baseUrl`, pin certyfikatu i tryb bez weryfikacji TLS w czasie działania (`Api.configure`), więc ten sam APK może wskazywać na telefon.
2. LiteLLM jest zbędny: `HYDRA_EXECUTION` ma domyślnie wartość `direct`, a ścieżka `litellm` jest osobnym, opcjonalnym branchorem. Wyłączenie LiteLLM nie zmienia `/v1/*` ani polityki zero-cost.
3. Prawdziwym wąskim gardłem nie jest Python, lecz PostgreSQL: Android nie ma System V semaforów, a termuxowy build Postgresa jest specjalnie patchowany; nie wiadomo, czy stockowy build Debiana w PRoot w ogóle wystartuje.
4. Python w PRoot (glibc) ma wheels `manylinux aarch64` dla wszystkich kluczowych zależności HYDRA; w Termux (Bionic) ich nie ma i trzeba by kompilować.
5. FastEmbed jest funkcjonalnie opcjonalny — kod sam przełącza się na full-text search — ale model to ~224 MB pliku i kilkaset MB RAM, więc na 4 GB jest kandydatem do wyłączenia w pierwszej iteracji.
6. PRoot nie daje supervisorów ani init systemu; `api/app/system.py` czyta metryki z `$HYDRA_HOST_PREFIX` (domyślnie `/hostfs`), którego na telefonie nie ma, więc odczyty są `None`, a panel pokazuje `-` — nie fałszywe liczby.
7. 24/7 jest wykonalne tylko na zasilaniu: Doze nie wchodzi na ładowarce, ale po odłączeniu zawiesza sieć i ignoruje wakelocki; wymagane wyłączenie optymalizacji baterii dla Termux i autostart przez Termux:Boot.
8. Tailscale na Androidzie nie ma CLI, więc nie ma Serve ani Funnel; zostaje bezpośredni dostęp do adresu tailnet i TLS z self-signed certyfikatem oraz pinem w kliencie.
9. Rekomendacja: wariant A2 (hybryda: PostgreSQL natywnie w Termux, API i nginx w PRoot Debian), jako POC na tym konkretnym S8; wariant B (SQLite) i C (natywny APK) odrzucone jako nieproporcjonalne.
10. Przed jakimkolwiek wdrożeniem trzeba zmierzyć na S8 cztery rzeczy: start Postgresa, RSS zestawu, czas pierwszego embeddingu i stabilność 8 h na zasilaniu — bez tego raport pozostaje hipotezą architektoniczną.

## 2. Tabela zgodności: komponent → status → dowód

Legenda statusu: **OK** = da się uruchomić bez zmiany kodu; **OK\*** = da się, ale wymaga obejścia konfiguracyjnego; **RYZYKO** = nie wiadomo bez urządzenia; **NIE** = nie da się w obecnej postaci.

| Komponent | Status | Dowód | Uwaga |
| --- | --- | --- | --- |
| FastAPI + uvicorn (Python 3.12) | OK | `api/Dockerfile` — `FROM python:3.12-slim`, `CMD uvicorn app.main:app`; Debian bookworm ma Python 3.11.2 (`packages.debian.org/bookworm/arm64/python3`) | Kod nie używa składni 3.12-only w sposób widoczny w `api/app/`; wymaga testu importu na 3.11 |
| pydantic-core | OK | PyPI: `pydantic_core-…-manylinux2014_aarch64` (2026-11-27) | wheel binarny, glibc ≥ 2.17 |
| psycopg[binary,pool] 3.2+ | OK | PyPI: `psycopg_binary-3.3.9-…-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl` (2026-11-27); `api/app/db.py` — `ConnectionPool(min_size=1, max_size=8)` | wymaga glibc ≥ 2.28; bookworm ma 2.36 (`packages.debian.org/bookworm/libc6`: `2.36-9+deb12u14`) |
| cryptography 43–46 | OK | PyPI: `cryptography-…-manylinux_2_17_aarch64.whl` (2026-11-27) | brak kompilacji Rust na urządzeniu |
| argon2-cffi | OK | PyPI: `argon2_cffi_bindings-26.2.0-…-manylinux_2_26_aarch64…whl` (2026-11-27); `api/app/auth.py:19` — `PasswordHasher()` | domyślne parametry argon2 (~64 MB na hash) — chwilowy skok RAM przy logowaniu admina; do zmierzenia |
| PyYAML 6 | OK | PyPI: `pyyaml-6.0.4-…-manylinux2014_aarch64…whl` (2026-11-27) | — |
| fastembed 0.4+ | OK | PyPI: `fastembed-0.9.1-py3-none-any.whl`; zależności: `onnxruntime`, `tokenizers`, `numpy`, `huggingface-hub` (2026-11-27) | pakiet czysto pythonowy; ciężar siedzi w ONNX i modelu |
| onnxruntime (przez fastembed) | OK | PyPI: `onnxruntime-1.23.2-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl`, 14.5 MB (2026-11-27); fastembed 0.9.1 wymaga `onnxruntime>=1.17` z wykluczeniem 1.20.0, 1.24.0 i 1.24.1 (na Pythonie 3.10 dodatkowo `<1.24`) | pin 1.23.2 jest zgodny i ma wheel `aarch64`; wersja 1.32.0 nie jest do niczego potrzebna |
| tokenizers (Rust) | OK | PyPI: `tokenizers-0.23.3-…-manylinux_2_17_aarch64…whl` (2026-11-27) | — |
| pywebpush + http-ece | OK | PyPI: `pywebpush-2.5.0-py3-none-any.whl` (2026-11-27); `api/app/notify.py` — VAPID z env | samo wysłanie push wymaga sieci i kluczy VAPID |
| LiteLLM | NIE (zbędny) | `api/app/orchestrator.py:26` — `EXECUTION = os.getenv("HYDRA_EXECUTION", "direct")`; `:339` — gałąź `if EXECUTION == "litellm"`; `ARCHITECTURE.md` — sekcja „Why execution is direct” | wyłączenie nie zmienia API; `/health` może czekać do 5 s na timeout LiteLLM (`api/app/main.py:118`), a dashboard pokaże fail w `checks.litellm`; status `overall` pozostaje `ok`, dopóki baza i gateway są zdrowe |
| mock provider | OK (opcjonalny) | `api/app/mock_provider.py`, usługa `mock` w `docker-compose.yml` | potrzebny tylko do testów awarii; na urządzeniu zbędny |
| n8n | NIE (poza POC) | `docker-compose.yml` — profil `automation`, `DB_TYPE: postgresdb` | Node + własna baza; nie ma sensu na 4 GB |
| nginx (dashboard `/`, SPA `/app/`, TLS) | OK\* | `nginx/templates/default.conf.template`, `nginx/hydra-locations.conf` — upstream `hydra_api`, porty 8080/8443 | w Termux nie ma Dockera i DNS `hydra_api`; trzeba podmienić upstream na `127.0.0.1:8000` i certyfikaty |
| Dashboard `/` i SPA `/app/` | OK | `nginx/templates/default.conf.template:45` — `root /usr/share/nginx/html`; `nginx/hydra-locations.conf` — `alias /usr/share/nginx/webapp/` dotyczy `/app/` | dashboard jest serwowany z root, nie z `/dashboard/`; nad tailnetem dashboard celowo zwraca 404 (`PROJECT_CONTEXT.md`) |
| OpenAI-compatible `/v1/*` | OK | `api/app/main.py` — `/v1/models`, `/v1/chat/completions`, `/v1/usage`, `/v1/tasks` | kontrakt bez zmian |
| Klient Android (Kotlin) | OK | `android/…/data/Api.kt` — `configure(baseUrl, pin, insecure)` | ten sam APK; wystarczy wpisać adres telefonu |
| Onboarding bez kodu (LAN) | OK\* | `api/app/devices.py` — `origin()`: loopback → `tailnet`; `enrollment_allowed()` odrzuca loopback | klient na tym samym telefonie trafi na `127.0.0.1`, więc **musi** użyć kodu parowania; to zmiana procesu, nie kontraktu |
| PostgreSQL 16 | RYZYKO | Termux `postgresql` build.sh: wersja **18.7**, `USE_UNNAMED_POSIX_SEMAPHORES=1` „Avoid using System V semaphores which are disabled on Android”; zależność `libandroid-shmem` | stockowy Debian/Ubuntu build nie ma tych łatek; start w PRoot jest nieudowodniony |
| Trwałość usług (supervisor) | RYZYKO | proot-distro README, „Limitations”: „starting service supervisors (systemd, OpenRC, socket-activated daemons) is generally not possible” | obejście: runit w Termux (`termux-services`) uruchamiający `proot-distro login` |
| Metryki systemowe (System Health) | OK (metryki puste) | `api/app/system.py:16` — `HOST = Path(settings.host_prefix)`, domyślnie `/hostfs`; odczyt `/hostfs/proc/*` na telefonie kończy się `OSError` i zwraca `None`; `dashboard/app.js:52` renderuje `-` | panel pokaże `-` zamiast liczb; brak `/hostfs` nie jest błędem, tylko brakiem metryk |
| Web Push (VAPID) | OK\* | `api/app/notify.py`; `PROJECT_STATE.md:217` — powiadomienie w pasku Androida „not implemented – in-app/server only” | push działa przez FCM/Chrome, ale serwer i klient na jednym telefonie to dodatkowa pętla przez internet; historia powiadomień w bazie pozostaje |
| Tailscale Serve/Funnel | NIE | tailscale.com/kb/1080/cli: „There is no CLI support for iOS and Android”; Serve jest funkcją CLI (kb/1312/serve) | zostaje bezpośredni adres tailnet + nginx na porcie 8443 |
| Termux na Android 9 | OK | `termux-app/gradle.properties`: `minSdkVersion=21` | Android 9 = API 28, powyżej minimum |

## 3. Budżet RAM i CPU

### 3.1 Punkt wyjścia

S8 ma 4 GB RAM. Android 9 z nakładką Samsunga zajmuje **SZACUNEK** 1,7–2,2 GB przed uruchomieniem czegokolwiek; dokładna wartość zależy od liczby aplikacji w tle i musi być zmierzona (`adb shell dumpsys meminfo`). Do dyspozycji dla serwera zostaje realnie 1,5–2,0 GB, a celem jest 1,2–1,5 GB, żeby nie wpaść w zabijanie procesów.

### 3.2 Tabela komponent → RSS

Wszystkie wartości w kolumnie RSS to **SZACUNEK** oparty na typowych rozmiarach tych procesów, nie pomiar na S8. Kolejność wielkości jest wiarygodna, konkretna liczba — nie.

| Komponent | RSS (szacunek) | Uwaga |
| --- | --- | --- |
| Python + FastAPI + uvicorn (bez ONNX) | 100–160 MB | 7 401 linii w `api/app/*.py`; import numpy podnosi dolną granicę |
| ONNX Runtime + FastEmbed (model załadowany) | 300–450 MB | model `model_optimized.onnx` = 235 052 644 B ≈ 224 MB (Hugging Face, `X-Linked-Size`, 2026-11-27) + aktywacje i tokenizer |
| PostgreSQL 16/18 (`shared_buffers=96MB`, `max_connections=15`) | 180–260 MB | `shared_buffers` 128 MB to domyślna wartość (dok. PG 16); 96 MB + backends |
| nginx | 8–15 MB | 1 worker |
| Termux + proot (narzut) | 30–60 MB | proot to osobny proces-rodzic i ptrace |
| **Suma bez embeddingów** | **~350–500 MB** | wariant „bezpieczny” |
| **Suma z embeddingami** | **~700–900 MB** | nadal poniżej 1,2 GB, ale z małym zapasem na skoki argon2 i VACUUM |
| LiteLLM (gdyby jednak) | 300–600 MB | **NIEWERYFIKOWANE** — brak oficjalnej liczby; dwa workery w `docker-compose.yml` (`--num_workers 2`) zwiększają koszt |
| n8n (gdyby) | 250–400 MB | **NIEWERYFIKOWANE** |

### 3.3 CPU

- S8 to 8 rdzeni (Exynos 8895 lub Snapdragon 835, zależnie od wersji rynkowej). **PRAWDOPOBNE** — to dane katalogowe producenta, których nie sprawdziłem w tym audycie; potwierdzenie na urządzeniu: `adb shell getprop ro.board.platform` i `adb shell cat /proc/cpuinfo`.
- Narzut PRoot: `ptrace` na **każdym** wywołaniu systemowym (proot-distro README). **POTWIERDZONE** co do mechanizmu, **NIEWERYFIKOWANE** co do mnożnika wydajności. Nie podaję procentów, bo nie mam pomiaru, a benchmarki z blogów nie spełniają wymogu źródła.
- Co realnie obciąży CPU: start Postgresa, `initdb`, `pip install` (jednorazowo), pierwsze ładowanie modelu ONNX, embeddingi przy każdej wiadomości. Zwykłe rozmowy przez `/v1` są lekkie, bo inferencja idzie do dostawcy w chmurze.
- Ryzyko termiczne: ciągła praca na ładowarce w zamkniętej obudowie. **PRAWDOPOBNE**; do sprawdzenia `adb shell cat /sys/class/thermal/thermal_zone*/temp` w trakcie testu 8 h.

### 3.4 Co wypada, żeby zmieścić się w 1,2–1,5 GB

1. LiteLLM — zbędny, `direct` jest domyślny. **Oszczędność ~300–600 MB.**
2. n8n — poza POC. **Oszczędność ~250–400 MB.**
3. Mock provider — tylko do testów.
4. Embeddingi — wyłączyć w pierwszej iteracji (`HYDRA_EMBED_ENABLED=false`); włączyć dopiero po pomiarze. **Oszczędność ~300–450 MB.**
5. `shared_buffers` 96 MB zamiast 128 MB, `max_connections` 15 zamiast domyślnych 100, `work_mem` 2–4 MB, `maintenance_work_mem` 32 MB. **Oszczędność ~60–80 MB.**
6. Media retention i konsolidacja pamięci działają w tle (`api/app/main.py` — pętle `asyncio`); nie wyłączaj, ale obserwuj.

## 4. Trzy warianty architektury

### Wariant A — Termux + PRoot + PostgreSQL

Dwa warianty wykonawcze, bo różnią się jednym krytycznym elementem.

#### A1 — PostgreSQL w PRoot (Debian/Ubuntu arm64)

| Aspekt | Ocena |
| --- | --- |
| Co działa | Python, wheels `manylinux`, nginx, pliki statyczne, cała logika API |
| Ryzyko główne | Start Postgresa: Android nie ma SysV semaforów (`USE_UNNAMED_POSIX_SEMAPHORES` w termuxowym build.sh), a `dynamic_shared_memory_type=posix` wymaga `shm_open`/`/dev/shm`, którego Android nie ma natywnie (`libandroid-shmem` emuluje SysV shm przez ashmem) |
| Czy PRoot to ratuje | **NIEWERYFIKOWANE.** `--sysvipc` jest w proot-distro włączone domyślnie, a README opisuje tylko `--no-sysvipc` jako wyłączenie emulacji System V IPC. Otwarte pozostaje, czy ta emulacja wystarcza PostgreSQL. |
| Nakład | 1–2 dni: instalacja, tuning, obejścia, test startu; jeśli PG nie wstanie — utopione |
| Ryzyko | **Wysokie** — jeden nieznany, nierozwiązywalny bez roota punkt |

#### A2 — PostgreSQL natywnie w Termux, API w PRoot (hybryda)

| Aspekt | Ocena |
| --- | --- |
| Co działa | Postgres z termuxowego pakietu (Bionic, patchowany pod Androida) na `127.0.0.1:5432`; API w PRoot Debian łączy się przez TCP |
| Ryzyko główne | Termux ma Postgresa **18.7**, a HYDRA jest testowana na 16; schemat i zapytania muszą przejść test na 18 |
| Dodatkowe ryzyko | Dwa „światy” (Bionic + glibc) i dwa systemy pakietów; awaria jednego nie zatrzymuje drugiego, więc potrzebny prosty health-check |
| Nakład | 1 dzień na uruchomienie, 0,5 dnia na test zgodności schematu |
| Ryzyko | **Średnie** — wszystko opiera się na tym, że termuxowy Postgres faktycznie startuje na S8 (to najbardziej prawdopodobne, ale nieudowodnione tutaj) |

Wspólne dla A:
- PRoot nie daje supervisorów; trwałość trzeba zbudować w Termux: `termux-services` (runit) + `proot-distro login -- COMMAND` jako usługa, plus `~/.termux/boot/` z `termux-wake-lock` (Termux:Boot README).
- Brak `/hostfs` na telefonie oznacza puste metryki System Health (`None` → `-` w panelu), a nie fałszywe liczby.
- Porty 8080/8443 zamiast 80/443 (brak roota); nginx przepisany na `127.0.0.1:8000`.
- Klient na tym samym telefonie: `https://127.0.0.1:8443`, self-signed cert + pin, onboarding **kodem parowania** (loopback jest klasyfikowany jako tailnet).

### Wariant B — PRoot + SQLite (przepisany storage)

| Aspekt | Ocena |
| --- | --- |
| Skala zmiany | 30 tabel (`CREATE TABLE` w `api/app/schema.sql`), 236 wywołań `db.execute/fetch_all/fetch_one` w `api/app/*.py` (7 401 linii), 15 kolumn `jsonb` w `schema.sql`, 18 `ON CONFLICT`, 10 `RETURNING`, 2 `ANY(...)`, 4 `to_tsvector`, 15 literałów `interval`, 126 `now()`; zakres zliczania: `api/app/*.py` + `schema.sql` |
| Co trzeba przepisać | warstwa DB, migracje, kolejka zadań, quota window, wyszukiwanie pełnotekstowe, JSON-operatory, pooling, współbieżność |
| Zysk pamięci | ~150–200 MB mniej niż Postgres |
| Nakład | **SZACUNEK** 2–4 tygodnie pracy + pełna regresja; ryzyko cichych błędów semantyki SQL |
| Ryzyko | **Wysokie** — duża zmiana przy małym zysku; łamie zasadę „nie zmieniaj kontraktu” na poziomie danych, nie tylko API |

### Wariant C — natywny APK (Chaquopy / osadzony Python + foreground service)

| Aspekt | Ocena |
| --- | --- |
| Co trzeba zrobić | nowa aplikacja hosta, osadzony Python, foreground service, brak Dockera, brak nginx (albo nginx w APK) |
| Blokada | Chaquopy wymaga wheels zbudowanych dla Androida; dla brakujących pakietów dokumentacja mówi wprost: zbuduj sam lub poproś o wsparcie (Chaquopy FAQ). `psycopg[binary]`, `onnxruntime`, `cryptography` nie mają wheels Androidowych w standardowym obiegu |
| PostgreSQL | brak sensownej drogi: nie ma natywnego PG w APK; trzeba by osadzić klienta i zewnętrzną bazę — czyli wracamy do A2 |
| Nakład | **SZACUNEK** 4–8 tygodni; nie POC, a produkt |
| Ryzyko | **Bardzo wysokie**, nieproporcjonalne do celu („uruchomić istniejący backend”) |

## 5. Rekomendacja

**Rekomendacja: A2 — hybryda (Postgres natywnie w Termux, API i nginx w PRoot Debian), z LiteLLM i n8n wyłączonymi, embeddingami wyłączonymi w pierwszej iteracji.**

Uzasadnienie:

1. A2 omija jedyny punkt, którego nie da się obejść konfiguracją: brak SysV semaforów i `/dev/shm` na Androidzie. Termuxowy Postgres jest właśnie pod to patchowany, a wersję 18 trzeba po prostu przetestować na schemacie.
2. A1 zostaje jako plan B, jeśli okaże się, że PRoot `--sysvipc` wystarcza. To tanie sprawdzenie: jeden `initdb` i `pg_ctl start`.
3. Python w PRoot jest jedynym wariantem, w którym `pip install -r api/requirements.txt` nie wymaga kompilacji na urządzeniu.
4. Kontrakt klientów nie wymaga zmian w kodzie: `baseUrl` jest konfigurowany, a `/v1`, `/assistant/api`, `/app` i dashboard pod `/` zostają na tych samych ścieżkach.
5. Warianty B i C są technicznie możliwe, ale ich nakład (tygodnie) i ryzyko regresji są nieproporcjonalne do celu, jakim jest POC na jednym telefonie.

Czego rekomendacja **nie** zakłada: że wydajność będzie wystarczająca, że S8 utrzyma 8 h bez zabicia Termuxa i że Postgres 18 przyjmie schemat bez poprawek. To są trzy hipotezy do obalenia w POC.

## 6. Minimalny zakres POC

Cel: jedna rozmowa z klienta Android na tym samym telefonie, jeden request `/v1/chat/completions` i jeden restart urządzenia bez utraty usługi. Nic więcej.

### 6.1 Co zbudować

1. **Termux + zależności systemowe**: Termux z F-Droid, `pkg install proot-distro termux-services termux-api postgresql`, Termux:Boot.
2. **Postgres natywnie**: `initdb` w `$PREFIX/var/lib/postgresql`, `shared_buffers=96MB`, `max_connections=15`, `work_mem=4MB`, `maintenance_work_mem=32MB`, `listen_addresses='127.0.0.1'`, `dynamic_shared_memory_type=mmap` (jeśli domyślne `posix` zawiedzie), użytkownik i baza HYDRA.
3. **Kontener PRoot**: `proot-distro install debian:12 --name hydra`, w środku `python3.11-venv`, `pip install --only-binary=:all: -r api/requirements.txt`.
4. **Migracja schematu**: `psql -f api/app/schema.sql` na Postgresie 18; zapisać każdy błąd składni/semantyki jako osobny punkt ryzyka.
5. **API**: `DATABASE_URL=postgresql://…@127.0.0.1:5432/…`, `HYDRA_EXECUTION=direct`, brak `LITELLM_*`, `HYDRA_EMBED_ENABLED=false` w iteracji 1, `HYDRA_ADMIN_PASSWORD` (wymagane na pustej bazie — bez niego `ensure_admin` rzuca `RuntimeError`), `HYDRA_PROXY_TOKEN` (musi być ten sam w nginx i API, inaczej `devices.origin` nie ufa nagłówkom proxy).
6. **nginx w PRoot**: ten sam `hydra-locations.conf`, upstream `127.0.0.1:8000`, self-signed cert na 8443, `X-HYDRA-Proxy` i `geo` bez zmian.
7. **Superwizja**: usługa runit w Termux, która uruchamia `proot-distro login hydra -- /opt/hydra/start.sh`; `start.sh` startuje Postgresa (jeśli nie działa), API, nginx i kończy się, gdy którykolwiek padnie (prosty `wait -n`).
8. **Autostart**: `~/.termux/boot/hydra` z `termux-wake-lock` jako pierwszą linią (wzorzec z Termux:Boot README).
9. **Klient**: ten sam APK, `baseUrl=https://127.0.0.1:8443`, pin certyfikatu, onboarding kodem parowania.
10. **Pomiar**: skrypt zbierający `dumpsys meminfo`, RSS każdego procesu, czas startu do pierwszego `/healthz`, czas pierwszego embeddingu, 20 requestów `/v1` i 8 h bezczynności na zasilaniu.

### 6.2 Czego nie budować w POC

- LiteLLM, n8n, mock provider, workflow, automations z harmonogramem.
- Embeddingi włączone od startu — dopiero po pomiarze RAM.
- Migracja danych produkcyjnych; POC startuje na pustej bazie.
- Reverse proxy z prawdziwym certyfikatem (Let's Encrypt nie zadziała bez publicznej ekspozycji).
- Aktualizacje automatyczne, backup, monitoring zewnętrzny.

### 6.3 Kryteria akceptacji POC

| Kryterium | Próg |
| --- | --- |
| `/healthz` odpowiada | < 60 s od zimnego startu telefonu |
| Rozmowa z klienta Android | odpowiedź przez `/assistant/api` |
| `/v1/chat/completions` | odpowiedź 200 z zewnętrznego klienta w LAN |
| RSS całości | < 1,3 GB po 1 h pracy |
| Bezczynność 8 h na zasilaniu | brak restartu, `/healthz` nadal 200 |
| Restart telefonu | usługa wraca bez ręcznego `proot-distro login` |

## 7. Czego nie dało się zweryfikować i jak to sprawdzić na S8

| # | Hipoteza | Jak sprawdzić | Punkt odcięcia |
| --- | --- | --- | --- |
| 1 | Termuxowy PostgreSQL 18.7 startuje na S8 | `initdb`, `pg_ctl -D … start`, `psql -c 'select version()'`; log w `$PREFIX/var/log` | brak startu w 15 min → A1 albo koniec wariantu A |
| 2 | Schemat HYDRA działa na PG 18 bez zmian | `psql -v ON_ERROR_STOP=1 -f api/app/schema.sql`; potem testy `api/tests` | > 3 błędy semantyki → pin PG 16 (kompilacja) albo odrzucenie A |
| 3 | Stockowy PG 16 z Debiana startuje w PRoot (`--sysvipc`) | w kontenerze: `apt install postgresql-16`, `pg_ctlcluster 16 main start` | brak startu → A1 zamknięte |
| 4 | Wszystkie wheels instalują się bez kompilacji | `pip install --only-binary=:all: -r requirements.txt`, potem `python -c "import psycopg, cryptography, argon2, fastembed, onnxruntime"` | jakakolwiek kompilacja Rust/C → zatrzymanie i raport |
| 5 | FastEmbed ładuje model i liczy embedding na arm64 | `python -c "from fastembed import TextEmbedding; …"`; zmierzyć czas pierwszego `embed` i RSS | > 60 s lub > 500 MB → pozostaje wyłączone |
| 6 | PRoot nie psuje integracji nginx → API → baza | `curl -k https://127.0.0.1:8443/healthz`, `/v1/models`, `/app/` | którykolwiek 502/404 → debug konfiguracji nginx |
| 7 | PTrace nie zabija wydajności | 20 requestów `/v1`, pomiar `latency_ms` z `request_log`; porównanie z Pi (te same modele, inna sieć — tylko orientacyjnie) | > 3× wolniej niż Pi → rezygnacja z PRoot na rzecz natywnego Pythona (wtedy wracamy do problemu wheels) |
| 8 | Termux przeżywa 8 h na zasilaniu | `dumpsys deviceidle`, wpis w `dumpsys activity processes`; brak `Termux` w killed | zabicie w < 8 h → sprawdzić „Samsung sleeping apps”, wyłączyć optymalizację dla Termux i Termux:Boot |
| 9 | Doze nie zawiesza sieci na ładowarce | test bez ładowarki jako kontrola: `adb shell dumpsys deviceidle force-idle`, potem `curl` z LAN | zawieszenie na ładowarce → sprzeczność z dokumentacją Androida, zgłosić |
| 10 | Tailscale na Androidzie przyjmuje połączenia na porcie 8443 | z laptopa w tailnecie `curl -k https://<s8-tailnet-ip>:8443/healthz` | brak połączenia → zostaje tylko LAN, tailnet odpada |
| 11 | Onboarding kodem działa z loopback | wygenerować kod w dashboardzie, wpisać w kliencie | błąd origin → poprawić `devices.origin` (jedyna zmiana kodu, jakiej bym bronił) |
| 12 | Powiadomienia docierają przy zgaszonym ekranie | wywołać `notify` z API, sprawdzić pasek i historię | brak push → zostaje in-app polling, kontrakt historii bez zmian |
| 13 | Termux:Boot startuje po restarcie | restart telefonu, `ps aux | grep proot` | brak autostartu → wymagane ręczne otwarcie Termuxa (akceptowalne dla POC, nie dla 24/7) |

Dodatkowo do zmierzenia, czego nie da się oszacować z dokumentacji: rzeczywisty RSS Androida z nakładką Samsunga, temperatura SoC po 1 h, zużycie baterii (procent/h), zużycie miejsca (rootfs + wheels + model + baza).

## 8. Ryzyka i punkty odcięcia

| # | Ryzyko | Prawdopodobieństwo | Wpływ | Punkt odcięcia |
| --- | --- | --- | --- | --- |
| R1 | PostgreSQL nie startuje w żadnej konfiguracji | Średnie | Krytyczny | po 2 dniach testów → projekt wstrzymany, HYDRA zostaje na Pi |
| R2 | Postgres 18 nie przyjmuje schematu | Średnie | Wysoki | > 3 błędy semantyki → kompilacja PG 16 w Termux (droga) albo koniec |
| R3 | OOM przy embeddingach | Wysokie | Średni | wyłączyć embeddingi; funkcja jest opcjonalna w kodzie |
| R4 | Samsung zabija Termux w tle | Wysokie | Wysoki | jeśli nie utrzyma 8 h po wyłączeniu optymalizacji → brak 24/7, tylko tryb „otwarta aplikacja” |
| R5 | PRoot psuje wydajność | Średnie | Średni | > 3× wolniej niż Pi → rezygnacja z PRoot |
| R6 | Brak połączenia przez tailnet | Niskie | Średni | tylko LAN; klient nadal działa |
| R7 | Przegrzewanie / zużycie baterii przy 24/7 | Średnie | Średni | temperatura > 45 °C lub bateria puchnie → przerwać test |
| R8 | Brak aktualizacji bezpieczeństwa Androida 9 | Pewne | Średni | urządzenie tylko w LAN/tailnecie, bez publicznej ekspozycji; zaakceptowane świadomie |
| R9 | Awaria karty SD / braku miejsca | Niskie | Wysoki | dane w pamięci aplikacji, nie na `/sdcard`; backup poza telefonem |
| R10 | Rozjazd dwóch systemów pakietów (Bionic + glibc) | Średnie | Średni | udokumentować wersje; aktualizacja Termuxa może zepsuć zgodność |

### Punkty odcięcia projektu („stop, nie brnij dalej”)

1. Postgres nie wstaje w żadnym z dwóch wariantów po 2 dniach.
2. Schemat wymaga więcej niż kosmetycznych poprawek na PG 18.
3. Telefon nie utrzymuje usługi 8 h na zasilaniu po wyłączeniu optymalizacji baterii.
4. RSS całości przekracza 1,5 GB w spoczynku.
5. Wydajność `/v1` jest ponad 3× gorsza niż na Pi przy tym samym modelu.

## 9. Źródła

Wszystkie dostępy: 2026-11-27.

| # | Źródło | Wykorzystane do |
| --- | --- | --- |
| S1 | `api/requirements.txt`, `api/Dockerfile`, `docker-compose.yml` (commit `2c33ebe`) | stack, wersje, brak Dockera w PRoot |
| S2 | `api/app/orchestrator.py:26`, `:339`; `ARCHITECTURE.md` | `direct` jako domyślny tryb, LiteLLM opcjonalny |
| S3 | `api/app/db.py`; `api/app/schema.sql` (30 `CREATE TABLE`) | pooling, skala schematu |
| S4 | `api/app/embeddings.py`; `api/app/main.py` (lifespan, warming) | opcjonalność embeddingów, czas ładowania |
| S5 | `api/app/system.py` | odczyt `/proc` |
| S6 | `api/app/devices.py` (`origin`, `enrollment_allowed`) | loopback = tailnet, wymóg kodu parowania |
| S7 | `api/app/notify.py`; `PROJECT_STATE.md:217` | Web Push i powiadomienia natywne |
| S8 | `android/…/data/Api.kt` (`configure`) | konfigurowalny `baseUrl`, pin, insecure |
| S9 | `nginx/hydra-locations.conf`, `nginx/templates/default.conf.template` | ścieżki, upstream, porty, nagłówki origin |
| S10 | https://github.com/termux/proot-distro (README, sekcje „Limitations”, „Fixed system statistics on Termux”) | ptrace, brak supervisorów, stałe `/proc` |
| S11 | https://raw.githubusercontent.com/termux/termux-packages/master/packages/postgresql/build.sh | wersja 18.7, `USE_UNNAMED_POSIX_SEMAPHORES`, `libandroid-shmem` |
| S12 | https://github.com/termux/libandroid-shmem (README) | emulacja SysV shm przez ashmem |
| S13 | https://www.postgresql.org/docs/16/runtime-config-resource.html | `shared_buffers`, `work_mem`, `maintenance_work_mem`, `shared_memory_type`, `dynamic_shared_memory_type` |
| S14 | https://pypi.org (JSON API poszczególnych pakietów: `onnxruntime`, `psycopg-binary`, `cryptography`, `argon2-cffi-bindings`, `fastembed`, `tokenizers`, `pyyaml`, `pydantic-core`) | dostępność wheels `aarch64` |
| S15 | https://packages.debian.org/bookworm/arm64/python3, https://packages.debian.org/bookworm/libc6 | Python 3.11.2, glibc 2.36 |
| S16 | https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q (`X-Linked-Size: 235052644`) | rozmiar modelu |
| S17 | https://github.com/termux/termux-boot (README) | `~/.termux/boot/`, `termux-wake-lock` |
| S18 | https://github.com/termux/termux-app (README; `gradle.properties`) | wyłączenie optymalizacji baterii, `minSdkVersion=21` |
| S19 | https://github.com/termux/termux-services (README) | runit w Termux |
| S20 | https://developer.android.com/training/monitoring-device-state/doze-standby | Doze: zawieszenie sieci, ignorowanie wakelocków, wyjście po podłączeniu ładowarki |
| S21 | https://tailscale.com/kb/1080/cli („There is no CLI support for iOS and Android”); https://tailscale.com/kb/1312/serve | brak Serve/Funnel na Androidzie |
| S22 | https://chaquo.com/chaquopy/doc/current/faq.html | wymóg wheels Androidowych, budowa pakietów samodzielnie |

## 10. Ograniczenia tego audytu

- Nie uruchamiano niczego na telefonie; nie ma pomiarów RSS, czasu startu, temperatury ani wydajności.
- Nie łączono się z Raspberry Pi ani z tailnetem produkcyjnym; zachowanie produkcyjne jest opisane wyłącznie na podstawie repozytorium i dokumentacji.
- Nie testowano schematu na PostgreSQL 18; liczba błędów po migracji jest nieznana.
- Nie weryfikowano, czy PRoot `--sysvipc` emuluje semafory wystarczająco dla stockowego Postgresa.
- Nie sprawdzano, czy Samsung na Androidzie 9 stosuje własne zabijanie aplikacji w tle poza standardowym Doze (wymaga urządzenia).
- Wszystkie liczby w tabeli RAM to szacunki; nie należy ich cytować jako pomiarów.
