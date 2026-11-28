# ARCH-REVIEW — HYDRA Pocket (niezależny review audytu)

| Pole | Wartość |
| --- | --- |
| Recenzowany dokument | `docs/android-host/ARCH-AUDIT.md` (282 linie w pliku, nagłówek deklaruje 227) |
| Repozytorium | `C:\AI\HYDRA-POCKET`, HEAD `2c33ebe`, branch `master` |
| Produkcja (tylko odczyt) | `C:\AI\HYDRA`, HEAD `2c33ebe`, czyste drzewo |
| Data review | 2026-11-27 |
| Metoda | ponowne przeliczenie liczb z kodu, przegląd wskazanych linii, weryfikacja źródeł zewnętrznych (PyPI JSON, GitHub raw, Tailscale KB) |
| Zakres zmian | wyłącznie ten plik; brak commitów, brak zmian w `api/`, `android/`, `scripts/`, brak połączeń z S8/Pi/tailnetem |

**Werdykt: GO z warunkami.** Audyt jest w większości poprawny i uczciwie oznacza szacunki, ale zawiera trzy twierdzenia, które należy poprawić przed użyciem go jako podstawy implementacji (pkt 4, 7, 11), jedną lukę blokującą start POC (`HYDRA_ADMIN_PASSWORD`) i jeden wewnętrznie sprzeczny próg (1,3 GB vs 1,5 GB).

## 0. Bilans werdyktów

| # | Punkt review | Werdykt |
| --- | --- | --- |
| 1 | Kontrakt klientów / wystarczy `baseUrl` | POTWIERDZONE z korektą (`/dashboard/` OBALONE) |
| 2 | `direct` domyślny, LiteLLM zbędny, `/health` | POTWIERDZONE z korektą (brak fałszywego statusu, ale jest fail w checks i do 5 s) |
| 3 | „Blocker to PostgreSQL, nie Python”; semafory / `--sysvipc` | POTWIERDZONE co do ryzyka; OBALONE uzasadnienie „semantyka nieopisana” |
| 4 | Wheels manylinux aarch64 bez kompilacji | POTWIERDZONE co do dostępności; OBALONA wersja `onnxruntime 1.32.0` |
| 5 | Liczby wariantu B | POTWIERDZONE, jedna rozbieżność > 10% (`interval`: 19 vs 15) |
| 6 | Loopback = tailnet, potrzebny kod parowania | POTWIERDZONE |
| 7 | `/proc` w PRoot psuje System Health | **OBALONE** (domyślny `/hostfs` daje `None`, panel pokazuje „-”) |
| 8 | Budżet RAM 350–500 MB | NIEROZSTRZYGALNE (szacunki; brak pomiaru) |
| 9 | Kryteria POC i punkty odcięcia | POTWIERDZONE z brakami i sprzecznością progów |
| 10 | Zakres POC (kompletny, bez zbędnych rzeczy) | POTWIERDZONE z luką: brak `HYDRA_ADMIN_PASSWORD` i weryfikacji dashboardu/parowania |
| 11 | Twierdzenia bez źródła / poza źródłem | **OBALONE częściowo** (4 przypadki, w tym 2 istotne) |

Bilans: 8 punktów potwierdzonych (z korektami), 2 obalone, 1 nierozstrzygalne. Szczegóły niżej.

## 1. Stan repo — sprawdzony

- `C:\AI\HYDRA-POCKET`: `git status` pokazuje wyłącznie `?? docs/android-host/`; `git rev-parse HEAD` = `2c33ebeaf7abfdf705fc47e7d9fc80aba606f81e`; brak zmian w kodzie poza tym katalogiem.
- `C:\AI\HYDRA`: `git status --porcelain` puste, HEAD `2c33ebe`.
- Audyt deklaruje 227 linii; plik ma 282 linie. To nie defekt merytoryczny, ale metadana do poprawy.

## 2. Ustalenia szczegółowe

### 2.1 Punkt 1 — kontrakt klientów i „wystarczy baseUrl”

**POTWIERDZONE w kodzie, niepełne w konfiguracji.**

