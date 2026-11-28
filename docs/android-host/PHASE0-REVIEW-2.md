# PHASE0-REVIEW-2 — ponowna weryfikacja Fazy 0 po poprawkach

| Pole | Wartość |
| --- | --- |
| Recenzja | druga runda po `PHASE0-REVIEW.md`; sprawdzane są dowody, nie deklaracje |
| Repozytorium | `C:\AI\HYDRA-POCKET`, HEAD `2c33ebe`, `git status`: tylko `?? docs/android-host/`, `?? pocket/` |
| Produkcja | `C:\AI\HYDRA`, HEAD `2c33ebe`, czyste drzewo |
| Data | 2026-11-27 |
| Metoda | przegląd linia po linii, test wzorca `grep`, `bash -n` 7/7, porównanie dokumentów, weryfikacja endpointów w kodzie API i dokumentacji pytest |
| Zmiany | wyłącznie ten plik; zero commitów, zero zmian w skryptach i kodzie |

**Werdykt: GO z warunkami.** B1, B3, B5, B6 są zamknięte dowodami; B2 jest zamknięte tylko częściowo (pytest zainstalowany, ale komenda w runbooku i w `install.sh` nadal nie zadziała), B4 jest zamknięte tylko częściowo (bateria przez `dumpsys`, który na Androidzie 14 zwykle odmawia). Doszły dwa nowe defekty ważne: brak sprzątania plików tymczasowych z sekretami przy błędzie oraz rozjazd metryki AC14 (PSS vs RSS w specyfikacji). Dokumenty nadal nie są spójne co do urządzenia (S8 vs S24 Ultra) i progu AC15 (29 vs 71).

## 0. Tabela B1–B6

| # | Poprzedni defekt | Status | Dowód |
| --- | --- | --- | --- |
| B1 | AC8: brak ścieżki pierwszego kodu parowania | **ZAMKNIĘTE** | `POC-RUNBOOK.md:335–359` używa admin API; `main.py:216` przyjmuje JSON `username/password`; `assistant.py:2628` przyjmuje sesję admina (`require_user` = sesja → device), więc `curl -b JAR` zadziała |
| B2 | AC15: brak pytest | **CZĘŚCIOWO — nadal blokujący** | pytest jest instalowany (`install.sh:198`), ale komenda `cd /opt/hydra/api && pytest tests` (`install.sh:273`, `POC-RUNBOOK.md:554`) nie doda `/opt/hydra/api` do `sys.path`: katalog `api/tests` nie ma `__init__.py`, więc pytest (tryb `prepend`) wstawia `api/tests`, a `from app import ...` kończy się `ModuleNotFoundError`. Dokumentacja pytest wprost: `pytest` vs `python -m pytest` różni się dodaniem cwd. Poprawka: `python -m pytest tests -q -rs` albo `PYTHONPATH=. pytest tests` |
| B3 | AC4: czas startu od startu skryptu | **ZAMKNIĘTE** (z jednym zastrzeżeniem) | `boot.sh:17–18` zapisuje `~/.hydra/boot.stamp`; `start.sh:40–41` `logs/start.stamp`; `start.sh:140–152` `logs/ready.stamp` po pierwszym `/healthz` 200; `measure.sh:162–198` liczy różnice z tych plików. Zastrzeżenie: gdy `ready.stamp` brak, `measure.sh:178–184` ustawia `ready_epoch = now`, czyli raportuje czas zawyżony (nie `n/a`) — patrz N2 |
| B4 | AC13: brak baterii % i restartów | **CZĘŚCIOWO** | `measure.sh:221–227,357–358,443–448` mierzy poziom baterii, a `:390–423,457` liczy restarty API i próbki `/healthz != 200`. Problem: `battery_level()` używa tylko `dumpsys battery`; na Androidzie 14 Termux bez uprawnienia DUMP zwykle dostaje `Permission Denial`, więc kolumna będzie `n/a` — a Termux:API jest już instalowany, więc brakuje fallbacku `termux-battery-status` |
| B5 | Brak kroków AC5/6/7/10/11 | **ZAMKNIĘTE** (AC7 z zastrzeżeniem) | `POC-RUNBOOK.md:294–312` (AC5 LAN), `:363–388` (AC6 + SSE), `:390–416` (AC7), `:418–428` (AC10), `:430–445` (AC11). Zastrzeżenie: AC7 w runbooku używa sesji admina (`-b "$JAR"`), a spec AC7 wymaga „ciasteczka urządzenia” — to nie ten sam dowód |
| B6 | `boot.sh` bez SVDIR / drugi runsvdir | **ZAMKNIĘTE** | `boot.sh:12` eksportuje `SVDIR`; `:27–37` uruchamia `service-daemon`, nie `runsvdir`; `POC-RUNBOOK.md:455–461` każe sprawdzić `pgrep -a runsvdir` = dokładnie jeden. Brak ręcznego `runsvdir` w skryptach (grep: tylko komentarz) |

