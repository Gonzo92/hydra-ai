# PRODUCTION-REVIEW — wdrożenie 33e0b46 na Pi (tylko odczyt)

| Pole | Wartość |
| --- | --- |
| Host | `gonzo@192.168.68.68` (hostname `omarchy`), uptime 2 dni 21:59 |
| Repo na Pi | `/opt/hydra`, `HYDRA_VERSION=33e0b46` |
| Data | 2026-11-28, ok. 20:13 czasu hosta (19:09–19:13 UTC dla API) |
| Metoda | SSH tylko do odczytu: `curl`, `docker ps/inspect/logs`, `docker exec ... psql -c '\\d request_log'`, porównanie `.env` z backupem |
| Zmiany | wyłącznie ten plik; zero restartów, zero zapisów na Pi, zero commitów |

**Werdykt: GO.** Wdrożenie jest spójne: API odpowiada jako `33e0b46`, migracja `is_local` jest na produkcyjnej bazie, nowe endpointy zwracają 401 bez sesji, admin loguje się poprawnie, a pozostałe kontenery nie zostały zrestartowane. Jedyne ograniczenie dowodowe: nie testowałem bootstrapu z **ciasteczkiem urządzenia** (wymagałoby nowego parowania/zapisu); sprawdziłem 401 bez sesji i 200 z sesją admina.

## 1. Wersja i health

```text
GET /healthz  -> 200 {"status":"ok","version":"33e0b46"}
GET /health   -> 200 {"status":"ok","version":"33e0b46",
                       "checks":{"database":{"ok":true,"version":"16.16"},
                                 "litellm":{"ok":true,"status":200},
                                 "gateway":{"ok":true,"eligible_models":12}}}
```

`HYDRA_VERSION=33e0b46` w `/opt/hydra/.env` (linia 61). Wersja Postgresa: **16.16**. LiteLLM zdrowy, gateway 12 modeli.

## 2. Migracja `request_log.is_local`

`docker exec hydra-db-1 psql -U hydra -d hydra -c '\d request_log'`:

```text
 is_local          | boolean                  |           | not null | false
Indexes:
    "request_log_local_idx" btree (is_local, ts DESC)
    "request_log_provider_idx" btree (provider, ts DESC)
```

Kolumna istnieje, jest `NOT NULL` z `DEFAULT false`; indeks `request_log_local_idx` istnieje. To potwierdza, że `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` z `schema.sql` wykonał się na działającej bazie.

## 3. Nowe endpointy bez sesji

```text
GET /assistant/api/briefing/widget -> 401
GET /assistant/api/briefing        -> 401
GET /assistant/api/bootstrap       -> 401
GET /healthz (TLS)                 -> 200
```

Widget nie zwraca 404, więc route jest wdrożony i wymaga uwierzytelnienia.

## 4. Logowanie admina i bootstrap

Skrypt na Pi (hasło z `.env` w zmiennej, nie w argv i nie w logu):

```text
has_password=yes
admin login POST /admin/api/login -> 200
cookie_set=yes
/admin/api/session                -> 200
/assistant/api/bootstrap          -> 200
/assistant/api/briefing           -> 200
/assistant/api/briefing/widget    -> 200
```

Sesja admina działa; bootstrap i briefing odpowiadają 200 po zalogowaniu. **Nie testowałem ścieżki ciasteczka urządzenia** (wymagałaby nowego parowania, czyli zapisu); bez sesji endpointy zwracają 401, więc nie ma 404/500.

## 5. Kontenery

```text
hydra-api-1     Up 3 minutes (healthy)   restart=0  started 2026-11-28T19:09:52Z
hydra-db-1      Up 2 days (healthy)      restart=0  started 2026-11-25T21:12:01Z
hydra-litellm-1 Up 2 days (healthy)      restart=0  started 2026-11-25T21:12:01Z
hydra-web-1     Up 34 hours (healthy)    restart=0  started 2026-11-27T09:27:57Z
hydra-n8n-1     Up 2 days (no health)    restart=0  started 2026-11-25T21:12:01Z
hydra-mock-1    Up 2 days (healthy)      restart=0  started 2026-11-25T21:12:01Z
```

Tylko `hydra-api-1` ma świeży start (recreate wdrożenia); db, litellm, n8n i mock działają od 25.11, web od 27.11, wszystkie z `RestartCount=0`. Brak restartu innych usług przy tej zmianie.

## 6. Logi API

`docker logs --since 5m hydra-api-1`:

- brak linii pasujących do `error|traceback|exception|critical|failed`;
- w ogonie tylko `GET /healthz 200`, `GET /health` 200 i trzy `401 Unauthorized` dla nowych endpointów (moje testy bez sesji);
- brak śladów wyjątków przy starcie.

## 7. `.env` a kopia w `/tmp`

Backup: `/tmp/hydra-env-backup-20261128-200928` (plik, nie katalog).

```text
current_line_count=61  backup_line_count=61
non_version_diff_rc=0   # po wyłączeniu linii HYDRA_VERSION
version_current_ok=yes  # HYDRA_VERSION=33e0b46
```

Poza `HYDRA_VERSION` plik `.env` jest identyczny z kopią; żadna inna zmienna nie została nadpisana.

## 8. Pochodzenie kodu i dokumentacja

To jedyne miejsce, które wymaga poprawki dokumentacyjnej/operacyjnej.

- `/opt/hydra` na Pi ma **HEAD `2c33ebe`**, 23 zmodyfikowane pliki w `api/app/` i **nie zawiera obiektów commitów** `33e0b46` ani `38c09c5` (`git cat-file` → „Not a valid object name”).
- `HYDRA_VERSION=33e0b46` jest ustawione ręcznie w `.env`; API je raportuje.
- Hashe kluczowych plików na Pi są identyczne z HYDRA-POCKET dla `33e0b46` (`registry.py`, `reporting.py`, `schema.sql`, `main.py`; lokalnie `git diff 33e0b46 --` dla nich pusty), więc **treść wdrożonego kodu odpowiada commitowi**, ale produkcja nie jest czystym checkoutem tego commita.
- `docs/HANDOVER.md:27` mówi: „Production checkout `/opt/hydra` on the Pi (git repo, branch `master`)”, a dalej: „Commits are made on the Pi”. Obecny stan tego nie spełnia — to kopia robocza na starym HEAD, bez commitów `33e0b46`/`38c09c5`.
- Wniosek: wdrożenie działa, ale provenance i ewentualny rollback nie są wiarygodne bez commita/checkoutu na Pi. Trzeba albo doprowadzić `/opt/hydra` do `33e0b46` (i usunąć 23 lokalne modyfikacje po potwierdzeniu, że są w commicie), albo zmienić HANDOVER na opis deployu kopiowanego i ręcznego `HYDRA_VERSION`.

## 9. Werdykt

**GO dla produkcji z warunkiem dokumentacyjnym.** Wszystkie sprawdzalne punkty runtime przechodzą; migracja jest zastosowana, API zdrowe, pozostałe kontenery nietknięte. Przed uznaniem wdrożenia za w pełni prześledzone trzeba naprawić rozjazd `/opt/hydra` (git HEAD `2c33ebe` + 23 dirty pliki) z deklarowanym `33e0b46` w HANDOVER. Do ewentualnego domknięcia pozostaje też test bootstrapu z prawdziwym ciasteczkiem urządzenia (wymaga nowego parowania).