- `android/app/src/main/java/net/hydra/assistant/data/Api.kt:62` — `configure(baseUrl, pin, insecure)` ustawia adres w czasie działania; wywołania w `AppViewModel.kt:212` i `:231`. Ten sam APK może wskazać telefon bez przebudowy. `url(path)` (`Api.kt:396`) składa ścieżki względem `baseUrl`.
- Ścieżki klienta to `/assistant/api/...` (np. `Api.kt:77,87,95`), a `/v1/*` jest po stronie serwera (`api/app/main.py:132,138,164,184`). Nginx ma `location /assistant/api/`, `/v1/`, `/app/` (`nginx/hydra-locations.conf`).
- **OBALONE: `/dashboard/`.** Nginx nie ma takiej lokalizacji; dashboard jest serwowany z `/` (`location /`, `root /usr/share/nginx/html`, wolumen `./dashboard`). Produkcja wprost wymaga, żeby `/dashboard/` zwracało 404 (`docs/HANDOVER.md:80`, `docs/PROJECT_STATE.md:40`). Zdanie z tabeli audytu (linia 52) i z punktu 1 zlecenia o `/dashboard` w nginx jest nieprawdziwe.
- Korekta do zdania „wystarczy zmiana `baseUrl`”: w kodzie tak, ale na telefonie trzeba jeszcze (a) podać pin certyfikatu albo `insecure`, (b) przejść onboarding kodem parowania, (c) podmienić w nginx upstream, porty i certyfikat. To nadal zero zmian w kodzie aplikacji i serwera — wniosek audytu się broni, ale lista warunków jest niepełna.
- Dodatkowo: `TlsPolicy` (`Api.kt:472–506`) przy pinie wyłącza weryfikację hostname (`hostnameVerifier { _, _ -> true }`), więc `https://127.0.0.1:8443` z self-signed certyfikatem zadziała.

### 2.2 Punkt 2 — `direct`, LiteLLM i `/health`

**POTWIERDZONE z korektą.**

- `api/app/orchestrator.py:26` — `EXECUTION = os.getenv("HYDRA_EXECUTION", "direct")`; `:339` — gałąź `if EXECUTION == "litellm"`. Domyślnie direct, LiteLLM opcjonalny; ścieżki `/v1/*` bez zmian.
- `api/app/main.py:107–126`: `/health` liczy `overall = database.ok and gateway.ok`; LiteLLM jest osobnym wpisem `checks["litellm"]`. **Brak LiteLLM nie zmienia `status`** — więc „fałszywy alarm health” w rozumieniu statusu jest nieprawdziwy. Ale:
  - `main.py:117–121` woła `httpx` z `timeout=5`, więc każde `/health` może czekać do 5 s na nieistniejący host;
  - dashboard (`dashboard/app.js:796–807`) pokazuje wszystkie `checks`, więc LiteLLM będzie widoczny jako czerwone `fail`.
  - Zdanie „kosmetyka” (audyt, linia 48) jest zbyt łagodne: to widoczny fail + opóźnienie, nie zerowy koszt.
- Ważniejsze: przy braku klucza dostawcy `gateway.ok = bool(candidates)` da `false` i status `degraded` — niezależnie od LiteLLM. Audyt tego nie rozdziela.

### 2.3 Punkt 3 — semafory SysV i `--sysvipc`

**POTWIERDZONE co do ryzyka, OBALONE co do uzasadnienia.**

- Termux `packages/postgresql/build.sh` (master, sprawdzony 2026-11-27): `TERMUX_PKG_VERSION="18.7"`, `USE_UNNAMED_POSIX_SEMAPHORES=1` z komentarzem „Avoid using System V semaphores which are disabled on Android”, zależność `libandroid-shmem`. Dokładnie jak w audycie; źródło jest aktualne, nie nieaktualne.
- `libandroid-shmem` emuluje SysV shm przez ashmem — zgodne z opisem.
- **OBALONE:** „PRoot ma flagę `--sysvipc`, ale jej semantyka nie jest opisana w README projektu” (audyt, linia 113). README proot-distro (master) opisuje `--no-sysvipc` jako „Disable System V IPC emulation” i pokazuje, że `--sysvipc` jest domyślnie włączony w `proot-distro login`. Semantyka jest więc opisana; otwarte pozostaje tylko, czy emulacja wystarcza PostgreSQL — i to nadal wymaga testu (słusznie NIEROZSTRZYGALNE).
- Wniosek „blocker to PostgreSQL, nie Python” podtrzymuję: ryzyko startu stockowego PG w PRoot jest realne (`/dev/shm`, `dynamic_shared_memory_type=posix`), a Python w PRoot ma wheels.