## 1. Tabela W1–W11 i K1–K5

| # | Defekt | Status | Dowód |
| --- | --- | --- | --- |
| W1 | Bind całego `~/.hydra` rw | **ZAMKNIĘTE** | `service/run:81–84` binduje tylko `pocket.env` i `logs/`; `install.sh:158–164` tworzy punkt montowania pliku i katalog logów; `pgdata/` zostaje poza kontenerem |
| W2 | Sekrety w argv `sed` | **ZAMKNIĘTE, nowe ryzyko N1** | `install.sh:105–120` używa `sed -i -f` z plikiem 600; `:236–242` to samo dla tokenu nginx. Ale pliki `.env-render.sed` i `.nginx-render.sed` są usuwane tylko po sukcesie — brak trapa |
| W3 | Licznik błędów psql zawsze 0 | **ZAMKNIĘTE** | `schema-check.sh:33–37` regex `(^\|: )(error\|fatal\|panic):`; test syntetyczny: `psql:plik:12: ERROR: ...` → 1, `psql: error: connection ...` → 1 |
| W4 | RSS podwójnie liczony | **ZAMKNIĘTE, nowe ryzyko N3** | `measure.sh:84–110` liczy PSS z `smaps_rollup`/`smaps`, `VmRSS` tylko jako fallback; nagłówek tabeli `:368–372` to opisuje. Ale spec AC14 nadal mówi „RSS”, a próg 1,5 GB powstał dla RSS — PSS jest mniejszy, więc próg jest teraz luźniejszy |
| W5 | 20 płatnych requestów domyślnie | **ZAMKNIĘTE** | `measure.sh:46–48,290–292` — `--chat` wyłączony domyślnie; runbook `:519–528` jawnie ostrzega |
| W6 | Brak restartu shella po termux-services | **ZAMKNIĘTE** | `POC-RUNBOOK.md:245–254` — `exit`/`service-daemon start`, potem `rm down` i `sv up` |
| W7 | Brak Termux:API (APK) | **ZAMKNIĘTE** | `POC-RUNBOOK.md:37–39,56–57` |
| W8 | Usługa startuje przed `initdb` | **ZAMKNIĘTE** | `install.sh:249–256` tworzy `down`; runbook `:251,256–257` usuwa go po schemacie |
| W9 | Brak dowodu AC3 (import) | **ZAMKNIĘTE** | `install.sh:200–202` oraz `POC-RUNBOOK.md:134–136` |
| W10 | Baseline AC15 29 vs 71 | **OTWARTE** | `POC-RUNBOOK.md:558–563` mówi „nie zakładaj 29, jest 71 funkcji”, ale `POC-SPEC.md:92` nadal ma „29 passed” — dokumenty są sprzeczne |
| W11 | Geo bez `172.18/16` | **ZAMKNIĘTE** | `pocket/nginx/pocket.conf:25` zawiera wpis; 9/9 location i 4/4 nagłówki bez zmian |
| K1 | `nginx -t` przed renderem | **ZAMKNIĘTE** | `install.sh` ma już tylko jeden `nginx -t`, po wrenderowaniu (`:262`) |
| K2 | `PD_RUNTIME_DIR` | **OTWARTE (kosmetyczne)** | `install.sh:19` nadal używa `PROOT_RUNTIME_DIR`, nieudokumentowanego przez proot-distro; działa tylko domyślna ścieżka |
| K3 | Trap cleanup po starcie procesów | **ZAMKNIĘTE** | `start.sh:94–110` — trap przed startem uvicorna/nginx |
| K4 | Format pinu | **ZAMKNIĘTE** | `POC-RUNBOOK.md:321–326` — `sed 's/^.*=//'` i ostrzeżenie o całej linii |
| K5 | Zagnieżdżenie `adb push` | **ZAMKNIĘTE** | `POC-RUNBOOK.md:64–69` — `rm -rf` przed push |

