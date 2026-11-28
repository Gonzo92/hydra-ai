# PHASE0-REVIEW-3 — finalna weryfikacja zawężona

| Pole | Wartość |
| --- | --- |
| Zakres | tylko B2, B4/N4, N1, N2, N5 oraz zgodność runbooka z nowym AC8/AC15 |
| Repozytorium | `C:\AI\HYDRA-POCKET`, HEAD `2c33ebe`; `git status`: tylko `?? docs/android-host/`, `?? pocket/` |
| Produkcja | `C:\AI\HYDRA`, HEAD `2c33ebe`, czyste drzewo |
| Data | 2026-11-27 |
| Zmiany | wyłącznie ten plik; zero commitów, zero zmian w skryptach |

## 1. Wynik punkt po punkcie

| # | Co sprawdzane | Werdykt | Dowód |
| --- | --- | --- | --- |
| 1 | B2: komenda pytest i import `app` | **ZAMKNIĘTE** | `install.sh:213` instaluje `pytest>=8,<9` w tym samym provisioning; `install.sh:289` i `POC-RUNBOOK.md:591` używają `cd /opt/hydra/api && /opt/hydra-venv/bin/python -m pytest tests -q -rs`. `python -m pytest` dodaje cwd (`/opt/hydra/api`) do `sys.path`, więc `from app import ...` znajduje pakiet `api/app`; brakuje już tylko wcześniejszego problemu z gołym `pytest` |
| 2 | B4/N4: bateria | **ZAMKNIĘTE** | `measure.sh:208–240` — `dumpsys battery`, potem `termux-battery-status`; wartość przyjmowana tylko cyframi, w przeciwnym razie `n/a`; `BATT_SOURCE` = `dumpsys`/`termux-api`/`none`. Kolumna „bateria źródło” w nagłówku (`:397`) i w każdym wierszu (`:450`), podsumowanie podaje źródło startu i końca (`:470`). Brak cichego podstawiania: brak danych = `n/a` |
| 3 | N1: trap na pliki `.sed` z sekretami | **ZAMKNIĘTE** | `install.sh:44–54` — tablica `TEMP_SECRET_FILES` + `cleanup_temp_files` + `trap ... EXIT INT TERM`; `:121–122` i `:253–254` rejestrują `.env-render.sed` i `.nginx-render.sed`; `fail()` robi `exit 1`, więc trap EXIT czyści także przy błędzie. Oba pliki nadal są w `~/.hydra` (700), nie w repo |
| 4 | N2: brak `ready.stamp` | **ZAMKNIĘTE** | `measure.sh:168–174` — brak znacznika ustawia `STARTUP_SOURCE="...; brak ready.stamp"` i wraca z `BOOT_TO_READY="n/a"`, bez podstawiania `now`. Nie ma już zawyżonego czasu |
| 5 | N5: AC7 ciasteczkiem urządzenia | **ZAMKNIĘTE** | `POC-RUNBOOK.md:358–372` — osobny `curl -c DEV_JAR` na `/assistant/api/onboarding` z kodem parowania; `assistant.py:2502–2517` wydaje ciasteczko urządzenia (`devices.issue`). `POC-RUNBOOK.md:410–416` jawnie: „Użyj DEV_JAR… Sesja admina nie jest dowodem AC7” |
| 6 | AC8/AC15 w runbooku | **CZĘŚCIOWO** | AC15: `POC-RUNBOOK.md:591` zgadza się ze spec `cd api && python -m pytest tests`; AC8: runbook opisuje profil admina i rolę (`:374–380`) zgodnie ze spec. **Brakuje dowodu 401** dla nowego zdania AC8 „dostęp do `/admin/api` nadal wymaga hasła, nie urządzenia” — w runbooku nie ma żadnej komendy sprawdzającej 401 z `DEV_JAR` |

## 2. Jedyny otwarty punkt

**AC8 / 401 (ważny, dokumentacyjny).** Spec (`POC-SPEC.md:86`) wymaga dowodu, że urządzenie nie dostaje dostępu do `/admin/api`. Runbook tego nie sprawdza. Poprawka to dwie linie, np.:

```bash
curl -sk -b "$DEV_JAR" -o /dev/null -w '%{http_code}\n' "$BASE/admin/api/overview"  # oczekiwane 401
curl -sk -b "$JAR"     -o /dev/null -w '%{http_code}\n' "$BASE/admin/api/overview"  # oczekiwane 200
```

Bez tego Faza 1 zbierze dowód parowania, ale nie dowód rozdzielenia sesji admina i urządzenia, które nowy AC8 wprost wymaga.

## 3. Co się zmieniło poza zakresem (potwierdzone przy okazji)

- AC14 w `POC-SPEC.md` mówi teraz **PSS** (zgodnie z `measure.sh`), więc rozjazd N3 z poprzedniej rundy zniknął.
- `POC-SPEC.md`, `MISSION.md` i `INSTALLER-SPEC.md` mówią teraz o **S24 Ultra jako pierwszym urządzeniu**, a S8 jest opcjonalny — rozjazd S24/S8 zniknął.
- AC15 w `POC-SPEC.md` nie ma już baseline’u 29; runbook i spec są zgodne.
- N6–N9/N11 nie były przedmiotem tej rundy (zakres zawężony), więc ich nie potwierdzam ponownie.

## 4. Stan repo

- `C:\AI\HYDRA-POCKET`: HEAD `2c33ebe`, tylko `?? docs/android-host/` i `?? pocket/`; brak zmian w `api/`, `android/`, `scripts/`, `nginx/`, `dashboard/`; zero commitów.
- `C:\AI\HYDRA`: HEAD `2c33ebe`, czyste drzewo.

## 5. Werdykt

**GO z jednym warunkiem:** Faza 0 jest gotowa do wykonania na S24 Ultra, ale przed zbieraniem dowodu AC8 trzeba dopisać do runbooka test 401 dla `/admin/api` z ciasteczkiem urządzenia (i 200 z sesją admina).