### 2.4 Punkt 4 — wheels

**POTWIERDZONE co do dostępności, OBALONA konkretna wersja.**

Sprawdzone w PyPI JSON (2026-11-27), pliki `aarch64`:

| Pakiet | Wersja z audytu | Wynik |
| --- | --- | --- |
| pydantic-core | 2.50.5 | `manylinux2014_aarch64` cp311/cp312 — OK |
| psycopg-binary | 3.3.9 | `manylinux_2_27/2_28_aarch64` cp311/cp312 — OK (glibc ≥ 2.28) |
| cryptography | 46.0.6 | `manylinux_2_17/2_28_aarch64` abi3 — OK |
| argon2-cffi-bindings | 26.2.0 | `cp310-abi3-manylinux_2_26/2_28_aarch64` — OK |
| tokenizers | 0.23.3 | `cp310-abi3-manylinux_2_17/2014_aarch64` — OK |
| PyYAML | 6.0.4 | `manylinux2014/2_17/2_28_aarch64` cp311/cp312 — OK |
| fastembed | 0.9.1 | `py3-none-any` — OK; `requires_python >= 3.10` |
| onnxruntime | **1.32.0** | wheel istnieje, **ale jest niezgodny z fastembed 0.9.1** |

**OBALONE:** `fastembed 0.9.1` wymaga `onnxruntime >= 1.17, < 1.24` (dla Pythona 3.11–3.12, z wykluczeniem 1.20.0, 1.24.0, 1.24.1). Wersja 1.32.0 **nie zostanie** zainstalowana przez resolver i nie jest zgodna. Poprawny pin to np. `onnxruntime==1.23.2` — wheel `manylinux_2_27/2_28_aarch64` cp311/cp312 istnieje. Sam wniosek „wszystkie wheels bez kompilacji” się broni, ale dowód w tabeli (linia 45) jest błędny i wewnętrznie sprzeczny z własną uwagą „trzeba przypiąć wersję zgodną z fastembed”.

Uwaga: `argon2-cffi` w `api/requirements.txt` jest pinowane `<26`, więc trafi 25.1.0 + bindings 26.2.0; to działa, ale opis w audycie sugeruje wersję bindings bez kontekstu pinu.

Nie udało się ponownie pobrać `packages.debian.org` (blokada automatycznego dostępu). Twierdzenia „bookworm: Python 3.11.2, glibc 2.36” przyjmuję jako znany stan bookworm, ale w tym review nie mam na nie świeżego dowodu — do potwierdzenia jednym `apt policy python3 libc6` na urządzeniu.

### 2.5 Punkt 5 — liczby wariantu B

Przeliczone na `api/app/*.py` + `api/app/schema.sql`, po wystąpieniach:

| Miara | Audyt | Przeliczone | Różnica |
| --- | --- | --- | --- |
| `CREATE TABLE` | 30 | 30 | 0% |
| `db.execute/fetch_all/fetch_one` | 236 | 232 | −1,7% |
| kolumny `JSONB` (schema) | 16 | 15 | −6,3% |
| `ON CONFLICT` | 18 | 18 | 0% |
| `RETURNING` | 10 | 10 | 0% |
| `ANY(...)` | 16 | 16 | 0% |
| `to_tsvector` (py + schema) | 4 | 4 (2+2) | 0% |
| literały `interval '...'` | 19 | 15 | **−21%** |
| `now()` (py + schema) | 126 | 129 (96+33) | +2,4% |

**POTWIERDZONE z jedną rozbieżnością > 10%:** `interval` (19 vs 15). Reszta w granicy błędu zliczania; audyt nie podaje jednak zakresu zliczania, więc liczb nie da się odtworzyć bez zgadywania. Zalecenie: dopisać „liczone w `api/app/*.py` + `schema.sql`” i poprawić `interval` na 15.