## 2. Nowe ryzyka wprowadzone poprawkami

| # | Priorytet | Ryzyko | Dowód | Poprawka |
| --- | --- | --- | --- | --- |
| N1 | ważny | Plik tymczasowy z sekretami zostaje przy błędzie/przerwaniu. | `install.sh:107–120` i `:238–242` — `rm -f` tylko po sukcesie; brak `trap ... EXIT`; plik leży w `~/.hydra` (700), więc nie w repo, ale w kopii zapasowej home już tak | Dodać `trap 'rm -f "$sed_script" "$RENDER_SCRIPT"' EXIT` albo czyścić w `fail()` |
| N2 | ważny | AC4 przy braku `ready.stamp` raportuje zawyżony czas zamiast `n/a`. | `measure.sh:178–184` — brak znacznika → `wait_for_healthz` (0 s, bo już 200) → `ready_epoch = now`; wynik obejmuje czas od bootu do uruchomienia pomiaru, nie do gotowości API | Gdy `ready.stamp` brak: `BOOT_TO_READY="n/a"` (albo ponowny start usługi i pomiar od `start.stamp`) |
| N3 | ważny | AC14 mierzy PSS, a specyfikacja i punkt odcięcia mówią o RSS (1,5 / 1,7 GB). PSS ≤ RSS, więc próg stał się luźniejszy i nieporównywalny z wcześniejszymi szacunkami. | `POC-SPEC.md:91,100`; `measure.sh:84–110,453`; `POC-RUNBOOK.md:511–516` | Zaktualizować AC14 i §6 na PSS (i przeliczyć próg) albo raportować obie wartości |
| N4 | ważny | Bateria prawdopodobnie `n/a`: `dumpsys battery` wymaga uprawnienia DUMP, którego Termux nie ma; brak fallbacku przez Termux:API. | `measure.sh:221–227`; `POC-RUNBOOK.md:533` sam dopuszcza `n/a` dla dumpsys | Dodać `termux-battery-status` (JSON `percentage`) jako drugie źródło i oznaczyć źródło w tabeli |
| N5 | ważny | AC7 dowodzi kontraktu sesją admina, a spec wymaga ciasteczka urządzenia. | `POC-SPEC.md:84` vs `POC-RUNBOOK.md:392–416` (`-b "$JAR"`) | Po parowaniu (AC8) powtórzyć bootstrap/rozmowę z ciasteczkiem urządzenia (APK lub curl z cookie device) i to zapisać jako AC7 |
| N6 | kosmetyczny | Sekrety w plikach roboczych zostają po przerwaniu: `~/.hydra/api-auth` (klucz API), `~/.hydra/admin-cookies.txt` (sesja), `.login.json` przy Ctrl-C, `.api-auth-$STAMP` w `reports/` przy przerwaniu `--chat`. | `POC-RUNBOOK.md:297–299,342–350`; `measure.sh:288,299,319` | Dodać `trap`/`rm` po użyciu i wpis w runbooku „usuń po dowodach” |
| N7 | kosmetyczny | `.pgpass` (600) zostaje na stałe; to druga kopia hasła bazy poza `~/.hydra`, bez procedury usunięcia. | `install.sh:130–136`; `POC-RUNBOOK.md:142–143` | Udokumentować jako świadome (psql bez argv) i dodać `rm ~/.pgpass` do ewentualnego uninstallu |
| N8 | kosmetyczny | `pgrep` może nie istnieć w minimalnym Termuxie; runbook opiera AC12 na `pgrep -a runsvdir`. | `POC-RUNBOOK.md:461` | Dodać `pkg install procps` albo fallback `ps -A \| grep runsvdir` |
| N9 | kosmetyczny | AC12 każe porównać liczbę rozmów „z przed restartu”, ale runbook nie każe jej zapisać przed restartem. | `POC-RUNBOOK.md:464–467` | Dodać komendę przed restartem i zapis wartości |
| N10 | nierozstrzygalne bez urządzenia | Bind pojedynczych plików (`pocket.env`, `logs/`) w PRoot — mechanizm istnieje, ale na tym urządzeniu nieprzetestowany; runbook sam ma to jako otwarte pytanie. | `service/run:81–84`; `POC-RUNBOOK.md:615–616` | Test na S24: `sv up`, potem `cat /run/hydra-secrets/pocket.env \| wc -l` i start API |
| N11 | kosmetyczny | `healthcheck.sh` ma zaszyte 30 tabel; każda przyszła zmiana schematu da fałszywy FAIL. | `healthcheck.sh:15,58` | Przenieść oczekiwanie do env lub liczyć z `schema.sql` |