### 2.6 Punkt 6 — loopback = tailnet

**POTWIERDZONE.**

- `api/app/devices.py:222` — `if ip.is_loopback or ip in 100.64.0.0/10: return "tailnet"`.
- `devices.py:272` — w `enrollment_allowed` loopback jest jawnie odrzucany; dodatkowo `origin(request) != "lan"` (`:265`).
- `nginx/templates/default.conf.template` — `geo $realip_remote_addr` mapuje `127.0.0.0/8` i `::1/128` na `tailnet`; nginx nadpisuje `X-Hydra-Origin`, więc klient tego nie obejdzie.
- Wniosek „na tym samym telefonie trzeba kodu parowania” jest poprawny i nie łamie kontraktu: kod parowania istnieje (`devices.new_pairing_code`, TTL 10 min), a klient ma endpoint `Api.kt:118`. To zmiana procesu, nie kodu.
- Warunek: w POC trzeba ustawić `HYDRA_PROXY_TOKEN` albo liczyć się z tym, że API nie zaufa nagłówkom proxy i i tak zakwalifikuje połączenie jako `tailnet` — wynik (parowanie) jest ten sam, ale `X-Real-IP` przestaje działać i rate-limit widzi jeden adres. Warto to jawnie skonfigurować.

### 2.7 Punkt 7 — `/proc` w PRoot a System Health

**OBALONE.**

- `api/app/system.py` nie czyta `/proc` bezpośrednio: `HOST = Path(settings.host_prefix)` i `_read("/proc/stat")` → `/hostfs/proc/stat`.
- `api/app/config.py:48` — `host_prefix=os.getenv("HYDRA_HOST_PREFIX", "/hostfs")`. POC (sekcja 6.1) nie ustawia tej zmiennej, a w PRoot `/hostfs` nie istnieje → `_read` zwraca `""` → `cpu_percent()`, `memory()`, `uptime_seconds()`, `load_average()` zwracają `None`/`0`.
- Dashboard renderuje brak danych jako `-`: `fmtPct(null) → "-"` (`dashboard/app.js:52`), karta pamięci używa `mem.percent` (`:236,780`), uptime `sys.uptime_text || "-"` (`:249`). Czyli **panel pokaże „-”, nie fałszywe liczby**.
- Twierdzenie audytu „panel pokaże nieprawdę” (linia 26, 58) jest prawdziwe tylko przy `HYDRA_HOST_PREFIX=/`, czego POC nie robi. Wniosek „NIE bez zmian” jest zbyt ostry: bez zmian kodu i UI metryki są już niedostępne. Jedyne, co warto dodać, to wpis w README, że na hoście telefonu metryki hosta są puste — nie zmiana w `system.py`.
- Konsekwencja dla POC: nie planować pracy „oznacz metryki jako niedostępne”; zamiast tego jedna linia dokumentacji.

### 2.8 Punkt 8 — budżet RAM

**NIEROZSTRZYGALNE.** Wszystkie składniki są szacunkami, a audyt sam to zastrzega (sekcja 3.2, linia 71). Ocena rzędu wielkości:

- Python + FastAPI + uvicorn 100–160 MB: prawdopodobne, ale przy imporcie `numpy`/`onnxruntime` dolna granica może być wyższa; błąd rzędu 1,3×.
- PostgreSQL 180–260 MB przy `shared_buffers=96MB`: wiarygodne, ale `shared_buffers` jest pamięcią współdzieloną i część RSS może być liczona podwójnie; realny szczyt przy `max_connections=15` i VACUUM może wyjść wyżej.
- ONNX + model 300–450 MB: wiarygodne; model 224 MB to plik, nie RSS — aktywacje i tokenizer dodają nieproporcjonalnie mało, ale pierwszy `embed` może skoczyć.
- Suma 350–500 MB bez embeddingów: **prawdopodobna, ale to dolna granica scenariusza „wszystko już załadowane i nic nie robi”**; pod obciążeniem i po 1 h realny szczyt może być 1,3–1,7× wyższy.
- Najbardziej ryzykowny element to nie suma RSS, lecz polityka Androida/Samsunga: zabicie Termuxa zależy od priorytetu procesu i Doze, nie od 1,2 GB.
- Błąd rzędu wielkości: pojedyncze setki MB (do ~2×) — wystarczający, by próg 1,3 GB był mylący bez pomiaru.

### 2.9 Punkt 9 — kryteria POC i punkty odcięcia

**POTWIERDZONE z brakami.**

Kryteria w 6.3 są mierzalne, ale:

- **Sprzeczność progów:** AC „RSS < 1,3 GB po 1 h” vs punkt odcięcia „RSS > 1,5 GB w spoczynku”. Przy 1,4 GB POC przechodzi AC, a jednocześnie spełnia warunek „stop”. Trzeba jeden próg i jedną definicję (szczyt vs spoczynek).
- **`/healthz < 60 s` jest na granicy:** `db.wait_ready` ma 30 prób × 2 s = do 60 s (`api/app/db.py`), a dopiero potem startuje API. Zimny start z wolnym Postgresem może wyczerpać cały budżet, zanim `/healthz` w ogóle powstanie. Próg powinien być liczony od zakończenia startu usług albo podniesiony.
- **Brak kryterium zgodności API:** żadne AC nie sprawdza `/v1/models`, streamingu, `/assistant/api/bootstrap`, `/app/` ani dashboardu `/`. „Jedna rozmowa” nie wystarcza do stwierdzenia „kontrakt zachowany”.
- **Brak kryterium bezpieczeństwa:** brak testu, że API/DB nie są wystawione poza loopback, że panel wymaga logowania, że pin TLS jest wymuszony, że brak publicznej ekspozycji.
- **Brak izolacji użytkowników:** HYDRA ma role/`owner_id`; POC zakłada jednego użytkownika i tego nie testuje. Dla „hosta domowego” to może być akceptowalne, ale musi być świadomą decyzją, nie przemilczeniem.
- **Brak trwałości danych po restarcie:** AC sprawdza powrót usługi, nie to, czy rozmowa i ustawienia przeżywają restart.
- **8 h bezczynności** mierzy tylko „brak restartu”; brak progu na baterię (%/h) i temperaturę, które są w ryzykach, ale nie w AC.

### 2.10 Punkt 10 — zakres POC

**POTWIERDZONE z luką blokującą.**

- POC nie buduje LiteLLM, n8n, embeddingów ani migracji danych — słusznie; nie ma tam rzeczy zbędnych.
- **Luka blokująca:** na pustej bazie `auth.ensure_admin()` wymaga `HYDRA_ADMIN_PASSWORD`; bez niego podnosi `RuntimeError("no admin hash and no HYDRA_ADMIN_PASSWORD to bootstrap from")` i API nie wystartuje. Sekcja 6.1 (punkt 5) nie wymienia tej zmiennej. To nie jest „nice to have” — to warunek pierwszego startu i logowania do dashboardu, z którego generuje się kod parowania.
- Brak w AC: `/app/` i dashboard (`/`), `/v1/models`, streaming, para urządzeń (pairing), powiadomienia (endpoint historii) — a klient APK z nich korzysta.
- Brak w POC: test, że po restarcie telefonu baza i dane wracają (tylko „usługa wraca”).
- Niepotrzebne w POC, ale nieszkodliwe: pełny nginx z TLS jest konieczny dla pinu; VAPID/Web Push można pominąć, jeśli AC nie wymaga powiadomień.

### 2.11 Punkt 11 — źródła i cytaty

**OBALONE częściowo.** Cztery przypadki:

1. **Linia 113:** „semantyka `--sysvipc` nie jest opisana w README projektu” — nieprawda; README proot-distro opisuje `--sysvipc`/`--no-sysvipc` jako emulację System V IPC i domyślne włączenie.
2. **Linia 45:** `onnxruntime 1.32.0` jako dowód „OK” — niezgodne z `fastembed 0.9.1` (`<1.24`). Poprawny pin: 1.23.2.
3. **Linia 58:** „`api/app/system.py` czyta `/proc/stat`…” — czyta `$HYDRA_HOST_PREFIX/proc/stat` (domyślnie `/hostfs`), nie `/proc`.
4. **Linia 52:** „Dashboard `/dashboard/` … `alias /usr/share/nginx/webapp/`” — `/dashboard/` nie istnieje w nginx; `alias` dotyczy wyłącznie `/app/`; produkcja celowo zwraca 404 dla `/dashboard/`.