## 3. Spójność dokumentów

| Dokument | Problem | Dowód |
| --- | --- | --- |
| `POC-SPEC.md` | Nadal opisuje **S8 4 GB** jako urządzenie docelowe (sekcje 1, 2, 7), podczas gdy runbook i `measure.sh` mówią o **S24 Ultra 12 GB** jako pierwszym urządzeniu. | `POC-SPEC.md:10,19,28,73,111,115` vs `POC-RUNBOOK.md:1–7`, `measure.sh:365–366` |
| `MISSION.md` | Cel misji to nadal „Samsung Galaxy S8, 4 GB”; brak S24 Ultra i nowej kolejności urządzeń. | `MISSION.md:3,25` |
| `INSTALLER-SPEC.md` | „Test na S8 jako pierwszym urządzeniem” sprzeczne z runbookiem (S24 Ultra pierwszy; S8 opcjonalny). | `INSTALLER-SPEC.md:86` vs `POC-RUNBOOK.md:5–7` |
| `POC-SPEC.md` AC15 | Nadal „29 passed” mimo deklaracji Product Partnera i zdania w runbooku o 71 funkcjach. | `POC-SPEC.md:92` vs `POC-RUNBOOK.md:558–563` |
| `POC-SPEC.md` AC14 i §6 | „Szczyt RSS” i próg 1,7 GB, a `measure.sh` mierzy PSS i porównuje z 1,5 GB. | `POC-SPEC.md:91,100` vs `measure.sh:453`, `POC-RUNBOOK.md:511–516` |
| `POC-SPEC.md` §4 | Nadal „`start.sh` startuje Postgres”, a faktycznie robi to `service/run`; runbook to dokumentuje, spec nie. | `POC-SPEC.md:54` vs `POC-RUNBOOK.md:269–272` |
| `INSTALLER-SPEC.md` | Spójny z resztą poza S8 (wyżej); „Android 7+” i „4 GB” to minima, nie sprzeczność z S24. | — |

Wniosek: dokumenty wymagają jednej decyzji Product Partnera (S24 Ultra jako pierwsze urządzenie, S8 jako opcjonalny) i trzech poprawek liczbowych (AC14 PSS/RSS, AC15 baseline, §4 kolejność startu).

## 4. Stan repo i ograniczenia misji