Dodatkowo nieścisłość bez konsekwencji: „`/health` doda 5 s opóźnienia” (linia 48) — to jest **do** 5 s (timeout), nie stałe 5 s.

Cytaty, które sprawdziłem i są wierne: komentarz `USE_UNNAMED_POSIX_SEMAPHORES` (build.sh), „starting service supervisors … is generally not possible” i „Fixed system statistics on Termux” (README proot-distro), „There is no CLI support for iOS and Android” (Tailscale KB), `minSdkVersion=21` (termux-app `gradle.properties`), `PROJECT_STATE.md:217` o powiadomieniu „not implemented”.

## 3. Konkretne poprawki w audycie

1. **Linia 52** — zamień wiersz tabeli na: „Dashboard `/` (root `dashboard/`) i SPA `/app/` (alias `webapp/`)”; usuń `/dashboard/` z listy ścieżek. W punkcie 1 zlecenia też.
2. **Linia 45** — zamień `onnxruntime 1.32.0` na `onnxruntime 1.23.2` (albo „dowolna 1.17–1.23.x zgodna z fastembed”), z adnotacją, że 1.32 jest wykluczony przez pin fastembed.
3. **Linie 26 i 58** — zamień „panel pokaże nieprawdę” na: „przy domyślnym `HYDRA_HOST_PREFIX=/hostfs` metryki są `None` i panel pokazuje «-»; fałszywe wartości pojawią się tylko po ustawieniu prefiksu na `/`”. Zmień status z „NIE (bez zmian)” na „OK (metryki puste)”.
4. **Linia 113** — zamień na: „README proot-distro opisuje `--sysvipc` jako emulację System V IPC; nie wiadomo, czy wystarcza PostgreSQL — to wymaga testu”.
5. **Linia 48** — zamień „doda 5 s opóźnienia — kosmetyka” na „może dodać do 5 s do `/health` i pokaże fail w «Service checks», choć `status` pozostaje `ok`”.
6. **Sekcja 6.1, punkt 5** — dodaj `HYDRA_ADMIN_PASSWORD` (wymagane na pustej bazie) i `HYDRA_PROXY_TOKEN` (dla `X-Real-IP`/rate-limit).
7. **Sekcja 6.3** — dodaj kryteria: (a) `/v1/models` i `/v1/chat/completions` (także streaming) z APK i z LAN; (b) `/app/` i dashboard `/` ładują się, logowanie admina działa, kod parowania działa; (c) po restarcie telefonu dane (rozmowa, ustawienia) są obecne; (d) API i DB nie są osiągalne spoza loopbacku/tailnetu; (e) pin TLS jest wymuszony (bez `insecure`).
8. **Sekcja 6.3 vs 8** — ujednolić próg RSS: jedno AC (np. „szczyt RSS < 1,5 GB w 1. godzinie”) i jeden punkt odcięcia („> 1,7 GB albo OOM”).
9. **Sekcja 6.3** — `/healthz < 60 s` licz od zakończenia `db.wait_ready`, albo podnieś do 120 s; obecnie próg pokrywa się z maksymalnym czasem oczekiwania na bazę.
10. **Sekcja 2, wiersz PostgreSQL** — dopisz, że 15 vs 19 `interval` i 16 vs 15 `JSONB` to liczby przybliżone, oraz podaj zakres zliczania.

## 4. Czego nie da się rozstrzygnąć bez S8

| # | Hipoteza | Test na S8 | Próg |
| --- | --- | --- | --- |
| 1 | Termuxowy PostgreSQL 18.7 startuje i przyjmuje schemat | `initdb`, `pg_ctl start`, `psql -v ON_ERROR_STOP=1 -f schema.sql` | start < 15 min; 0 błędów semantyki (nie 3) |
| 2 | Stockowy PG w PRoot (`--sysvipc`) w ogóle startuje | `apt install postgresql`, `pg_ctlcluster start`, `psql -c 'select 1'` | start < 15 min |
| 3 | Wszystkie wheels instalują się bez kompilacji | `pip install --only-binary=:all: -r requirements.txt` z pinem `onnxruntime==1.23.2` | brak wywołań `rustc`/`gcc` |
| 4 | Realny RSS zestawu i temperatura | `dumpsys meminfo`, RSS per proces, `thermal_zone*/temp` po 1 h | szczyt < 1,5 GB; temp < 45 °C |
| 5 | Termux przeżywa 8 h na zasilaniu i po restarcie | `dumpsys deviceidle`, `ps`, restart telefonu | usługa wraca bez ręcznego logowania |
| 6 | Klient APK działa przez `https://127.0.0.1:8443` z pinem i parowaniem | onboarding + rozmowa + `/v1/models` | 200 i poprawny JSON, brak błędu TLS |

## 5. Warunki go/no-go

**GO** na POC wariantu A2, jeśli spełnione są wszystkie poniższe:

1. **Poprawki audytu** z sekcji 3 (co najmniej punkty 2, 3, 6, 7) — bez nich zespół będzie instalował niezgodny `onnxruntime` i „naprawiał” metryki, które już są bezpieczne.
2. **POC zawiera `HYDRA_ADMIN_PASSWORD`** i krok logowania do dashboardu oraz wygenerowania kodu parowania; inaczej pierwszy start kończy się `RuntimeError`.
3. **Jeden próg RSS** (1,5 GB szczyt) zamiast dwóch sprzecznych (1,3/1,5).
4. **AC obejmuje kontrakt** (`/v1/models`, `/v1/chat`, streaming, `/app/`, dashboard `/`) oraz bezpieczeństwo (loopback/tailnet, auth, pin), a nie tylko `/healthz` i jedną rozmowę.
5. **Przed implementacją zmierzone** cztery rzeczy z sekcji 1.10 audytu (start PG, RSS, pierwszy embedding, 8 h) — bez tego POC jest hipotezą, nie planem.
6. **Zero zmian w kodzie** poza ewentualnym `devices.origin` (którego — jak pokazuje pkt 6 — nie trzeba ruszać, jeśli użyje się kodu parowania).

**NO-GO**, jeśli po 2 dniach PG nie startuje w żadnym wariancie, schemat na PG 18 wymaga więcej niż kosmetycznych poprawek, albo telefon nie utrzymuje usługi 8 h po wyłączeniu optymalizacji baterii — te punkty odcięcia z audytu (sekcja 8) podtrzymuję.

## 6. Źródła sprawdzone w tym review

- Lokalne: `api/app/{orchestrator,main,devices,system,config,embeddings,auth,db}.py`, `api/app/schema.sql`, `api/requirements.txt`, `api/Dockerfile`, `docker-compose.yml`, `nginx/templates/default.conf.template`, `nginx/hydra-locations.conf`, `dashboard/app.js`, `android/.../Api.kt`, `AppViewModel.kt`, `ARCHITECTURE.md`, `docs/PROJECT_STATE.md`, `docs/HANDOVER.md`, `docs/PROJECT_CONTEXT.md`.
- Zewnętrzne (2026-11-27): PyPI JSON API (`fastembed`, `onnxruntime`, `psycopg-binary`, `cryptography`, `argon2-cffi-bindings`, `pydantic-core`, `tokenizers`, `pyyaml`, `argon2-cffi`); raw GitHub: `termux/termux-packages/packages/postgresql/build.sh`, `termux/proot-distro/README.md`, `termux/termux-app/gradle.properties`; `tailscale.com/kb/1080/cli`.
- Nie udało się pobrać: `packages.debian.org` (blokada automatycznego dostępu) — wersje Pythona 3.11.2 i glibc 2.36 w bookworm pozostają niepotwierdzone w tym review.

## 7. Ograniczenia tego review

- Brak urządzenia: żadnych pomiarów RSS, temperatury, wydajności, startu Postgresa.
- Brak dostępu do `packages.debian.org` i do pełnego drzewa źródeł PRoot (tylko README).
- Nie testowano schematu na PostgreSQL 18.
- Nie weryfikowano fizycznie, czy PRoot `--sysvipc` wystarcza PostgreSQL — to nadal wymaga S8.