- `C:\AI\HYDRA-POCKET`: HEAD `2c33ebe`; `git status` tylko `?? docs/android-host/` i `?? pocket/`; brak zmian w `api/`, `android/`, `scripts/`, `nginx/`, `dashboard/`; zero commitów.
- `C:\AI\HYDRA`: HEAD `2c33ebe`, czyste drzewo.
- Skrypty: `bash -n` 7/7 (bash 5.2.26), LF w 9 plikach, brak odwołań do Dockera, brak realnych sekretów (tylko `CHANGE_ME_*`).
- `proot-distro install debian:12 --name hydra`, `login --bind SRC:DST`, oba layouty rootfs — nadal poprawne; bez zmian.

## 5. Co jest gotowe do Fazy 1 na S24 Ultra, a co musi poczekać

**Gotowe:** instalacja (pakiety, kontener, venv, wheels-only, import check), nginx z 9/9 location i tokenem, usługa runit z `down` do initdb, `boot.sh` z SVDIR i `service-daemon`, healthcheck, schema-check z poprawnym licznikiem błędów, runbook od zera do AC1–AC12 z komendami, pomiar PSS/temperatury/restartów/`/healthz`.

**Musi poczekać:** uruchomienie pytest na urządzeniu (komenda do poprawy), dowód AC13 z baterią (fallback `termux-battery-status`), decyzja o metryce AC14 (PSS vs RSS), dowód AC7 ciasteczkiem urządzenia, oraz ujednolicenie dokumentów (S24/S8, 29/71, §4). Bez tych pięciu rzeczy Faza 1 da wyniki, których nie da się jednoznacznie przypisać do AC.

## 6. Warunki go/no-go

**GO** na Fazę 1 po:
1. poprawie komendy pytest na `python -m pytest tests -q -rs` (albo `PYTHONPATH=.`), w `install.sh` i runbooku;
2. dodaniu fallbacku `termux-battery-status` do `measure.sh`;
3. decyzji i zapisie metryki AC14 (PSS) oraz progu w specyfikacji;
4. oznaczeniu AC7 jako testu z ciasteczkiem urządzenia po parowaniu;
5. ujednoliceniu S24 Ultra / S8 i baseline’u AC15 w `POC-SPEC.md` i `MISSION.md`.

**NO-GO**, jeśli Faza 1 miałaby się odbyć z komendą pytest, która nie importuje `app`, i bez źródła baterii — wtedy AC13 i AC15 byłyby „zaliczone” tylko deklaracją, nie dowodem.

## 7. Czego nie da się sprawdzić bez urządzenia

1. Czy PRoot binduje pojedynczy plik `pocket.env` i czy API go widzi (N10).
2. Czy `dumpsys battery`/`dumpsys meminfo` są dozwolone dla Termux na One UI (N4).
3. Czy `service-daemon` + Termux:Boot dają dokładnie jeden `runsvdir` (B6).
4. Czy nginx w PRoot startuje z `user www-data` (setuid).
5. Czy PostgreSQL 18.7 startuje z `dynamic_shared_memory_type=posix`.
6. Czy `python -m pytest` przechodzi na urządzeniu i jaki jest realny baseline (W10).

## 8. Źródła sprawdzone w tej rundzie

- Lokalne: wszystkie `pocket/*`, `POC-SPEC.md`, `POC-RUNBOOK.md`, `MISSION.md`, `INSTALLER-SPEC.md`, `api/app/{main,assistant,auth}.py`, `api/tests/*`, `pocket/nginx/pocket.conf`.
- Zewnętrzne: dokumentacja pytest „pytest import mechanisms and sys.path/PYTHONPATH” (tryb `prepend`, różnica `pytest` vs `python -m pytest`), README proot-distro, termux-services `start-services.sh`/`service-daemon` (z pierwszej rundy).
- Testy lokalne: `bash -n` 7/7; regex licznika błędów na dwóch syntetycznych logach; brak CRLF.
